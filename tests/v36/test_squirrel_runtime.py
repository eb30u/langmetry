"""Portable offline regression tests for Squirrel SHA-256-pinned runtime bridge (run.py).

Standalone and self-contained:
- Targets implementations/squirrel/{run.py, meta.json, README.md} (or SQUIRREL_IMPL_DIR override).
- No dependency on campaign staging directories or private files; no binary copies or real runtime launches.
- Default offline tests use synthetic byte markers with mocked _sha256_file and mocked
  shutil.which so they are deterministic on both Windows and POSIX hosts. All OS process
  creation APIs are hard-blocked in the offline test class (a local spy replaces only
  subprocess.call during main() bridge tests).
- Live Squirrel tests are explicit opt-in only (LANGMETRY_V36_LIVE_SQUIRREL=1 on Windows)
  and skip by default.
"""
from __future__ import annotations

import ast
import hashlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True

ROOT = Path(__file__).resolve().parents[2]
IMPL_DIR = Path(os.environ.get("SQUIRREL_IMPL_DIR") or (ROOT / "implementations" / "squirrel")).resolve()

PIN_SHA = "deb36195b7204deabf134b5b03f654096d1db9ce89375d761077b3b475c6d011"
PIN_BYTES = 774184
CORE_NUT_SHA = "361b0d30a3e516c72f63680feff3be5db6ce356d76ea019ad40ea019d1de0fbb"

GOOD_BYTES = b"SYNTHETIC_GOOD_SQUSEDOUBLE_BYTES_FOR_OFFLINE_TEST"
BAD_BYTES = b"SYNTHETIC_WRONG_HASH_DECOY_BYTES"


def _sha_file(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def _synthetic_sha(p: Path) -> str:
    data = Path(p).read_bytes()
    if data == GOOD_BYTES:
        return PIN_SHA
    return hashlib.sha256(data).hexdigest()


def _load_module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, str(path))
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


