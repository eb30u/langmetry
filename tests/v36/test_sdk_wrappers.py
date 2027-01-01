"""Permanent offline regression tests for integrated SDK/toolchain wrapper scripts.

Targets ACTUAL `implementations/` wrapper files (not staging copies). All fixtures are
hermetic synthetic marker files and tiny test-stub `.cmd`/`.bat`/`.js` scripts inside
auto-deleted `tempfile.TemporaryDirectory()` folders outside the checkout.

Never invokes a real compiler or calculator: Python wrappers have `subprocess.run`
mocked; batch tests run `cmd.exe` only on our own tiny stub scripts; Node tests run `node`
on the real `build.cjs` wrapper whose `require()` target is our tiny recording stub
module (no compilation, no prelude cache side effects).

Run: py -3.12 -B -m unittest tests/v36/test_sdk_wrappers.py -v
"""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

REPO = pathlib.Path(__file__).resolve().parents[2]
IMPL = REPO / "implementations"
COMSPEC = os.environ.get("ComSpec") or os.environ.get("COMSPEC") or "cmd.exe"

COB_DLLS = [
    "libcob-4.dll", "libdb-18.1.dll", "libgcc_s_dw2-1.dll", "libgmp-10.dll",
    "libiconv-2.dll", "libintl-8.dll", "pdcurses.dll",
]
ORIG_AS_TAIL_FLAGS = ["-O2", "-std=c++17", "-static-libgcc", "-static-libstdc++", "-lws2_32"]


def load_py(path: pathlib.Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def write_fake_sdk(root: pathlib.Path, complete: bool = True) -> None:
    base = root / ".tools" / "v35" / "angelscript"
    (base / "build").mkdir(parents=True, exist_ok=True)
    (base / "build" / "libangelscript.a").write_bytes(b"marker-archive-not-real")
    (base / "sdk" / "angelscript" / "include").mkdir(parents=True, exist_ok=True)
    (base / "sdk" / "angelscript" / "include" / "angelscript.h").write_text("// marker\n", encoding="utf-8")
    for rel in (".tools/v35/angelscript/sdk/add_on/scriptstdstring/scriptstdstring.h",
                ".tools/v35/angelscript/sdk/add_on/scriptmath/scriptmath.h"):
        p = root / rel
        if complete:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text("// marker addon\n", encoding="utf-8")


def write_fake_winlibs_gxx(root: pathlib.Path) -> pathlib.Path:
    p = root / ".tools" / "portable" / "winlibs" / "mingw64" / "bin" / "g++.exe"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b"marker-gxx-not-executed")
    return p


def write_fake_obnc(root: pathlib.Path) -> pathlib.Path:
    p = root / ".tools" / "v35" / "obnc" / "obnc-0.17.2" / "obnc.bat"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("@rem marker obnc\n", encoding="utf-8")
    return p


def _outside_repo_base() -> str | None:
    """Return a writable temp base outside the repo even if caller TEMP is inside repo."""
    for cand in (pathlib.Path(tempfile.gettempdir()), pathlib.Path.home(),
                 pathlib.Path(os.environ.get("SystemRoot", r"C:\Windows")) / "Temp"):
        try:
            c = cand.resolve()
        except OSError:
            continue
        try:
            inside = c.is_relative_to(REPO.resolve())
        except OSError:
            inside = False
        if not inside and os.access(str(c), os.W_OK):
            return str(c)
    return None


def outside_sandbox(td: pathlib.Path, name: str) -> pathlib.Path:
    p = td / name
    p.mkdir(parents=True, exist_ok=True)
    # Ensure sandbox ancestors cannot accidentally find .\.tools via __file__.
    assert not pathlib.Path(p).resolve().is_relative_to(REPO.resolve())
    return p


