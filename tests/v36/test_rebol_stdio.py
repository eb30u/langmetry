"""Durable offline tests for implementations/rebol/run.py stdio safety and raw-fd stdin reader.

Clean-checkout self-contained: depends ONLY on tracked files (`implementations/rebol/run.py`,
`implementations/rebol/meta.json`) and stdlib temp fixtures (never `work/`, `.tools`, or ignored files).

Two layers of REBOL safety:
1. In-process tests patch `subprocess.Popen` to raise AssertionError in setUp and mock `subprocess.run`.
2. Subprocess-isolated tests spawn ONLY `sys.executable -B` running a generated synthetic Python
   bootstrap script in a temp dir with restricted PATH (Python dir only). Inside the child:
   - `run.find_rebol` is replaced by an in-memory stub returning a synthetic sentinel string
     (never searches `.tools` or PATH for REBOL);
   - `subprocess.run` is replaced by an interceptor that ONLY delegates to real `subprocess.run`
     for the exact sentinel string, substituting `sys.executable -B synthetic_child.py` (a Python
     fixture script); any non-sentinel executable raises AssertionError before Popen;
   - `subprocess.Popen` itself is wrapped by a guard that only permits argv[0] == sys.executable
     with our exact synthetic child script path; a self-test verifies the guard blocks REBOL names.
"""
from __future__ import annotations

import base64
import hashlib
import importlib.util
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
ACTUAL_LAUNCHER = REPO_ROOT / "implementations" / "rebol" / "run.py"
META_PATH = REPO_ROOT / "implementations" / "rebol" / "meta.json"

SENTINEL = "SYNTHETIC_REBOL_SENTINEL_NEVER_EXECUTED"

# Child-side bootstrap (pure Python, runs via sys.executable -B; never touches REBOL).
_BOOTSTRAP_SRC = r'''import base64
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys

mode = sys.argv[1]
run_py_path = sys.argv[2]
timeout_s = float(sys.argv[3])
work = Path(sys.argv[4])
cli_args = json.loads(sys.argv[5])

meta = {"find_calls": 0, "run_calls": 0, "blocked_spawn_attempts": 0}

def save():
    (work / "meta.json").write_text(json.dumps(meta), encoding="utf-8")

save()

spec = importlib.util.spec_from_file_location("ereb4_isolated_run_py", run_py_path)
run = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run)
run.STDIN_READ_TIMEOUT_SECONDS = timeout_s

real_run = subprocess.run
real_popen = subprocess.Popen
child_py = str(work / "synthetic_child.py")
exe_py = str(Path(sys.executable).resolve())

def guarded_popen(args, *a, **kw):
    try:
        ok = (
            isinstance(args, (list, tuple)) and len(args) >= 3
            and str(Path(str(args[0])).resolve()) == exe_py
            and str(Path(str(args[2])).resolve()) == str(Path(child_py).resolve())
        )
    except Exception:
        ok = False
    if not ok:
        meta["blocked_spawn_attempts"] += 1
        save()
        raise AssertionError(f"GUARD_BLOCKED_REAL_CHILD_SPAWN: {args!r}")
    return real_popen(args, *a, **kw)

def fake_find_rebol(script_dir=None):
    meta["find_calls"] += 1
    save()
    return "__SENTINEL_PLACEHOLDER__"

def make_intercept(is_timeout_mode):
    def _intercept(cmd, **kwargs):
        meta["run_calls"] += 1
        inp = kwargs.get("input")
        (work / "run_call.json").write_text(json.dumps({
            "cmd": list(cmd),
            "input_b64": base64.b64encode(inp).decode("ascii") if isinstance(inp, bytes) else repr(inp),
            "stdin_kw": kwargs.get("stdin"),
            "timeout": kwargs.get("timeout"),
        }), encoding="utf-8")
        save()
        if is_timeout_mode:
            raise AssertionError("subprocess.run must never be called on stdin read timeout")
        if not cmd or cmd[0] != "__SENTINEL_PLACEHOLDER__":
            raise AssertionError(f"GUARD_BLOCKED_NON_SENTINEL_EXECUTABLE: {cmd!r}")
        assert isinstance(inp, bytes), "wrapper must pass bytes input="
        assert kwargs.get("stdin") is None, "wrapper must not pass inherited stdin handle"
        py_cmd = [sys.executable, "-B", child_py, *[str(x) for x in cmd[1:]]]
        return real_run(py_cmd, **kwargs)
    return _intercept

run.find_rebol = fake_find_rebol

if mode == "guard_self_test":
    # Install guards then directly probe interceptor with a real-looking REBOL command token.
    intercept = make_intercept(False)
    run.find_rebol = fake_find_rebol
    subprocess.run = intercept
    subprocess.Popen = guarded_popen
    try:
        intercept(["rebol3-bulk-windows-x64.exe", "-q", "calc.r3"], input=b"")
    except AssertionError:
        meta["guard_self_test_blocked_rebol_token"] = True
    try:
        guarded_popen(["rebol3-bulk-windows-x64.exe"])
    except AssertionError:
        meta["guard_self_test_blocked_popen"] = True
    save()
    sys.exit(0)

subprocess.Popen = guarded_popen
subprocess.run = make_intercept(mode == "timeout")
sys.argv = ["run.py"] + cli_args
sys.exit(run.main())
'''

