"""Permanent regression tests for the promoted Rhai stack-overflow fix.

Default mode is strictly offline and static/model-based: it never launches a
calculator, compiler, build, probe, or timing measurement, and never touches
registry, historical data, REBOL, WSL, or Bash. Offline tests hard-patch real
subprocess/os.system APIs to fail if anything attempts to launch a process.

Actual runtime regression checks are permanent but OPT-IN via environment:
    LANGMETRY_V36_LIVE_RHAI=1

Opt-in prerequisites (never auto-installed or auto-built by these tests):
  - A fresh offline build of promoted ``implementations/rhai/src/main.rs``
    already present at ``implementations/rhai/target/release/`` (the test skips
    with a rebuild-required message if the binary is missing or older than the
    promoted source).

Live cases cover: nesting depth d=32 (including the second L4 expression),
the 512-call-level boundary d=80..88 with a recovery line after every case,
over-limit recovery beyond the band, and interactive persistent stdin (line by
line before stdin is closed).
"""
from __future__ import annotations

import hashlib
import os
import queue
import re
import subprocess
import sys
import threading
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

RHAI_DIR = ROOT / "implementations" / "rhai"
MAIN_RS = RHAI_DIR / "src" / "main.rs"
BINARY_CANDIDATES = (
    RHAI_DIR / "target" / "release" / "rhai-scientific-calculator.exe",
    RHAI_DIR / "target" / "release" / "rhai-scientific-calculator",
)

LIVE_OPT_IN_ENV = "LANGMETRY_V36_LIVE_RHAI"

C04D_PROMOTED_MAIN_RS_SHA256 = "87de47590795e8e70983919ab1252d9d9805b63f6bc4fc54e23674b8d8ed8a2e"
WORKER_STACK_BYTES = 64 * 1024 * 1024
MAX_CALL_LEVELS = 512
MAX_OPERATIONS = 2_000_000
BASE_CALL_LEVELS = 8
CALL_LEVELS_PER_PAREN_DEPTH = 6

BOUNDARY_DS = tuple(range(80, 89))
BOUNDARY_MAX_ACCEPTED = 84


def live_enabled() -> bool:
    return os.environ.get(LIVE_OPT_IN_ENV, "") == "1"


def nested(depth: int, inner: str = "2+3") -> str:
    return "(" * depth + inner + ")" * depth


def script_call_levels(depth: int) -> int:
    """Empirical Rhai script call-level model for paren nesting (C04D diagnosis)."""
    return CALL_LEVELS_PER_PAREN_DEPTH * depth + BASE_CALL_LEVELS


def boundary_payload() -> bytes:
    lines = []
    for depth in BOUNDARY_DS:
        lines.append(nested(depth))
        lines.append("2+3*4")
    return ("\n".join(lines) + "\n").encode("utf-8")


def expected_boundary_outputs() -> list[str]:
    out = []
    for depth in BOUNDARY_DS:
        out.append("5" if depth <= BOUNDARY_MAX_ACCEPTED else "Error: syntax")
        out.append("14")
    return out


def find_built_binary() -> Path | None:
    for candidate in BINARY_CANDIDATES:
        if candidate.is_file():
            return candidate
    return None


def run_offline_subprocess(argv, payload: bytes, timeout: int = 60):
    kwargs = {
        "input": payload,
        "stdout": subprocess.PIPE,
        "stderr": subprocess.PIPE,
        "timeout": timeout,
    }
    if os.name == "nt":
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return subprocess.run(argv, **kwargs)