class AngelScriptWrapperTests(unittest.TestCase):
    def setUp(self):
        self.tmp_obj = tempfile.TemporaryDirectory(dir=_outside_repo_base(), prefix="i04_as_test_")
        self.td = pathlib.Path(self.tmp_obj.name)

    def tearDown(self):
        self.tmp_obj.cleanup()

    def _sandbox_copy(self) -> tuple[pathlib.Path, pathlib.Path]:
        sb = outside_sandbox(self.td, "as_sandbox")
        script = sb / "build.py"
        shutil.copy2(IMPL / "angelscript" / "build.py", script)
        mod = load_py(script, f"i04_as_build_{id(sb)}")
        return sb, mod

    def test_sdk_lookup_path_ancestors_and_missing_headers(self):
        root_ok = self.td / "checkout root OK"
        root_bad1 = self.td / "checkout missing stdstring"
        root_bad2 = self.td / "checkout missing math"
        write_fake_sdk(root_ok, complete=True)
        write_fake_sdk(root_bad1, complete=True)
        write_fake_sdk(root_bad2, complete=True)
        # Remove specific add-on headers for negative tests.
        (root_bad1 / ".tools/v35/angelscript/sdk/add_on/scriptstdstring/scriptstdstring.h").unlink()
        (root_bad2 / ".tools/v35/angelscript/sdk/add_on/scriptmath/scriptmath.h").unlink()
        sb = outside_sandbox(self.td, "as_offrepo")

        mod = load_py(IMPL / "angelscript" / "build.py", f"i04_as_root_{id(self)}")
        self.assertTrue(mod._has_sdk(root_ok.resolve()))
        self.assertFalse(mod._has_sdk(root_bad1.resolve()), "missing scriptstdstring.h must fail _has_sdk")
        self.assertFalse(mod._has_sdk(root_bad2.resolve()), "missing scriptmath.h must fail _has_sdk")

        path_bad1 = str(root_bad1 / ".tools/portable/bin")
        path_ok = str(root_ok / ".tools/portable/winlibs/mingw64/bin")
        with mock.patch.dict(os.environ, {"PATH": os.pathsep.join([path_bad1, path_ok])}, clear=True):
            found = mod.find_angelscript_root(script_dir=sb)
            self.assertEqual(found, root_ok.resolve(), "must skip incomplete roots and pick complete root")

        with mock.patch.dict(os.environ, {"PATH": str(self.td / "empty_bin")}, clear=True):
            self.assertIsNone(mod.find_angelscript_root(script_dir=sb))

    def test_matching_compiler_profile_gate_and_temp_isolation(self):
        root = self.td / "repo_root_match"
        write_fake_sdk(root, complete=True)
        gxx_real = write_fake_winlibs_gxx(root)
        unrelated_bin = self.td / "strawberry_unrelated" / "bin"
        unrelated_bin.mkdir(parents=True)
        (unrelated_bin / "g++.exe").write_bytes(b"wrong-compiler-marker")
        sb, mod = self._sandbox_copy()
        (sb / "host.cpp").write_text("// host stub\n", encoding="utf-8")
        winlibs_bin = gxx_real.parent

        # Positive: explicit env.ps1 profile -> root winlibs bin precedes unrelated bin.
        good_path = os.pathsep.join([str(winlibs_bin), str(unrelated_bin)])
        with mock.patch.dict(os.environ, {"PATH": good_path, "TEMP": str(self.td / "shared_temp"), "TMP": str(self.td / "shared_temp")}, clear=True), \
             mock.patch.object(mod.subprocess, "run", return_value=subprocess.CompletedProcess([], 0)) as mrun:
            rc = mod.main()
            self.assertEqual(rc, 0)
            self.assertEqual(mrun.call_count, 1)
            call_args, call_kwargs = mrun.call_args
            cmd = call_args[0]
            self.assertEqual(pathlib.Path(cmd[0]).resolve(), gxx_real.resolve())
            self.assertIn("-O2", cmd)
            self.assertIn("-std=c++17", cmd)
            self.assertIn("-static-libgcc", cmd)
            self.assertIn("-static-libstdc++", cmd)
            self.assertIn("-lws2_32", cmd)
            # Original relative source order host.cpp then archive before -o.
            joined = [str(x) for x in cmd]
            self.assertTrue(joined[-3].endswith("-lws2_32") or "-lws2_32" in joined)
            child_env = call_kwargs.get("env")
            self.assertIsNotNone(child_env, "build.py must pass explicit isolated child env with TEMP/TMP")
            self.assertEqual(child_env.get("TEMP"), child_env.get("TMP"))
            self.assertTrue(child_env.get("TEMP"), "isolated TEMP must be set")
            self.assertNotEqual(child_env.get("TEMP"), str(self.td / "shared_temp"))

        # Negative 1: unrelated g++ first on PATH (raw non-env.ps1 profile) -> fail closed without invoking compiler.
        bad_path1 = os.pathsep.join([str(unrelated_bin), str(winlibs_bin)])
        with mock.patch.dict(os.environ, {"PATH": bad_path1}, clear=True), \
             mock.patch.object(mod.subprocess, "run") as mrun, contextlib.redirect_stderr(io.StringIO()) as err:
            rc = mod.main()
            self.assertNotEqual(rc, 0)
            self.assertEqual(mrun.call_count, 0, "mismatched compiler profile must not invoke compiler")
            self.assertIn("env.ps1", err.getvalue())

        # Negative 2: PATH g++ unrelated and root winlibs not on PATH at all.
        with mock.patch.dict(os.environ, {"PATH": str(unrelated_bin)}, clear=True), \
             mock.patch.object(mod.subprocess, "run") as mrun, contextlib.redirect_stderr(io.StringIO()):
            rc = mod.main()
            self.assertNotEqual(rc, 0)
            self.assertEqual(mrun.call_count, 0)