class SquirrelRuntimeOfflineTests(unittest.TestCase):
    def setUp(self):
        self._orig_mkstemp = tempfile.mkstemp
        self._ps = []
        for t in (
            "subprocess.Popen",
            "subprocess.run",
            "subprocess.call",
            "subprocess.check_call",
            "subprocess.check_output",
            "os.system",
            "os.popen",
        ):
            p = mock.patch(t, side_effect=AssertionError(f"offline test forbids process creation: {t}"))
            p.start()
            self._ps.append(p)
            self.addCleanup(p.stop)

        self._td = tempfile.TemporaryDirectory()
        self.addCleanup(self._td.cleanup)
        self.work = Path(self._td.name)
        self.case_tmp = self.work / "sys_temp"
        self.case_tmp.mkdir()
        self.impl = IMPL_DIR
        self.meta = json.loads((self.impl / "meta.json").read_text(encoding="utf-8-sig"))
        self.mod = _load_module(self.impl / "run.py", f"sq_test_{id(self)}")

    def _dir_with_token(self, name: str, content: bytes | None) -> Path:
        d = self.work / name
        d.mkdir(parents=True, exist_ok=True)
        if content is not None:
            (d / "sq-double.exe").write_bytes(content)
        return d

    def _local_mkstemp(self, *args, **kwargs):
        kwargs["dir"] = str(self.case_tmp)
        return self._orig_mkstemp(*args, **kwargs)

    def _run_main(self, argv, path_env="", plat="win32", resolve=None, inner_call=None):
        err = io.StringIO()
        out = io.StringIO()
        calls = []

        def recording_call(cmd):
            calls.append(list(cmd))
            assert Path(cmd[1]).is_file(), "bootstrap temp file must exist while child runs"
            if inner_call is not None:
                return inner_call(cmd)
            return 0

        with mock.patch.object(sys, "platform", plat), \
             mock.patch.object(sys, "argv", ["run.py", *argv]), \
             mock.patch.object(sys, "stderr", err), \
             mock.patch.object(sys, "stdout", out), \
             mock.patch.dict(os.environ, {"PATH": path_env, "TEMP": str(self.case_tmp), "TMP": str(self.case_tmp)}, clear=False), \
             mock.patch.object(self.mod.tempfile, "mkstemp", side_effect=self._local_mkstemp), \
             mock.patch.object(self.mod.subprocess, "call", side_effect=recording_call):
            if resolve is not None:
                with mock.patch.object(self.mod, "resolve_runtime", return_value=resolve):
                    rc = self.mod.main()
            else:
                rc = self.mod.main()
        leftovers = list(self.case_tmp.glob("polycalc_sq_*.nut"))
        return rc, out.getvalue(), err.getvalue(), calls, leftovers

    # --- Manifest / static / docs checks ---

    def test_01_manifest_contract(self):
        m = self.meta
        self.assertEqual(m["source_files"], ["calc.nut", "run.py"])
        self.assertEqual(m["run"], [["py", "-3", "run.py"]])
        self.assertIsNone(m["build"])
        self.assertEqual(m["source"], "calc.nut")
        self.assertEqual(m["toolchain"], ["sq-double"])
        self.assertNotIn("sq-double.exe", m["source_files"])
        self.assertNotIn("falls back to sq on PATH", m["notes"])
        self.assertIn("sq-double.exe is excluded from source_files", m["notes"])

    def test_02_readme_self_contained_windows_scope_no_work_dep(self):
        rt = (self.impl / "README.md").read_text(encoding="utf-8-sig")
        self.assertNotIn("work/v36", rt)
        self.assertNotIn("work\\", rt)
        self.assertNotIn("or a matching sq on PATH", rt)
        self.assertIn("Windows x64", rt)
        self.assertIn("adjacent", rt.lower())
        self.assertIn("cwd", rt)
        self.assertTrue("scoped" in rt.lower() or "per-process" in rt.lower())
        self.assertIn(PIN_SHA, rt)
        self.assertIn("redistribution", rt.lower())

    def test_03_pin_constants_and_ast_safety(self):
        self.assertEqual(self.mod.EXPECTED_SQ_DOUBLE_SHA256, PIN_SHA)
        self.assertEqual(self.mod.RUNTIME_TOKEN, "sq-double")
        tree = ast.parse((self.impl / "run.py").read_text(encoding="utf-8"))
        imports = set()
        for n in ast.walk(tree):
            if isinstance(n, ast.Import):
                imports.update(a.name.split(".")[0] for a in n.names)
            elif isinstance(n, ast.ImportFrom) and n.module:
                imports.add(n.module.split(".")[0])
            elif isinstance(n, ast.Call):
                fn = n.func
                nm = fn.attr if isinstance(fn, ast.Attribute) else (fn.id if isinstance(fn, ast.Name) else "")
                self.assertNotIn(nm, {"measure", "validate_record", "Timing"})
                for kw in n.keywords:
                    if kw.arg == "shell" and isinstance(kw.value, ast.Constant):
                        self.assertFalse(kw.value.value, "shell=True forbidden")
        self.assertTrue(imports <= {"__future__", "hashlib", "os", "shutil", "subprocess", "sys", "tempfile", "pathlib"}, imports)

    def test_04_source_inventory_text_only(self):
        self.assertTrue((self.impl / "calc.nut").is_file())
        self.assertTrue((self.impl / "run.py").is_file())
        self.assertTrue(all(not f.lower().endswith((".exe", ".dll", ".so")) for f in self.meta["source_files"]))
        self.assertEqual(_sha_file(self.impl / "calc.nut"), CORE_NUT_SHA)

    # --- Resolution logic (synthetic mocks, host-independent) ---

    def test_05_explicit_path_verified_precedence_over_adjacent(self):
        adj = self._dir_with_token("adj_g", GOOD_BYTES)
        pd = self._dir_with_token("path_g", GOOD_BYTES)
        with mock.patch.object(self.mod, "_sha256_file", side_effect=_synthetic_sha), \
             mock.patch.object(self.mod.shutil, "which", return_value=str(pd / "sq-double.exe")) as w:
            path, reason = self.mod.resolve_runtime(path_env=str(pd), here=adj)
        self.assertEqual(Path(path), (pd / "sq-double.exe").resolve())
        self.assertEqual(reason, "explicit-path:ok")
        w.assert_called_once_with("sq-double", path=str(pd))

    def test_06_wrong_hash_path_fails_closed_no_adjacent_bypass(self):
        adj = self._dir_with_token("adj_g2", GOOD_BYTES)
        bad = self._dir_with_token("path_b", BAD_BYTES)
        with mock.patch.object(self.mod, "_sha256_file", side_effect=_synthetic_sha), \
             mock.patch.object(self.mod.shutil, "which", return_value=str(bad / "sq-double.exe")):
            path, reason = self.mod.resolve_runtime(path_env=str(bad), here=adj)
            self.assertIsNone(path)
            self.assertIn("no local bypass", reason)
            self.assertIn("SHA-256 mismatch", reason)
            rc, out, err, calls, leftovers = self._run_main(["2+3"], path_env=str(bad))
        self.assertEqual(rc, 1)
        self.assertEqual(out, "")
        self.assertIn("fail closed", err)
        self.assertEqual(calls, [])
        self.assertEqual(leftovers, [])

    def test_07_adjacent_used_when_no_token_on_path(self):
        adj = self._dir_with_token("adj_ok", GOOD_BYTES)
        f32dir = str(self.work / "float32_dir")
        with mock.patch.object(self.mod, "_sha256_file", side_effect=_synthetic_sha), \
             mock.patch.object(self.mod.shutil, "which", return_value=None):
            path, reason = self.mod.resolve_runtime(path_env=f32dir, here=adj)
        self.assertEqual(Path(path), (adj / "sq-double.exe").resolve())
        self.assertEqual(reason, "adjacent:ok")

    def test_08_wrong_hash_adjacent_fails_closed_never_float32(self):
        adj = self._dir_with_token("adj_bad", BAD_BYTES)
        with mock.patch.object(self.mod, "_sha256_file", side_effect=_synthetic_sha), \
             mock.patch.object(self.mod.shutil, "which", return_value=None):
            path, reason = self.mod.resolve_runtime(path_env=str(self.work), here=adj)
        self.assertIsNone(path)
        self.assertIn("adjacent sq-double.exe rejected", reason)

    def test_09_missing_runtime_clean_error_not_syntax(self):
        empty_dir = self._dir_with_token("empty_here", None)
        with mock.patch.object(self.mod.shutil, "which", return_value=None):
            direct_path, direct_reason = self.mod.resolve_runtime(path_env=str(self.work), here=empty_dir)
            self.assertIsNone(direct_path)
            self.assertIn("float32 sq fallback prohibited", direct_reason)
            # Exercise main() when resolve_runtime reports nothing found
            with mock.patch.object(self.mod, "resolve_runtime", return_value=(None, direct_reason)):
                rc, out, err, calls, leftovers = self._run_main(["2+3"], path_env=str(self.work))
        self.assertEqual(rc, 1)
        self.assertEqual(out, "")
        self.assertIn("verified sq-double.exe unavailable", err)
        self.assertNotEqual(err.strip(), "Error: syntax")
        self.assertEqual(calls, [])
        self.assertEqual(leftovers, [])

    def test_10_no_parent_or_checkout_ancestor_walk(self):
        gp = self.work / "anc" / "a" / "b"
        gp.mkdir(parents=True)
        (gp / "sq-double.exe").write_bytes(GOOD_BYTES)
        leaf = gp / "leaf" / "sandbox"
        leaf.mkdir(parents=True)
        with mock.patch.object(self.mod, "_sha256_file", side_effect=_synthetic_sha), \
             mock.patch.object(self.mod.shutil, "which", return_value=None):
            path, reason = self.mod.resolve_runtime(path_env="", here=leaf)
        self.assertIsNone(path)
        self.assertIn("no sq-double on PATH and no adjacent", reason)

    def test_11_cwd_shadow_semantics_pin_still_enforced(self):
        cwd_bad = self._dir_with_token("cwd_bad", BAD_BYTES)
        good_pd = self._dir_with_token("good_pd", GOOD_BYTES)
        with mock.patch.object(self.mod, "_sha256_file", side_effect=_synthetic_sha), \
             mock.patch.object(self.mod.shutil, "which", return_value=str(cwd_bad / "sq-double.exe")):
            path, reason = self.mod.resolve_runtime(path_env=str(good_pd), here=good_pd)
            self.assertIsNone(path, "wrong-hash cwd file must fail closed rather than run")
            self.assertIn("SHA-256 mismatch", reason)

        cwd_good = self._dir_with_token("cwd_good", GOOD_BYTES)
        bad_pd = self._dir_with_token("bad_pd", BAD_BYTES)
        with mock.patch.object(self.mod, "_sha256_file", side_effect=_synthetic_sha), \
             mock.patch.object(self.mod.shutil, "which", return_value=str(cwd_good / "sq-double.exe")):
            path2, reason2 = self.mod.resolve_runtime(path_env=str(bad_pd), here=good_pd)
            self.assertEqual(Path(path2), (cwd_good / "sq-double.exe").resolve())
            self.assertTrue(reason2.startswith("explicit-path:"))

    def test_12_blank_path_skips_which_direct_adjacent(self):
        adj = self._dir_with_token("adj_blank", GOOD_BYTES)
        with mock.patch.object(self.mod, "_sha256_file", side_effect=_synthetic_sha), \
             mock.patch.object(self.mod.shutil, "which", return_value=None) as w:
            path, reason = self.mod.resolve_runtime(path_env="   ", here=adj)
        self.assertEqual(w.call_count, 0, "shutil.which must not be called for blank PATH")
        self.assertIsNotNone(path)
        self.assertEqual(reason, "adjacent:ok")

    def test_13_find_interpreter_compat_helper(self):
        adj = self._dir_with_token("adj_fi", GOOD_BYTES)
        with mock.patch.object(self.mod, "_sha256_file", side_effect=_synthetic_sha), \
             mock.patch.object(self.mod.shutil, "which", return_value=None):
            self.assertEqual(Path(self.mod.find_interpreter(path_env="", here=adj)), (adj / "sq-double.exe").resolve())
        bad = self._dir_with_token("adj_fi_bad", BAD_BYTES)
        with mock.patch.object(self.mod, "_sha256_file", side_effect=_synthetic_sha), \
             mock.patch.object(self.mod.shutil, "which", return_value=None):
            self.assertIsNone(self.mod.find_interpreter(path_env="", here=bad))

    # --- main() platform, I/O bridge, cleanup and exit codes ---

    def test_14_posix_refusal_zero_spawn_even_with_good_runtime(self):
        for plat in ("linux", "darwin"):
            good = str(self.impl / "sq-double.exe")
            with mock.patch.object(self.mod, "resolve_runtime", return_value=(good, "explicit-path:ok")) as rm:
                rc, out, err, calls, leftovers = self._run_main(["2+3"], plat=plat)
            self.assertEqual(rc, 1)
            self.assertIn("Windows x64", err)
            self.assertIn("non-Windows", err)
            self.assertEqual(calls, [])
            self.assertEqual(leftovers, [])
            rm.assert_not_called()

    def test_15_windows_bootstrap_literal_transport_and_cleanup(self):
        fake_exe = str((self.work / "sq-double.exe").resolve())
        args = ['sin(90)+2', 'q"\\', "caf\u00e9\n"]
        cap = {}

        def fake_call(cmd):
            cap["argv"] = list(cmd)
            cap["text"] = Path(cmd[1]).read_text(encoding="ascii")
            return 0

        rc, out, err, calls, leftovers = self._run_main(args, resolve=(fake_exe, "adjacent:ok"), inner_call=fake_call)
        self.assertEqual(rc, 0)
        self.assertEqual(err, "")
        self.assertEqual(len(calls), 1)
        self.assertEqual(Path(cap["argv"][0]), Path(fake_exe))
        expected_lits = ", ".join(self.mod.squirrel_literal(a) for a in args)
        self.assertIn(f"POLY_CLI_ARGS <- [{expected_lits}];", cap["text"])
        self.assertIn("return dofile(", cap["text"])
        dofile_arg = cap["text"].split("dofile(", 1)[1].split(",", 1)[0]
        self.assertNotIn("\\", dofile_arg)
        self.assertIn("/", dofile_arg)
        self.assertTrue(dofile_arg.endswith('calc.nut"'))
        self.assertEqual(leftovers, [], "bootstrap file must be removed after run")

        self.assertEqual(self.mod.squirrel_literal('a"b\\c'), '"a\\"b\\\\c"')
        self.assertIn("\\xC3\\xA9", self.mod.squirrel_literal("\u00e9"))

    def test_16_launch_oserror_clean_rc1_and_cleanup(self):
        fake_exe = str((self.work / "sq-double.exe").resolve())
        seen = []

        def raise_os(cmd):
            seen.append(cmd[1])
            raise OSError(5, "Access is denied")

        rc, out, err, calls, leftovers = self._run_main(["2+3"], resolve=(fake_exe, "explicit-path:ok"), inner_call=raise_os)
        self.assertEqual(rc, 1)
        self.assertEqual(out, "")
        self.assertIn("failed to launch verified sq-double.exe", err)
        self.assertNotIn("Traceback", err)
        self.assertTrue(seen and not Path(seen[0]).exists())
        self.assertEqual(leftovers, [])

    def test_17_exit_code_passthrough(self):
        fake_exe = str((self.work / "sq-double.exe").resolve())
        for child_rc in (0, 1, 2, 7):
            rc, _, err, calls, leftovers = self._run_main(["-2^2"], resolve=(fake_exe, "adjacent:ok"), inner_call=lambda cmd, r=child_rc: r)
            self.assertEqual(rc, child_rc)
            self.assertEqual(err, "")
            self.assertEqual(len(calls), 1)
            self.assertEqual(leftovers, [])

    def test_18_binary_unchanged_when_tracked_binary_present(self):
        live_bin = ROOT / "implementations/squirrel/sq-double.exe"
        if not live_bin.is_file():
            self.skipTest("source-only checkout without tracked binary")
        self.assertEqual(live_bin.stat().st_size, PIN_BYTES)
        self.assertEqual(_sha_file(live_bin), PIN_SHA)


