"""C04K3 pure synthetic offline tests — mocked clocks/children/threads/queues/jobs only.

Hard guarantees in setUp:
- All subprocess.Popen/run/call/check_* and os.system/os.popen hard-blocked (real children = 0).
- threading.Thread and ctypes.WinDLL hard-blocked (no real threads, no real Win32 handles/jobs).
- time.monotonic and time.sleep hard-blocked (no real clocks/timers/sleeps); tests use FakeClock.
- No stress loops: fixed bounded scenario tables only.
"""
from __future__ import annotations

import ast
import ctypes
import hashlib
import importlib.util
import io
import json
import os
import queue
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True

ROOT = Path(__file__).resolve().parents[4]
C04K3 = ROOT / "work/v36/C04K3"
SLUGS = ("autohotkey", "autoit")
SCRIPT_NAMES = {"autohotkey": "calc.ahk", "autoit": "calc.au3"}


def load_staged(slug: str, tag: str):
    p = C04K3 / "staging" / slug / "run.py"
    spec = importlib.util.spec_from_file_location(f"c04k3_{slug}_{tag}_{id(object())}", p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class FakeClock:
    def __init__(self, start: float = 1000.0):
        self.t = start

    def __call__(self) -> float:
        return self.t

    def advance(self, dt: float) -> None:
        self.t += float(dt)


class FakeStream:
    def __init__(self, tty: bool = False):
        self.buffer = io.BytesIO()
        self._tty = tty
        self.isatty_calls = 0

    def isatty(self) -> bool:
        self.isatty_calls += 1
        return self._tty

    def write(self, s):
        return self.buffer.write(s.encode("utf-8") if isinstance(s, str) else s)

    def flush(self):
        pass

    def text(self) -> str:
        return self.buffer.getvalue().decode("utf-8")


class FakeQueue:
    def __init__(self, maxsize=1):
        self.items = []
        self.get_timeouts = []
        self.on_get = None

    def put(self, item):
        self.items.append(item)

    def get(self, timeout=None):
        self.get_timeouts.append(timeout)
        if self.on_get is not None:
            return self.on_get(self)
        if self.items:
            return self.items.pop(0)
        raise queue.Empty


class SyncThread:
    def __init__(self, target=None, name=None, daemon=None):
        self._target = target
        self.daemon = daemon
        self.started = False

    def start(self):
        self.started = True
        self._target()


class BlockedThread:
    def __init__(self, target=None, name=None, daemon=None):
        self.daemon = daemon
        self.started = False

    def start(self):
        self.started = True  # never runs target -> simulates permanently blocked worker without real thread


class FakeJobGuard:
    def __init__(self, attach_result=(True, "ok")):
        self.attach_result = attach_result
        self.attach_calls = []
        self.terminate_calls = 0
        self.close_calls = 0
        self.events = []

    def attach(self, proc):
        self.attach_calls.append(proc)
        self.events.append("attach")
        return self.attach_result

    def terminate_tree(self):
        self.terminate_calls += 1
        self.events.append("terminate_tree")

    def close(self):
        self.close_calls += 1
        self.events.append("close")


class FakeProc:
    _seq = 700000

    def __init__(self, clock, script, on_communicate=None):
        FakeProc._seq += 1
        self._handle = FakeProc._seq
        self.pid = 123456  # distinct from _handle to prove handle-based calls
        self.clock = clock
        self.script = list(script)
        self.on_communicate = on_communicate
        self.comm_calls = []
        self.kill_calls = 0
        self.returncode = None

    def communicate(self, timeout=None, input=None):
        self.comm_calls.append({"timeout": timeout, "input": input})
        if self.on_communicate is not None and len(self.comm_calls) == 1:
            self.on_communicate()
        step = self.script.pop(0) if self.script else {"kind": "ok", "rc": 0, "out": b"", "err": b"", "dt": 0.0}
        kind = step["kind"]
        if kind == "timeout_exact":
            self.clock.advance(float(timeout))
            raise subprocess.TimeoutExpired(["synthetic"], timeout)
        dt = min(step.get("dt", 0.0), float(timeout)) if kind == "drain_capped" else step.get("dt", 0.0)
        self.clock.advance(dt)
        self.returncode = step.get("rc", 0)
        return step.get("out", b""), step.get("err", b"")

    def poll(self):
        return self.returncode

    def kill(self):
        self.kill_calls += 1
        if self.returncode is None:
            self.returncode = -9


class NoAttributeStream:
    def fileno(self):
        return 4242

    @property
    def buffer(self):
        raise AssertionError("wrapper must never access .buffer in read_stdin_bounded")

    def read(self, *a):
        raise AssertionError("wrapper must never call buffered read in read_stdin_bounded")


class C04K3OfflineTests(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.addCleanup(self._td.cleanup)
        self.work = Path(self._td.name)
        self.case_tmp = self.work / "case_temp"
        self.case_tmp.mkdir()

        self._blocks = []
        for target in ("subprocess.Popen", "subprocess.run", "subprocess.call", "subprocess.check_call",
                       "subprocess.check_output", "os.system", "os.popen", "threading.Thread", "ctypes.WinDLL",
                       "time.monotonic", "time.sleep"):
            p = mock.patch(target, side_effect=AssertionError(f"forbidden real operation in offline mock test: {target}"))
            p.start()
            self._blocks.append(p)
            self.addCleanup(p.stop)

        self.mods = {s: load_staged(s, "t") for s in SLUGS}

    def _run_main(self, m, args, clock, proc_script=None, attach_result=(True, "ok"), guard_obj="default",
                  resolve=None, stdin_tty=False, stdin_none=False, guard_factory=None, find_runtime_side=None):
        fake_stdin = None if stdin_none else FakeStream(tty=stdin_tty)
        fake_out, fake_err = FakeStream(), FakeStream()
        popen_calls = []
        procs = []

        proc_script = list(proc_script or [{"kind": "ok", "rc": 0, "out": b"5\n", "err": b"", "dt": 0.01}])

        def clean_popen(cmd, **kw):
            p = FakeProc(clock, list(proc_script))
            popen_calls.append((list(cmd), dict(kw), p))
            procs.append(p)
            return p

        g = guard_obj if guard_obj != "default" else FakeJobGuard(attach_result=attach_result)

        if find_runtime_side is not None:
            fr_patch = mock.patch.object(m, "find_runtime", side_effect=find_runtime_side)
        else:
            fr_patch = mock.patch.object(m, "find_runtime", return_value="C:/synthetic_verified/runtime.exe")

        gf = guard_factory if guard_factory is not None else (lambda: g)

        with mock.patch.object(sys, "argv", ["run.py", *args]), \
             mock.patch.object(sys, "stdin", fake_stdin), \
             mock.patch.object(sys, "stdout", fake_out), \
             mock.patch.object(sys, "stderr", fake_err), \
             mock.patch.dict(os.environ, {"TEMP": str(self.case_tmp), "TMP": str(self.case_tmp)}, clear=False), \
             fr_patch, \
             mock.patch.object(m, "create_tree_guard", side_effect=gf), \
             mock.patch.object(m.subprocess, "Popen", side_effect=clean_popen) as mp:
            if resolve is not None:
                with mock.patch.object(m, "read_stdin_bounded", side_effect=resolve):
                    rc = m.main(clock=clock)
            else:
                rc = m.main(clock=clock)

        leftovers = list(self.case_tmp.iterdir())
        out_txt = fake_out.buffer.getvalue()
        err_txt = fake_err.buffer.getvalue().decode("utf-8", "replace")
        return {
            "rc": rc, "stdout_bytes": out_txt, "stderr_text": err_txt,
            "popen_calls": popen_calls, "procs": procs, "guard": g if g is not None else gf,
            "leftovers": leftovers, "guard_obj": g,
        }

    # ---------- Static scope / budget / no-external-kill checks ----------

    def test_01_wrapper_only_scope_and_meta_contract(self):
        for slug in SLUGS:
            m = self.mods[slug]
            script = SCRIPT_NAMES[slug]
            stg = C04K3 / "staging" / slug
            self.assertFalse((stg / script).exists())
            patch_txt = (C04K3 / f"{slug}.patch").read_text(encoding="utf-8")
            self.assertIn(f"b/implementations/{slug}/run.py", patch_txt)
            self.assertIn(f"b/implementations/{slug}/meta.json", patch_txt)
            self.assertNotIn(f"b/implementations/{slug}/{script}", patch_txt)
            meta = json.loads((stg / "meta.json").read_text(encoding="utf-8"))
            self.assertEqual(meta["source_files"], [script, "run.py"])
            self.assertEqual(meta["run"], [["py", "-3", "run.py"]])
            self.assertEqual(m.SCRIPT_NAME, script)
            self.assertIn("Job Object", meta["notes"])

    def test_02_no_external_kill_utility_or_shell_calls_in_source(self):
        for slug in SLUGS:
            src = (C04K3 / "staging" / slug / "run.py").read_text(encoding="utf-8")
            self.assertNotIn("taskkill", src.lower())
            tree = ast.parse(src)
            for node in ast.walk(tree):
                if isinstance(node, ast.Call):
                    fn = node.func
                    attr = fn.attr if isinstance(fn, ast.Attribute) else (fn.id if isinstance(fn, ast.Name) else "")
                    self.assertNotIn(attr, {"run", "check_call", "check_output", "system", "popen", "killpg"},
                                     f"forbidden external-kill/shell call {attr}")
                    for kw in node.keywords:
                        if kw.arg == "shell" and isinstance(kw.value, ast.Constant):
                            self.assertFalse(kw.value.value)
            # Only ctypes.WinDLL for kernel32 job APIs, never PowerShell/subprocess helpers
            self.assertNotIn("powershell", src.lower())

    def test_03_budget_constants_compose_under_15_and_20(self):
        pol = json.loads((ROOT / "runtimes/policy.json").read_text(encoding="utf-8"))
        self.assertEqual(pol["timeouts"]["test_seconds"], 20)
        self.assertEqual(pol["timeouts"]["benchmark_seconds"], 20)
        for slug in SLUGS:
            m = self.mods[slug]
            self.assertEqual(m.WRAPPER_BUDGET_S, 12.0)
            self.assertEqual(m.STDIN_READ_TIMEOUT_S, 3.0)
            self.assertEqual(m.CHILD_TIMEOUT_S, 10.0)
            self.assertEqual(m.CLEANUP_RESERVE_S, 2.0)
            self.assertEqual(m.DRAIN_TIMEOUT_S, 1.5)
            self.assertLess(m.WRAPPER_BUDGET_S, 15.0)
            self.assertLessEqual(15.0 - m.WRAPPER_BUDGET_S, 3.0)  # exact 3s outer margin
            self.assertLessEqual(m.CHILD_TIMEOUT_S + m.CLEANUP_RESERVE_S, m.WRAPPER_BUDGET_S)
            self.assertLessEqual(m.DRAIN_TIMEOUT_S, m.CLEANUP_RESERVE_S)
            self.assertLess(m.STDIN_READ_TIMEOUT_S + m.CLEANUP_RESERVE_S, m.WRAPPER_BUDGET_S)

    # ---------- classify_argv and --ans routing ----------

    def test_04_verify_v35_and_screen_cli_vectors(self):
        vecs = [["-2^2"], [""], ["--deg", "sin(90)"], ["sin(90)", "--deg"], ["ans+1", "--ans", "3"],
                ["--ans", "3", "ans+1"], ["1/0"], ["sqrt(-1)"], ["171!"], ["2 3"], ["2+3*4"], ["-h"], ["--help"]]
        for slug in SLUGS:
            m = self.mods[slug]
            for v in vecs:
                self.assertEqual(m.classify_argv(v), "cli", f"{slug} {v}")

    def test_05_valid_flags_only_batches_preserved(self):
        batches = [[], ["--deg"], ["--rad", "--deg"], ["--ans", "3"], ["--ans", "-2.5e-1", "--rad"], ["--ans", " 3.5 "]]
        for slug in SLUGS:
            m = self.mods[slug]
            for b in batches:
                self.assertEqual(m.classify_argv(b), "batch", f"{slug} {b}")

    def test_06_ans_bad_values_routing_per_calculator_grammar(self):
        common_cli = [["--ans"], ["--ans", ""], ["--ans", "abc"], ["--ans", "1+2"], ["--ans", "--deg"],
                      ["--ans", "abc", "--help"], ["--ans", "abc", "2+3"], ["--ans", "   "]]
        for slug in SLUGS:
            m = self.mods[slug]
            for v in common_cli:
                self.assertEqual(m.classify_argv(v), "cli", f"{slug} {v}")
        ahk, au3 = self.mods["autohotkey"], self.mods["autoit"]
        # AHK finite hex accepted -> batch; overflow inf -> immediate overflow error -> cli
        self.assertEqual(ahk.classify_argv(["--ans", "0x10"]), "batch")
        self.assertEqual(ahk.classify_argv(["--ans", "1e999"]), "cli")
        self.assertEqual(ahk.classify_argv(["--ans", "-1e999", "2+3"]), "cli")
        # AutoIt exact IsNumberText: hex rejected (immediate syntax) -> cli; 1e999 matches regex (no finite gate in calc.au3)
        self.assertEqual(au3.classify_argv(["--ans", "0x10"]), "cli")
        self.assertEqual(au3.classify_argv(["--ans", "0x10", "2+3"]), "cli")
        self.assertEqual(au3.classify_argv(["--ans", "1e999"]), "batch")

    def test_07_bad_ans_main_never_touches_stdin_or_temp(self):
        for slug in SLUGS:
            m = self.mods[slug]
            clock = FakeClock()
            with mock.patch.object(m, "read_stdin_bounded", side_effect=AssertionError("stdin must not be read")):
                # stdin_none=True proves batch guard not even entered
                r = self._run_main(m, ["--ans", "abc"], clock, proc_script=[{"kind": "ok", "rc": 1, "out": b"", "err": b"Error: syntax\n", "dt": 0.01}],
                                   stdin_none=True)
            self.assertEqual(r["rc"], 1)
            self.assertEqual(r["stdout_bytes"], b"")
            self.assertEqual(r["stderr_text"], "Error: syntax\n")
            self.assertEqual(len(r["popen_calls"]), 1)
            cmd, kw, proc = r["popen_calls"][0]
            self.assertEqual(proc.comm_calls[0]["input"], b"", "cli child stdin must be closed empty pipe")
            self.assertEqual(cmd[1], "/ErrorStdOut")
            self.assertTrue(cmd[2].endswith(SCRIPT_NAMES[slug]))
            self.assertEqual(cmd[-2:], ["--ans", "abc"])
            self.assertEqual(r["leftovers"], [])
            self.assertEqual(r["guard_obj"].close_calls, 1)

    # ---------- read_stdin_bounded with fully mocked os/thread/queue ----------

    def test_08_stdin_normal_eof_raw_read_worker_closes_only_dup(self):
        for slug in SLUGS:
            m = self.mods[slug]
            clock = FakeClock()
            closed = []
            reads = [b"2+3\n", b"1+1\n", b""]
            with mock.patch.object(m.os, "dup", return_value=777) as ddup, \
                 mock.patch.object(m.os, "close", side_effect=lambda fd: closed.append(fd)), \
                 mock.patch.object(m.os, "read", side_effect=lambda fd, n: (self.assertEqual((fd, n), (777, 65536)), reads.pop(0))[1]) as rd, \
                 mock.patch.object(m.threading, "Thread", SyncThread), \
                 mock.patch.object(m.queue, "Queue", FakeQueue):
                data, err = m.read_stdin_bounded(NoAttributeStream(), deadline_s=3.0, clock=clock)
            self.assertEqual(err, None)
            self.assertEqual(data, b"2+3\n1+1\n")
            self.assertEqual(closed, [777], "only dup fd closed, by worker")
            ddup.assert_called_once_with(4242)
            self.assertEqual(rd.call_count, 3)

    def test_09_stdin_stall_timeout_no_main_fd_close_no_buffer(self):
        for slug in SLUGS:
            m = self.mods[slug]
            clock = FakeClock()
            closed = []
            made_q = []
            def qfactory(maxsize=1):
                q = FakeQueue(maxsize)
                q.on_get = lambda qq: (_ for _ in ()).throw(queue.Empty)
                made_q.append(q)
                return q
            with mock.patch.object(m.os, "dup", return_value=778), \
                 mock.patch.object(m.os, "close", side_effect=lambda fd: closed.append(fd)), \
                 mock.patch.object(m.os, "read", side_effect=AssertionError("blocked worker never read")), \
                 mock.patch.object(m.threading, "Thread", BlockedThread), \
                 mock.patch.object(m.queue, "Queue", qfactory):
                data, err = m.read_stdin_bounded(NoAttributeStream(), deadline_s=2.5, clock=clock)
            self.assertIsNone(data)
            self.assertIn("deadline", err)
            self.assertEqual(closed, [], "main must NOT close dup fd while worker blocked")
            self.assertEqual(made_q[0].get_timeouts, [2.5])

    def test_10_stdin_cap_enforced_and_worker_closes_dup(self):
        for slug in SLUGS:
            m = self.mods[slug]
            clock = FakeClock()
            closed = []
            with mock.patch.object(m.os, "dup", return_value=779), \
                 mock.patch.object(m.os, "close", side_effect=lambda fd: closed.append(fd)), \
                 mock.patch.object(m.os, "read", side_effect=[b"x" * 100, b"y" * 100, b""]), \
                 mock.patch.object(m.threading, "Thread", SyncThread), \
                 mock.patch.object(m.queue, "Queue", FakeQueue):
                data, err = m.read_stdin_bounded(NoAttributeStream(), max_bytes=150, deadline_s=3.0, clock=clock)
            self.assertIsNone(data)
            self.assertIn("cap", err)
            self.assertEqual(closed, [779])

    def test_11_thread_start_failure_safe_close_and_dup_failure(self):
        for slug in SLUGS:
            m = self.mods[slug]
            closed = []

            class FailStartThread:
                def __init__(self, *a, **kw): pass
                def start(self): raise RuntimeError("cannot start")

            with mock.patch.object(m.os, "dup", return_value=780), \
                 mock.patch.object(m.os, "close", side_effect=lambda fd: closed.append(fd)), \
                 mock.patch.object(m.threading, "Thread", FailStartThread):
                data, err = m.read_stdin_bounded(NoAttributeStream(), clock=FakeClock())
            self.assertIsNone(data)
            self.assertIn("cannot start stdin reader", err)
            self.assertEqual(closed, [780], "safe close when worker never started")

            with mock.patch.object(m.os, "dup", side_effect=OSError("bad fd")), \
                 mock.patch.object(m.threading, "Thread", side_effect=AssertionError("no thread")):
                d2, e2 = m.read_stdin_bounded(NoAttributeStream(), clock=FakeClock())
            self.assertIsNone(d2)
            self.assertIn("cannot duplicate stdin fd", e2)

    # ---------- Deadline composition with mocked clock & child ----------

    def test_12_fast_stdin_hung_child_total_under_15s(self):
        for slug in SLUGS:
            m = self.mods[slug]
            clock = FakeClock(500.0)
            t0 = clock()

            def slow_stdin(stream, max_bytes, deadline_s, clock):
                self.assertEqual(deadline_s, 3.0)
                clock.advance(0.01)
                return b"1+1\n", None

            r = self._run_main(m, [], clock,
                               resolve=slow_stdin,
                               proc_script=[{"kind": "timeout_exact"}, {"kind": "drain_capped", "dt": 1.5}])
            self.assertEqual(r["rc"], 1)
            self.assertIn("Error: calculator child timed out", r["stderr_text"])
            proc = r["procs"][0]
            self.assertAlmostEqual(proc.comm_calls[0]["timeout"], 9.99, places=9)  # 12 - 0.01 stdin - 2 reserve
            self.assertAlmostEqual(proc.comm_calls[1]["timeout"], 1.5)
            elapsed = clock() - t0
            self.assertLessEqual(elapsed, 12.0)
            self.assertLess(elapsed, 15.0)
            self.assertEqual(r["guard_obj"].terminate_calls, 1)
            self.assertEqual(r["guard_obj"].close_calls, 1)
            self.assertGreaterEqual(proc.kill_calls, 1)
            self.assertEqual(r["leftovers"], [])

    def test_13_slow_stdin_clips_child_timeout_and_drain_even_on_hung_drain(self):
        for slug in SLUGS:
            m = self.mods[slug]
            clock = FakeClock(1000.0)
            t0 = clock()

            def full_stdin_timeout(stream, max_bytes, deadline_s, clock):
                clock.advance(deadline_s)  # consume full 3.0s stdin budget
                return b"batch\n", None

            r = self._run_main(m, ["--deg"], clock,
                               resolve=full_stdin_timeout,
                               proc_script=[{"kind": "timeout_exact"}, {"kind": "timeout_exact"}])
            proc = r["procs"][0]
            self.assertAlmostEqual(proc.comm_calls[0]["timeout"], 7.0, places=9)
            self.assertAlmostEqual(proc.comm_calls[1]["timeout"], 1.5, places=9)
            elapsed = clock() - t0
            self.assertAlmostEqual(elapsed, 11.5, places=6)
            self.assertLess(elapsed, 15.0)
            self.assertLess(elapsed, 20.0)
            self.assertEqual(r["rc"], 1)
            self.assertEqual(r["leftovers"], [])

    def test_14_budget_exhausted_before_stdin_or_child_zero_spawn(self):
        for slug in SLUGS:
            m = self.mods[slug]
            # Before stdin: find_runtime consumed 10.5s of 12s budget -> stdin_to = min(3, 12-10.5-2) = -0.5 -> refuse
            clock = FakeClock(2000.0)
            def fr_slow(*a, **kw):
                clock.advance(10.5)
                return "C:/synthetic_verified/runtime.exe"
            r = self._run_main(m, [], clock, find_runtime_side=fr_slow)
            self.assertEqual(r["rc"], 1)
            self.assertIn("budget exhausted before stdin read", r["stderr_text"])
            self.assertEqual(r["popen_calls"], [])
            self.assertEqual(r["leftovers"], [])

            # Before child: stdin consumed 10.5s -> remaining-reserve <= 0 -> no child spawned, temp cleaned
            clock2 = FakeClock(2000.0)
            def long_stdin(stream, max_bytes, deadline_s, clock):
                clock.advance(10.5)
                return b"data\n", None
            r2 = self._run_main(m, [], clock2, resolve=long_stdin)
            self.assertEqual(r2["rc"], 1)
            self.assertIn("budget exhausted before child launch", r2["stderr_text"])
            self.assertEqual(r2["popen_calls"], [])
            self.assertEqual(r2["leftovers"], [])

    # ---------- Job containment lifecycle & cleanup (mocked guard + fake Popen) ----------

    def test_15_guard_unavailable_refuses_spawn_and_cleans_temp(self):
        for slug in SLUGS:
            m = self.mods[slug]
            for gf in (lambda: None, lambda: (_ for _ in ()).throw(RuntimeError("job create failed"))):
                clock = FakeClock()
                r = self._run_main(m, [], clock, resolve=lambda *a, **kw: (b"1+2\n", None), guard_factory=gf)
                self.assertEqual(r["rc"], 1)
                self.assertIn("process-tree containment", r["stderr_text"])
                self.assertEqual(r["popen_calls"], [])
                self.assertEqual(r["leftovers"], [])

    def test_16_attach_failure_kills_via_handle_and_never_runs_uncontained(self):
        for slug in SLUGS:
            m = self.mods[slug]
            clock = FakeClock()
            r = self._run_main(m, ["2+3"], clock, attach_result=(False, "simulated access denied"),
                               proc_script=[{"kind": "ok", "rc": 99, "out": b"SHOULD_NOT_FORWARD", "err": b"", "dt": 0.01}])
            self.assertEqual(r["rc"], 1)
            self.assertEqual(r["stdout_bytes"], b"", "child output must not be forwarded on containment failure")
            self.assertIn("process-tree containment attach failed", r["stderr_text"])
            proc = r["procs"][0]
            self.assertGreaterEqual(proc.kill_calls, 1)
            self.assertEqual(r["guard_obj"].terminate_calls, 1)
            self.assertEqual(r["guard_obj"].close_calls, 1)
            self.assertLess(proc.comm_calls[0]["timeout"], 2.0)
            self.assertEqual(r["leftovers"], [])

    def test_17_normal_batch_regular_file_stdin_and_cleanup_and_exit_passthrough(self):
        for slug in SLUGS:
            m = self.mods[slug]
            payload = b"2+3*4\nln(e)\n"
            seen = {}

            def slow_stdin(stream, max_bytes, deadline_s, clock):
                return payload, None

            for child_rc in (0, 4):
                clock = FakeClock()
                # Use fresh resolve per iteration via closure returning payload
                def res(st, max_bytes, deadline_s, clock):
                    return payload, None

                captured = {}
                file_checks = {}

                with mock.patch.object(m, "read_stdin_bounded", side_effect=res), \
                     mock.patch.object(m, "find_runtime", return_value="C:/synthetic_verified/rt.exe"), \
                     mock.patch.object(m, "create_tree_guard", return_value=FakeJobGuard()) as gf, \
                     mock.patch.object(sys, "argv", ["run.py", "--deg"]), \
                     mock.patch.object(sys, "stdin", FakeStream(tty=False)), \
                     mock.patch.object(sys, "stdout", FakeStream()) as so, \
                     mock.patch.object(sys, "stderr", FakeStream()) as se, \
                     mock.patch.dict(os.environ, {"TEMP": str(self.case_tmp), "TMP": str(self.case_tmp)}, clear=False):
                    fake_p = FakeProc(clock, [{"kind": "ok", "rc": child_rc, "out": b"14\n", "err": b"" if child_rc == 0 else b"E\n", "dt": 0.05}])
                    def cap_popen(cmd, **kw):
                        captured.update(kw)
                        fh = kw["stdin"]
                        file_checks["is_reg"] = stat.S_ISREG(os.fstat(fh.fileno()).st_mode)
                        file_checks["pos0"] = (fh.tell() == 0)
                        return fake_p
                    with mock.patch.object(m.subprocess, "Popen", side_effect=cap_popen):
                        rc = m.main(clock=clock)
                    so_bytes = so.buffer.getvalue()
                    se_bytes = se.buffer.getvalue()
                    inp_handle = captured["stdin"]
                    self.assertTrue(inp_handle.closed)
                    self.assertTrue(file_checks["is_reg"] and file_checks["pos0"])
                self.assertEqual(rc, child_rc)
                self.assertEqual(so_bytes, b"14\n")
                self.assertEqual(se_bytes.decode(), "" if child_rc == 0 else "E\n")
                self.assertEqual(list(self.case_tmp.iterdir()), [])
                guard_inst = gf.return_value
                self.assertEqual(guard_inst.close_calls, 1)
                self.assertEqual(guard_inst.terminate_calls, 0)

    def test_18_popen_oserror_clean_rc1_job_closed_temp_removed(self):
        for slug in SLUGS:
            m = self.mods[slug]
            clock = FakeClock()
            g = FakeJobGuard()
            fake_err = FakeStream()
            with mock.patch.object(m, "find_runtime", return_value="C:/synthetic_verified/rt.exe"), \
                 mock.patch.object(m, "create_tree_guard", return_value=g), \
                 mock.patch.object(sys, "argv", ["run.py", "2+3"]), \
                 mock.patch.object(sys, "stdout", FakeStream()), \
                 mock.patch.object(sys, "stderr", fake_err), \
                 mock.patch.object(m.subprocess, "Popen", side_effect=OSError(2, "missing")):
                rc = m.main(clock=clock)
            self.assertEqual(rc, 1)
            self.assertIn("calculator launch failed", fake_err.text())
            self.assertNotIn("Traceback", fake_err.text())
            self.assertEqual(g.close_calls, 1)
            self.assertEqual(list(self.case_tmp.iterdir()), [])

    def test_19_tty_and_none_stdin_batch_guard_before_any_read_or_spawn(self):
        for slug in SLUGS:
            m = self.mods[slug]
            for tty, none in ((True, False), (False, True)):
                with mock.patch.object(m, "read_stdin_bounded", side_effect=AssertionError("no stdin read")):
                    r = self._run_main(m, ["--deg"], FakeClock(), stdin_tty=tty, stdin_none=none)
                self.assertEqual(r["rc"], 1)
                self.assertEqual(r["popen_calls"], [])
                self.assertEqual(r["leftovers"], [])

    # ---------- Direct _Win32JobGuard logic against fake k32 (zero real WinDLL) ----------

    def test_20_win32_job_guard_handle_only_and_idempotent_close(self):
        m = self.mods["autohotkey"]
        k32 = mock.MagicMock()
        k32.AssignProcessToJobObject.return_value = 1
        k32.TerminateJobObject.return_value = 1
        k32.CloseHandle.return_value = 1

        def is_in_job(ph, jh, ptr):
            ptr._obj.value = 1
            return 1
        k32.IsProcessInJob.side_effect = is_in_job

        g = m._Win32JobGuard(handle=555, k32=k32)
        fake_proc = type("FP", (), {"_handle": 314159, "pid": 271828})()
        ok, msg = g.attach(fake_proc)
        self.assertTrue(ok, msg)
        args, _ = k32.AssignProcessToJobObject.call_args
        self.assertEqual(args[0].value, 555)
        self.assertEqual(args[1].value, 314159, "attach must use process HANDLE, not PID 271828")

        g.terminate_tree()
        k32.TerminateJobObject.assert_called_once()
        targs, _ = k32.TerminateJobObject.call_args
        self.assertEqual(targs[0].value, 555)
        self.assertEqual(targs[1], 1)

        g.close()
        g.close()  # idempotent second close must not call CloseHandle again
        self.assertEqual(k32.CloseHandle.call_count, 1)
        self.assertEqual(k32.CloseHandle.call_args[0][0].value, 555)
        g.terminate_tree()  # after close -> no-op
        self.assertEqual(k32.TerminateJobObject.call_count, 1)

    def test_21_win32_job_guard_create_sets_limits_and_fails_closed_on_error(self):
        m = self.mods["autohotkey"]
        with mock.patch.object(m.os, "name", "nt"), \
             mock.patch("ctypes.WinDLL") as wdll:
            k32 = mock.MagicMock()
            wdll.return_value = k32
            k32.CreateJobObjectW.return_value = 888
            seen_info = []
            def set_info(h, info_class, ptr, size):
                seen_info.append((info_class, ptr._obj))
                return 1
            k32.SetInformationJobObject.side_effect = set_info
            k32.CloseHandle.return_value = 1
            # Patch wintypes.HANDLE inside create via ctypes.wintypes real import -> works on Windows host
            g = m._Win32JobGuard.create()
            self.assertIsNotNone(g)
            classes = [c for c, _ in seen_info]
            self.assertEqual(classes, [9, 4], "JobObjectExtendedLimitInformation then JobObjectBasicUIRestrictions")
            self.assertEqual(seen_info[0][1].BasicLimitInformation.LimitFlags, 0x2000 | 0x0008)
            self.assertEqual(seen_info[0][1].BasicLimitInformation.ActiveProcessLimit, 64)
            self.assertEqual(seen_info[1][1].UIRestrictionsClass, 0x80 | 0x01)
            g.close()

            # Failure path: SetInformationJobObject returns 0 -> create returns None and closes handle
            k32.SetInformationJobObject.side_effect = lambda *a: 0
            k32.CloseHandle.reset_mock()
            g2 = m._Win32JobGuard.create()
            self.assertIsNone(g2)
            self.assertGreaterEqual(k32.CloseHandle.call_count, 1)

    def test_22_job_extended_struct_x64_size(self):
        if ctypes.sizeof(ctypes.c_void_p) == 8:
            for slug in SLUGS:
                self.assertEqual(ctypes.sizeof(self.mods[slug]._JobExtendedInfo), 144)


if __name__ == "__main__":
    unittest.main(verbosity=2)