_SYNTHETIC_CHILD_SRC = r'''import base64
import json
import os
from pathlib import Path
import sys

work = Path(os.environ["SYNTH_WORK_DIR"])
data = sys.stdin.buffer.read()
(work / "child_received.bin").write_bytes(data)
(work / "child_argv.json").write_text(json.dumps(sys.argv[1:]), encoding="utf-8")
out = base64.b64decode(os.environ.get("FAKE_CHILD_OUT_B64", ""))
err = base64.b64decode(os.environ.get("FAKE_CHILD_ERR_B64", ""))
if not out and not err:
    out = f"SYNTH_CHILD_OK:{len(data)}\n".encode("ascii")
rc = int(os.environ.get("FAKE_CHILD_RC", "0"))
sys.stdout.buffer.write(out)
sys.stdout.buffer.flush()
if err:
    sys.stderr.buffer.write(err)
    sys.stderr.buffer.flush()
sys.exit(rc)
'''


class _FdStdin:
    """sys.stdin stand-in backed by a REAL OS fd (temp file or pipe), with .buffer.read blocked."""

    def __init__(self, fd: int, tty: bool = False):
        self._fd = fd
        self._tty = tty
        outer = self

        class _Buf:
            def read(self_inner, *a, **kw):
                raise AssertionError("wrapper must not read shared sys.stdin.buffer; use dup fd + os.read")

            def write(self_inner, b):
                return len(b)

            def flush(self_inner):
                pass

        self.buffer = _Buf()

    def fileno(self):
        return self._fd

    def isatty(self):
        return self._tty

    def read(self, *a):
        raise AssertionError("sys.stdin.read must not be used")


class _OutStream:
    def __init__(self):
        self.written = bytearray()

        class _B:
            def write(b_self, data):
                self.written.extend(data)
                return len(data)

            def flush(b_self):
                pass

        self.buffer = _B()

    def write(self, s):
        b = s.encode("utf-8") if isinstance(s, str) else bytes(s)
        self.written.extend(b)
        return len(b)

    def flush(self):
        pass

    def isatty(self):
        return False


