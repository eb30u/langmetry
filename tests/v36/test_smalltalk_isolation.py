"""Permanent portable mock-only tests for Smalltalk run_st.py wrapper isolation.

Never launches Pharo, a VM, a compiler, or any subprocess. Every test runs with
subprocess.Popen/call/check_* /os.system hard-blocked and subprocess.run replaced
by a mock whose default side effect raises (per-test side effects are simulated
functions only). Uses synthetic tiny image/changes files inside TemporaryDirectory
folders and a copy of the promoted wrapper in an isolated fake language dir, so
tests are portable across hosts and independent of local .tools installations.
"""
from __future__ import annotations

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
LIVE_WRAPPER = ROOT / "implementations" / "smalltalk" / "run_st.py"
LIVE_CALC_ST = ROOT / "implementations" / "smalltalk" / "calc.st"


class _CaptureStream:
    """Minimal text/binary stream capture with .buffer BytesIO interface."""

    def __init__(self):
        self.buffer = io.BytesIO()

    def write(self, s):
        data = s.encode("utf-8") if isinstance(s, str) else bytes(s)
        self.buffer.write(data)
        return len(s)

    def flush(self):
        pass


class SmalltalkWrapperIsolationMockTests(unittest.TestCase):
    def setUp(self):
        self.tmp_ctx = tempfile.TemporaryDirectory(prefix="st_iso_")
        self.work = Path(self.tmp_ctx.name).resolve()

        # Fake checkout layout: <fake_root>/.tools/pharo/{Pharo.image,Pharo.changes,pharo-vm/<console>}
        self.fake_root = self.work / "fake_checkout"
        pharo_dir = self.fake_root / ".tools" / "pharo"
        vm_dir = pharo_dir / "pharo-vm"
        vm_dir.mkdir(parents=True)
        self.src_image = pharo_dir / "Pharo.image"
        self.src_changes = pharo_dir / "Pharo.changes"
        self.src_image.write_bytes(b"SYNTHETIC_SHARED_IMAGE_BYTES")
        self.src_changes.write_bytes(b"SYNTHETIC_SHARED_CHANGES_BYTES")
        self.vm_name = "PharoConsole.exe" if os.name == "nt" else "PharoConsole"
        self.fake_vm = vm_dir / self.vm_name
        self.fake_vm.write_bytes(b"MZ" + b"\x00" * 128)

        # Isolated language dir with wrapper copy and calc.st
        self.lang_dir = self.work / "lang"
        self.lang_dir.mkdir()
        wrapper_copy = self.lang_dir / "run_st.py"
        shutil.copyfile(LIVE_WRAPPER, wrapper_copy)
        shutil.copyfile(LIVE_CALC_ST, self.lang_dir / "calc.st")
        spec = importlib.util.spec_from_file_location(f"run_st_mock_{self._testMethodName}", wrapper_copy)
        self.mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.mod)

        self.fake_stdout = _CaptureStream()
        self.fake_stderr = _CaptureStream()
        self.tmp_base = self.work / "tmp_base"
        self.tmp_base.mkdir()

        # Hard-block ALL process creation paths, including subprocess.run by default.
        self.patches = [
            mock.patch("subprocess.Popen", side_effect=AssertionError("Popen forbidden in mock-only tests")),
            mock.patch("subprocess.call", side_effect=AssertionError("subprocess.call forbidden")),
            mock.patch("subprocess.check_call", side_effect=AssertionError("check_call forbidden")),
            mock.patch("subprocess.check_output", side_effect=AssertionError("check_output forbidden")),
            mock.patch("os.system", side_effect=AssertionError("os.system forbidden")),
            mock.patch.object(sys, "stdout", self.fake_stdout),
            mock.patch.object(sys, "stderr", self.fake_stderr),
        ]
        for p in self.patches:
            p.start()
        self.m_run = mock.patch("subprocess.run", side_effect=AssertionError("subprocess.run real execution forbidden")).start()
        self.addCleanup(self._cleanup_all)

    def _cleanup_all(self):
        self.m_run.stop()
        for p in reversed(self.patches):
            p.stop()
        self.tmp_ctx.cleanup()

    def _clean_env_overrides(self, extra=None):
        base = {k: v for k, v in os.environ.items() if k not in ("PHARO_IMAGE", "PHARO_VM")}
        base["TEMP"] = str(self.tmp_base)
        base["TMP"] = str(self.tmp_base)
        if extra:
            base.update(extra)
        return mock.patch.dict(os.environ, base, clear=True)

    def _patch_roots(self):
        return mock.patch.object(self.mod, "_candidate_roots", return_value=[self.fake_root])

    def _assert_no_private_leftovers(self):
        leftovers = [p.name for p in self.tmp_base.iterdir() if p.name.startswith("c04j_pharo_")]
        self.assertEqual(leftovers, [], f"private temp dirs leaked: {leftovers}")

    def _base_argv(self, extra):
        return mock.patch.object(sys, "argv", ["run_st.py"] + extra)

    def test_01_headless_vm_and_shared_private_copy_cleanup_success(self):
        captured = {}

        def fake_run(cmd, **kw):
            priv_img = Path(cmd[2]).resolve()
            cwd = Path(kw["cwd"]).resolve()
            captured["priv_dir"] = cwd
            captured["kw"] = kw
            captured["cmd"] = cmd
            # Private image/changes exist with exact source bytes and differ from shared source path.
            self.assertTrue(cwd.is_dir())
            self.assertNotEqual(priv_img, self.src_image.resolve())
            self.assertEqual(priv_img.read_bytes(), b"SYNTHETIC_SHARED_IMAGE_BYTES")
            chg_priv = cwd / Path(priv_img).name.replace(".image", ".changes")
            self.assertTrue(chg_priv.is_file())
            # Simulate VM creating session side files inside private cwd.
            (cwd / "PharoDebug.log").write_bytes(b"vm debug side file")
            return subprocess.CompletedProcess(cmd, 0, stdout=b"14\n", stderr=b"")

        self.m_run.side_effect = fake_run
        with self._clean_env_overrides(), self._patch_roots(), self._base_argv(["2+3*4"]):
            rc = self.mod.main()

        self.assertEqual(rc, 0)
        self.assertEqual(self.fake_stdout.buffer.getvalue(), b"14\n")
        self.assertEqual(self.fake_stderr.buffer.getvalue(), b"")
        self.assertEqual(self.m_run.call_count, 1)
        cmd, kw = captured["cmd"], captured["kw"]
        self.assertEqual(Path(cmd[0]).name, self.vm_name)
        self.assertEqual(cmd[1], "--headless")
        self.assertEqual(cmd[3], "st")
        self.assertIn("--no-source", cmd)
        self.assertIn("--quit", cmd)
        self.assertEqual(Path(cmd[-2]), (self.lang_dir / "calc.st").resolve())
        # Inherited stdin check: private stdout/stderr pipes used (never wrapper stdio), shell False, inner timeout < 100.
        self.assertEqual(kw.get("stdout"), subprocess.PIPE)
        self.assertEqual(kw.get("stderr"), subprocess.PIPE)
        self.assertFalse(kw.get("shell", False))
        self.assertEqual(kw.get("timeout"), 60)
        self.assertLess(kw["timeout"], 100)
        # stdin is inherited from wrapper (key absent) — bounded by inner timeout and verified on finite outer input pipes.
        self.assertNotIn("stdin", kw)
        self.assertNotIn("input", kw)
        if os.name == "nt":
            self.assertTrue(kw.get("creationflags", 0) & subprocess.CREATE_NO_WINDOW)
        self.assertFalse(captured["priv_dir"].exists(), "private dir with side files must be removed in finally")
        self._assert_no_private_leftovers()
        # Shared source files untouched
        self.assertEqual(self.src_image.read_bytes(), b"SYNTHETIC_SHARED_IMAGE_BYTES")
        self.assertEqual(self.src_changes.read_bytes(), b"SYNTHETIC_SHARED_CHANGES_BYTES")

    def test_02_gui_pharo_exe_and_non_console_names_rejected(self):
        gui_root = self.work / "gui_only_root"
        gui = gui_root / ".tools" / "pharo" / "pharo-vm" / "Pharo.exe"
        gui.parent.mkdir(parents=True)
        gui.write_bytes(b"MZ" + b"\x00" * 64)
        self.assertFalse(self.mod._is_headless_console_name(Path("Pharo.exe")))
        self.assertFalse(self.mod._is_headless_console_name(Path("NotPharo.exe")))
        # Only GUI present: PHARO_VM pointing to GUI must be ignored and discovery must not return GUI.
        with self._clean_env_overrides({"PHARO_VM": str(gui)}), \
             mock.patch.object(self.mod, "_candidate_roots", return_value=[gui_root]), \
             mock.patch.object(self.mod.shutil, "which", return_value=None):
            self.assertIsNone(self.mod.find_pharo_vm(here=gui_root, path_env=""))
        # GUI override ignored in favor of valid console in fake_root:
        with self._clean_env_overrides({"PHARO_VM": str(gui)}), self._patch_roots():
            found = self.mod.find_pharo_vm(here=self.lang_dir, path_env="")
        self.assertIsNotNone(found)
        self.assertNotEqual(Path(found).resolve(), gui.resolve())

        # Non-MZ executable rejected when _is_pe_mz returns False (portable MZ gate check)
        with mock.patch.object(self.mod, "_is_pe_mz", return_value=False):
            self.assertIsNone(self.mod._valid_vm(self.fake_vm))
        # MZ check positive on synthetic MZ file
        self.assertIsNotNone(self.mod._valid_vm(self.fake_vm))

    def test_03_timeout_kills_cleanup_and_safe_error(self):
        seen_dirs = []

        def fake_timeout(cmd, **kw):
            cwd = Path(kw["cwd"]).resolve()
            seen_dirs.append(cwd)
            # Simulate VM having already written session files into private dir before timeout kill
            (cwd / "session.partial").write_bytes(b"partial")
            raise subprocess.TimeoutExpired(cmd, kw.get("timeout", 60))

        self.m_run.side_effect = fake_timeout
        with self._clean_env_overrides(), self._patch_roots(), self._base_argv(["2+3"]):
            rc = self.mod.main()
        self.assertEqual(rc, 1)
        self.assertEqual(len(seen_dirs), 1)
        self.assertFalse(seen_dirs[0].exists(), "private dir must be cleaned after timeout")
        err = self.fake_stderr.buffer.getvalue().decode("utf-8")
        self.assertIn("timed out", err)
        self.assertNotEqual(err.strip(), "Error: syntax")
        self._assert_no_private_leftovers()

    def test_04_exception_and_nonzero_cleanup_and_exact_stderr_forwarding(self):
        # Inner OSError
        self.m_run.side_effect = OSError("simulated spawn failure")
        with self._clean_env_overrides(), self._patch_roots(), self._base_argv(["1+1"]):
            rc = self.mod.main()
        self.assertEqual(rc, 1)
        self.assertIn("launch failure", self.fake_stderr.buffer.getvalue().decode("utf-8"))
        self._assert_no_private_leftovers()

        # Nonzero exit forwards exact stderr/stdout bytes and cleans up
        self.fake_stdout.buffer = io.BytesIO()
        self.fake_stderr.buffer = io.BytesIO()

        def fake_nonzero(cmd, **kw):
            (Path(kw["cwd"]) / "extra.log").write_bytes(b"x")
            return subprocess.CompletedProcess(cmd, 1, stdout=b"partial-out\n", stderr=b"Error: domain\n")

        self.m_run.side_effect = fake_nonzero
        with self._clean_env_overrides(), self._patch_roots(), self._base_argv(["sqrt(-1)"]):
            rc = self.mod.main()
        self.assertEqual(rc, 1)
        self.assertEqual(self.fake_stdout.buffer.getvalue(), b"partial-out\n")
        self.assertEqual(self.fake_stderr.buffer.getvalue(), b"Error: domain\n")
        self._assert_no_private_leftovers()

    def test_05_copy_failure_still_cleans_private_dir_in_finally(self):
        with self._clean_env_overrides(), self._patch_roots(), self._base_argv(["1+1"]):
            with mock.patch.object(self.mod.shutil, "copyfile", side_effect=OSError("disk full")):
                with self.assertRaises(OSError):
                    self.mod.main()
        self.assertEqual(self.m_run.call_count, 0, "VM must not run when image copy fails")
        self._assert_no_private_leftovers()

    def test_06_missing_assets_clear_error_and_zero_spawn_zero_temp_dirs(self):
        self.m_run.side_effect = AssertionError("subprocess.run must never be called when assets missing")
        with self._clean_env_overrides(), self._base_argv(["1+1"]):
            with mock.patch.object(self.mod, "find_pharo_vm", return_value=None), \
                 mock.patch.object(self.mod, "find_pharo_image_and_changes", return_value=None):
                rc = self.mod.main()
        self.assertEqual(rc, 1)
        self.assertEqual(self.m_run.call_count, 0)
        err = self.fake_stderr.buffer.getvalue().decode("utf-8")
        self.assertIn("headless PharoConsole", err)
        self.assertIn("not found", err)
        self.assertNotEqual(err.strip(), "Error: syntax")
        self._assert_no_private_leftovers()

    def test_07_hex_json_payload_roundtrip_unicode_and_ancestor_discovery(self):
        seen = {}

        def fake_run(cmd, **kw):
            seen["cmd"] = cmd
            seen["cwd"] = kw["cwd"]
            return subprocess.CompletedProcess(cmd, 0, stdout=b"1\n", stderr=b"")

        self.m_run.side_effect = fake_run
        args = ["--deg", "-2+3", "√(2)+π", "a b"]
        with self._clean_env_overrides(), self._base_argv(args):
            # Use real _candidate_roots starting from a nested script path inside fake_root so discovery finds fake_root/.tools
            with mock.patch.object(self.mod, "_candidate_roots", return_value=[self.lang_dir, self.fake_root]):
                rc = self.mod.main()
        self.assertEqual(rc, 0)
        cmd = seen["cmd"]
        decoded = json.loads(bytes.fromhex(cmd[-1]).decode("ascii"))
        self.assertEqual(decoded, args)
        self.assertTrue(cmd[-1].isalnum() or all(c in "0123456789abcdef" for c in cmd[-1]))

        # Discovery without mocking _candidate_roots (real PATH-style ancestor walk from nested dir)
        nested_here = self.fake_root / "a" / "b" / "c"
        nested_here.mkdir(parents=True)
        with self._clean_env_overrides():
            found_vm = self.mod.find_pharo_vm(here=nested_here, path_env="")
            found_pair = self.mod.find_pharo_image_and_changes(here=nested_here, path_env="")
        self.assertEqual(Path(found_vm).resolve(), self.fake_vm.resolve())
        self.assertEqual(Path(found_pair[0]).resolve(), self.src_image.resolve())
        self.assertEqual(Path(found_pair[1]).resolve(), self.src_changes.resolve())

    def test_08_policy_allowlist_unmodified_and_no_wrapper_monkeypatch(self):
        pol = json.loads((ROOT / "runtimes" / "policy.json").read_text(encoding="utf-8"))
        self.assertNotIn("PHARO_IMAGE", pol["env_allowlist"])
        self.assertNotIn("PHARO_VM", pol["env_allowlist"])
        src = LIVE_WRAPPER.read_text(encoding="utf-8")
        for bad in ("env_allowlist", "load_policy", "mock.patch", "policy.json"):
            self.assertNotIn(bad, src)


if __name__ == "__main__":
    unittest.main(verbosity=2)
