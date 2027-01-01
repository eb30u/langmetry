"""Permanent offline mock regressions for I06 applied wrappers (beanshell, euphoria, fantom, octave).

Targets ACTUAL tracked files under implementations/<slug>/ (not staged/work copies).
Clean-checkout portable: depends only on tracked implementation files and tracked
registry/correctness-v35.json plus stdlib tempfile fixtures (never work/ or repo .tools).

ABSOLUTE SAFETY (no runtime launches, no probes):
- subprocess.Popen, subprocess.run, subprocess.call and os.system are hard-patched in setUp
  to raise AssertionError for EVERY test. Individual tests only install explicit recording
  mocks returning in-memory CompletedProcess objects or integer codes.
- All java/eui/octave paths and jars/binaries used in fixtures are synthetic non-executable
  temp files; REBOL, smalltalk and algol are never touched.
"""
from __future__ import annotations

import importlib.util
import io
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

REPO = pathlib.Path(__file__).resolve().parents[2]
IMP = REPO / "implementations"
REGISTRY_PATH = REPO / "registry" / "correctness-v35.json"

SLUGS = ("beanshell", "euphoria", "fantom", "octave")
CORE_NAMES = {"beanshell": "calc.bsh", "euphoria": "calc.ex", "fantom": "calc.fan", "octave": "calc.m"}


class _Stream:
    def __init__(self, stdin_bytes: bytes = b""):
        self._in = stdin_bytes
        outer = self

        class _Buf:
            def read(self_inner, *a):
                return outer._in

            def write(self_inner, b):
                outer.written.extend(b)
                return len(b)

            def flush(self_inner):
                pass

        self.buffer = _Buf()
        self.written = bytearray()

    def write(self, s):
        b = s.encode("utf-8") if isinstance(s, str) else bytes(s)
        self.written.extend(b)
        return len(b)

    def flush(self):
        pass

    def isatty(self):
        return False


class OfflineWrapperTestCase(unittest.TestCase):
    def setUp(self):
        # Hard fail-safe on EVERY real process execution API.
        self._blocks = []
        for target, name in (("subprocess.Popen", "Popen"), ("subprocess.run", "run"),
                             ("subprocess.call", "call"), ("subprocess.check_call", "check_call"),
                             ("os.system", "os.system")):
            p = mock.patch(target, side_effect=AssertionError(f"real {name} forbidden in offline mock tests"))
            p.start()
            self._blocks.append(p)
            self.addCleanup(p.stop)
        self.tmp_obj = tempfile.TemporaryDirectory(prefix="i06_wrapper_test_")
        self.addCleanup(self.tmp_obj.cleanup)
        self.tmp = pathlib.Path(self.tmp_obj.name)
        self.reg = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
        self._mod_counter = 0

    def load(self, slug: str):
        self._mod_counter += 1
        path = IMP / slug / "run.py"
        self.assertTrue(path.is_file(), f"expected live wrapper missing: {path}")
        spec = importlib.util.spec_from_file_location(f"i06_live_{slug}_{self._mod_counter}", str(path))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod

    def _run_main(self, mod, argv, stdin_s=None, run_rc=None, run_out=b"", call_rc=0, which_map=None, cwd_check=True):
        out_s, err_s = _Stream(), _Stream()
        calls = []

        def fake_run(cmd, **kw):
            calls.append(("run", list(cmd), kw))
            return subprocess.CompletedProcess(list(cmd), run_rc if run_rc is not None else 0, stdout=run_out, stderr=b"")

        def fake_call(cmd, **kw):
            calls.append(("call", list(cmd), kw))
            return call_rc

        which_map = which_map or {}
        patches = [
            mock.patch.object(sys, "argv", list(argv)),
            mock.patch.object(sys, "stdout", out_s),
            mock.patch.object(sys, "stderr", err_s),
            mock.patch("subprocess.run", side_effect=fake_run),
            mock.patch("subprocess.call", side_effect=fake_call),
        ]
        if stdin_s is not None:
            patches.append(mock.patch.object(sys, "stdin", stdin_s))
        if which_map is not None:
            patches.append(mock.patch("shutil.which", side_effect=lambda tok, *a, **kw: which_map.get(str(tok), None)))

        from contextlib import ExitStack
        with ExitStack() as stack:
            for p in patches:
                stack.enter_context(p)
            rc = mod.main()
        return rc, bytes(out_s.written), bytes(err_s.written), calls


