"""EREB2 targeted offline tests for REBOL Windows direct version-probe suppression.

Exercises ONLY actual project source files via standard package imports:
  - benchmarks/runner/bench.py         -> probe_tool_version / probe_runtime_versions
  - tools/v36/toolchain/version.py     -> probe_version

No environment/module-path overrides, no staged copies, no ignored artifact dependencies.

SAFETY: uses blocked mocks only — subprocess.Popen always patched to raise; subprocess.run and
injected runner callables are mocks. ZERO real subprocesses, discovery, builds, REBOL, timing or installs.
"""
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock
import subprocess as _sp
import psutil

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from benchmarks.runner import bench as bench_mod  # noqa: E402
from tools.v36.toolchain import version as ver_mod  # noqa: E402
from tools.v36.toolchain.model import ToolResolution  # noqa: E402

EXPECTED_BENCH_FILE = (REPO / "benchmarks/runner/bench.py").resolve()
EXPECTED_VERSION_FILE = (REPO / "tools/v36/toolchain/version.py").resolve()
CHILDREN_AT_IMPORT = len(psutil.Process().children())


class TestRebolProbeGuards(unittest.TestCase):
    def setUp(self):
        # Hard block on any real Popen anywhere in these tests
        self._popen_block = mock.patch("subprocess.Popen", side_effect=AssertionError("real subprocess.Popen forbidden in EREB2 tests"))
        self._popen_block.start()
        self.addCleanup(self._popen_block.stop)

        self.tmp_obj = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp_obj.cleanup)
        self.tmp = Path(self.tmp_obj.name)
        self.rebol_exe = self.tmp / "rebol3-bulk-windows-x64.exe"
        self.rebol_exe.write_bytes(b"MZ" + b"\x00" * 128)  # inert marker file, never executed
        self.node_exe = self.tmp / "node.exe"
        self.node_exe.write_bytes(b"MZ" + b"\x00" * 128)
        self.env = {"PATH": str(self.tmp), "PATHEXT": ".EXE"}

    def fake_which(self, token, path=None):
        s = str(token).lower().replace("/", "\\")
        if "rebol" in s or s.endswith("r3") or s.endswith("r3.exe"):
            return str(self.rebol_exe)
        if "node" in s:
            return str(self.node_exe)
        return None

    def legacy_unavailable_keys(self):
        with mock.patch("shutil.which", return_value=None), \
             mock.patch("subprocess.run", side_effect=AssertionError("must not run for missing tool")) as m:
            r = bench_mod.probe_tool_version("definitely_missing_tool_xyz", self.tmp, self.env)
            self.assertEqual(m.call_count, 0)
            self.assertEqual(r["status"], "unavailable")
        return set(r.keys())

    def test_01_bench_probe_windows_rebol_tokens_paths_aliases_suppressed(self):
        expected_keys = self.legacy_unavailable_keys()
        variants = [
            "rebol3-bulk-windows-x64.exe",
            str(self.rebol_exe),                                  # full path
            str(self.rebol_exe).replace("\\", "/"),                # forward-slash full path
            "rebol",                                              # alias
            "rebol3",                                            # alias
            "r3",                                                # short alias
            "r3.exe",
            "rebol.exe",
            "REBOL3.EXE",
            "rebol3-bulk-windows-x64",                            # no-extension name
            "rebol64.exe",
            str(REPO / ".tools/v35/rebol3-bulk-windows-x64.exe"),  # project full path
        ]
        with mock.patch.object(sys, "platform", "win32"), \
             mock.patch("shutil.which", side_effect=self.fake_which), \
             mock.patch("subprocess.run", return_value=_sp.CompletedProcess(["r"], 0, stdout=b"Rebol 3.22.1\n", stderr=b"")) as mrun:
            for tok in variants:
                with self.subTest(token=tok):
                    mrun.reset_mock()
                    r = bench_mod.probe_tool_version(tok, self.tmp, self.env)
                    self.assertEqual(r["status"], "unavailable", f"{tok}: expected unavailable, got {r['status']} (spawned?)")
                    self.assertIsNone(r["version"])
                    self.assertIn("REBOL_PROBE_SUPPRESSED_WINDOWS", str(r["reason"]))
                    self.assertEqual(set(r.keys()), expected_keys, f"return schema drift for {tok}")
                    self.assertEqual(r["executable"], tok)
                    self.assertEqual(mrun.call_count, 0, f"subprocess.run called for {tok}")

    def test_02_bench_probe_runtime_versions_batch_suppressed(self):
        toks = ["rebol3-bulk-windows-x64.exe", "rebol", "r3"]
        with mock.patch.object(sys, "platform", "win32"), \
             mock.patch("shutil.which", side_effect=self.fake_which), \
             mock.patch("subprocess.run", side_effect=AssertionError("probe must not spawn for Rebol")) as mrun:
            versions, details = bench_mod.probe_runtime_versions(toks, self.tmp, self.env)
            self.assertEqual(mrun.call_count, 0)
            self.assertEqual(set(versions.keys()), set(toks))
            self.assertTrue(all(v is None for v in versions.values()))
            for t in toks:
                self.assertEqual(details[t].get("status"), "unavailable")
                self.assertIn("REBOL_PROBE_SUPPRESSED_WINDOWS", str(details[t].get("reason")))

    def test_03_version_py_windows_rebol_resolution_forms_suppressed_without_runner_or_subprocess(self):
        forms = [
            ToolResolution("rebol3", None, self.rebol_exe, "path"),
            ToolResolution("rebol", None, None, "system"),           # alias via tool_id even when executable None
            ToolResolution("r3", None, self.rebol_exe, "path"),      # short alias tool_id
            ToolResolution("customlabel", None, self.rebol_exe, "path"),  # arbitrary tool_id with REBOL binary path
            self.rebol_exe,                                         # direct Path full path
            str(self.rebol_exe),                                    # direct str full path
            Path(r"D:\other\dir\rebol3-bulk-windows-x64.exe"),       # non-project full path
            "rebol3-bulk-windows-x64",                              # alias string token
            "r3",
            SimpleNamespace(executable=self.rebol_exe, tool_id="rebol3-bulk"),  # duck-typed resolution
        ]
        reason_code = "REBOL_PROBE_SUPPRESSED_WINDOWS"
        with mock.patch.object(sys, "platform", "win32"), \
             mock.patch("subprocess.run", side_effect=AssertionError("subprocess.run must not be called")) as mrun:
            for idx, res in enumerate(forms):
                with self.subTest(idx=idx, form=str(res)):
                    for mode in ("no_runner", "injected_runner"):
                        runner_m = mock.MagicMock(return_value=_sp.CompletedProcess(["r"], 0, stdout=b"Rebol 3.22.1\n"))
                        obs = ver_mod.probe_version(res, None, self.env, None, runner=(runner_m if mode == "injected_runner" else None))
                        self.assertEqual(obs.status, "unavailable", f"{res}: status {obs.status}")
                        self.assertIsNone(obs.version)
                        self.assertIn(reason_code, str(obs.reason))
                        self.assertIsNone(obs.command)
                        self.assertTrue(obs.resolved_executable is None or isinstance(obs.resolved_executable, Path))
                        self.assertEqual(mrun.call_count, 0, "global subprocess.run called during suppressed probe")
                        self.assertEqual(runner_m.call_count, 0, "injected runner called during suppressed probe")

    def test_04_non_windows_rebol_not_suppressed_by_this_guard(self):
        res = ToolResolution("rebol3", None, self.rebol_exe, "path")
        runner_m = mock.MagicMock(return_value=_sp.CompletedProcess(["r"], 0, stdout=b"Rebol 3.22.1\n"))
        with mock.patch.object(sys, "platform", "linux"):
            obs = ver_mod.probe_version(res, None, {}, None, runner=runner_m)
        self.assertGreaterEqual(runner_m.call_count, 1, "non-Windows probe_version wrongly suppressed REBOL")
        self.assertNotIn("REBOL_PROBE_SUPPRESSED_WINDOWS", str(obs.reason or ""))

        with mock.patch.object(sys, "platform", "linux"), \
             mock.patch.object(bench_mod, "is_available", return_value=True), \
             mock.patch("shutil.which", side_effect=self.fake_which), \
             mock.patch("subprocess.run", return_value=_sp.CompletedProcess(["r"], 0, stdout=b"Rebol 3.22.1\n", stderr=b"")) as mrun:
            bench_mod.probe_tool_version("rebol3-bulk-windows-x64.exe", self.tmp, self.env)
        self.assertGreaterEqual(mrun.call_count, 1, "non-Windows bench probe_tool_version wrongly suppressed REBOL")

    def test_05_windows_non_rebol_behavior_preserved(self):
        with mock.patch.object(sys, "platform", "win32"):
            runner_m = mock.MagicMock(return_value=_sp.CompletedProcess(["n"], 0, stdout=b"v22.18.0\n", stderr=b""))
            obs = ver_mod.probe_version(ToolResolution("node", None, self.node_exe, "path"), None, self.env, None, runner=runner_m)
            self.assertEqual(obs.status, "passed")
            self.assertEqual(obs.version, "22.18.0")
            self.assertEqual(runner_m.call_count, 1)

            with mock.patch("subprocess.run", return_value=_sp.CompletedProcess(["n"], 0, stdout=b"v22.18.0\n", stderr=b"")) as mrun:
                obs2 = ver_mod.probe_version(ToolResolution("node", None, self.node_exe, "path"), None, self.env, None)
                self.assertEqual(obs2.status, "passed")
                self.assertGreaterEqual(mrun.call_count, 1)

            with mock.patch.object(bench_mod, "is_available", return_value=True), \
                 mock.patch("shutil.which", return_value=str(self.node_exe)), \
                 mock.patch("subprocess.run", return_value=_sp.CompletedProcess(["n"], 0, stdout=b"v22.18.0\n", stderr=b"")) as mrun:
                r_node = bench_mod.probe_tool_version("node", self.tmp, self.env)
                self.assertEqual(r_node["status"], "passed")
                self.assertEqual(mrun.call_count, 1)

    def test_06_actual_project_files_exercised_and_zero_children_spawned(self):
        self.assertEqual(Path(bench_mod.__file__).resolve(), EXPECTED_BENCH_FILE, "bench module not loaded from active project source")
        self.assertEqual(Path(ver_mod.__file__).resolve(), EXPECTED_VERSION_FILE, "version module not loaded from active project source")
        self.assertIn("REBOL_PROBE_SUPPRESSED_WINDOWS", EXPECTED_BENCH_FILE.read_text(encoding="utf-8"))
        self.assertIn("REBOL_PROBE_SUPPRESSED_WINDOWS", EXPECTED_VERSION_FILE.read_text(encoding="utf-8"))
        now_children = len(psutil.Process().children())
        self.assertEqual(now_children, CHILDREN_AT_IMPORT, "real child process spawned during EREB2 tests")


if __name__ == "__main__":
    unittest.main(verbosity=2)
