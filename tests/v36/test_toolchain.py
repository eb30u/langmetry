"""Offline unit tests for the V3.6 section 9 toolchain layer (core/resolution/pins)."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools.v36.toolchain import (
    Catalog,
    Diagnostic,
    Target,
    TargetLock,
    ToolchainError,
    build_policy_env,
    check_requirements,
    detect_target,
    environment_id,
    load_catalog,
    load_lock,
    load_manifest,
    load_manifests,
    normalize_version,
    pick_command,
    probe_version,
    resolve_command,
    resolve_tool,
    select_alternative,
    validate_manifest_extensions,
    verify_pins,
)

REPO_ROOT = Path(__file__).resolve().parents[2]


def make_exe(path: Path, content: str = "fake-binary") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    if os.name == "posix":
        path.chmod(0o755)
    return path


def posix_script(path: Path, shebang: bool = True) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/bin/sh\necho ok\n" if shebang else "plain data\n", encoding="utf-8")
    return path


class TargetTests(unittest.TestCase):
    def test_windows_and_linux_targets(self):
        win = detect_target(system="Windows", machine="AMD64", release="10", env={})
        self.assertEqual(win.target_id, "windows-x86_64")
        self.assertEqual(win.environment, "native")
        self.assertEqual(environment_id(win), "windows-x86_64/native")

        arm = detect_target(system="Linux", machine="aarch64", release="6.8", env={})
        self.assertEqual(arm.target_id, "linux-arm64")
        self.assertEqual(arm.arch, "arm64")

        mac = detect_target(system="Darwin", machine="arm64", release="24", env={})
        self.assertEqual(mac.target_id, "macos-arm64")

    def test_wsl2_and_explicit_container_environments(self):
        wsl = detect_target(
            system="Linux", machine="x86_64",
            release="5.15.0-microsoft-standard-WSL2",
            env={"WSL_DISTRO_NAME": "Ubuntu"},
        )
        self.assertEqual(wsl.target_id, "linux-x86_64")
        self.assertEqual(wsl.environment, "wsl2")

        cont = detect_target(
            system="Linux", machine="x86_64", release="6.8", env={},
            execution_environment="container-linux",
        )
        self.assertEqual(environment_id(cont), "linux-x86_64/container-linux")

    def test_unsupported_target_raises_structured_error(self):
        with self.assertRaises(ToolchainError) as cm:
            detect_target(system="Plan9", machine="mips", release="1", env={})
        self.assertEqual(cm.exception.diagnostic.code, "TARGET_UNSUPPORTED")
        with self.assertRaises(ToolchainError) as cm2:
            detect_target(system="Linux", machine="riscv128", release="1", env={})
        self.assertEqual(cm2.exception.diagnostic.code, "TARGET_UNSUPPORTED")


class CatalogAndLockTests(unittest.TestCase):
    def test_default_catalog_aliases_and_policy_loading(self):
        cat = load_catalog()
        self.assertEqual(cat.canonical("python3"), "python")
        self.assertEqual(cat.canonical("py"), "python")
        self.assertEqual(cat.canonical("nodejs"), "node")
        self.assertEqual(cat.canonical("AutoHotkey64.exe"), "autohotkey")
        self.assertEqual(cat.canonical("AutoIt3.exe"), "autoit")
        self.assertIsNone(cat.canonical("not-a-real-tool-xyz"))

    def test_custom_catalog_and_lock_and_invalid_config(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            cat_path = root / "cat.json"
            cat_path.write_text(json.dumps({
                "schema_version": "1.0.0",
                "tools": {
                    "myrt": {
                        "aliases": ["myrt", "mr"],
                        "kind": "runtime",
                        "install": "system-only",
                        "probe": [["{exe}", "--version"]],
                        "version_pattern": r"myrt (\d+\.\d+\.\d+)",
                    }
                },
            }), encoding="utf-8")
            cat = load_catalog(cat_path)
            self.assertEqual(cat.canonical("MR"), "myrt")

            lock_path = root / "lock.json"
            lock_path.write_text(json.dumps({
                "schema_version": "1.0.0",
                "targets": {
                    "linux-x86_64": {
                        "tools": {"myrt": {"version": "1.2.3", "install": "system-only"}}
                    }
                },
            }), encoding="utf-8")
            lock = load_lock(lock_path, "linux-x86_64")
            self.assertEqual(lock.tools["myrt"]["version"], "1.2.3")
            empty = load_lock(lock_path, "windows-x86_64")
            self.assertEqual(empty.tools, {})

            bad = root / "bad.json"
            bad.write_text('{"schema_version": "9.9.9"}', encoding="utf-8")
            with self.assertRaises(ToolchainError) as cm:
                load_catalog(bad)
            self.assertEqual(cm.exception.exit_code, 2)
            with self.assertRaises(ToolchainError):
                load_lock(bad, "linux-x86_64")


class ResolutionTests(unittest.TestCase):
    def setUp(self):
        self.win = Target("windows", "x86_64", "native")
        self.linux = Target("linux", "x86_64", "native")

    def test_bare_exe_is_path_resolved_not_cwd_only(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            cwd = root / "impl"
            cwd.mkdir()
            bin_dir = root / "bin"
            exe = make_exe(bin_dir / "AutoHotkey64.exe")
            env = {"PATH": str(bin_dir), "PATHEXT": ".COM;.EXE;.BAT;.CMD"}

            got = resolve_command(["AutoHotkey64.exe", "calc.ahk"], cwd, self.win, env=env)
            self.assertEqual(got.executable, exe.resolve())
            self.assertEqual(got.argv, [str(exe.resolve()), "calc.ahk"])
            self.assertEqual(got.source, "path")

            got2 = resolve_command(["AutoHotkey64", "calc.ahk"], cwd, self.win, env=env)
            self.assertEqual(got2.executable, exe.resolve())

    def test_local_cwd_binary_and_extensionless_windows_only(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            local_exe = make_exe(root / "calc.exe")
            env = {"PATH": str(root / "empty"), "PATHEXT": ".EXE;.BAT"}

            w = resolve_command(["./calc"], root, self.win, env=env)
            self.assertEqual(w.executable, local_exe.resolve())
            self.assertEqual(w.source, "local")

            bare = resolve_command(["calc.exe"], root, self.win, env=env)
            self.assertEqual(bare.executable, local_exe.resolve())

            # On POSIX target, ./calc must NOT silently become calc.exe.
            posix_script(root / "calc", shebang=True)
            p = resolve_command(["./calc"], root, self.linux, env={"PATH": str(root)})
            self.assertEqual(p.executable, (root / "calc").resolve())

            (root / "onlywin").unlink(missing_ok=True)
            p2 = resolve_command(["./onlywin"], root, self.linux, env={"PATH": str(root)})
            self.assertIsNone(p2.executable)
            self.assertTrue(p2.rejections)

    def test_posix_execute_bits_and_directory_rejection(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            script = posix_script(root / "goodtool", shebang=True)
            noexec = posix_script(root / "noexec", shebang=False)
            adir = root / "adir"
            adir.mkdir()

            ok = resolve_command(["./goodtool"], root, self.linux, env={"PATH": ""})
            self.assertEqual(ok.executable, script.resolve())

            bad = resolve_command(["./noexec"], root, self.linux, env={"PATH": ""})
            self.assertIsNone(bad.executable)
            self.assertTrue(any(d.code == "NOT_EXECUTABLE" for d in bad.rejections))

            dres = resolve_command(["./adir"], root, self.linux, env={"PATH": ""})
            self.assertIsNone(dres.executable)

    def test_uses_supplied_env_path_not_parent_environ(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            empty = root / "empty"
            empty.mkdir()
            with mock.patch.dict(os.environ, {"PATH": str(REPO_ROOT)}, clear=True):
                res = resolve_command(["./definitely_missing_tool"], root, self.linux, env={"PATH": str(empty)})
            self.assertIsNone(res.executable)
            self.assertTrue(any(d.code in ("TOOL_NOT_FOUND", "EXECUTABLE_NOT_FOUND") for d in res.rejections))

    def test_search_roots_and_placeholder_expansion(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            sroot = root / "portable"
            exe = make_exe(sroot / "bin" / "mycc.exe")
            lib = root / "sdk" / "lib"
            lib.mkdir(parents=True)
            (lib / "libx.a").write_bytes(b"archive-lib")
            cat = load_catalog()
            lock = load_lock(target_id="windows-x86_64")
            res = resolve_tool(
                "mycc", self.win, lock, cat,
                env={"PATH": "", "PATHEXT": ".EXE"}, search_roots=[sroot],
            )
            self.assertEqual(res.executable, exe.resolve())
            self.assertEqual(res.source, "search_root")
            self.assertTrue(any(d.code == "TOOL_UNMAPPED" and d.severity == "warning" for d in res.diagnostics))

            make_exe(root / "run.exe")
            cmd = resolve_command(
                ["./run.exe", "{tool:sdk}/lib/libx.a"], root, self.win,
                env={"PATH": ""}, tool_paths={"sdk": root / "sdk"},
            )
            self.assertIsNotNone(cmd)
            self.assertEqual(Path(cmd.argv[1]), root / "sdk" / "lib" / "libx.a")

            unresolved = resolve_command(
                ["./run.exe", "{tool:missing_sdk}/x"], root, self.win,
                env={"PATH": ""}, tool_paths={},
            )
            self.assertIsNone(unresolved.executable)
            self.assertTrue(any(d.code == "TOOL_PLACEHOLDER_UNRESOLVED" for d in unresolved.rejections))

    def test_select_alternative_platform_precedence_and_rejections(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            posix_script(root / "any_tool", shebang=True)
            posix_script(root / "linux_tool", shebang=True)
            meta = {
                "run": [["./missing_legacy"], ["./legacy2"]],
                "platforms": {
                    "linux-x86_64": {"run": [["./missing_platform"], ["./linux_tool"]]},
                    "any": {"run": [["./any_tool"]]},
                },
            }
            got = select_alternative(meta, "run", root, self.linux, env={"PATH": ""})
            self.assertEqual(got.executable, (root / "linux_tool").resolve())
            self.assertTrue(len(got.rejections) >= 1)

            # Exact override absent tool -> falls back to 'any' before legacy.
            meta2 = {
                "run": [["./any_tool"]],
                "platforms": {
                    "linux-x86_64": {"run": [["./does_not_exist"]]},
                    "any": {"run": [["./any_tool"]]},
                },
            }
            got2 = select_alternative(meta2, "run", root, self.linux, env={"PATH": ""})
            self.assertEqual(got2.executable, (root / "any_tool").resolve())

            meta3 = {"run": [["./any_tool"]], "platforms": {}}
            self.assertEqual(pick_command(meta3["run"], root, self.linux, env={"PATH": ""}), [str((root / "any_tool").resolve())])
            self.assertIsNone(pick_command([["./nope"]], root, self.linux, env={"PATH": ""}))

    def test_autohotkey_manifest_portable_selection(self):
        meta = load_manifest("autohotkey", root=REPO_ROOT)
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            bindir = root / "bin"
            exe = make_exe(bindir / "AutoHotkey64.exe")
            sel = select_alternative(
                meta, "run", root, Target("windows", "x86_64"),
                env={"PATH": str(bindir), "PATHEXT": ".EXE;.BAT;.CMD"},
            )
            self.assertEqual(sel.executable, exe.resolve())


class VersionTests(unittest.TestCase):
    def setUp(self):
        self.catalog = load_catalog()

    def test_golden_normalization(self):
        cases = [
            ("gcc (Ubuntu 13.3.0-6ubuntu1~24.04) 13.3.0", "gcc", "13.3.0"),
            ('openjdk version "17.0.13" 2024-10-15 LTS', "java", "17.0.13"),
            ("javac 17.0.13", "javac", "17.0.13"),
            ("Python 3.14.0", "python", "3.14.0"),
            ("v22.18.0", "node", "22.18.0"),
            ("Microsoft (R) C/C++ Optimizing Compiler Version 19.44.35207 for x64", "cl", "19.44.35207"),
        ]
        for text, tool, expected in cases:
            with self.subTest(text=text):
                self.assertEqual(normalize_version(text, tool, self.catalog), expected)

    def test_rejects_ambiguous_or_untrusted_strings(self):
        for bad in ("1.2.3 and 4.5.6", "/usr/bin/1.2.3", "user@1.2.3", "1.2.3:80", "v1.2.3\\x", ""):
            with self.subTest(bad=bad):
                self.assertIsNone(normalize_version(bad, None, self.catalog))
        # Generic path-less single banner still works for unmapped tools.
        self.assertEqual(normalize_version("Widget 4.5.6", "widget", self.catalog), "4.5.6")

    def test_probe_version_with_injected_runner_and_cl_nonzero(self):
        obs_res = resolve_tool(
            "node", Target("windows", "x86_64"),
            load_lock(target_id="windows-x86_64"), self.catalog,
            env={"PATH": ""},
        )
        # Point at a synthetic executable path directly via ToolResolution-like object.
        from tools.v36.toolchain import ToolResolution
        exe = Path("C:/fake/node.exe")
        res = ToolResolution("node", None, exe, "path", None, ())
        calls = []

        def fake_runner(argv, cwd=None, env=None, timeout=None):
            calls.append((list(argv), env, timeout))
            self.assertIsInstance(argv, list)
            return subprocess.CompletedProcess(argv, 0, stdout=b"v22.18.0\n", stderr=b"")

        obs = probe_version(res, Target("windows", "x86_64"), {"PATH": "x"}, self.catalog, runner=fake_runner)
        self.assertEqual(obs.status, "passed")
        self.assertEqual(obs.version, "22.18.0")
        self.assertTrue(calls)

        cl_res = ToolResolution("cl", None, Path("C:/fake/cl.exe"), "path", None, ())

        def cl_runner(argv, cwd=None, env=None, timeout=None):
            return subprocess.CompletedProcess(
                argv, 2, stdout=b"",
                stderr=b"Microsoft (R) C/C++ Optimizing Compiler Version 19.44.35207 for x64\n",
            )

        cl_obs = probe_version(cl_res, Target("windows", "x86_64"), {}, self.catalog, runner=cl_runner)
        self.assertEqual(cl_obs.status, "passed")
        self.assertEqual(cl_obs.version, "19.44.35207")

        missing_res = ToolResolution("node", None, None, "missing", None, ())
        called = []
        unavail = probe_version(missing_res, Target("linux", "x86_64"), {}, self.catalog,
                                runner=lambda *a, **k: called.append(1))
        self.assertEqual(unavail.status, "unavailable")
        self.assertEqual(called, [])

    def test_probe_real_python_interpreter_readonly(self):
        from tools.v36.toolchain import ToolResolution
        exe = Path(sys.executable).resolve()
        res = ToolResolution("python", None, exe, "path", None, ())
        obs = probe_version(res, detect_target(), {"PATH": str(exe.parent), "SystemRoot": os.environ.get("SystemRoot", "")}, self.catalog)
        self.assertEqual(obs.status, "passed")
        self.assertTrue(obs.version.startswith(f"{sys.version_info.major}.{sys.version_info.minor}"))


class PinAndRequirementTests(unittest.TestCase):
    def setUp(self):
        self.catalog = load_catalog()
        self.target = Target("linux", "x86_64")

    def test_exact_pin_matching_and_aliases(self):
        self.assertEqual(verify_pins({"node": "22.18.0"}, {"nodejs": "v22.18.0"}, catalog=self.catalog), [])
        diags = verify_pins({"python": "1.2.0"}, {"python": "11.2.0"}, catalog=self.catalog, stage="pre-build")
        self.assertEqual(len(diags), 1)
        self.assertEqual(diags[0].code, "PIN_MISMATCH")
        self.assertEqual(diags[0].expected, "1.2.0")
        self.assertEqual(diags[0].observed, "11.2.0")

        drift = verify_pins({"toolchain_pins": {"python": "3.14.0"}}, {"python": None}, catalog=self.catalog)
        self.assertEqual(drift[0].code, "PIN_MISMATCH")

    def test_check_requirements_env_deps_and_compiler_consistency(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            bindir = root / "bin"
            posix_script(bindir / "node", shebang=True)
            posix_script(bindir / "gcc", shebang=True)
            (bindir / "node").write_text("#!/bin/sh\necho v22.18.0\n", encoding="utf-8")
            env = {"PATH": str(bindir)}
            lock = load_lock(target_id="linux-x86_64")

            meta = {
                "run": [["node", "calc.js"]],
                "build": [["gcc", "calc.c"]],
                "toolchain": ["node", "gcc", "fantom"],
                "dependencies": ["elm/core"],
                "toolchain_pins": {"node": "22.18.0", "bogus_tool": "1.2.3"},
                "compiler": {"name": "gcc", "version": "13.3.0", "kind": "compiler"},
            }
            # Add synthetic FAN_HOME requirement via custom catalog copy.
            cat = Catalog({
                "tools": {
                    **self.catalog.tools,
                    "fantom": {
                        "aliases": ["fantom"], "kind": "runtime", "install": "system-only",
                        "required_env": ["FAN_HOME"], "probe": [["{exe}", "-version"]],
                    },
                }
            })
            diags = check_requirements(meta, self.target, lock, cat, env=env, cwd=root, probe=False)
            codes = {d.code for d in diags}
            self.assertIn("ENV_REQUIRED_MISSING", codes)
            self.assertIn("DEP_UNPINNED", codes)
            self.assertIn("PIN_TOOL_UNDECLARED", codes)

            # compiler.version 13.3.0 vs pin gcc 13.2.0 conflicts.
            meta2 = {
                "run": [["node", "calc.js"]],
                "toolchain": ["node", "gcc"],
                "toolchain_pins": {"gcc": "13.2.0"},
                "compiler": {"name": "gcc", "version": "13.3.0", "kind": "compiler"},
            }
            diags2 = check_requirements(meta2, self.target, lock, cat, env=env, cwd=root, probe=False)
            self.assertTrue(any(d.code == "PIN_MISMATCH" and d.tool == "gcc" for d in diags2))

            # Probed version mismatch with fake runner.
            meta3 = {"run": [["node", "calc.js"]], "toolchain": ["node"], "toolchain_pins": {"node": "22.18.0"}}
            def bad_probe(argv, cwd=None, env=None, timeout=None):
                return subprocess.CompletedProcess(argv, 0, stdout=b"v20.0.0\n", stderr=b"")
            diags3 = check_requirements(meta3, self.target, lock, cat, env=env, cwd=root, probe=True, runner=bad_probe)
            self.assertTrue(any(d.code == "PIN_MISMATCH" and d.observed == "20.0.0" for d in diags3))


class ManifestExtensionAndPolicyTests(unittest.TestCase):
    def test_all_102_legacy_manifests_load_and_validate_extensions(self):
        metas = load_manifests(root=REPO_ROOT)
        self.assertGreaterEqual(len(metas), 100)
        for meta in metas:
            diags = validate_manifest_extensions(meta)
            self.assertFalse([d for d in diags if d.severity == "error"], f"{meta.get('slug')}: {diags}")

    def test_extension_validation_errors_and_legacy_escape_warnings(self):
        bad = {
            "run": [["{tool:}/x"]],
            "build": [["../../escape", "X:/ExampleProject/hard"]],
            "platforms": {"solaris-sparc": {"run": [["./x"]]}, "linux-x86_64": {"run": "not-list"}},
            "toolchain_pins": {"gcc": "latest"},
        }
        diags = validate_manifest_extensions(bad)
        codes = {d.code for d in diags}
        self.assertTrue({"PLACEHOLDER_INVALID", "TARGET_UNSUPPORTED", "COMMAND_SHAPE_INVALID", "INVALID_PIN"} <= codes)
        self.assertTrue(any(d.code in ("COMMAND_PATH_ESCAPE", "COMMAND_ABSOLUTE_PATH") for d in diags))
        strict_diags = validate_manifest_extensions(bad, strict=True)
        self.assertTrue(any(d.code in ("COMMAND_PATH_ESCAPE", "COMMAND_ABSOLUTE_PATH") and d.severity == "error" for d in strict_diags))

    def test_placeholder_auto_resolves_from_verified_cache_and_dep_pins(self):
        import io, zipfile
        from tools.v36.toolchain import install_archive
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w") as zf:
                zf.writestr("pkg/lib/libx.a", b"libbytes")
                zf.writestr("pkg/bin/mytool", b"#!/bin/sh\n")
            blob = buf.getvalue()
            archive_path = tmp / "t.zip"
            archive_path.write_bytes(blob)
            import hashlib
            sha = hashlib.sha256(blob).hexdigest()
            asset = {
                "tool": "mytool", "version": "1.2.0", "target": "linux-x86_64",
                "install": "archive", "archive": "zip", "url": archive_path.as_uri(),
                "sha256": sha, "size": len(blob),
                "executables": {"mytool": "bin/mytool"}, "strip_components": 1,
            }
            cache = tmp / "cache"
            install_archive(asset, cache, dry_run=False)
            lock = TargetLock("linux-x86_64", {"mytool": asset})
            cat = load_catalog()

            # No explicit tool_paths given -> resolved from verified cache root.
            exe_dir = tmp / "bindir"
            make_exe(exe_dir / "node")
            posix_script(exe_dir / "node", shebang=True)
            res = resolve_command(
                [str(exe_dir / "node"), "{tool:mytool}/lib/libx.a"], tmp,
                Target("linux", "x86_64"), env={"PATH": str(exe_dir)},
                lock=lock, catalog=cat, cache_dir=cache,
            )
            self.assertTrue(res.ok, res.as_dict())
            from tools.v36.toolchain.cache import install_dir as _install_dir
            expected_lib = _install_dir(cache, "mytool", "1.2.0", "linux-x86_64", sha, environment="native") / "lib" / "libx.a"
            self.assertEqual(Path(res.argv[1]), expected_lib)

            good_dep = {"dependency_pins": {"elm/core": {"version": "1.0.5", "sha256": sha}}}
            self.assertFalse([d for d in validate_manifest_extensions(good_dep) if d.severity == "error"])
            bad_dep = {"dependency_pins": {"elm/core": {"version": "latest", "sha256": "bad"}}}
            self.assertTrue(any(d.code == "DEP_PIN_INVALID" for d in validate_manifest_extensions(bad_dep)))

    def test_env_policy_parity_with_benchmark_engine(self):
        from benchmarks.runner import bench
        policy = json.loads((REPO_ROOT / "runtimes" / "policy.json").read_text(encoding="utf-8"))
        source = {
            "PATH": "C:\\bin", "SystemRoot": "C:\\Windows", "PYTHONTOKEN": "secret",
            "api_key": "k", "FAN_HOME": "C:\\fan", "Extra": "keepme", "ELM_HOME": "E:\\elm",
        }
        for purpose in ("run", "build"):
            with mock.patch.dict(os.environ, source, clear=True):
                expected_env, expected_stripped = bench.build_env(policy, purpose)
                got_env, got_stripped = build_policy_env(dict(os.environ), policy, purpose=purpose)
            self.assertEqual(got_env, expected_env)
            self.assertEqual(set(got_stripped), set(expected_stripped))

        extended, _ = build_policy_env(source, policy, purpose="run", extra_allow=("FAN_HOME",))
        self.assertEqual(extended.get("FAN_HOME"), "C:\\fan")
        self.assertNotIn("PYTHONTOKEN", extended)
        self.assertNotIn("api_key", extended)


if __name__ == "__main__":
    unittest.main()
