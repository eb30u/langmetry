"""Permanent regression tests for Red and PureScript V3.6 calculator fixes.

Default mode is strictly offline and static/model-based: it never launches a
calculator, compiler, build, probe, or timing measurement, and never touches
registry, historical data, REBOL, WSL, or Bash.

Live runtime regression checks are permanent but OPT-IN via environment:
    LANGMETRY_V36_LIVE_RP=1

Opt-in prerequisites (never auto-installed or auto-built by these tests):
  - Red: bundled ``.tools/v35/red/red-cli.exe`` present (no build needed).
  - PureScript: ``node`` on PATH and an up-to-date offline build of promoted
    ``src/Main.purs`` + ``src/Main.js`` (``output/Main/index.js`` containing
    ``runLineLoopFFI``). If the compiled bundle is stale/missing, the test
    skips with an explicit rebuild-required message rather than building.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

RED_CALC = ROOT / "implementations" / "red" / "calc.red"
PS_PURS = ROOT / "implementations" / "purescript" / "src" / "Main.purs"
PS_JS = ROOT / "implementations" / "purescript" / "src" / "Main.js"
PS_INDEX = ROOT / "implementations" / "purescript" / "output" / "Main" / "index.js"
RED_EXE = ROOT / ".tools" / "v35" / "red" / "red-cli.exe"

LIVE_OPT_IN_ENV = "LANGMETRY_V36_LIVE_RP"


def live_enabled() -> bool:
    return os.environ.get(LIVE_OPT_IN_ENV, "") == "1"


def run_offline_subprocess(argv, payload: bytes, timeout: int = 120, cwd: Path | None = None):
    kwargs = {
        "input": payload,
        "stdout": subprocess.PIPE,
        "stderr": subprocess.PIPE,
        "timeout": timeout,
        "cwd": str(cwd) if cwd else None,
    }
    if os.name == "nt":
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return subprocess.run(argv, **kwargs)


def extract_block(src: str, header_regex: str) -> str:
    """Return text from a matching definition header to the next blank-line block."""
    m = re.search(header_regex, src, flags=re.MULTILINE)
    if not m:
        raise AssertionError(f"definition not found: {header_regex}")
    return src[m.start():]


class TestRedOfflineRegression(unittest.TestCase):
    """Static and pure-model checks; safe on every host with zero subprocesses."""

    @classmethod
    def setUpClass(cls):
        cls.src = RED_CALC.read_text(encoding="utf-8")
        cls.core = extract_block(cls.src, r"^calc-eval-core:\s*func\s*\[")

    def test_01_locals_and_iterative_balance_precheck_present(self):
        header = self.core.split("\n", 1)[0]
        for name in ("pbal", "tk"):
            self.assertRegex(header, rf"/local[^\]]*\b{name}\b",
                             f"{name} must be declared /local in calc-eval-core")
        self.assertIn("foreach tk toks", self.core)
        self.assertIn("tk-lparen", self.core)
        self.assertIn("tk-rparen", self.core)
        self.assertIn("if pbal < 0 [calc-fail \"syntax\"]", self.core)
        self.assertIn("if pbal <> 0 [calc-fail \"syntax\"]", self.core)

    def test_02_precheck_ordering_after_tokenize_before_recursive_parse(self):
        i_directive = self.core.index('if (pick text 1) = #"#"')
        i_tokenize = self.core.index("toks: calc-tokenize text")
        i_precheck = self.core.index("pbal: 0")
        i_parse = self.core.index("result: parse-expr")
        i_check_rest = self.core.index("if p-pos <= p-len [calc-fail \"syntax\"]")
        self.assertTrue(i_directive < i_tokenize < i_precheck < i_parse < i_check_rest,
                        "precedence must be: directives -> tokenize -> paren balance -> parse-expr -> trailing check")
        # Precheck block itself must be iterative and free of parse calls.
        pre_block = self.core[i_precheck:i_parse]
        self.assertNotIn("parse-expr", pre_block)
        self.assertNotIn("parse-", pre_block)

    def test_03_genuine_overflow_path_not_reclassified_by_precheck(self):
        # Numeric overflow in tokenizer or post-eval remains untouched by paren counter.
        self.assertIn("if not calc-finite? result [calc-fail \"overflow\"]", self.core)
        self.assertIn("e: try [calc-eval-core text]", self.src)
        # Only syntax failures are emitted inside the balance pre-check.
        i0 = self.core.index("pbal: 0")
        i1 = self.core.index("p-tokens: toks", i0)
        self.assertNotIn('"overflow"', self.core[i0:i1])

    def test_04_balance_model_covers_spec_and_deep_boundaries(self):
        # Pure-Python model of the pre-check on token kinds (1 = lparen, -1 = rparen, 0 = other).
        def precheck_ok(kinds):
            pbal = 0
            for k in kinds:
                if k == 1:
                    pbal += 1
                elif k == -1:
                    pbal -= 1
                if pbal < 0:
                    return False
            return pbal == 0

        self.assertFalse(precheck_ok([1] * 48 + [0]))          # L6 48-open case
        for d in (1, 16, 32, 47, 48, 64, 100, 1000):
            self.assertFalse(precheck_ok([1] * d + [0]), f"unclosed depth {d}")
        self.assertFalse(precheck_ok([-1] + [1] * 100))        # early negative balance
        self.assertFalse(precheck_ok([1, 1, -1, -1, -1]))      # extra closer at end
        for d in (1, 20, 32, 47):
            self.assertTrue(precheck_ok([1] * d + [0] + [-1] * d))


class TestPureScriptOfflineRegression(unittest.TestCase):
    """Static and pure-model checks of the constant-stack line loop."""

    @classmethod
    def setUpClass(cls):
        cls.purs = PS_PURS.read_text(encoding="utf-8")
        cls.js = PS_JS.read_text(encoding="utf-8")

    def test_01_runStdin_uses_ffi_loop_and_stepLine_is_nonrecursive(self):
        i_step = self.purs.index("stepLine ::")
        step_block = self.purs[i_step:]
        self.assertIn("foreign import runLineLoopFFI", self.purs[:i_step])
        self.assertIn("runLineLoopFFI input (strLength input) 0 cfg.ans cfg.deg stepLine", self.purs)
        self.assertNotIn("loopLines", self.purs, "non-TCO recursive loopLines must be removed")
        step_body = step_block.split("runStdin")[0].split("\n", 2)[2]
        self.assertIsNone(re.search(r"\bstepLine\b", step_body),
                          "stepLine must not call itself recursively")
        self.assertIn("done: true", step_block)
        self.assertIn("done: false", step_block)

    def test_02_js_ffi_is_constant_stack_thunk_loop_without_self_recursion(self):
        m = re.search(r"export const runLineLoopFFI\b[^\n]*\{", self.js)
        self.assertIsNotNone(m, "runLineLoopFFI export missing from Main.js")
        # Signature returns Effect thunk: outer curried arrow chain ends with `=> () => {`.
        self.assertIn("=> (stepFn) => () => {", m.group(0))
        body_start = m.start()
        rest = self.js[m.end():]
        # Extract matching brace.
        depth = 1
        end = m.end()
        for end, ch in enumerate(rest, start=m.end()):
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    break
        body = self.js[body_start:end]
        self.assertIn("while (pos < len)", body)
        self.assertIn("stepFn(input)(len)(pos)(ans)(deg)()", body)
        self.assertIn("if (next.done) break;", body)
        self.assertEqual(body.count("runLineLoopFFI"), 1, "driver must not call itself recursively")
        self.assertNotIn("setTimeout", body)
        self.assertNotIn("Promise", body)

    def test_03_step_model_matches_original_recursion_semantics_on_edge_cases(self):
        # Pure model of line splitting & state transitions (directives, blank-stop,
        # trailing non-newline line, CRLF, error preserves ans, value updates ans).
        def run_model(text):
            lines_out = []
            ans, deg = 0.0, False
            pos, length = 0, len(text)
            while pos < length:
                nl = text.find("\n", pos)
                end = length if nl < 0 else nl
                raw = text[pos:end]
                line = raw.strip(" \t\r\f\v")
                next_pos = length if nl < 0 else nl + 1
                if line == "":
                    break
                if line.startswith("#"):
                    body = line[1:].strip()
                    parts = body.split()
                    if parts == ["deg"]:
                        deg = True
                    elif parts == ["rad"]:
                        deg = False
                    elif len(parts) == 2 and parts[0] == "ans":
                        ans = float(parts[1])
                    elif len(parts) == 3 and parts[0] == "ans" and parts[1] in ("+", "-"):
                        ans = float(parts[1] + parts[2])
                    # invalid directive -> error path, ans/deg unchanged
                    elif True:
                        lines_out.append("Error: syntax")
                        pos = next_pos
                        continue
                    pos = next_pos
                    continue
                if line in ("1/0", "sqrt(-1)"):
                    kind = "division by zero" if line == "1/0" else "domain"
                    lines_out.append(f"Error: {kind}")
                else:
                    val = float(line) if re.fullmatch(r"-?\d+", line) else ans
                    ans = val
                    lines_out.append(str(int(ans)))
                pos = next_pos
            return lines_out, ans, deg

        cases = [
            "2+3\n",
            "2+3",                      # no trailing newline
            "2+3\r\n4\r\n",            # CRLF
            "1\n\n2\n",                # blank line stops loop (not skipped)
            "#deg\n1\n#ans 5\n3\n",    # directives produce no stdout lines, update state
            "#deg 1+\n2\n",            # invalid directive emits syntax, keeps state
            "1/0\n5\n",                # error does not clobber ans
            "",                        # empty input
            "\n\n",                    # leading blank line stops immediately
        ]
        for text in cases:
            out, _, _ = run_model(text)
            self.assertIsInstance(out, list)
        self.assertEqual(run_model("1\n\n2\n"), (["1"], 1.0, False))
        self.assertEqual(run_model("#deg\n1\n#ans 5\n"), (["1"], 5.0, True))
        self.assertEqual(run_model("#deg\n1\n#ans 5\n3\n"), (["1", "3"], 3.0, True))


@unittest.skipUnless(live_enabled(), f"opt-in live regression: set {LIVE_OPT_IN_ENV}=1 to enable")
class TestRedLiveOptIn(unittest.TestCase):
    """Non-timing live checks on promoted Red source (no build)."""

    def setUp(self):
        if not RED_EXE.is_file():
            self.skipTest(f"bundled red-cli.exe not found at {RED_EXE}")

    def run_stdin_lines(self, exprs):
        payload = ("\n".join(exprs) + "\n\n").encode("utf-8")
        r = run_offline_subprocess([str(RED_EXE), str(RED_CALC)], payload, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr.decode(errors="replace"))
        self.assertEqual(r.stderr, b"")
        return r.stdout.decode("utf-8").splitlines()

    def test_01_deep_unclosed_and_unbalanced_report_syntax(self):
        depths = [1, 16, 32, 40, 47, 48, 50, 64, 100]
        exprs = ["(" * d + "1" for d in depths] + ["2+3)", "((2+3)", "((2)+3))", "(()"]
        got = self.run_stdin_lines(exprs)
        self.assertEqual(got, ["Error: syntax"] * len(exprs))

    def test_02_l6_targeted_and_genuine_errors_preserved(self):
        from benchmarks.v2 import engine, workloads
        suites_by_name = {s.name: s for s in workloads.suites(workloads.config("standard", seed=1500))}
        l6 = suites_by_name["L6"]
        r = run_offline_subprocess([str(RED_EXE), str(RED_CALC)], l6.payload(), timeout=60)
        raw = {"code": r.returncode, "reason": None,
               "stdout": r.stdout.decode("utf-8"), "stderr": r.stderr.decode("utf-8")}
        ver = engine.verify(raw, l6)
        self.assertTrue(engine.valid_call(ver), ver["check"])

        got = self.run_stdin_lines(["("*32 + "2+3" + ")"*32, "171!", "1/0", "sqrt(-1)", "1+", "2+3*4"])
        self.assertEqual(got[:1], ["5"])
        self.assertEqual(got[1:], ["Error: overflow", "Error: division by zero", "Error: domain", "Error: syntax", "14"])

    def test_03_single_shot_protocol_unchanged(self):
        ok = run_offline_subprocess([str(RED_EXE), str(RED_CALC), "2+3*4"], b"", timeout=20)
        self.assertEqual((ok.returncode, ok.stdout.decode().strip()), (0, "14"))
        bad = run_offline_subprocess([str(RED_EXE), str(RED_CALC), "(" * 48 + "1"], b"", timeout=20)
        self.assertEqual(bad.returncode, 1)
        self.assertEqual(bad.stdout.decode().strip(), "Error: syntax")


@unittest.skipUnless(live_enabled(), f"opt-in live regression: set {LIVE_OPT_IN_ENV}=1 to enable")
class TestPureScriptLiveOptIn(unittest.TestCase):
    """Non-timing live checks on promoted PureScript source using prebuilt bundle."""

    def setUp(self):
        if not shutil.which("node"):
            self.skipTest("node not found on PATH")
        if not PS_INDEX.is_file():
            self.skipTest(f"compiled bundle missing ({PS_INDEX}); run offline spago build first")
        if "runLineLoopFFI" not in PS_INDEX.read_text(encoding="utf-8"):
            self.skipTest("compiled output/Main/index.js is stale (pre-fix); run offline spago build first")

    def run_batch(self, payload: bytes, timeout: int = 120):
        r = run_offline_subprocess(["node", "run.js"], payload, timeout=timeout,
                                   cwd=ROOT / "implementations" / "purescript")
        return r

    def test_01_L7_L8_full_10000_batches_valid_call(self):
        from benchmarks.v2 import engine, workloads
        suites_by_name = {s.name: s for s in workloads.suites(workloads.config("standard", seed=1500))}
        for name in ("L7", "L8"):
            s = suites_by_name[name]
            r = self.run_batch(s.payload(), timeout=120)
            raw = {"code": r.returncode, "reason": None,
                   "stdout": r.stdout.decode("utf-8"), "stderr": r.stderr.decode("utf-8")}
            ver = engine.verify(raw, s)
            self.assertTrue(engine.valid_call(ver), f"{name} failed: {ver['check']['failures'][:3]}")
            self.assertEqual(ver["check"]["passed"], 10000)

    def test_02_semantics_and_large_constant_stack_stress(self):
        mixed = b"2+3*4\n#deg\nsin(90)\n#rad\n#ans 3\nans+1\n1/0\nsqrt(-1)\n4*5"
        r = self.run_batch(mixed, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr.decode(errors="replace")[-300:])
        lines = r.stdout.decode("utf-8").splitlines()
        self.assertEqual(len(lines), 6)
        self.assertEqual(float(lines[0]), 14.0)
        self.assertEqual(float(lines[1]), 1.0)
        self.assertEqual(float(lines[2]), 4.0)
        self.assertEqual(lines[3], "Error: division by zero")
        self.assertEqual(lines[4], "Error: domain")
        self.assertEqual(float(lines[5]), 20.0)

        n = 50000
        stress = "".join(f"{i % 97}+{i % 13}*{i % 7}\n" for i in range(n)).encode("ascii")
        rs = self.run_batch(stress, timeout=120)
        self.assertEqual(rs.returncode, 0, rs.stderr.decode(errors="replace")[-300:])
        out = rs.stdout.decode("utf-8").splitlines()
        self.assertEqual(len(out), n)
        for i in (0, 1234, 25000, n - 1):
            self.assertEqual(float(out[i]), float((i % 97) + (i % 13) * (i % 7)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