class RebolLauncherStdioTests(unittest.TestCase):
    """In-process mock tests: zero real subprocesses allowed (Popen hard-blocked)."""

    def setUp(self):
        self._popen_block = mock.patch("subprocess.Popen", side_effect=AssertionError("real subprocess.Popen forbidden in in-process tests"))
        self._popen_block.start()
        self.addCleanup(self._popen_block.stop)
        self.tmp_obj = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp_obj.cleanup)
        self.tmp = pathlib.Path(self.tmp_obj.name)
        fake_exe = self.tmp / "rebol3-bulk-windows-x64.exe"
        fake_exe.write_bytes(b"synthetic-exe-placeholder")  # never executed
        self.fake_exe = str(fake_exe)
        self._fds_to_close = []
        self.addCleanup(self._close_tracked_fds)
        self._baseline_daemon_threads = sum(1 for t in threading.enumerate() if t.is_alive() and t.daemon)

    def _track_fd(self, fd: int) -> int:
        self._fds_to_close.append(fd)
        return fd

    def _close_tracked_fds(self):
        for fd in self._fds_to_close:
            try:
                os.close(fd)
            except OSError:
                pass

    def _file_stdin(self, data: bytes = b"", tty: bool = False) -> _FdStdin:
        f = (self.tmp / f"stdin_{id(data)}_{time.monotonic_ns()}.bin")
        f.write_bytes(data)
        fp = open(f, "rb")  # file object kept alive in closure below via tracked close
        self.addCleanup(fp.close)
        return _FdStdin(fp.fileno(), tty=tty)

    def _pipe_stdin(self, initial: bytes = b"", tty: bool = False):
        rfd, wfd = os.pipe()
        self._track_fd(rfd)
        self._track_fd(wfd)
        if initial:
            os.write(wfd, initial)
        s = _FdStdin(rfd, tty=tty)
        return s, wfd

    def load_main(self):
        try:
            with mock.patch("subprocess.run", side_effect=AssertionError("subprocess.run called at import time")):
                spec = importlib.util.spec_from_file_location("actual_rebol_run_under_test", ACTUAL_LAUNCHER)
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
        except Exception as exc:  # noqa: BLE001
            self.fail(f"launcher must be import-safe without running child at import: {type(exc).__name__}: {exc}")
        self.assertTrue(callable(getattr(mod, "main", None)), "launcher must expose main() -> int")
        return mod, self.fake_exe

    def invoke(self, argv, stdin_stream, run_result=None, run_side_effect=None, patch_os_read=None):
        mod, exe = self.load_main()
        out_s, err_s = _OutStream(), _OutStream()
        patch_kw = {}
        if run_side_effect is not None:
            patch_kw["side_effect"] = run_side_effect
        else:
            patch_kw["return_value"] = run_result if run_result is not None else subprocess.CompletedProcess(["r"], 0, stdout=b"", stderr=b"")
        with mock.patch.object(sys, "argv", list(argv)), \
             mock.patch.object(sys, "stdin", stdin_stream), \
             mock.patch.object(sys, "stdout", out_s), \
             mock.patch.object(sys, "stderr", err_s), \
             mock.patch.object(mod.shutil, "which", return_value=exe), \
             mock.patch("subprocess.run", **patch_kw) as mrun:
            if patch_os_read is not None:
                with mock.patch.object(mod.os, "read", side_effect=patch_os_read):
                    rc = mod.main()
            else:
                rc = mod.main()
        return rc, bytes(out_s.written), bytes(err_s.written), mrun

    def test_manifest_invokes_wrapper(self):
        meta = json.loads(META_PATH.read_text(encoding="utf-8-sig"))
        self.assertIn("run.py", meta["source_files"])
        self.assertTrue(meta["run"], "meta.run must be non-empty")
        for alt in meta["run"]:
            self.assertIn("run.py", alt[1:], f"run alternative bypasses wrapper: {alt}")
        self.assertEqual(meta["run"][0], ["py", "-3", "run.py"])

    def test_single_expression_uses_fresh_explicit_input_bytes_not_stdin(self):
        cp = subprocess.CompletedProcess(["r"], 0, stdout=b"14\r\n", stderr=b"")
        hostile = _FdStdin(fd=-1, tty=True)  # isatty True AND fileno -1; single-shot must not touch stdin at all
        rc, out, err, mrun = self.invoke(["run.py", "2+3*4"], hostile, run_result=cp)
        self.assertEqual(rc, 0)
        self.assertEqual(out, b"14\r\n")
        self.assertEqual(err, b"")
        self.assertEqual(mrun.call_count, 1)
        call_args, call_kwargs = mrun.call_args
        cmd = call_args[0]
        self.assertEqual(cmd[1:], ["-q", "calc.r3", "2+3*4"])
        self.assertIn("input", call_kwargs)
        self.assertEqual(call_kwargs["input"], b"")
        self.assertIsNone(call_kwargs.get("stdin"), "child stdin must be fresh input pipe, never shared handle")

    def test_flags_only_deg_with_stdin_preserves_flags_and_exact_bytes(self):
        data = b"sin(90)\n2+3\n"
        cp = subprocess.CompletedProcess(["r"], 0, stdout=b"1\n5\n", stderr=b"")
        rc, out, err, mrun = self.invoke(["run.py", "--deg"], self._file_stdin(data), run_result=cp)
        self.assertEqual(rc, 0)
        self.assertEqual(out, b"1\n5\n")
        self.assertEqual(mrun.call_count, 1)
        cargs, kwargs = mrun.call_args
        cmd = cargs[0]
        self.assertEqual(cmd[1:], ["-q", "calc.r3", "--deg"])
        self.assertEqual(kwargs.get("input"), data, "flags-only batch must forward exact stdin bytes (no silent loss)")

    def test_flags_ans_rad_batch_and_flags_after_expression(self):
        data = b"#deg\nsin(90)\n"
        cp = subprocess.CompletedProcess(["r"], 0, stdout=b"1\n", stderr=b"")
        rc, out, _e, mrun = self.invoke(["run.py", "--ans", "3", "--rad"], self._file_stdin(data), run_result=cp)
        self.assertEqual(rc, 0)
        cargs, kwargs = mrun.call_args
        cmd = cargs[0]
        self.assertEqual(cmd[1:], ["-q", "calc.r3", "--ans", "3", "--rad"])
        self.assertEqual(kwargs.get("input"), data)

        # Flags after expression: single-expression mode -> explicit b"" input and exact args forwarded
        cp2 = subprocess.CompletedProcess(["r"], 0, stdout=b"1\n", stderr=b"")
        rc2, out2, _e2, m2 = self.invoke(["run.py", "sin(90)", "--deg"], _FdStdin(fd=-1), run_result=cp2)
        self.assertEqual(rc2, 0)
        self.assertEqual(out2, b"1\n")
        cmd2 = m2.call_args.args[0]
        kw2 = m2.call_args.kwargs
        self.assertEqual(cmd2[1:], ["-q", "calc.r3", "sin(90)", "--deg"])
        self.assertEqual(kw2.get("input"), b"")

    def test_batch_preserves_exact_bytes_without_newline_mangling(self):
        for data in (b"1+2", b"#deg\n3\n\n99\n", b"\r\n2+2\r\n", bytes(range(256)) * 8):
            cp = subprocess.CompletedProcess(["r"], 0, stdout=b"3\n", stderr=b"")
            rc, _out, _err, mrun = self.invoke(["run.py"], self._file_stdin(data), run_result=cp)
            self.assertEqual(rc, 0)
            self.assertEqual(mrun.call_args.kwargs.get("input"), data)

    def test_interactive_tty_stdin_without_expression_fails_closed(self):
        rc, out, err, mrun = self.invoke(["run.py"], _FdStdin(fd=-1, tty=True))
        self.assertEqual(rc, 2)
        self.assertEqual(mrun.call_count, 0)
        self.assertIn(b"REBOL_STDIN_UNSUPPORTED", err)
        self.assertEqual(out, b"")

    def test_none_stdin_fails_closed_without_spawning(self):
        rc, out, err, mrun = self.invoke(["run.py"], None)
        self.assertEqual(rc, 2)
        self.assertEqual(mrun.call_count, 0)
        self.assertIn(b"REBOL_STDIN_UNSUPPORTED", err)

    def test_unreadable_stdin_fails_closed_without_spawning_rebol(self):
        # Exercise actual raw os.read failure on a real duplicated pipe fd (not just missing fileno).
        stdin_s, wfd = self._pipe_stdin(b"partial")

        def boom_read(_fd, _n):
            raise OSError(22, "Invalid handle")

        mod, exe = self.load_main()
        err_s = _OutStream()
        dup_fds = []
        real_dup = os.dup
        with mock.patch.object(mod.os, "dup", side_effect=lambda fd: dup_fds.append(real_dup(fd)) or dup_fds[-1]), \
             mock.patch.object(sys, "argv", ["run.py"]), \
             mock.patch.object(sys, "stdin", stdin_s), \
             mock.patch.object(sys, "stderr", err_s), \
             mock.patch.object(mod.shutil, "which", return_value=exe), \
             mock.patch("subprocess.run") as mrun:
            mrun.side_effect = AssertionError("must not spawn on unreadable stdin")
            with mock.patch.object(os, "read", side_effect=boom_read):
                rc = mod.main()
        self.assertEqual(rc, 2)
        self.assertEqual(mrun.call_count, 0)
        self.assertIn(b"REBOL_STDIN_UNSUPPORTED", bytes(err_s.written))
        # Worker closes duplicated fd even on read exception (poll briefly for thread exit).
        deadline = time.monotonic() + 2.0
        while time.monotonic() < deadline and dup_fds:
            closed = True
            for d in dup_fds:
                try:
                    os.fstat(d)
                    closed = False
                except OSError:
                    pass
            if closed:
                break
            time.sleep(0.02)
        self.assertTrue(dup_fds)
        for d in dup_fds:
            with self.assertRaises(OSError):
                os.fstat(d)
        os.close(wfd)
        self._fds_to_close.remove(wfd)
        with self.assertRaises(OSError):
            os.fstat(dup_fds[0])

    def test_unsupported_stdin_without_fileno_fails_closed(self):
        class NoFdStream:
            def isatty(self): return False
            buffer = None
        rc, out, err, mrun = self.invoke(["run.py"], NoFdStream())
        self.assertEqual(rc, 2)
        self.assertEqual(mrun.call_count, 0)
        self.assertIn(b"REBOL_STDIN_UNSUPPORTED", err)

    def test_blocking_stdin_read_times_out_closed_without_spawning_rebol(self):
        # Real OS pipe with write end held open: raw os.read blocks until timeout, no BufferedReader lock.
        stdin_s, wfd = self._pipe_stdin(b"partial-no-eof")
        mod, exe = self.load_main()
        out_s, err_s = _OutStream(), _OutStream()
        dup_fds = []
        real_dup = os.dup
        with mock.patch.object(mod, "STDIN_READ_TIMEOUT_SECONDS", 0.1, create=True), \
             mock.patch.object(mod.os, "dup", side_effect=lambda fd: dup_fds.append(real_dup(fd)) or dup_fds[-1]), \
             mock.patch.object(sys, "argv", ["run.py", "--deg"]), \
             mock.patch.object(sys, "stdin", stdin_s), \
             mock.patch.object(sys, "stdout", out_s), \
             mock.patch.object(sys, "stderr", err_s), \
             mock.patch.object(mod.shutil, "which", return_value=exe), \
             mock.patch("subprocess.run") as mrun:
            mrun.side_effect = AssertionError("Rebol child must never be spawned on stdin read timeout")
            rc = mod.main()
        self.assertEqual(rc, 2)
        self.assertEqual(mrun.call_count, 0, "must fail closed before launching Rebol when stdin never reaches EOF")
        self.assertIn(b"REBOL_STDIN_TIMEOUT", bytes(err_s.written))
        self.assertNotIn(b"Fatal Python error", bytes(err_s.written))
        self.assertEqual(bytes(out_s.written), b"")
        # Release writer -> worker unblocks from os.read and closes dup fd in finally (no thread/fd leak).
        os.close(wfd)
        self._fds_to_close.remove(wfd)
        deadline = time.monotonic() + 2.0
        while time.monotonic() < deadline:
            alive_daemons = sum(1 for t in threading.enumerate() if t.is_alive() and t.daemon)
            try:
                os.fstat(dup_fds[0])
                fd_still_open = True
            except OSError:
                fd_still_open = False
            if alive_daemons <= self._baseline_daemon_threads and not fd_still_open:
                break
            time.sleep(0.02)
        self.assertEqual(sum(1 for t in threading.enumerate() if t.is_alive() and t.daemon), self._baseline_daemon_threads,
                         "daemon worker thread did not exit after stdin writer closed")
        self.assertEqual(dup_fds and len(dup_fds), 1)
        with self.assertRaises(OSError):
            os.fstat(dup_fds[0])

    def test_eof_stdin_closes_all_dup_fds_and_leaves_original_open(self):
        stdin_s = self._file_stdin(b"3\nans*2\n")
        orig_fd = stdin_s.fileno()
        rc, _out, _err, mrun = self.invoke(["run.py"], stdin_s, run_result=subprocess.CompletedProcess(["r"], 0, b"3\n6\n", b""))
        self.assertEqual(rc, 0)
        self.assertEqual(mrun.call_args.kwargs.get("input"), b"3\nans*2\n")
        # Original stdin fd is still valid (worker only closed its duplicated fd).
        os.fstat(orig_fd)

    def test_child_timeout_and_oserror_fail_closed_without_retry(self):
        rc1, _o, err1, m1 = self.invoke(["run.py", "2+2"], self._file_stdin(b""), run_side_effect=subprocess.TimeoutExpired(cmd=["r"], timeout=10))
        self.assertEqual(rc1, 3)
        self.assertEqual(m1.call_count, 1)
        self.assertIn(b"REBOL_HOST_TIMEOUT", err1)

        rc2, _o2, err2, m2 = self.invoke(["run.py", "2+2"], _FdStdin(fd=-1), run_side_effect=OSError(193, "bad format"))
        self.assertEqual(rc2, 2)
        self.assertEqual(m2.call_count, 1)
        self.assertIn(b"REBOL_LAUNCH_ERROR", err2)

    def test_error_output_routing_preserved(self):
        cp = subprocess.CompletedProcess(["r"], 1, stdout=b"Error: division by zero\r\n", stderr=b"")
        rc, out, err, mrun = self.invoke(["run.py", "1/0"], _FdStdin(fd=-1), run_result=cp)
        self.assertEqual(rc, 1)
        self.assertEqual(out, b"")
        self.assertIn(b"Error: division by zero", err)
        self.assertEqual(mrun.call_args.kwargs.get("input"), b"")

    def test_find_rebol_lookup_offline_is_file_only_and_never_executes(self):
        mod, _ = self.load_main()
        marker_root = self.tmp / "tree"
        marker = marker_root / ".tools/v35/rebol3-bulk-windows-x64.exe"
        marker.parent.mkdir(parents=True)
        marker.write_bytes(b"SYNTHETIC_PLACEHOLDER_NEVER_EXECUTED")
        sdir = marker_root / "sub" / "sandbox"
        sdir.mkdir(parents=True)
        with mock.patch("shutil.which", return_value=None), mock.patch.dict(os.environ, {"PATH": str(sdir)}, clear=True):
            found = mod.find_rebol(script_dir=sdir)
        self.assertEqual(found, str(marker.resolve()))
        with tempfile.TemporaryDirectory() as ext, \
             mock.patch("shutil.which", return_value=None), \
             mock.patch.dict(os.environ, {"PATH": str(pathlib.Path(ext) / "none")}, clear=True):
            missing = mod.find_rebol(script_dir=pathlib.Path(ext) / "sandbox")
        self.assertIsNone(missing)