class ManifestAndHashTests(OfflineWrapperTestCase):
    def test_all_four_manifests_core_hashes_and_wrapper_source_integrity(self):
        for s in SLUGS:
            with self.subTest(slug=s):
                d = IMP / s
                meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
                self.assertEqual(meta["slug"], s)
                self.assertEqual(meta["run"], [["py", "-3", "run.py"]])
                self.assertIsNone(meta["build"])
                self.assertIn("run.py", meta["source_files"])
                self.assertIn(CORE_NAMES[s], meta["source_files"])
                for f in meta["source_files"]:
                    self.assertTrue((d / f).is_file(), f"{s}: source_files member missing {f}")
                import hashlib
                core_sha = hashlib.sha256((d / CORE_NAMES[s]).read_bytes()).hexdigest()
                self.assertEqual(core_sha, self.reg[s]["sources"][CORE_NAMES[s]], f"{s} frozen core hash changed")
                txt = (d / "run.py").read_text(encoding="utf-8")
                self.assertIsNone(re.search(r"[A-Za-z]:[\\/]", txt), f"{s}: hardcoded drive path literal in wrapper")
                if s != "beanshell":
                    self.assertEqual(hashlib.sha256((d / "meta.json").read_bytes()).hexdigest(), self.reg[s]["meta_sha256"],
                                     f"{s} meta.json must remain byte-identical to registry")
                else:
                    self.assertEqual(meta["toolchain"], ["java"])
                    self.assertEqual(meta["source"], "calc.bsh")


class BeanshellWrapperTests(OfflineWrapperTestCase):
    def _jar_tree(self) -> tuple[pathlib.Path, pathlib.Path, pathlib.Path]:
        root = self.tmp / "checkout root with spaces"
        jar = root / ".tools/v35/bsh-2.0b6.jar"
        jar.parent.mkdir(parents=True)
        jar.write_bytes(b"synthetic jar marker (never executed)")
        path_dir = root / "tools" / "bin_entry"
        path_dir.mkdir(parents=True)
        outside = self.tmp / "outside_sandbox"
        outside.mkdir()
        return jar, path_dir, outside

    def test_beanshell_finds_jar_via_path_ancestor_from_external_sandbox(self):
        mod = self.load("beanshell")
        jar, path_dir, outside = self._jar_tree()
        with mock.patch.dict(os.environ, {"PATH": str(path_dir)}, clear=True):
            found = mod.find_bsh_jar(script_dir=outside)
        self.assertIsNotNone(found)
        self.assertEqual(pathlib.Path(found).resolve(), jar.resolve())

    def test_beanshell_missing_jar_or_java_fails_closed_without_spawning(self):
        mod = self.load("beanshell")
        jar, path_dir, outside = self._jar_tree()
        # Missing jar: hermetic non-existent marker constant patched.
        with mock.patch.object(mod, "JAR_REL", pathlib.Path(".tools/v36/never_existing_jar_xyz/nope.jar")), \
             mock.patch.dict(os.environ, {"PATH": str(path_dir)}, clear=True):
            rc, out, err, calls = self._run_main(mod, ["run.py"], _Stream())
        self.assertEqual(rc, 2)
        self.assertIn(b"jar not found", err)
        self.assertEqual(calls, [])

        # Jar present but java missing on PATH.
        with mock.patch.dict(os.environ, {"PATH": str(path_dir)}, clear=True):
            rc2, out2, err2, calls2 = self._run_main(mod, ["run.py"], _Stream(), which_map={"java": None})
        self.assertEqual(rc2, 2)
        self.assertIn(b"java not found on PATH", err2)
        self.assertEqual(calls2, [])

    def test_beanshell_main_uses_java_cp_and_forwards_flags_and_exit_code(self):
        # Load wrapper copy from a synthetic checkout script dir so script-dir marker lookup
        # uses our temp fixture (never the real repo .tools marker), exercising real find_bsh_jar too.
        jar, _path_dir, _outside = self._jar_tree()
        synth_script_dir = self.tmp / "checkout root with spaces" / "implementations" / "beanshell"
        synth_script_dir.mkdir(parents=True)
        import shutil
        synth_run_py = synth_script_dir / "run.py"
        shutil.copyfile(IMP / "beanshell" / "run.py", synth_run_py)
        spec = importlib.util.spec_from_file_location("i06_beanshell_synth_tree_run", str(synth_run_py))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        here = synth_script_dir.resolve()

        java_exe = self.tmp / "java bin" / "java.exe"
        java_exe.parent.mkdir(parents=True)
        java_exe.write_bytes(b"synthetic java exe marker")

        for call_rc in (0, 7):
            with mock.patch.dict(os.environ, {"PATH": ""}, clear=False):
                rc, out, err, calls = self._run_main(
                    mod, ["run.py", "--deg", "sin(90)"], _Stream(), call_rc=call_rc, which_map={"java": str(java_exe)}
                )
            self.assertEqual(rc, call_rc)
            self.assertEqual(out, b"")
            self.assertEqual(len(calls), 1)
            kind, cmd, kw = calls[0]
            self.assertEqual(kind, "call")
            self.assertEqual(cmd, [str(java_exe.resolve()), "-cp", str(jar), "bsh.Interpreter", "calc.bsh", "--deg", "sin(90)"])
            self.assertEqual(pathlib.Path(kw["cwd"]), here)
            self.assertFalse(kw.get("shell", False))


