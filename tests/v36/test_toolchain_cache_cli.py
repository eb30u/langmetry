"""Offline unit tests for toolchain caching, safe archives, resume and CLI."""
from __future__ import annotations

import contextlib
import io
import json
import os
import stat
import subprocess
import sys
import tarfile
import tempfile
import unittest
import urllib.request
import zipfile
from pathlib import Path
from unittest import mock

from tools.v36.toolchain import (
    Target,
    TargetLock,
    ToolchainError,
    ToolResolution,
    VersionObservation,
    cache_root,
    disk_usage,
    install_archive,
    load_catalog,
    plan_install,
    prepare,
    resolve_tool,
    verify_archive_sha256,
    verify_cached_install,
)
from tools.v36.toolchain.cli import main as cli_main
from tools.v36.toolchain.model import Target as TargetModel


def make_zip(entries: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name, data in entries.items():
            zf.writestr(name, data)
    return buf.getvalue()


def sha256_hex(data: bytes) -> str:
    import hashlib
    return hashlib.sha256(data).hexdigest()


def write_lock(tools: dict) -> TargetLock:
    return TargetLock(target_id="linux-x86_64", tools=tools)


def local_asset(tool: str, version: str, archive_bytes: bytes, tmp: Path, executables: dict, strip_components: int = 1) -> dict:
    archive_path = tmp / f"{tool}-{version}.zip"
    archive_path.write_bytes(archive_bytes)
    return {
        "tool": tool,
        "version": version,
        "target": "linux-x86_64",
        "install": "archive",
        "archive": "zip",
        "url": archive_path.as_uri(),
        "sha256": sha256_hex(archive_bytes),
        "size": len(archive_bytes),
        "executables": executables,
        "strip_components": strip_components,
    }


class ChecksumAndArchiveTests(unittest.TestCase):
    def test_checksum_verification_and_mismatch(self):
        with tempfile.TemporaryDirectory() as td:
            f = Path(td) / "a.zip"
            f.write_bytes(b"hello archive")
            good = sha256_hex(b"hello archive")
            self.assertEqual(verify_archive_sha256(f, good.upper()), good)
            with self.assertRaises(ToolchainError) as cm:
                verify_archive_sha256(f, "0" * 64)
            self.assertEqual(cm.exception.diagnostic.code, "CHECKSUM_MISMATCH")
            with self.assertRaises(ToolchainError):
                verify_archive_sha256(f, good, expected_size=999)
            with self.assertRaises(ToolchainError):
                verify_archive_sha256(f, "not-a-sha")

    def test_dry_run_is_pure_no_writes_no_network(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            blob = make_zip({"pkg/bin/tool": b"binary"})
            asset = local_asset("tool", "1.2.3", blob, tmp, {"tool": "bin/tool"})
            cache_dir = tmp / "cache"
            with mock.patch.object(urllib.request, "urlopen", side_effect=AssertionError("network forbidden")):
                out = install_archive(asset, cache_dir, dry_run=True)
            self.assertTrue(out["dry_run"])
            self.assertFalse(out["installed"])
            self.assertFalse(cache_dir.exists())

    def test_install_verify_tamper_and_reuse(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            blob = make_zip({"pkg/bin/tool": b"binary-v1"})
            asset = local_asset("tool", "1.2.3", blob, tmp, {"tool": "bin/tool"})
            cache_dir = tmp / "cache"
            rec = install_archive(asset, cache_dir, dry_run=False)
            self.assertTrue(rec["installed"])
            dest = Path(rec["path"])
            self.assertTrue((dest / "receipt.json").is_file())
            self.assertEqual((dest / "bin" / "tool").read_bytes(), b"binary-v1")

            expected = {"tool": "tool", "version": "1.2.3", "target": "linux-x86_64", "sha256": asset["sha256"]}
            ok, diags = verify_cached_install(dest, expected=expected)
            self.assertTrue(ok, diags)

            # Tamper with installed binary -> verification and cache resolution reject it.
            (dest / "bin" / "tool").write_bytes(b"tampered")
            ok2, diags2 = verify_cached_install(dest, expected=expected)
            self.assertFalse(ok2)
            self.assertTrue(diags2)

            lock = write_lock({"tool": {k: asset[k] for k in ("version", "sha256", "url", "archive", "size", "executables", "strip_components")}})
            rt = resolve_tool("tool", Target("linux", "x86_64"), lock, load_catalog(), env={"PATH": ""}, cache_dir=cache_dir)
            self.assertNotEqual(rt.source, "cache")

            # Reinstall from verified archive repairs tampered cache deterministically.
            rec2 = install_archive(asset, cache_dir, dry_run=False)
            self.assertTrue(verify_cached_install(Path(rec2["path"]), expected=expected)[0])

    def test_unsafe_zip_entries_rejected_without_escape(self):
        cases = [
            {"../evil.txt": b"bad"},
            {"/abs_evil.txt": b"bad"},
            {"C:\\evil.txt": b"bad"},
            {"pkg/../../evil2.txt": b"bad"},
        ]
        for entries in cases:
            with self.subTest(entries=list(entries)):
                with tempfile.TemporaryDirectory() as td:
                    tmp = Path(td)
                    blob = make_zip(entries)
                    asset = local_asset("badtool", "1.0.0", blob, tmp, {}, strip_components=0)
                    with self.assertRaises(ToolchainError) as cm:
                        install_archive(asset, tmp / "cache", dry_run=False)
                    self.assertEqual(cm.exception.diagnostic.code, "ARCHIVE_UNSAFE")
                    self.assertFalse((tmp / "evil.txt").exists())
                    self.assertFalse((tmp / "evil2.txt").exists())
                    self.assertFalse(list((tmp / "cache").rglob("*.part")) if (tmp / "cache").exists() else [])

    def test_zip_symlink_and_tar_symlink_and_traversal_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w") as zf:
                info = zipfile.ZipInfo("link")
                info.create_system = 3
                info.external_attr = (stat.S_IFLNK | 0o777) << 16
                zf.writestr(info, "../../outside")
            asset = local_asset("ziplink", "1.0.0", buf.getvalue(), tmp, {}, strip_components=0)
            with self.assertRaises(ToolchainError) as cm:
                install_archive(asset, tmp / "cache1", dry_run=False)
            self.assertEqual(cm.exception.diagnostic.code, "ARCHIVE_UNSAFE")

            tar_bytes = io.BytesIO()
            with tarfile.open(fileobj=tar_bytes, mode="w") as tf:
                ti = tarfile.TarInfo("pkg/link")
                ti.type = tarfile.SYMTYPE
                ti.linkname = "../../outside"
                tf.addfile(ti)
            tpath = tmp / "t.tar"
            tpath.write_bytes(tar_bytes.getvalue())
            tasset = {
                "tool": "tlink", "version": "1.0.0", "target": "linux-x86_64",
                "archive": "tar", "local_path": str(tpath),
                "sha256": sha256_hex(tar_bytes.getvalue()), "executables": {},
            }
            with self.assertRaises(ToolchainError) as cm2:
                install_archive(tasset, tmp / "cache2", dry_run=False)
            self.assertEqual(cm2.exception.diagnostic.code, "ARCHIVE_UNSAFE")

            # Plain tar traversal too.
            tar2 = io.BytesIO()
            with tarfile.open(fileobj=tar2, mode="w") as tf:
                data = b"bad"
                ti = tarfile.TarInfo("pkg/../../escape.txt")
                ti.size = len(data)
                tf.addfile(ti, io.BytesIO(data))
            t2path = tmp / "t2.tar"
            t2path.write_bytes(tar2.getvalue())
            tasset2 = dict(tasset, local_path=str(t2path), sha256=sha256_hex(tar2.getvalue()))
            with self.assertRaises(ToolchainError):
                install_archive(tasset2, tmp / "cache3", dry_run=False)

    def test_wrong_checksum_rejected_before_extraction(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            blob = make_zip({"pkg/bin/tool": b"ok"})
            asset = local_asset("tool", "1.2.3", blob, tmp, {"tool": "bin/tool"})
            asset["sha256"] = "0" * 64
            with self.assertRaises(ToolchainError) as cm:
                install_archive(asset, tmp / "cache", dry_run=False)
            self.assertEqual(cm.exception.diagnostic.code, "CHECKSUM_MISMATCH")
            cache = tmp / "cache"
            self.assertFalse((cache / "tool").exists())
            self.assertFalse(list(cache.rglob("*.part")) if cache.exists() else [])

    def test_insecure_url_and_offline_mode_fail_closed(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            bad_url = dict(local_asset("t", "1.0.0", make_zip({"a/b": b"x"}), tmp, {}),
                           url="http://example.com/x.zip")
            with self.assertRaises(ToolchainError):
                install_archive(bad_url, tmp / "cache", dry_run=False)

            https_asset = dict(bad_url, url="https://example.invalid/x.zip")
            called = []
            with self.assertRaises(ToolchainError) as cm:
                install_archive(https_asset, tmp / "cache", dry_run=False, offline=True,
                                fetcher=lambda *a, **k: called.append(1))
            self.assertEqual(cm.exception.diagnostic.code, "OFFLINE_MODE")
            self.assertEqual(called, [])

    def test_plan_install_pure_and_system_only(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            lock = write_lock({
                "node": {"version": "22.18.0", "install": "archive", "sha256": "a" * 64, "url": "https://example.invalid/n.zip", "size": 10},
                "cl": {"version": "19.44.35207", "install": "system-only"},
            })
            cat = load_catalog()
            plan = plan_install(lock, Target("linux", "x86_64"), cat, selected_tools=["node", "cl"], cache_dir=tmp / "cache")
            self.assertFalse((tmp / "cache").exists())
            actions = {e["tool"]: e["action"] for e in plan.entries}
            self.assertEqual(actions["cl"], "manual-system-only")
            self.assertEqual(actions["node"], "download-and-extract")
            self.assertIsInstance(plan.as_dict(), dict)


class PrepareAndDiskTests(unittest.TestCase):
    def test_resumable_prepare_and_idempotence(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            a_blob = make_zip({"pkg/bin/toola": b"aaa"})
            b_blob = make_zip({"pkg/bin/toolb": b"bbb"})
            a_path = tmp / "a.zip"
            a_path.write_bytes(a_blob)
            b_path = tmp / "b.zip"
            b_path.write_bytes(b_blob)
            lock = write_lock({
                "toola": {"version": "1.0.0", "install": "archive", "archive": "zip",
                          "url": a_path.as_uri(), "sha256": sha256_hex(a_blob), "size": len(a_blob),
                          "executables": {"toola": "bin/toola"}, "strip_components": 1},
                "toolb": {"version": "2.0.0", "install": "archive", "archive": "zip",
                          "url": b_path.as_uri(), "sha256": sha256_hex(b_blob), "size": len(b_blob),
                          "executables": {"toolb": "bin/toolb"}, "strip_components": 1},
            })
            cat = load_catalog()
            cache_dir = tmp / "cache"
            (cache_dir).mkdir()
            (cache_dir / "keep-me.txt").write_text("unrelated", encoding="utf-8")
            state_path = tmp / "state.json"

            fail_once = {"pending": True}

            def flaky_fetcher(url, dest_part, max_bytes=None):
                if url == b_path.as_uri() and fail_once["pending"]:
                    fail_once["pending"] = False
                    Path(dest_part).write_bytes(b"corrupt partial download")
                    raise RuntimeError("simulated interruption")
                Path(dest_part).write_bytes(a_blob if url == a_path.as_uri() else b_blob)

            first = prepare(
                Target("linux", "x86_64"), ["toola", "toolb"], lock, cat, cache_dir,
                resume=True, state_path=state_path, offline=True, fetcher=flaky_fetcher,
                env={"PATH": ""}, probe=False,
            )
            self.assertFalse(first.ok)
            statuses1 = {r["tool"]: r["status"] for r in first.results}
            self.assertIn(statuses1["toola"], ("installed", "reused"))
            self.assertEqual(statuses1["toolb"], "failed")
            self.assertTrue(state_path.is_file())
            self.assertTrue((cache_dir / "keep-me.txt").is_file())

            second = prepare(
                Target("linux", "x86_64"), ["toola", "toolb"], lock, cat, cache_dir,
                resume=True, state_path=state_path, offline=True, fetcher=flaky_fetcher,
                env={"PATH": ""}, probe=False,
            )
            self.assertTrue(second.ok, second.as_dict())
            statuses2 = {r["tool"]: r["status"] for r in second.results}
            self.assertEqual(statuses2["toola"], "skipped-verified")
            self.assertEqual(statuses2["toolb"], "installed")

            third = prepare(
                Target("linux", "x86_64"), ["toola", "toolb"], lock, cat, cache_dir,
                resume=True, state_path=state_path, offline=True, fetcher=flaky_fetcher,
                env={"PATH": ""}, probe=False,
            )
            self.assertTrue(third.ok)
            self.assertTrue(all(r["status"] == "skipped-verified" for r in third.results))
            self.assertTrue((cache_dir / "keep-me.txt").is_file())

    def test_disk_usage_reporting_and_missing_dir(self):
        with tempfile.TemporaryDirectory() as td:
            cache = Path(td) / "cache"
            self.assertEqual(disk_usage(cache)["total_bytes"], 0)
            f1 = cache / "toola" / "1.0.0" / "linux-x86_64" / "abc" / "bin" / "toola"
            f1.parent.mkdir(parents=True)
            f1.write_bytes(b"12345")
            f2 = cache / "toola" / "1.0.0" / "linux-x86_64" / "abc" / "receipt.json"
            f2.write_bytes(b"1234567890")
            d = disk_usage(cache)
            self.assertEqual(d["total_bytes"], 15)
            self.assertEqual(d["tools"]["toola"], 15)
            self.assertIn("free_bytes", d)


class CliTests(unittest.TestCase):
    def setUp(self):
        self.tmp_obj = tempfile.TemporaryDirectory()
        self.tmp = Path(self.tmp_obj.name)
        self.cache = self.tmp / "cache"

        # Fixture catalog: toola is system-only; arc tool is archive.
        self.blob = make_zip({"pkg/bin/arctool": b"archive-tool"})
        arc_path = self.tmp / "arc.zip"
        arc_path.write_bytes(self.blob)
        self.cat_path = self.tmp / "cat.json"
        self.cat_path.write_text(json.dumps({
            "schema_version": "1.0.0",
            "tools": {
                "toola": {"aliases": ["toola"], "kind": "runtime", "install": "system-only",
                          "probe": [["{exe}", "--version"]], "version_pattern": r"toola (\d+\.\d+\.\d+)"},
                "arctool": {"aliases": ["arctool"], "kind": "compiler", "install": "archive",
                            "probe": [["{exe}", "--version"]], "version_pattern": r"(\d+\.\d+\.\d+)"},
            },
        }), encoding="utf-8")
        self.lock_path = self.tmp / "lock.json"
        self.lock_path.write_text(json.dumps({
            "schema_version": "1.0.0",
            "targets": {
                "linux-x86_64": {
                    "tools": {
                        "toola": {"version": "1.2.3", "install": "system-only"},
                        "arctool": {
                            "version": "1.0.0", "install": "archive", "archive": "zip",
                            "url": arc_path.as_uri(), "sha256": sha256_hex(self.blob),
                            "size": len(self.blob), "executables": {"arctool": "bin/arctool"},
                            "strip_components": 1,
                        },
                    }
                }
            },
        }), encoding="utf-8")

    def tearDown(self):
        self.tmp_obj.cleanup()

    def run_cli(self, args: list[str]) -> tuple[int, dict | None, str]:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = cli_main(args)
        text = buf.getvalue()
        data = json.loads(text) if "--json" in args and text.strip().startswith("{") else None
        return code, data, text

    def base_args(self) -> list[str]:
        return ["--catalog", str(self.cat_path), "--lock", str(self.lock_path), "--cache", str(self.cache)]

    def test_doctor_list_and_stable_envelope(self):
        bindir = self.tmp / "bin"
        bindir.mkdir()
        (bindir / "toola.exe").write_bytes(b"x")
        with mock.patch.dict(os.environ, {"PATH": str(bindir), "PATHEXT": ".EXE"}, clear=False):
            code, env, _ = self.run_cli(["doctor", "--json", "--target", "linux-x86_64", *self.base_args()])
        self.assertIsNotNone(env)
        for key in ("command", "schema_version", "target", "environment_id", "ok", "diagnostics", "data"):
            self.assertIn(key, env)
        self.assertEqual(env["command"], "doctor")
        self.assertEqual(env["target"], "linux-x86_64")
        self.assertFalse(self.cache.exists())

        code, env, _ = self.run_cli(["list", "--json", "--target", "linux-x86_64", "--usage", *self.base_args()])
        self.assertEqual(code, 0)
        self.assertTrue(env["ok"])
        ids = {t["id"]: t for t in env["data"]["tools"]}
        self.assertEqual(ids["arctool"]["pinned_version"], "1.0.0")
        self.assertEqual(ids["arctool"]["state"], "missing")

    def test_install_dry_run_default_and_apply_offline_local_archive(self):
        # Default (no --apply) is dry-run.
        code, env, _ = self.run_cli([
            "install", "--json", "--tools", "arctool", "--target", "linux-x86_64", *self.base_args()
        ])
        self.assertEqual(code, 0)
        self.assertTrue(env["data"]["dry_run"])
        self.assertFalse(self.cache.exists())

        code, env, _ = self.run_cli([
            "install", "--json", "--apply", "--offline", "--tools", "arctool", "--target", "linux-x86_64", *self.base_args()
        ])
        self.assertEqual(code, 0, env)
        self.assertTrue(self.cache.exists())
        tools = {t["id"]: t for t in self.run_cli(["list", "--json", "--target", "linux-x86_64", *self.base_args()])[1]["data"]["tools"]}
        self.assertEqual(tools["arctool"]["state"], "cache")

    def test_prepare_resume_and_smoke_with_fake_probe(self):
        code, env, _ = self.run_cli([
            "prepare", "--json", "--offline", "--tools", "arctool", "--target", "linux-x86_64",
            "--state", str(self.tmp / "prep-state.json"), *self.base_args(),
        ])
        self.assertEqual(code, 0, env)
        self.assertTrue(env["ok"])

        fake_obs = VersionObservation("arctool", self.cache / "x", "1.0.0", "passed", ("x", "--version"), None)
        with mock.patch("tools.v36.toolchain.cli.probe_version", return_value=fake_obs):
            code, env, _ = self.run_cli([
                "smoke", "--json", "--tools", "arctool", "--target", "linux-x86_64", *self.base_args(),
            ])
        self.assertEqual(code, 0, env)
        self.assertTrue(env["data"]["results"][0]["ok"])

    def test_check_manifest_and_error_exit_codes(self):
        root = self.tmp / "repo"
        impl = root / "implementations" / "demo"
        impl.mkdir(parents=True)
        (impl / "calc.txt").write_text("source", encoding="utf-8")
        (impl / "meta.json").write_text(json.dumps({
            "schema_version": "1.0.0", "slug": "demo", "language": "Demo",
            "source": "calc.txt", "source_files": ["calc.txt"],
            "run": [["toola", "calc.txt"]], "build": None, "toolchain": ["toola"],
            "dependencies": [], "compiler": {"name": "toola", "version": None, "kind": "interpreter"},
        }), encoding="utf-8")
        bindir = self.tmp / "bin2"
        bindir.mkdir()
        (bindir / "toola").write_bytes(b"fake")

        code, env, _ = self.run_cli([
            "check", "--json", "--lang", "demo", "--root", str(root),
            "--target", "windows-x86_64", "--catalog", str(self.cat_path),
            "--lock", str(self.lock_path), "--cache", str(self.cache),
        ])
        # toola.exe in bindir? Only toola (extensionless) created -> Windows won't find toola.
        self.assertIsNotNone(env)
        self.assertFalse(env["ok"])
        self.assertEqual(code, 1)

        (bindir / "toola.exe").write_bytes(b"fake")
        with mock.patch.dict(os.environ, {"PATH": str(bindir), "PATHEXT": ".EXE"}, clear=False):
            code, env, _ = self.run_cli([
                "check", "--json", "--lang", "demo", "--root", str(root),
                "--target", "windows-x86_64", "--catalog", str(self.cat_path),
                "--lock", str(self.lock_path), "--cache", str(self.cache),
            ])
        self.assertEqual(code, 0, env)

        code, env, _ = self.run_cli([
            "check", "--json", "--lang", "../bad", "--root", str(root), *self.base_args(),
        ])
        self.assertEqual(code, 2)
        self.assertFalse(env["ok"])
        self.assertTrue(any(d["code"] == "INVALID_SLUG" for d in env["diagnostics"]))

        code, env, _ = self.run_cli([
            "check", "--json", "--lang", "missing", "--root", str(root), *self.base_args(),
        ])
        self.assertEqual(code, 1)
        self.assertFalse(env["ok"])

    def test_module_entrypoint_offline_list(self):
        proc = subprocess.run(
            [sys.executable, "-B", "-m", "tools.v36.toolchain", "list", "--json",
             "--catalog", str(self.cat_path), "--lock", str(self.lock_path), "--cache", str(self.cache)],
            cwd=Path(__file__).resolve().parents[2],
            capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        payload = json.loads(proc.stdout)
        self.assertTrue(payload["ok"])
        self.assertFalse(self.cache.exists())


if __name__ == "__main__":
    unittest.main()