class TestRhaiDepthOfflineRegression(unittest.TestCase):
    """Static and pure-model checks; safe on every host with zero subprocesses."""

    @classmethod
    def setUpClass(cls):
        cls.src = MAIN_RS.read_text(encoding="utf-8")

    def setUp(self):
        self._blocks = []
        for target, name in (
            ("subprocess.Popen", "Popen"),
            ("subprocess.run", "run"),
            ("subprocess.call", "call"),
            ("subprocess.check_call", "check_call"),
            ("os.system", "os.system"),
        ):
            patcher = mock.patch(target, side_effect=AssertionError(f"real {name} forbidden in offline Rhai tests"))
            patcher.start()
            self._blocks.append(patcher)
            self.addCleanup(patcher.stop)

    def test_01_promoted_main_rs_is_exact_verified_c04d_bytes(self):
        self.assertTrue(MAIN_RS.is_file(), f"promoted Rhai source missing: {MAIN_RS}")
        actual = hashlib.sha256(MAIN_RS.read_bytes()).hexdigest()
        self.assertEqual(
            actual,
            C04D_PROMOTED_MAIN_RS_SHA256,
            "promoted implementations/rhai/src/main.rs must remain the exact C04D-verified bytes",
        )

    def test_02_worker_thread_large_stack_and_exit_propagation(self):
        src = self.src
        self.assertIn("fn main() -> ExitCode", src)
        self.assertIn("fn run() -> ExitCode", src)
        self.assertIn("const WORKER_STACK_BYTES: usize = 64 * 1024 * 1024;", src)
        self.assertRegex(
            src,
            r'std::thread::Builder::new\(\)\s*\.name\("[^"]+"\.to_string\(\)\)\s*\.stack_size\(WORKER_STACK_BYTES\)\s*\.spawn\(run\)',
            "main() must spawn run() on a named worker thread with the explicit 64 MiB stack reserve",
        )
        self.assertIn("match handle.join()", src)
        self.assertIn("Ok(code) => code", src)
        self.assertIn("eprintln!(\"failed to start calculator worker thread: {e}\")", src)
        self.assertIn("eprintln!(\"calculator worker thread panicked\")", src)
        self.assertGreaterEqual(src.count("return ExitCode::from(1);"), 2)
        self.assertNotIn("unsafe", src, "no unsafe code may be introduced")

    def test_03_call_levels_and_operation_budget_stay_bounded(self):
        src = self.src
        self.assertEqual(src.count("set_max_call_levels("), 1)
        call_levels = re.findall(r"set_max_call_levels\(\s*([0-9_]+)\s*\)", src)
        self.assertEqual(call_levels, [str(MAX_CALL_LEVELS)],
                         "bounded 512 script call-level cap must remain exactly once and not be raised/removed")
        self.assertEqual(src.count("set_max_operations("), 1)
        operations = re.findall(r"set_max_operations\(\s*([0-9_]+)\s*\)", src)
        self.assertEqual(operations, ["2_000_000"],
                         "2,000,000 operation budget must remain bounded and unchanged")
        self.assertIn('engine.register_fn("calc_pow"', src)
        self.assertIn('engine.register_fn("calc_fmod"', src)

    def test_04_stdin_loop_updates_state_and_continues_after_errors(self):
        src = self.src
        self.assertIn('if mode == "stdin"', src)
        self.assertIn("let stdin = io::stdin();", src)
        self.assertIn("for line_result in input.lines()", src)
        self.assertIn('engine.call_fn(&mut scope, &ast, "process_line", (line, deg, ans))', src)
        # Error branch must emit syntax and continue the same process for later lines.
        self.assertRegex(
            src,
            r'Err\(_\)\s*=>\s*\{\s*let _ = writeln!\(out, "Error: syntax"\);\s*continue;\s*\}',
            "per-line error path must write Error: syntax and continue the persistent stdin loop",
        )
        self.assertIn("deg = result[2].clone().cast::<bool>();", src)
        self.assertIn("ans = result[3].clone().cast::<f64>();", src)
        self.assertIn("let _ = out.flush();", src)

    def test_05_depth_call_level_model_and_boundary(self):
        self.assertEqual(script_call_levels(32), 200)
        self.assertLessEqual(script_call_levels(32), MAX_CALL_LEVELS)
        accepted = [d for d in BOUNDARY_DS if script_call_levels(d) <= MAX_CALL_LEVELS]
        self.assertEqual(accepted, list(range(80, BOUNDARY_MAX_ACCEPTED + 1)))
        self.assertEqual(script_call_levels(BOUNDARY_MAX_ACCEPTED), 512)
        self.assertEqual(script_call_levels(BOUNDARY_MAX_ACCEPTED + 1), 518)
        self.assertGreater(script_call_levels(BOUNDARY_MAX_ACCEPTED + 1), MAX_CALL_LEVELS)

    def test_06_boundary_payload_has_recovery_after_every_case(self):
        payload = boundary_payload().decode("utf-8").splitlines()
        self.assertEqual(len(payload), 2 * len(BOUNDARY_DS))
        for i, depth in enumerate(BOUNDARY_DS):
            self.assertEqual(payload[2 * i], nested(depth))
            self.assertEqual(payload[2 * i + 1], "2+3*4")
        expected = expected_boundary_outputs()
        self.assertEqual(len(expected), 2 * len(BOUNDARY_DS))
        self.assertEqual(expected[:4], ["5", "14", "5", "14"])
        self.assertEqual(expected[-2:], ["Error: syntax", "14"])
        self.assertEqual(expected, [
            item
            for depth in BOUNDARY_DS
            for item in ("5" if depth <= BOUNDARY_MAX_ACCEPTED else "Error: syntax", "14")
        ])