class EuphoriaWrapperTests(OfflineWrapperTestCase):
    def _eui_marker_tree(self):
        root = self.tmp / "eui checkout"
        eui = root / ".tools/v35/euphoria/euphoria-4.1.0-Windows-x64/bin/eui.exe"
        eui.parent.mkdir(parents=True)
        eui.write_bytes(b"MZ synthetic eui")
        path_dir = root / "entry"
        path_dir.mkdir()
        outside = self.tmp / "eui outside sandbox"
        outside.mkdir()
        return eui, path_dir, outside

    def test_euphoria_path_eui_preferred_then_marker_fallback(self):
        mod = self.load("euphoria")
        eui, path_dir, outside = self._eui_marker_tree()
        path_eui = self.tmp / "system path" / "eui.exe"
        path_eui.parent.mkdir(parents=True)
        path_eui.write_bytes(b"MZ system eui")
        with mock.patch("shutil.which", side_effect=lambda n, *a, **kw: str(path_eui) if n == "eui.exe" else None):
            got_path = mod.find_eui(script_dir=outside)
        self.assertEqual(pathlib.Path(got_path).resolve(), path_eui.resolve())

        with mock.patch("shutil.which", return_value=None), mock.patch.dict(os.environ, {"PATH": str(path_dir)}, clear=True):
            got_marker = mod.find_eui(script_dir=outside)
        self.assertEqual(pathlib.Path(got_marker).resolve(), eui.resolve())

    def test_euphoria_build_euphoria_env_sets_eudir_without_mutating_os_environ(self):
        mod = self.load("euphoria")
        eui_path = self.tmp / "dist root" / "bin" / "eui.exe"
        before_eudir = os.environ.get("EUDIR")
        before_path = os.environ.get("PATH")
        env = mod.build_euphoria_env(str(eui_path))
        self.assertEqual(env["EUDIR"], str(eui_path.resolve().parent.parent))
        self.assertEqual(env.get("PATH"), before_path)
        self.assertEqual(os.environ.get("EUDIR"), before_eudir, "os.environ EUDIR must not be mutated")
        self.assertIsNot(env, os.environ)

    def test_euphoria_main_cmd_eudir_and_rc_output_routing(self):
        mod = self.load("euphoria")
        fake_eui = str(self.tmp / "root_dist" / "bin" / "eui.exe")
        here = (IMP / "euphoria").resolve()

        with mock.patch.object(mod, "find_eui", return_value=fake_eui):
            rc0, out0, err0, c0 = self._run_main(mod, ["run.py", "2+3*4"], _Stream(), run_rc=0, run_out=b"14\n")
        self.assertEqual(rc0, 0)
        self.assertEqual(out0, b"14\n")
        self.assertEqual(len(c0), 1)
        _kind, cmd0, kw0 = c0[0]
        self.assertEqual(cmd0, [fake_eui, "-batch", "calc.ex", "2+3*4"])
        self.assertEqual(pathlib.Path(kw0["cwd"]), here)
        self.assertEqual(kw0["env"]["EUDIR"], str(pathlib.Path(fake_eui).resolve().parent.parent))
        self.assertFalse(kw0.get("shell", False))

        with mock.patch.object(mod, "find_eui", return_value=fake_eui):
            rc1, out1, err1, c1 = self._run_main(mod, ["run.py", "1/0"], _Stream(), run_rc=1, run_out=b"Error: division by zero\n")
        self.assertEqual(rc1, 1)
        self.assertEqual(out1, b"")
        self.assertIn(b"Error: division by zero", err1)
        self.assertNotIn("input", c1[0][2])

    def test_euphoria_missing_eui_fails_closed_no_subprocess(self):
        mod = self.load("euphoria")
        with mock.patch.object(mod, "find_eui", return_value=None):
            rc, out, err, calls = self._run_main(mod, ["run.py", "2+2"], _Stream(), run_rc=0)
        self.assertEqual(rc, 2)
        self.assertIn(b"eui executable not found", err)
        self.assertEqual(calls, [])