class RebolLauncherSubprocessIsolationTests(unittest.TestCase):
    """Durable subprocess-isolated Python-only tests on real OS stdin pipes (clean checkout)."""

    def _temp_dir(self) -> pathlib.Path:
        t = tempfile.TemporaryDirectory(prefix="ereb4_rebol_stdio_")
        self.addCleanup(t.cleanup)
        return pathlib.Path(t.name)

    def _reap(self, p: subprocess.Popen):
        if p.poll() is None:
            try:
                p.kill()
            except OSError:
                pass
            try:
                p.wait(timeout=5)
            except Exception:
                pass
        for s in (p.stdin, p.stdout, p.stderr):
            if s is not None and not s.closed:
                try:
                    s.close()
                except OSError:
                    pass

    def _spawn_bootstrap(self, work: pathlib.Path, mode: str, args: list[str], stdin_timeout: float = 0.2,
                         child_env: dict | None = None) -> subprocess.Popen:
        bootstrap = work / "bootstrap.py"
        child_py = work / "synthetic_child.py"
        bootstrap.write_text(_BOOTSTRAP_SRC.replace("__SENTINEL_PLACEHOLDER__", SENTINEL), encoding="utf-8")
        child_py.write_text(_SYNTHETIC_CHILD_SRC, encoding="utf-8")
        env = {
            "SystemRoot": os.environ.get("SystemRoot", r"C:\Windows"),
            # Restrict PATH to Python's directory only: no REBOL binary can be found on PATH.
            "PATH": str(pathlib.Path(sys.executable).resolve().parent),
            "SYNTH_WORK_DIR": str(work),
        }
        if child_env:
            env.update(child_env)
        p = subprocess.Popen(
            [sys.executable, "-B", str(bootstrap), mode, str(ACTUAL_LAUNCHER), str(stdin_timeout), str(work), json.dumps(args)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            cwd=str(work), env=env,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        self.addCleanup(self._reap, p)
        return p

    def _assert_clean_stderr_no_fatal(self, err: bytes):
        for bad in (b"Fatal Python error", b"_enter_buffered_busy", b"Traceback", b"Exception ignored", b"AssertionError"):
            self.assertNotIn(bad, err, f"forbidden error marker {bad!r} in stderr: {err!r}")

    def test_guard_active_blocks_rebol_tokens_in_isolated_child(self):
        work = self._temp_dir()
        p = self._spawn_bootstrap(work, "guard_self_test", [], stdin_timeout=0.2)
        p.communicate(timeout=8)
        self.assertEqual(p.returncode, 0)
        meta = json.loads((work / "meta.json").read_text(encoding="utf-8"))
        self.assertTrue(meta.get("guard_self_test_blocked_rebol_token"), meta)
        self.assertTrue(meta.get("guard_self_test_blocked_popen"), meta)
        self.assertEqual(meta["blocked_spawn_attempts"], 1, meta)
        self.assertEqual(meta["find_calls"], 0, meta)

    def test_subprocess_stalled_stdin_no_eof_exits_exact_rc2_within_hard_bounds_no_fatal(self):
        for label, args in (("no_args", []), ("flags_only", ["--deg"])):
            with self.subTest(case=label):
                work = self._temp_dir()
                p = self._spawn_bootstrap(work, "timeout", args, stdin_timeout=0.2)
                t0 = time.monotonic()
                # Deliberately DO NOT write EOF and DO NOT close p.stdin until after child exits.
                rc = p.wait(timeout=8.0)  # hard bound
                elapsed = time.monotonic() - t0
                out = p.stdout.read()
                err = p.stderr.read()
                p.stdin.close()
                self.assertEqual(rc, 2, f"expected clean rc 2 on timeout, got {rc} ({hex(rc & 0xffffffff)}); stderr={err!r}")
                self.assertLess(elapsed, 5.0, f"timeout exit took too long (shutdown stall?): {elapsed:.3f}s")
                self.assertEqual(out, b"")
                self.assertIn(b"REBOL_STDIN_TIMEOUT", err)
                self._assert_clean_stderr_no_fatal(err)
                meta = json.loads((work / "meta.json").read_text(encoding="utf-8"))
                self.assertEqual(meta["find_calls"], 0, meta)
                self.assertEqual(meta["run_calls"], 0, meta)
                self.assertFalse((work / "run_call.json").exists(), "child must never attempt to spawn on timeout")

    def test_subprocess_stalled_stdin_partial_bytes_no_eof_exits_rc2_no_fatal(self):
        for label, partial, args in (
            ("partial_expr_no_newline", b"2+3", []),
            ("partial_batch_lines", b"#deg\nsin(90)\n2+3", ["--deg"]),
        ):
            with self.subTest(case=label):
                work = self._temp_dir()
                p = self._spawn_bootstrap(work, "timeout", args, stdin_timeout=0.2)
                p.stdin.write(partial)
                p.stdin.flush()
                t0 = time.monotonic()
                rc = p.wait(timeout=8.0)
                elapsed = time.monotonic() - t0
                out = p.stdout.read()
                err = p.stderr.read()
                p.stdin.close()
                self.assertEqual(rc, 2, f"partial no-EOF expected rc 2, got {rc}; stderr={err!r}")
                self.assertLess(elapsed, 5.0)
                self.assertEqual(out, b"")
                self.assertIn(b"REBOL_STDIN_TIMEOUT", err)
                self._assert_clean_stderr_no_fatal(err)
                meta = json.loads((work / "meta.json").read_text(encoding="utf-8"))
                self.assertEqual(meta["find_calls"], 0)
                self.assertEqual(meta["run_calls"], 0)

    def test_subprocess_byte_exact_closed_pipe_batch_and_flags(self):
        # Large binary+directive payload exceeding pipe buffer proves pipe streaming + EOF delivery.
        payload = b"#deg\r\n#ans 3\nsin(90)\n\xff\x00\r\n2+3" + (bytes(range(256)) * 1024)  # ~263 KB incl. NUL/CRLF/no final NL
        for label, args in (
            ("batch_no_flags", []),
            ("flags_only_rad_ans", ["--rad", "--ans", "-2.5"]),
            ("flags_mixed_deg_ans", ["--deg", "--ans", "3"]),
        ):
            with self.subTest(case=label):
                work = self._temp_dir()
                p = self._spawn_bootstrap(work, "exec", args, stdin_timeout=5.0,
                                          child_env={"FAKE_CHILD_OUT_B64": base64.b64encode(b"STREAM_DONE\n").decode()})
                out, err = p.communicate(input=payload, timeout=15.0)  # writes bytes & closes child stdin pipe (EOF)
                self.assertEqual(p.returncode, 0, err)
                self._assert_clean_stderr_no_fatal(err)
                self.assertEqual(out, b"STREAM_DONE\n")
                self.assertEqual(err, b"")
                self.assertEqual((work / "child_received.bin").read_bytes(), payload, "child must receive exact bytes via fresh EOF pipe")
                self.assertEqual(json.loads((work / "child_argv.json").read_text(encoding="utf-8")),
                                 ["-q", "calc.r3", *args])
                rc_meta = json.loads((work / "run_call.json").read_text(encoding="utf-8"))
                self.assertEqual(base64.b64decode(rc_meta["input_b64"]), payload)
                self.assertIsNone(rc_meta["stdin_kw"])
                self.assertEqual(rc_meta["timeout"], 10)
                meta = json.loads((work / "meta.json").read_text(encoding="utf-8"))
                self.assertEqual(meta["find_calls"], 1)
                self.assertEqual(meta["run_calls"], 1)

    def test_subprocess_expression_with_stalled_stdin_uses_empty_input_pipe_and_never_waits_eof(self):
        for args in (["2+3*4"], ["sin(90)", "--deg"], ["--ans", "3", "ans+1"]):
            with self.subTest(args=args):
                work = self._temp_dir()
                p = self._spawn_bootstrap(work, "exec", args, stdin_timeout=5.0)
                # Keep stdin pipe open with no EOF and no data: expression mode must not read it.
                t0 = time.monotonic()
                rc = p.wait(timeout=8.0)
                elapsed = time.monotonic() - t0
                out = p.stdout.read()
                err = p.stderr.read()
                p.stdin.close()
                self.assertEqual(rc, 0, err)
                self.assertLess(elapsed, 4.0, "expression run must not block on open wrapper stdin")
                self._assert_clean_stderr_no_fatal(err)
                self.assertIn(b"SYNTH_CHILD_OK:0\n", out)
                self.assertEqual((work / "child_received.bin").read_bytes(), b"")
                self.assertEqual(json.loads((work / "child_argv.json").read_text(encoding="utf-8")),
                                 ["-q", "calc.r3", *args])

    def test_subprocess_child_error_routing_rc_preserved_end_to_end(self):
        work = self._temp_dir()
        out_b64 = base64.b64encode(b"Error: division by zero\n").decode()
        p = self._spawn_bootstrap(work, "exec", ["1/0"], stdin_timeout=2.0,
                                  child_env={"FAKE_CHILD_OUT_B64": out_b64, "FAKE_CHILD_RC": "1"})
        out, err = p.communicate(input=b"", timeout=10)
        self.assertEqual(p.returncode, 1)
        self.assertEqual(out, b"")
        self.assertEqual(err, b"Error: division by zero\n")
        self._assert_clean_stderr_no_fatal(err)


if __name__ == "__main__":
    unittest.main()