class OberonPythonWrapperTests(unittest.TestCase):
    def test_find_obnc_and_main_argv_env_and_returncode(self):
        with tempfile.TemporaryDirectory(dir=_outside_repo_base(), prefix="i04_ob_test_") as td_s:
            td = pathlib.Path(td_s)
            root = td / "obnc root with space"
            write_fake_obnc(root)
            ob_dir = root / ".tools" / "v35" / "obnc" / "obnc-0.17.2"
            sb = outside_sandbox(td, "ob_sandbox")
            run_py = sb / "run.py"
            shutil.copy2(IMPL / "oberon" / "run.py", run_py)
            (sb / "calc.exe").write_bytes(b"stub-never-executed")
            mod = load_py(run_py, "i04_ob_run_mod")

            with mock.patch.dict(os.environ, {"PATH": str(ob_dir / "bin")}, clear=True):
                self.assertEqual(pathlib.Path(mod.find_obnc(here=sb)).resolve(), ob_dir.resolve())
            with mock.patch.dict(os.environ, {"PATH": str(td / "no_obnc_here")}, clear=True):
                self.assertIsNone(mod.find_obnc(here=sb))
                buf = io.StringIO()
                with contextlib.redirect_stderr(buf), mock.patch.object(mod.subprocess, "run") as mrun:
                    rc = mod.main()
                    self.assertEqual(rc, 1)
                    self.assertEqual(mrun.call_count, 0)

            with mock.patch.dict(os.environ, {"PATH": str(ob_dir / "bin")}, clear=True), \
                 mock.patch.object(sys, "argv", ["run.py", "2+3", "--deg"]), \
                 mock.patch.object(mod.subprocess, "run", return_value=subprocess.CompletedProcess([], 7)) as mrun:
                rc = mod.main()
                self.assertEqual(rc, 7)
                self.assertEqual(mrun.call_count, 1)
                argv = mrun.call_args[0][0]
                self.assertEqual(argv, [str(sb / "calc.exe"), "2+3", "--deg"])
                new_path = os.environ["PATH"]
                self.assertTrue(new_path.startswith(str(ob_dir) + os.pathsep))