class FantomWrapperTests(OfflineWrapperTestCase):
    def _fan_tree(self):
        root = self.tmp / "fan checkout"
        home = root / ".tools/v35/fantom/fantom-1.0.84"
        (home / "lib/java").mkdir(parents=True)
        (home / "lib/java/sys.jar").write_bytes(b"synthetic sys.jar marker")
        path_dir = root / "entry"
        path_dir.mkdir()
        outside = self.tmp / "fan outside sandbox"
        outside.mkdir()
        return home, path_dir, outside

    def test_fantom_fan_home_env_override_and_invalid_env_fallback_to_marker(self):
        mod = self.load("fantom")
        home, path_dir, outside = self._fan_tree()
        custom_home = self.tmp / "custom fan home"
        (custom_home / "lib/java").mkdir(parents=True)
        (custom_home / "lib/java/sys.jar").write_bytes(b"synthetic sys.jar 2")

        with mock.patch.dict(os.environ, {"FAN_HOME": str(custom_home)}, clear=True):
            got_env = mod.find_fan_home(script_dir=outside)
        self.assertEqual(pathlib.Path(got_env).resolve(), custom_home.resolve())

        with mock.patch.dict(os.environ, {"FAN_HOME": str(self.tmp / "bad home no jar"), "PATH": str(path_dir)}, clear=True):
            got_fb = mod.find_fan_home(script_dir=outside)
        self.assertEqual(pathlib.Path(got_fb).resolve(), home.resolve())

    def test_fantom_main_sets_child_env_and_java_flags_preserving_parent_env(self):
        mod = self.load("fantom")
        home, path_dir, outside = self._fan_tree()
        java_exe = str(self.tmp / "jdk" / "bin" / "java.exe")
        here = (IMP / "fantom").resolve()
        base_env = dict(os.environ)
        base_env["PATH"] = str(path_dir)
        # Use FAN_HOME env override (checked first by find_fan_home) pointing at synthetic home
        # so main() never depends on real repo .tools markers on live script ancestors.
        base_env["FAN_HOME"] = str(home)

        with mock.patch.dict(os.environ, base_env, clear=True):
            for call_rc in (0, 1):
                rc, out, err, calls = self._run_main(
                    mod, ["run.py", "--ans", "5", "ans*2"], _Stream(), call_rc=call_rc, which_map={"java": java_exe}
                )
                self.assertEqual(rc, call_rc)
                self.assertEqual(len(calls), 1)
                kind, cmd, kw = calls[0]
                self.assertEqual(kind, "call")
                expected_home = str(home.resolve())
                self.assertEqual(cmd, [
                    java_exe, "-Dfan.home=" + expected_home, "-cp", str(home.resolve() / "lib/java/sys.jar"),
                    "fanx.tools.Fan", "calc.fan", "--ans", "5", "ans*2",
                ])
                self.assertEqual(kw["env"]["FAN_HOME"], expected_home)
                self.assertEqual(pathlib.Path(kw["cwd"]), here)
                self.assertFalse(kw.get("shell", False))
            self.assertEqual(os.environ.get("FAN_HOME"), str(home), "wrapper must not mutate parent FAN_HOME value")

    def test_fantom_missing_fan_home_fails_closed_no_subprocess(self):
        mod = self.load("fantom")
        with mock.patch.object(mod, "FAN_HOME_REL", pathlib.Path(".tools/v36/nonexistent_fan_home_xyz")), \
             mock.patch.dict(os.environ, {"PATH": str(self.tmp)}, clear=False):
            if "FAN_HOME" in os.environ:
                del os.environ["FAN_HOME"]
            rc, out, err, calls = self._run_main(mod, ["run.py", "2+2"], _Stream(), call_rc=0)
        self.assertEqual(rc, 2)
        self.assertIn(b"Fantom runtime FAN_HOME not found", err)
        self.assertEqual(calls, [])