@unittest.skipUnless(live_enabled(), f"opt-in live regression: set {LIVE_OPT_IN_ENV}=1 to enable")
class TestRhaiLiveOptIn(unittest.TestCase):
    """Non-timing actual runtime checks on the promoted Rhai binary (never builds)."""

    def setUp(self):
        self.binary = find_built_binary()
        if self.binary is None:
            self.skipTest(
                "Rhai binary not found under implementations/rhai/target/release/; "
                "an offline cargo build of promoted src/main.rs is required (tests never build)"
            )
        if self.binary.stat().st_mtime < MAIN_RS.stat().st_mtime:
            self.skipTest(
                f"{self.binary} predates promoted src/main.rs; "
                "offline rebuild required before live Rhai regression (tests never build)"
            )

    def run_stdin_lines(self, exprs: list[str], timeout: int = 60) -> list[str]:
        payload = ("\n".join(exprs) + "\n").encode("utf-8")
        r = run_offline_subprocess([str(self.binary)], payload, timeout=timeout)
        self.assertEqual(r.returncode, 0, r.stderr.decode(errors="replace"))
        self.assertEqual(r.stderr, b"")
        return r.stdout.decode("utf-8").splitlines()

    def test_01_nesting_depth_32(self):
        got = self.run_stdin_lines([nested(32), "sqrt((2+(3*(4-1)))^2)"])
        self.assertEqual(got, ["5", "11"])

    def test_02_boundary_and_subsequent_recovery(self):
        r = run_offline_subprocess([str(self.binary)], boundary_payload(), timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr.decode(errors="replace"))
        self.assertEqual(r.stderr, b"")
        self.assertEqual(r.stdout.decode("utf-8").splitlines(), expected_boundary_outputs())
        # Beyond the transition band, clean rejection and recovery must still hold.
        got = self.run_stdin_lines([
            nested(5000),
            "2+3*4",
            nested(100),
            "sqrt(-1)",
            "2+3*4",
        ])
        self.assertEqual(got, ["Error: syntax", "14", "Error: syntax", "Error: domain", "14"])

    def test_03_persistent_stdin_line_by_line(self):
        kwargs = {
            "stdin": subprocess.PIPE,
            "stdout": subprocess.PIPE,
            "stderr": subprocess.PIPE,
        }
        if os.name == "nt":
            kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        proc = subprocess.Popen([str(self.binary)], **kwargs)
        eof = object()
        lines: queue.Queue = queue.Queue()

        def reader():
            try:
                for raw in iter(proc.stdout.readline, b""):
                    lines.put(raw.decode("utf-8", "replace").rstrip("\r\n"))
            finally:
                lines.put(eof)

        thread = threading.Thread(target=reader, daemon=True)
        thread.start()

        def next_line(timeout: float = 20.0) -> str:
            try:
                item = lines.get(timeout=timeout)
            except queue.Empty:
                self.fail("timed out waiting for persistent Rhai response before stdin was closed")
            if item is eof:
                self.fail("Rhai process closed stdout before responding to persistent input")
            return item

        try:
            # Every response must arrive while stdin stays open (true persistent protocol).
            for expr, expected in (
                (nested(32), "5"),
                ("2+3*4", "14"),
                (nested(85), "Error: syntax"),
                ("sqrt(81)+cos(0)", "10"),
            ):
                proc.stdin.write((expr + "\n").encode("utf-8"))
                proc.stdin.flush()
                self.assertEqual(next_line(), expected, f"persistent response mismatch for {expr[:24]!r}")
            proc.stdin.close()
            self.assertEqual(proc.wait(timeout=20), 0)
            self.assertEqual(proc.stderr.read(), b"")
            thread.join(timeout=5)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=10)
            try:
                proc.stdin.close()
            except Exception:
                pass


if __name__ == "__main__":
    unittest.main(verbosity=2)