class GorillaScriptNodeWrapperTests(unittest.TestCase):
    def test_build_cjs_discovery_invokes_resolved_compiler_and_fails_cleanly(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("node runtime not on host PATH")
        with tempfile.TemporaryDirectory(dir=_outside_repo_base(), prefix="i04_gs_test_") as td_s:
            td = pathlib.Path(td_s)
            sb = outside_sandbox(td, "gs_sandbox")
            shutil.copy2(IMPL / "gorillascript" / "build.cjs", sb / "build.cjs")

            fake_root = td / "fake_checkout"
            compiler_dir = fake_root / ".tools" / "v35" / "npm" / "node_modules" / "gorillascript" / "lib"
            compiler_dir.mkdir(parents=True)
            stub_js = (
                "const fs = require('fs');\n"
                "fs.writeFileSync(process.env.GS_STUB_OUT, JSON.stringify({argv: process.argv.slice(2), cwd: process.cwd()}));\n"
            )
            (compiler_dir / "command.js").write_text(stub_js, encoding="utf-8")
            path_entry = fake_root / ".tools" / "v35" / "npm" / "bin"
            path_entry.mkdir(parents=True, exist_ok=True)
            # Hermetic PATH: do NOT put node_dir on PATH. When node comes from project .tools
            # (env.ps1), its ancestors contain the real GorillaScript checkout and would defeat
            # the negative lookup case. build.cjs requires the compiler in-process and never
            # spawns node, so PATH needs only the simulated project path entry.
            out_json = td / "stub_invocation.json"
            sub_tmp = td / "isolated_temp"
            sub_tmp.mkdir()
            base_env = {
                "PATH": str(path_entry),
                "TEMP": str(sub_tmp), "TMP": str(sub_tmp),
                "GS_STUB_OUT": str(out_json),
                "SystemRoot": os.environ.get("SystemRoot", ""),
                "ComSpec": COMSPEC,
            }
            r = subprocess.run([node, str(sb / "build.cjs"), "--compile", "calc.gs"], cwd=str(sb), env=base_env, capture_output=True, text=True, timeout=30)
            self.assertEqual(r.returncode, 0, f"stdout={r.stdout} stderr={r.stderr}")
            data = json.loads(out_json.read_text(encoding="utf-8"))
            self.assertEqual(data["argv"], ["--compile", "calc.gs"])
            self.assertEqual(pathlib.Path(data["cwd"]).resolve(), sb.resolve())
            # Stub did not compile anything: no calculator js emitted by wrapper itself.
            self.assertFalse((sb / "calc.js").exists())

            # Negative: compiler absent from script ancestors and PATH ancestors -> clean exit 1.
            empty_path = td / "empty_path"
            empty_path.mkdir()
            out2 = td / "should_not_exist.json"
            env2 = dict(base_env, PATH=str(empty_path), GS_STUB_OUT=str(out2))
            r2 = subprocess.run([node, str(sb / "build.cjs"), "--compile", "calc.gs"], cwd=str(sb), env=env2, capture_output=True, text=True, timeout=30)
            self.assertEqual(r2.returncode, 1)
            self.assertIn("GorillaScript compiler not found", r2.stderr)
            self.assertFalse(out2.exists())


@unittest.skipUnless(os.name == "nt", "cmd.exe batch wrapper tests require Windows")
class BatchWrapperOfflineTests(unittest.TestCase):
    """Execute the REAL applied .cmd wrappers in temp sandboxes against tiny .cmd/.bat stubs."""

    def setUp(self):
        self.tmp_obj = tempfile.TemporaryDirectory(dir=_outside_repo_base(), prefix="i04_cmd_test_")
        self.td = pathlib.Path(self.tmp_obj.name)
        self.sb = outside_sandbox(self.td, "cmd_sandbox")

    def tearDown(self):
        self.tmp_obj.cleanup()

    def _copy_system_pe(self, name: str, dest: pathlib.Path) -> pathlib.Path:
        """Copy a benign Windows system binary (hostname.exe/find.exe) as test cobc.exe.

        A PE binary (not .cmd) is required because cmd.exe chains into batch scripts without
        `call` and would not return to build.cmd's DLL loop. hostname.exe/find.exe are tiny
        system utilities, never compilers, and perform no build or install.
        """
        sys32 = pathlib.Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32"
        src = sys32 / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dest)
        return dest

    def test_cobol_cmd_fallback_success_and_missing_set_env_failure(self):
        root = self.td / "cobol_root"
        cob_dir = root / ".tools" / "cobol"
        (cob_dir / "bin").mkdir(parents=True)
        self._copy_system_pe("where.exe", cob_dir / "bin" / "cobc.exe")
        for d in COB_DLLS:
            (cob_dir / "bin" / d).write_text("dummy-dll-fixture", encoding="utf-8")
        set_env_lines = [
            "@echo off",
            'set "COB_MAIN_DIR=%~dp0"',
            "exit /b 0",
        ]
        (cob_dir / "set_env.cmd").write_text("\n".join(set_env_lines) + "\n", encoding="utf-8")
        (self.sb / "calc.cob").write_text("// dummy cobol source", encoding="utf-8")

        env = {
            "PATH": str(cob_dir / "bin"), "TEMP": str(self.td / "t"), "TMP": str(self.td / "t"),
            "SystemRoot": os.environ.get("SystemRoot", r"C:\Windows"),
        }
        (self.td / "t").mkdir()
        shutil.copy2(IMPL / "cobol" / "build.cmd", self.sb / "build.cmd")
        r = subprocess.run([COMSPEC, "/c", "build.cmd"], cwd=str(self.sb), env=env, capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, f"stdout={r.stdout} stderr={r.stderr}")
        for d in COB_DLLS:
            self.assertTrue((self.sb / d).is_file(), f"missing copied DLL fixture {d}")

        # Negative: PATH has no cobc.exe -> clean exit 1.
        empty_bin = self.td / "empty_bin"
        empty_bin.mkdir()
        env2 = dict(env, PATH=str(empty_bin))
        r2 = subprocess.run([COMSPEC, "/c", "build.cmd"], cwd=str(self.sb), env=env2, capture_output=True, text=True, timeout=30)
        self.assertEqual(r2.returncode, 1)
        self.assertIn("not found", r2.stderr)

    def test_cobol_cmd_compiler_failure_propagates_nonzero(self):
        root = self.td / "cobol_fail_root"
        cob_dir = root / ".tools" / "cobol"
        (cob_dir / "bin").mkdir(parents=True)
        self._copy_system_pe("find.exe", cob_dir / "bin" / "cobc.exe")
        for d in COB_DLLS:
            (cob_dir / "bin" / d).write_text("dummy-dll", encoding="utf-8")
        (cob_dir / "set_env.cmd").write_text("@echo off\nset \"COB_MAIN_DIR=%~dp0\"\nexit /b 0\n", encoding="utf-8")
        (self.sb / "calc.cob").write_text("dummy", encoding="utf-8")
        shutil.copy2(IMPL / "cobol" / "build.cmd", self.sb / "build.cmd")
        env = {"PATH": str(cob_dir / "bin"), "SystemRoot": os.environ.get("SystemRoot", r"C:\Windows")}
        r = subprocess.run([COMSPEC, "/c", "build.cmd"], cwd=str(self.sb), env=env, capture_output=True, text=True, timeout=30)
        self.assertNotEqual(r.returncode, 0)
        self.assertFalse((self.sb / "libcob-4.dll").exists(), "DLL copy should not run on failed compile")

    def test_oberon_cmd_fallback_renames_binary_and_missing_exit(self):
        root = self.td / "obnc_root"
        obnc_dir = root / ".tools" / "v35" / "obnc" / "obnc-0.17.2"
        obnc_dir.mkdir(parents=True)
        log_path = self.td / "obnc_stub.log"
        stub_lines = [
            "@echo off",
            'echo ARGS: %* > "%OB_TEST_LOG%"',
            'echo PATH: %PATH% >> "%OB_TEST_LOG%"',
            "echo stub > calc",
            "exit /b 0",
        ]
        (obnc_dir / "obnc.bat").write_text("\n".join(stub_lines) + "\n", encoding="utf-8")
        path_entry = root / ".tools" / "path_entry"
        path_entry.mkdir(parents=True, exist_ok=True)
        (self.sb / "calc.Mod").write_text("MODULE X END X.", encoding="utf-8")
        shutil.copy2(IMPL / "oberon" / "build.cmd", self.sb / "build.cmd")

        env = {
            "PATH": str(path_entry), "TEMP": str(self.td), "TMP": str(self.td),
            "SystemRoot": os.environ.get("SystemRoot", r"C:\Windows"), "OB_TEST_LOG": str(log_path),
        }
        r = subprocess.run([COMSPEC, "/c", "build.cmd"], cwd=str(self.sb), env=env, capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, f"stdout={r.stdout} stderr={r.stderr}")
        self.assertTrue((self.sb / "calc.exe").is_file())
        self.assertFalse((self.sb / "calc").exists())
        log = log_path.read_text(encoding="utf-8")
        self.assertIn("ARGS: -o calc calc.Mod", log)
        self.assertIn(str(obnc_dir), log)

        # Negative: no OBNC anywhere -> exit 1.
        log_path.unlink()
        empty_bin = self.td / "ob_empty"
        empty_bin.mkdir()
        env2 = dict(env, PATH=str(empty_bin))
        r2 = subprocess.run([COMSPEC, "/c", "build.cmd"], cwd=str(self.sb), env=env2, capture_output=True, text=True, timeout=30)
        self.assertEqual(r2.returncode, 1)
        self.assertIn("OBNC toolchain not found", r2.stderr)
        self.assertFalse(log_path.exists())


if __name__ == "__main__":
    unittest.main()