class OctaveWrapperTests(OfflineWrapperTestCase):
    def _octave_marker(self) -> tuple[pathlib.Path, pathlib.Path, pathlib.Path]:
        root = self.tmp / "octave checkout"
        exe = root / ".tools/v35/octave/octave-11.3.0-w64/mingw64/bin/octave-cli.exe"
        exe.parent.mkdir(parents=True)
        exe.write_bytes(b"MZ synthetic octave-cli")
        path_dir = root / "bin_entry"
        path_dir.mkdir()
        outside = self.tmp / "octave outside sandbox"
        outside.mkdir()
        return exe, path_dir, outside

    def test_octave_marker_discovery_via_path_ancestors_and_explicit_root(self):
        mod = self.load("octave")
        exe, path_dir, outside = self._octave_marker()
        with mock.patch.dict(os.environ, {"PATH": str(path_dir)}, clear=True):
            found = mod.find_octave_bundled(script_dir=outside)
            checkout = exe
            for _ in range(len(mod.OCTAVE_REL.parts)):
                checkout = checkout.parent
            found_explicit = mod.find_octave(root=checkout)
        self.assertEqual(pathlib.Path(found).resolve(), exe.resolve())
        self.assertEqual(pathlib.Path(found_explicit).resolve(), exe.resolve())

    def test_octave_main_exact_cli_flags_absolute_script_and_rc_passthrough(self):
        mod = self.load("octave")
        fake_exe = str(self.tmp / "octave bin" / "octave-cli.exe")
        here = (IMP / "octave").resolve()
        expected_script = str(here / "calc.m")
        for rc_val in (0, 4):
            with mock.patch.object(mod, "find_octave", return_value=fake_exe):
                rc, out, err, calls = self._run_main(mod, ["run.py", "sin(90)", "--deg"], _Stream(), run_rc=rc_val)
            self.assertEqual(rc, rc_val)
            self.assertEqual(len(calls), 1)
            kind, cmd, kw = calls[0]
            self.assertEqual(kind, "run")
            self.assertEqual(cmd, [fake_exe, "--quiet", "--no-init-file", expected_script, "sin(90)", "--deg"])
            self.assertFalse(kw.get("shell", False))

    def test_octave_missing_runtime_current_reviewed_fail_closed_behavior(self):
        mod = self.load("octave")
        with mock.patch.object(mod, "find_octave", return_value=None):
            rc, out, err, calls = self._run_main(mod, ["run.py", "2+2"], _Stream(), run_rc=0)
        self.assertEqual(rc, 1)
        self.assertEqual(err, b"Error: syntax\n")
        self.assertEqual(calls, [])


if __name__ == "__main__":
    unittest.main()