LIVE_OPT_IN = os.environ.get("LANGMETRY_V36_LIVE_SQUIRREL") == "1" and sys.platform.startswith("win")


@unittest.skipUnless(LIVE_OPT_IN, "opt-in live Squirrel tests disabled (require LANGMETRY_V36_LIVE_SQUIRREL=1 on authorized Windows slot)")
class SquirrelRuntimeOptInLiveTests(unittest.TestCase):
    """Only run when an authorized Windows slot explicitly sets LANGMETRY_V36_LIVE_SQUIRREL=1."""

    def setUp(self):
        if not LIVE_OPT_IN:
            self.skipTest("live disabled")
        self.live = (ROOT / "implementations/squirrel").resolve()

    def test_live_01_adjacent_manual_single_shot_and_stdin(self):
        env = dict(os.environ)
        env["PATH"] = os.pathsep.join(
            e for e in env.get("PATH", "").split(os.pathsep)
            if e and os.path.normcase(os.path.abspath(e)) != os.path.normcase(str(self.live))
        )
        r1 = subprocess.run([sys.executable, "-B", str(self.live / "run.py"), "2+3*4"],
                            cwd=str(self.live), env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(r1.returncode, 0, r1.stderr)
        self.assertEqual(float(r1.stdout.strip()), 14.0)
        r2 = subprocess.run([sys.executable, "-B", str(self.live / "run.py")], input="2+3*4\n",
                            cwd=str(self.live), env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(r2.returncode, 0, r2.stderr)
        self.assertEqual(r2.stdout.splitlines(), ["14"])

    def test_live_02_clean_text_only_fixture_with_inline_scoped_path(self):
        with tempfile.TemporaryDirectory() as td:
            fx = Path(td) / "squirrel"
            fx.mkdir()
            for name in ("calc.nut", "run.py"):
                shutil.copyfile(self.live / name, fx / name)
            self.assertEqual(sorted(p.name for p in fx.iterdir()), ["calc.nut", "run.py"])
            env = dict(os.environ)
            env["PATH"] = str(self.live) + os.pathsep + env.get("PATH", "")
            r = subprocess.run([sys.executable, "-B", "run.py", "ln(e)"], cwd=str(fx), env=env,
                               capture_output=True, text=True, timeout=60)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertAlmostEqual(float(r.stdout.strip()), 1.0, places=12)
            self.assertFalse((fx / "sq-double.exe").exists(), "fixture must never contain binary")

    def test_live_03_missing_runtime_clean_fail_closed(self):
        rt_norm = os.path.normcase(str(self.live))
        py_dir = str(Path(sys.executable).resolve().parent)
        py_norm = os.path.normcase(py_dir)
        clean_entries = [
            e for e in os.environ.get("PATH", "").split(os.pathsep)
            if e and os.path.normcase(os.path.abspath(e)) not in (rt_norm, py_norm) and "squirrel" not in e.lower()
        ]
        clean_path = py_dir + os.pathsep + os.pathsep.join(clean_entries)
        with tempfile.TemporaryDirectory() as td:
            fx = Path(td)
            for name in ("calc.nut", "run.py"):
                shutil.copyfile(self.live / name, fx / name)
            env = dict(os.environ, PATH=clean_path)
            r = subprocess.run([sys.executable, "-B", str(fx / "run.py"), "2+3*4"], cwd=str(fx), env=env,
                               capture_output=True, text=True, timeout=60)
            self.assertEqual(r.returncode, 1)
            self.assertIn("verified sq-double.exe unavailable", r.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
