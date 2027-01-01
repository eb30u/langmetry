"""Offline regression tests for E01 review findings F01-F22 and lookup/cache propagation.

Every fixture is synthetic and local to TemporaryDirectory; network is blocked in setUp/tearDown.
Run: py -3.12 -B -m unittest discover -s tests/v36 -p "test_toolchain*.py"
"""
from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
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
    Catalog, Target, TargetLock, ToolchainError, ToolResolution, VersionObservation,
    check_requirements, install_archive, load_catalog, load_lock, load_manifest,
    normalize_version, plan_install, prepare, probe_version, resolve_command, resolve_tool,
    select_alternative, verify_cached_install, verify_pins, install_archive as _ia,
)
from tools.v36.toolchain.cache import _safe_rel_path, install_dir
from tools.v36.toolchain.cli import main as cli_main
from tools.v36.toolchain.resolve import _path_dirs

REPO = Path(__file__).resolve().parents[2]
CATALOG = load_catalog()
WIN = Target("windows", "x86_64", "native")
LIN = Target("linux", "x86_64", "native")


def sha256_hex(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def zip_bytes(mapping: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for k, v in mapping.items():
            zf.writestr(k, v)
    return buf.getvalue()


def make_win_exe(path: Path, content: bytes = b"MZ-real-binary") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return path


def make_posix_tool(path: Path, body: str = "#!/bin/sh\necho ok\n") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")
    if os.name == "posix":
        path.chmod(0o755)
    return path


def asset_for(tool: str, blob: bytes, tmp: Path, executables: dict, strip: int = 1,
              target: str = "linux-x86_64") -> dict:
    p = tmp / f"{tool}-{len(blob)}.zip"
    p.write_bytes(blob)
    return {
        "tool": tool, "version": "1.0.0", "target": target, "install": "archive",
        "archive": "zip", "local_path": str(p), "url": p.as_uri(),
        "sha256": sha256_hex(blob), "size": len(blob),
        "executables": executables, "strip_components": strip,
    }


def run_cli(args: list[str]) -> tuple[int, dict | None]:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = cli_main(args)
    txt = buf.getvalue()
    data = json.loads(txt) if txt.strip().startswith("{") else None
    return code, data


class OfflineGuard(unittest.TestCase):
    def setUp(self):
        self._net_patch = mock.patch(
            "urllib.request.OpenerDirector.open",
            side_effect=AssertionError("network forbidden in A05R remediation tests"),
        )
        self._net_patch.start()

    def tearDown(self):
        self._net_patch.stop()


class CacheIntegrityTests(OfflineGuard):
    # F01 + F03
    def test_F01_cache_returns_only_verified_receipt_executables(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            blob = zip_bytes({"pkg/bin/tool": b"good-binary", "pkg/extra/data.bin": b"orig-extra"})
            asset = asset_for("tool", blob, tmp, {"tool": "bin/tool"})
            cache = tmp / "cache"
            rec = install_archive(asset, cache, dry_run=False)
            dest = Path(rec["path"])
            expected_pin = "1.0.0"
            lock = TargetLock("linux-x86_64", {"tool": {
                "version": expected_pin, "sha256": asset["sha256"], "executables": {"tool": "bin/tool"},
            }})
            good = resolve_tool("tool", LIN, lock, CATALOG, env={"PATH": ""}, cache_dir=cache)
            self.assertEqual(good.source, "cache")
            self.assertIsNone(good.version)
            self.assertEqual(getattr(good, "expected_version", None), expected_pin)
            self.assertEqual(getattr(good, "archive_sha256", None), asset["sha256"])
            self.assertEqual(getattr(good, "verified_sha256", None), sha256_hex(b"good-binary"))

            # Tamper non-executable file -> full inventory check must reject cache.
            (dest / "extra" / "data.bin").write_bytes(b"TAMPERED")
            rt_tam = resolve_tool("tool", LIN, lock, CATALOG, env={"PATH": ""}, cache_dir=cache)
            self.assertNotEqual(rt_tam.source, "cache")
            (dest / "extra" / "data.bin").write_bytes(b"orig-extra")

            # Lock overriding executable to non-receipt file or escaping path must not be returned.
            for bad_rel in ("extra/data.bin", os.path.relpath(tmp / "outside.exe", dest).replace("\\", "/")):
                (tmp / "outside.exe").write_bytes(b"outside")
                bad_lock = TargetLock("linux-x86_64", {"tool": {
                    "version": "1.0.0", "sha256": asset["sha256"], "executables": {"tool": bad_rel},
                }})
                rt_bad = resolve_tool("tool", LIN, bad_lock, CATALOG, env={"PATH": ""}, cache_dir=cache)
                self.assertNotEqual(rt_bad.source, "cache")
                if rt_bad.executable is not None:
                    self.assertTrue(rt_bad.executable.resolve().is_relative_to(cache.resolve()))

    # F02
    def test_F02_multi_executable_map_selects_matching_tool(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            blob = zip_bytes({"pkg/bin/gcc": b"gcc", "pkg/bin/gxx": b"gxx"})
            asset = asset_for("gxx", blob, tmp, {"gcc": "bin/gcc", "gxx": "bin/gxx"})
            cache = tmp / "cache"
            install_archive(asset, cache, dry_run=False)
            entry = dict(asset, executables={"gcc": "bin/gcc", "gxx": "bin/gxx"})
            lock = TargetLock("linux-x86_64", {"gxx": entry})
            cat = Catalog({"tools": {
                "gxx": {"aliases": ["gxx"], "install": "archive"},
                "gcc": {"aliases": ["gcc"], "install": "archive"},
            }})
            rt_gxx = resolve_tool("gxx", LIN, lock, cat, env={"PATH": ""}, cache_dir=cache)
            self.assertEqual(rt_gxx.source, "cache")
            self.assertEqual(rt_gxx.executable.name, "gxx")
            rt_gcc = resolve_tool("gcc", LIN, lock, cat, env={"PATH": ""}, cache_dir=cache)
            # gcc is a different canonical tool not keyed in lock -> no false cache hit.
            self.assertNotEqual(rt_gcc.source, "cache")

    # F03
    def test_F03_placeholder_cache_resolution_verifies_libraries_and_target_existence(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            blob = zip_bytes({"pkg/lib/libx.a": b"lib-good", "pkg/bin/mytool": b"tool"})
            asset = asset_for("mytool", blob, tmp, {"mytool": "bin/mytool"})
            cache = tmp / "cache"
            rec = install_archive(asset, cache, dry_run=False)
            dest = Path(rec["path"])
            lock = TargetLock("linux-x86_64", {"mytool": dict(asset, executables={"mytool": "bin/mytool"})})
            (tmp / "run").write_bytes(b"#!/bin/sh\n")

            good = resolve_command(["./run", "{tool:mytool}/lib/libx.a"], tmp, LIN, env={"PATH": ""}, lock=lock, catalog=CATALOG, cache_dir=cache)
            self.assertTrue(good.ok, good.as_dict())

            (dest / "lib" / "libx.a").write_bytes(b"TAMPERED-LIB")
            bad = resolve_command(["./run", "{tool:mytool}/lib/libx.a"], tmp, LIN, env={"PATH": ""}, lock=lock, catalog=CATALOG, cache_dir=cache)
            self.assertFalse(bad.ok)

            # Missing referenced target path via explicit tool_paths is rejected too.
            missing_ref = resolve_command(
                ["./run", "{tool:mytool}/lib/missing.a"], tmp, LIN, env={"PATH": ""},
                tool_paths={"mytool": tmp / "some_root"},
            )
            self.assertFalse(missing_ref.ok)


class PinAndVersionTests(OfflineGuard):
    # F04
    def test_F04_lock_pins_enforced_and_unprobed_version_not_faked(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            bdir = tmp / "bin"
            make_win_exe(bdir / "node.exe")
            lock = TargetLock("windows-x86_64", {"node": {"version": "22.18.0", "install": "system-only"}})
            meta = {"run": [["node", "calc.js"]], "toolchain": ["node"]}
            env = {"PATH": str(bdir), "PATHEXT": ".EXE"}

            rt = resolve_tool("node", WIN, lock, CATALOG, env=env)
            self.assertIsNone(rt.version)
            self.assertEqual(getattr(rt, "expected_version", None), "22.18.0")

            calls = []

            def runner_bad(argv, cwd=None, env=None, timeout=None):
                calls.append(argv)
                return subprocess.CompletedProcess(argv, 0, stdout=b"v20.0.0\n", stderr=b"")

            diags = check_requirements(meta, WIN, lock, CATALOG, env=env, cwd=tmp, probe=True, runner=runner_bad)
            self.assertTrue(any(d.code == "PIN_MISMATCH" and d.tool == "node" for d in diags), [d.as_dict() for d in diags])
            self.assertTrue(len(calls) >= 1)

            def runner_good(argv, cwd=None, env=None, timeout=None):
                return subprocess.CompletedProcess(argv, 0, stdout=b"v22.18.0\n", stderr=b"")
            good_diags = check_requirements(meta, WIN, lock, CATALOG, env=env, cwd=tmp, probe=True, runner=runner_good)
            self.assertFalse([d for d in good_diags if d.code == "PIN_MISMATCH"])

    # F05
    def test_F05_prepare_system_provenance_and_resume_probe(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            bdir = tmp / "bin"
            make_win_exe(bdir / "node.exe")
            env = {"PATH": str(bdir), "PATHEXT": ".EXE"}
            lock = TargetLock("windows-x86_64", {"node": {"version": "22.18.0", "install": "system-only"}})
            cat = Catalog({"tools": {"node": {"aliases": ["node"], "install": "system-only", "probe": [["{exe}", "--version"]], "version_pattern": r"v?(\d+\.\d+\.\d+)"}}})
            cache = tmp / "cache"
            st = tmp / "st.json"
            p1 = prepare(WIN, ["node"], lock, cat, cache, resume=False, state_path=st, env=env, probe=False)
            self.assertEqual(p1.results[0]["status"], "system")
            self.assertIsNone(p1.results[0].get("version"))

            calls = []

            def runner_mismatch(argv, cwd=None, env=None, timeout=None):
                calls.append(argv)
                return subprocess.CompletedProcess(argv, 0, stdout=b"v19.0.0\n", stderr=b"")
            p2 = prepare(WIN, ["node"], lock, cat, cache, resume=True, state_path=st, env=env, probe=True, runner=runner_mismatch)
            self.assertTrue(len(calls) >= 1)
            self.assertNotEqual(p2.results[0]["status"], "skipped-verified")
            self.assertFalse(p2.ok)

            calls.clear()

            def runner_match(argv, cwd=None, env=None, timeout=None):
                calls.append(argv)
                return subprocess.CompletedProcess(argv, 0, stdout=b"v22.18.0\n", stderr=b"")
            p3 = prepare(WIN, ["node"], lock, cat, cache, resume=True, state_path=st, env=env, probe=True, runner=runner_match)
            self.assertTrue(p3.ok, p3.as_dict())
            self.assertEqual(p3.results[0]["version"], "22.18.0")
            self.assertTrue(len(calls) >= 1)

    # F06 + F18
    def test_F06_platform_toolchain_and_pins_enforced(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            bdir = tmp / "bin"
            for n in ("node.exe", "fan.exe"):
                make_win_exe(bdir / n)
            env = {"PATH": str(bdir), "PATHEXT": ".EXE"}
            cat = Catalog({"tools": {
                "node": {"aliases": ["node"], "install": "system-only", "version_pattern": r"v?(\d+\.\d+\.\d+)", "probe": [["{exe}", "--version"]]},
                "fantom": {"aliases": ["fan", "fantom"], "install": "system-only", "required_env": ["FAN_HOME"], "version_pattern": r"(\d+\.\d+\.\d+)"},
            }})
            meta = {"run": [["./node.exe"]], "platforms": {"windows-x86_64": {
                "run": [["./node.exe"]], "toolchain": ["fantom"], "toolchain_pins": {"node": "22.18.0"},
            }}, "toolchain": []}
            d_np = check_requirements(meta, WIN, TargetLock("windows-x86_64", {}), cat, env=env, cwd=tmp, probe=False)
            codes = [d.code for d in d_np]
            self.assertIn("ENV_REQUIRED_MISSING", codes)
            self.assertIn("PIN_UNVERIFIED", codes)

            meta2 = {"run": [["node", "x.js"]], "platforms": {"windows-x86_64": {
                "run": [["node", "x.js"]], "toolchain_pins": {"node": "22.18.0"},
            }}, "toolchain": ["node"]}

            def runner(argv, cwd=None, env=None, timeout=None):
                return subprocess.CompletedProcess(argv, 0, stdout=b"v20.0.0\n", stderr=b"")
            d_p = check_requirements(meta2, WIN, TargetLock("windows-x86_64", {}), cat, env=env, cwd=tmp, probe=True, runner=runner)
            self.assertTrue(any(d.code == "PIN_MISMATCH" for d in d_p))

            # 'any' platform toolchain override also applies when exact absent.
            meta3 = {"run": [["node", "x.js"]], "toolchain": [], "platforms": {"any": {"toolchain": ["fantom"]}}}
            d_any = check_requirements(meta3, WIN, TargetLock("windows-x86_64", {}), cat, env=env, cwd=tmp, probe=False)
            self.assertTrue(any(d.code == "ENV_REQUIRED_MISSING" and d.expected == "FAN_HOME" for d in d_any))

    # F07
    def test_F07_verify_pins_lock_scoped_to_subject(self):
        lock = TargetLock("linux-x86_64", {"node": {"version": "22.18.0"}, "gcc": {"version": "13.3.0"}})
        self.assertEqual(verify_pins({"node": "22.18.0"}, {"node": "22.18.0"}, catalog=CATALOG, lock=lock), [])
        from_lock_only = verify_pins({}, {"node": "22.18.0"}, catalog=CATALOG, lock=lock, include_lock_for=["node"])
        self.assertEqual(from_lock_only, [])

    # F08
    def test_F08_real_minGW_awk_perl_banners_and_strict_tool_pattern(self):
        cases = [
            ("g++.exe (MinGW-W64 x86_64-ucrt-posix-seh, built by Brecht Sanders, r8) 13.2.0", "g++", "13.2.0"),
            ("gcc.exe (MinGW-W64 x86_64-posix-seh, built by Brecht Sanders, r8) 13.2.0", "gcc", "13.2.0"),
            ("GNU Awk 5.4.0, API 4.1, PMA Avon 8-g1, (GNU MPFR 4.2.2, GNU MP 6.3.0)", "awk", "5.4.0"),
            ("GNU Awk 5.3.0, API: 3.3", "gawk", "5.3.0"),
            ("This is perl 5, version 38, subversion 2 (v5.38.2) built for MSWin32-x64-multi-thread", "perl", "5.38.2"),
            ("gcc (Ubuntu 13.3.0-6ubuntu1~24.04) 13.3.0", "gcc", "13.3.0"),
        ]
        for text, tool, want in cases:
            with self.subTest(tool=tool):
                self.assertEqual(normalize_version(text, tool, CATALOG), want)
        # Cross-tool banner must not be silently accepted by generic fallback for a patterned tool.
        self.assertIsNone(normalize_version("Python 3.14.0", "node", CATALOG))
        self.assertEqual(normalize_version("v22.18.0", "python", CATALOG), "22.18.0")

        # Offline CLI smoke with mocked subprocess.run on MinGW g++ banner succeeds.
        with tempfile.TemporaryDirectory() as td:
            bdir = Path(td) / "bin"
            make_win_exe(bdir / "g++.exe")
            fake_proc = subprocess.CompletedProcess(["g++"], 0, stdout=b"g++.exe (MinGW-W64 x86_64-ucrt-posix-seh) 13.2.0\n", stderr=b"")
            with mock.patch.dict(os.environ, {"PATH": str(bdir), "PATHEXT": ".EXE"}, clear=True), \
                 mock.patch("tools.v36.toolchain.version.subprocess.run", return_value=fake_proc):
                code, env = run_cli(["smoke", "--tools", "g++", "--json", "--cache", str(Path(td) / "cache"), "--target", "windows-x86_64"])
            self.assertEqual(code, 0, env)
            self.assertTrue(env["ok"])

    # F18
    def test_F18_real_fantom_manifest_requires_FAN_HOME(self):
        meta = load_manifest("fantom", root=REPO)
        with tempfile.TemporaryDirectory() as td:
            bdir = Path(td) / "bin"
            make_win_exe(bdir / "py.exe")
            make_win_exe(bdir / "java.exe")
            env = {"PATH": str(bdir), "PATHEXT": ".EXE"}
            diags = check_requirements(meta, WIN, TargetLock("windows-x86_64", {}), CATALOG, env=env, cwd=REPO / "implementations" / "fantom", probe=False)
            self.assertTrue(any(d.code == "ENV_REQUIRED_MISSING" and d.expected == "FAN_HOME" for d in diags), [d.as_dict() for d in diags])
            env_ok = dict(env, FAN_HOME=str(bdir))
            diags2 = check_requirements(meta, WIN, TargetLock("windows-x86_64", {}), CATALOG, env=env_ok, cwd=REPO / "implementations" / "fantom", probe=False)
            self.assertFalse([d for d in diags2 if d.code == "ENV_REQUIRED_MISSING" and d.expected == "FAN_HOME"])


class ResolutionSafetyTests(OfflineGuard):
    # F09
    def test_F09_windowsapps_zero_byte_stub_skipped_for_real_python(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            stub_dir = tmp / "stub"
            real_dir = tmp / "real"
            stub_dir.mkdir(); real_dir.mkdir()
            make_win_exe(stub_dir / "python3.exe", b"")  # 0-byte alias stub
            make_win_exe(real_dir / "python3.exe", b"MZ-real-python")

            env = {"PATH": f"{stub_dir}{';'}{real_dir}", "PATHEXT": ".EXE;.BAT"}
            rc = resolve_command(["python3"], tmp, WIN, env=env)
            self.assertTrue(rc.ok, rc.as_dict())
            self.assertEqual(rc.executable, (real_dir / "python3.exe").resolve())

            only_stub = resolve_command(["python3"], tmp, WIN, env={"PATH": str(stub_dir), "PATHEXT": ".EXE"})
            self.assertFalse(only_stub.ok)
            self.assertTrue(any(d.code == "BROKEN_LAUNCHER_STUB" for d in only_stub.rejections))

            meta_algol = load_manifest("algol", root=REPO)
            sel = select_alternative(meta_algol, "run", REPO / "implementations" / "algol", WIN, env=env)
            self.assertTrue(sel.ok)
            self.assertEqual(sel.executable, (real_dir / "python3.exe").resolve())

    # F10 + F11
    def test_F10_F11_cross_target_posix_path_and_elf(self):
        self.assertEqual(_path_dirs({"PATH": "/usr/local/bin:/usr/bin:/bin"}, LIN), ["/usr/local/bin", "/usr/bin", "/bin"])
        self.assertEqual(_path_dirs({"PATH": "/a:/b"}, WIN if False else LIN), ["/a", "/b"])
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            elf = tmp / "calc"
            elf.write_bytes(b"\x7fELF\x02\x01\x01" + b"\x00" * 64)
            rc = resolve_command(["./calc"], tmp, LIN, env={"PATH": ""})
            self.assertTrue(rc.ok, rc.as_dict())
            # Non-executable plain data still rejected on POSIX target.
            plain = tmp / "plain"
            plain.write_text("not executable", encoding="utf-8")
            self.assertFalse(resolve_command(["./plain"], tmp, LIN, env={"PATH": ""}).ok)
            # ELF is not a valid native Windows binary on Windows target.
            self.assertFalse(resolve_command(["./calc"], tmp, WIN, env={"PATH": ""}).ok)

        # Multi-directory colon-separated PATH resolution using relative dirs inside temp cwd.
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            (tmp / "empty").mkdir()
            make_posix_tool(tmp / "bindir" / "mytool")
            prev = os.getcwd()
            try:
                os.chdir(tmp)
                r2 = resolve_command(["mytool"], Path("."), LIN, env={"PATH": "empty:bindir"})
                self.assertTrue(r2.ok, r2.as_dict())
            finally:
                os.chdir(prev)

    # F22
    def test_F22_broken_reparse_oserror_does_not_crash(self):
        broken = REPO / ".tools/v35/linux/usr/lib/gcc/x86_64-linux-gnu/13/libobjc.so"
        if os.path.lexists(str(broken)):
            rc = resolve_command([str(broken)], REPO, LIN, env={"PATH": ""})
            self.assertFalse(rc.ok)
        with tempfile.TemporaryDirectory() as td:
            with mock.patch("os.lstat", side_effect=OSError(1920, "unaccessible reparse")):
                rc = resolve_command(["./whatever"], Path(td), LIN, env={"PATH": ""})
            self.assertFalse(rc.ok)

    # F17
    def test_F17_exe_map_fallback_tries_all_candidates(self):
        with tempfile.TemporaryDirectory() as td:
            bdir = Path(td) / "bin"
            make_win_exe(bdir / "real_target.exe")
            env = {"PATH": str(bdir), "PATHEXT": ".EXE"}
            entry = {"version": "1.0.0", "executables": {"first": "bin/aaa_missing.exe", "second": "bin/real_target.exe"}}
            lock = TargetLock("windows-x86_64", {"mytool": entry})
            cat = Catalog({"tools": {"mytool": {"aliases": ["mytool"], "install": "system-only"}}})
            rt = resolve_tool("mytool", WIN, lock, cat, env=env)
            self.assertIsNotNone(rt.executable)
            self.assertEqual(rt.executable.name, "real_target.exe")

    # Bare lookup + cache_dir forwarding
    def test_bare_command_resolves_from_verified_cache_and_check_forwards_cache_dir(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            blob = zip_bytes({"pkg/bin/nu": b"nu-binary"})
            asset = asset_for("nu", blob, tmp, {"nu": "bin/nu"})
            cache = tmp / "cache"
            install_archive(asset, cache, dry_run=False)
            entry = {k: asset[k] for k in ("version", "sha256", "archive", "size", "executables", "strip_components")}
            lock = TargetLock("linux-x86_64", {"nu": entry})
            meta = {"run": [["nu", "--stdin"]], "toolchain": ["nu"]}

            rc = resolve_command(["nu"], tmp, LIN, env={"PATH": ""}, lock=lock, catalog=CATALOG, cache_dir=cache)
            self.assertTrue(rc.ok, rc.as_dict())
            self.assertEqual(rc.source, "cache")
            self.assertTrue(rc.executable.is_file())

            sa = select_alternative(meta, "run", tmp, LIN, env={"PATH": ""}, lock=lock, catalog=CATALOG, cache_dir=cache)
            self.assertTrue(sa.ok)
            diags = check_requirements(meta, LIN, lock, CATALOG, env={"PATH": ""}, cwd=tmp, cache_dir=cache)
            self.assertFalse([d for d in diags if d.severity == "error" and d.code == "TOOL_NOT_FOUND"], [d.as_dict() for d in diags])

            # Tampered cache binary -> bare lookup no longer returns cache.
            dest = rc.executable
            dest.write_bytes(b"tampered-nu")
            rc2 = resolve_command(["nu"], tmp, LIN, env={"PATH": ""}, lock=lock, catalog=CATALOG, cache_dir=cache)
            self.assertNotEqual(rc2.source, "cache")

    def test_unclosed_placeholder_rejected_by_direct_resolve(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            make_win_exe(tmp / "run.exe")
            rc = resolve_command(["./run.exe", "{tool:unclosed"], tmp, WIN, env={"PATH": ""})
            self.assertFalse(rc.ok)
            self.assertTrue(any(d.code == "PLACEHOLDER_INVALID" for d in rc.rejections))


class CacheArchiveAndCliTests(OfflineGuard):
    # F12
    def test_F12_check_all_and_tool_row_ok_consistency(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            root = tmp / "repo"
            for slug in ("one", "two"):
                d = root / "implementations" / slug
                d.mkdir(parents=True)
                (d / "calc.txt").write_text("src", encoding="utf-8")
                (d / "meta.json").write_text(json.dumps({
                    "schema_version": "1.0.0", "slug": slug, "language": slug,
                    "source": "calc.txt", "source_files": ["calc.txt"], "run": [["toola"]],
                    "build": None, "toolchain": ["toola"], "dependencies": [],
                    "compiler": {"name": "toola", "version": None, "kind": "runtime"},
                }), encoding="utf-8")
            bdir = tmp / "bin"
            make_win_exe(bdir / "toola.exe")
            cat_p = tmp / "cat.json"
            cat_p.write_text(json.dumps({"schema_version": "1.0.0", "tools": {
                "toola": {"aliases": ["toola"], "install": "system-only", "probe": [["{exe}", "--version"]], "version_pattern": r"(\d+\.\d+\.\d+)"},
            }}), encoding="utf-8")
            lock_p = tmp / "lock.json"
            lock_p.write_text(json.dumps({"schema_version": "1.0.0", "targets": {}}), encoding="utf-8")
            base = ["--root", str(root), "--catalog", str(cat_p), "--lock", str(lock_p), "--cache", str(tmp / "cache"), "--target", "windows-x86_64"]
            with mock.patch.dict(os.environ, {"PATH": str(bdir), "PATHEXT": ".EXE"}, clear=True):
                code_all, env_all = run_cli(["check", "--all", "--json", *base])
                self.assertEqual(code_all, 0, env_all)
                self.assertEqual(len(env_all["data"]["manifests"]), 2)
                self.assertTrue(all(r["ok"] for r in env_all["data"]["manifests"]))

                fake_obs = VersionObservation("toola", bdir / "toola.exe", None, "probe_failed", ("x",), "bad")
                with mock.patch("tools.v36.toolchain.cli.probe_version", return_value=fake_obs):
                    code_t, env_t = run_cli(["check", "--tools", "toola", "--probe", "--json", *base])
                self.assertEqual(code_t, 1)
                self.assertFalse(env_t["ok"])
                self.assertFalse(env_t["data"]["manifests"][0]["ok"])

    # F13
    def test_F13_invalid_regex_and_unexpected_errors_return_envelope(self):
        bad_cat = Catalog({"tools": {"t": {"aliases": ["t"]}}})  # sanity
        del bad_cat
        with self.assertRaises(ToolchainError) as cm:
            Catalog({"tools": {"toola": {"version_pattern": "("}}})
        self.assertEqual(cm.exception.diagnostic.code, "CONFIG_INVALID")
        self.assertEqual(cm.exception.exit_code, 2)

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            cat_p = tmp / "badcat.json"
            cat_p.write_text(json.dumps({"schema_version": "1.0.0", "tools": {"toola": {"version_pattern": "("}}}), encoding="utf-8")
            lock_p = tmp / "lock.json"
            lock_p.write_text(json.dumps({"schema_version": "1.0.0", "targets": {}}), encoding="utf-8")
            code, env = run_cli(["smoke", "--tools", "toola", "--json", "--catalog", str(cat_p), "--lock", str(lock_p), "--cache", str(tmp / "c"), "--target", "windows-x86_64"])
            self.assertEqual(code, 2)
            self.assertIsNotNone(env)
            self.assertFalse(env["ok"])

        # Unexpected exception inside a handler must not escape --json mode.
        with tempfile.TemporaryDirectory() as td:
            with mock.patch("tools.v36.toolchain.cli._cmd_list", side_effect=RuntimeError("boom")):
                code, env = run_cli(["list", "--json", "--cache", str(Path(td) / "c")])
            self.assertIsNotNone(env)
            self.assertFalse(env["ok"])
            self.assertNotEqual(code, 0)

    # F14
    def test_F14_receipt_name_collision_excluded_and_reuse_full_verify(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            blob = zip_bytes({"pkg/receipt.json": b'{"attacker": true}', "pkg/bin/tool": b"real-bin"})
            asset = asset_for("tool", blob, tmp, {"tool": "bin/tool"})
            cache = tmp / "cache"
            r1 = install_archive(asset, cache, dry_run=False)
            dest = Path(r1["path"])
            self.assertTrue(verify_cached_install(dest, verify_files=True)[0])
            on_disk = json.loads((dest / "receipt.json").read_text(encoding="utf-8"))
            self.assertNotIn("attacker", on_disk)
            self.assertNotIn("receipt.json", on_disk["files"])
            r2 = install_archive(asset, cache, dry_run=False)
            self.assertTrue(r2.get("reused"), r2)
            self.assertFalse(r2.get("installed"))

            # Extra untracked file added after install breaks full verification.
            (dest / "extra.bin").write_bytes(b"untracked")
            self.assertFalse(verify_cached_install(dest, verify_files=True)[0])

    # F15
    def test_F15_lock_archive_fields_infer_archive_mode(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            blob = zip_bytes({"pkg/bin/node": b"n"})
            ap = tmp / "node.zip"
            ap.write_bytes(blob)
            entry = {"version": "22.18.0", "sha256": sha256_hex(blob), "url": ap.as_uri(),
                     "size": len(blob), "archive": "zip", "executables": {"node": "bin/node"}, "strip_components": 1}
            lock = TargetLock("windows-x86_64", {"node": entry})
            plan = plan_install(lock, WIN, CATALOG, selected_tools=["node"], cache_dir=tmp / "cache")
            self.assertEqual(plan.entries[0]["action"], "download-and-extract")

    # F16
    def test_F16_cache_and_receipt_distinguish_environment(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            blob = zip_bytes({"pkg/bin/tool": b"linux-bin"})
            asset = asset_for("tool", blob, tmp, {"tool": "bin/tool"})
            asset["environment"] = "wsl2"
            cache = tmp / "cache"
            rec = install_archive(asset, cache, dry_run=False)
            dest = Path(rec["path"])
            rec_doc = json.loads((dest / "receipt.json").read_text(encoding="utf-8"))
            self.assertEqual(rec_doc.get("environment"), "wsl2")
            self.assertEqual(rec_doc.get("environment_id"), "linux-x86_64/wsl2")

            lock = TargetLock("linux-x86_64", {"tool": dict(asset, executables={"tool": "bin/tool"})})
            cat = Catalog({"tools": {"tool": {"aliases": ["tool"], "install": "archive"}}})
            rt_wsl = resolve_tool("tool", Target("linux", "x86_64", "wsl2"), lock, cat, env={"PATH": ""}, cache_dir=cache)
            rt_cont = resolve_tool("tool", Target("linux", "x86_64", "container-linux"), lock, cat, env={"PATH": ""}, cache_dir=cache)
            self.assertEqual(rt_wsl.source, "cache")
            self.assertIsNotNone(rt_wsl.executable)
            self.assertNotEqual(rt_cont.source, "cache")
            self.assertNotEqual(rt_cont.executable, rt_wsl.executable)

            # prepare must pass target.environment through to cache installs.
            prep_cache = tmp / "prep_cache"
            rep = prepare(Target("linux", "x86_64", "container-linux"), ["tool"], lock, cat, prep_cache,
                          state_path=tmp / "st.json", offline=True, env={"PATH": ""}, probe=False)
            self.assertTrue(rep.ok, rep.as_dict())
            rt_prep = resolve_tool("tool", Target("linux", "x86_64", "container-linux"), lock, cat, env={"PATH": ""}, cache_dir=prep_cache)
            self.assertEqual(rt_prep.source, "cache")

    # F20
    def test_F20_ADS_reserved_names_and_case_collisions_rejected(self):
        for bad_name in ("pkg/notes.txt:hidden_stream", "pkg/CON.txt", "pkg/NUL", "pkg/foo.", "pkg/foo ", "pkg/a\x01b"):
            with self.subTest(name=bad_name):
                with self.assertRaises(ToolchainError) as cm:
                    _safe_rel_path(bad_name, 1)
                self.assertEqual(cm.exception.diagnostic.code, "ARCHIVE_UNSAFE")

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            ads_blob = zip_bytes({"pkg/notes.txt": b"base", "pkg/notes.txt:hidden_stream": b"ADS"})
            with self.assertRaises(ToolchainError) as cm:
                install_archive(asset_for("ads", ads_blob, tmp, {}), tmp / "cache", dry_run=False)
            self.assertEqual(cm.exception.diagnostic.code, "ARCHIVE_UNSAFE")

            coll_blob = zip_bytes({"pkg/Bin/x": b"1", "pkg/bin/x": b"2"})
            with self.assertRaises(ToolchainError) as cm2:
                install_archive(asset_for("coll", coll_blob, tmp, {}), tmp / "cache2", dry_run=False)
            self.assertEqual(cm2.exception.diagnostic.code, "ARCHIVE_UNSAFE")

    # F19 + F21 positive controls
    def test_F19_no_duplicate_cli_diagnostics_and_F21_positive_controls(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            impl = tmp / "repo" / "implementations" / "demo"
            impl.mkdir(parents=True)
            (impl / "calc.txt").write_text("x", encoding="utf-8")
            (impl / "meta.json").write_text(json.dumps({
                "schema_version": "1.0.0", "slug": "demo", "language": "Demo",
                "source": "calc.txt", "source_files": ["calc.txt"],
                "run": [["nonexistent_tool_xyz"]], "build": None,
                "toolchain": ["nonexistent_tool_xyz"],
                "toolchain_pins": {"nonexistent_tool_xyz": "not-a-version"},
                "platforms": {"bogus-target": {}},
                "dependencies": [], "compiler": {"name": "x", "version": None},
            }), encoding="utf-8")
            code, env = run_cli(["check", "--lang", "demo", "--root", str(tmp / "repo"), "--json", "--target", "windows-x86_64", "--cache", str(tmp / "cache")])
            self.assertEqual(code, 1)
            env_keys = [(d["code"], d["message"], d["tool"]) for d in env["diagnostics"]]
            self.assertEqual(len(env_keys), len(set(env_keys)))
            for row in env["data"]["manifests"]:
                rk = [(d["code"], d["message"], d["tool"]) for d in row["diagnostics"]]
                self.assertEqual(len(rk), len(set(rk)))

            # Positive dry-run purity and traversal safety with network blocked.
            good_blob = zip_bytes({"pkg/bin/t": b"t"})
            dr = install_archive(asset_for("good", good_blob, tmp, {"t": "bin/t"}), tmp / "dry", dry_run=True)
            self.assertTrue(dr["dry_run"] and not dr["installed"])
            self.assertFalse((tmp / "dry").exists())
            bad_blob = zip_bytes({"../escape": b"x"})
            with self.assertRaises(ToolchainError):
                install_archive(asset_for("bad", bad_blob, tmp, {}, strip=0), tmp / "c2", dry_run=False)
            self.assertFalse((tmp / "escape").exists())


if __name__ == "__main__":
    unittest.main()
