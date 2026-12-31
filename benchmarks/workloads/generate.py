#!/usr/bin/env python3
"""Deterministic benchmark workload generator for Polycalc.

Workload version: ``workloads.v1`` (per-workload schema version ``1.0.0``).
Default seed: ``20261229``.

Every numeric expected value is computed by the independent high-precision
reference (``benchmarks/runner/reference.py``); error cases record the error
kind raised by that reference.  Generation is fully deterministic: the same
``(kind, count, seed)`` always produces byte-identical cases.

Usage
-----
Regenerate the committed default files under ``benchmarks/workloads/v1/``::

    py benchmarks/workloads/generate.py --write-defaults

Generate a larger (or arbitrary) workload on demand::

    py benchmarks/workloads/generate.py --kind mixed --size 100000 --out mixed_100000.json
    py benchmarks/workloads/generate.py --kind trig --size 1000 > trig_1000.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from benchmarks.runner.reference import RefError, evaluate  # noqa: E402

WORKLOAD_VERSION = "workloads.v1"
WORKLOAD_SCHEMA_VERSION = "1.0.0"
GENERATOR_VERSION = "1.0.0"
DEFAULT_SEED = 20261229
SUPPORTED_SIZES = [1, 100, 1000, 10000, 100000, 1000000]
KINDS = ["single", "mixed", "trig", "nested", "precision", "errors"]
DEFAULT_DIR = Path(__file__).resolve().parent / "v1"
DEFAULT_SPECS = [
    ("single", 1),
    ("mixed", 100),
    ("mixed", 1000),
    ("mixed", 10000),
    ("trig", 100),
    ("nested", 100),
    ("precision", 50),
    ("errors", 50),
]
DEFAULT_WORKLOAD_IDS = [
    "single" if kind == "single" and count == 1 else f"{kind}_{count}"
    for kind, count in DEFAULT_SPECS
]
TOLERANCE = 1e-9
ERROR_KINDS = ("syntax", "division by zero", "domain", "overflow")
MAX_ABS = 1e9

# ---------------------------------------------------------------------------
# Reference helper (cached, deterministic)
# ---------------------------------------------------------------------------

_REF_CACHE: dict[tuple[str, str, str], tuple[str, object]] = {}
_REF_CACHE_LIMIT = 400_000


def _ref(expr: str, mode: str | None = None, ans: float | None = None) -> float:
    """Evaluate with the high-precision reference, caching by expression."""
    key = (expr, mode or "rad", repr(ans))
    hit = _REF_CACHE.get(key)
    if hit is not None:
        tag, payload = hit
        if tag == "err":
            raise RefError(str(payload))
        return float(payload)  # type: ignore[arg-type]
    try:
        value = evaluate(expr, mode=mode or "rad", ans=0.0 if ans is None else ans)
    except RefError as exc:
        _REF_CACHE[key] = ("err", exc.kind)
        raise
    if len(_REF_CACHE) >= _REF_CACHE_LIMIT:
        _REF_CACHE.clear()
    _REF_CACHE[key] = ("ok", value)
    return value


def _rng(seed: int, kind: str, count: int) -> random.Random:
    digest = hashlib.sha256(f"{seed}:{kind}:{count}".encode("utf-8")).digest()
    return random.Random(int.from_bytes(digest[:8], "big"))


def _numeric_ok(value: float, min_abs: float = 0.0, max_abs: float = MAX_ABS,
                allow_zero: bool = True) -> bool:
    if not isinstance(value, (int, float)) or not math.isfinite(value):
        return False
    magnitude = abs(float(value))
    if magnitude > max_abs:
        return False
    if magnitude == 0.0:
        return allow_zero
    if magnitude < min_abs:
        return False
    return True


def _try_expr(expr: str, mode: str | None, ans: float | None,
              min_abs: float, max_abs: float, allow_zero: bool) -> float | None:
    try:
        value = _ref(expr, mode, ans)
    except RefError:
        return None
    if not _numeric_ok(value, min_abs, max_abs, allow_zero):
        return None
    return value


def _case(expr: str, expected: float | None = None, mode: str | None = None,
          ans: float | None = None, error: str | None = None) -> dict:
    case: dict = {"expr": expr}
    if mode and mode != "rad":
        case["mode"] = mode
    if ans is not None:
        case["ans"] = ans
    if error is not None:
        case["error"] = error
    else:
        if expected is None:
            raise ValueError(f"missing expected value for {expr!r}")
        case["expected"] = float(expected)
    return case


def _generate_from_builders(rng: random.Random, count: int, builders: list,
                            min_abs: float = 1e-6, max_abs: float = MAX_ABS,
                            allow_zero: bool = True) -> list[dict]:
    """Cycle through builders (deterministically shuffled) and validate via reference."""
    order = list(range(len(builders)))
    rng.shuffle(order)
    cases: list[dict] = []
    for i in range(count):
        builder = builders[order[i % len(order)]]
        last_error = None
        for _ in range(60):
            expr, mode, ans = builder(rng)
            value = _try_expr(expr, mode, ans, min_abs, max_abs, allow_zero)
            if value is not None:
                cases.append(_case(expr, value, mode, ans))
                break
            last_error = expr
        else:  # pragma: no cover - defensive; builders are well-conditioned
            raise RuntimeError(
                f"could not generate a valid case with {builder.__name__} "
                f"(last candidate {last_error!r})"
            )
    return cases


# ---------------------------------------------------------------------------
# Kind: single (simple arithmetic)
# ---------------------------------------------------------------------------

def _single_builders() -> list:
    def add(rng):
        return f"{rng.randint(1, 99)} + {rng.randint(1, 99)}", None, None

    def sub(rng):
        a, b = rng.randint(10, 99), rng.randint(1, 9)
        return f"{a} - {b}", None, None

    def mul(rng):
        return f"{rng.randint(2, 12)} * {rng.randint(2, 12)}", None, None

    def div(rng):
        return f"{rng.randint(2, 99)} / {rng.randint(2, 12)}", None, None

    def precedence(rng):
        return f"{rng.randint(1, 20)} + {rng.randint(2, 9)} * {rng.randint(2, 9)}", None, None

    def parens(rng):
        return f"({rng.randint(1, 12)} + {rng.randint(1, 12)}) * {rng.randint(2, 9)}", None, None

    def mod(rng):
        return f"{rng.randint(10, 99)} mod {rng.randint(2, 9)}", None, None

    return [add, sub, mul, div, precedence, parens, mod]


def _gen_single(rng: random.Random, count: int) -> list[dict]:
    if count == 1:
        expr = "2 + 3 * 4"
        return [_case(expr, _ref(expr))]
    cases = [_case("2 + 3 * 4", _ref("2 + 3 * 4"))]
    if count > 1:
        cases.extend(_generate_from_builders(rng, count - 1, _single_builders(),
                                             min_abs=0.0, max_abs=1e6))
    return cases


# ---------------------------------------------------------------------------
# Kind: mixed
# ---------------------------------------------------------------------------

_DEG_ANGLES = [0, 30, 45, 60, 90, 120, 135, 150, 180, 210, 225, 240, 300, 315, 330, 360]
_DEG_TAN_ANGLES = [0, 30, 45, 60, 120, 135, 150, 180, 210, 225, 240, 300, 315, 330, 360]
_RAD_TAN_ANGLES = ["pi/6", "pi/4", "pi/3", "pi", "5pi/6", "7pi/6", "5pi/4", "4pi/3",
                   "2pi/3", "11pi/6"]
_RAD_ANGLES = ["pi/6", "pi/4", "pi/3", "pi/2", "2pi/3", "3pi/4", "pi", "5pi/6",
               "7pi/6", "5pi/4", "4pi/3", "3pi/2", "5pi/3", "7pi/4", "11pi/6", "2pi"]


def _mixed_builders() -> list:
    def arith(rng):
        a, b, c = rng.randint(1, 20), rng.randint(2, 12), rng.randint(1, 15)
        return f"{a} + {b} * {c}", None, None

    def parens(rng):
        a, b, c = rng.randint(1, 15), rng.randint(1, 15), rng.randint(3, 12)
        d = rng.randint(1, c - 1)
        return f"({a} + {b}) * ({c} - {d})", None, None

    def div(rng):
        a, b, c = rng.randint(1, 50), rng.randint(2, 12), rng.randint(1, 20)
        return f"{a} / {b} + {c}", None, None

    def neg(rng):
        a, b, c = rng.randint(1, 9), rng.randint(2, 12), rng.randint(1, 9)
        return f"-{a} + {b} * {c}", None, None

    def mod(rng):
        return f"{rng.randint(10, 99)} mod {rng.randint(2, 12)}", None, None

    def decimals(rng):
        x = round(rng.uniform(0.1, 40.0), 2)
        y = round(rng.uniform(0.1, 12.0), 2)
        z = round(rng.uniform(0.1, 20.0), 2)
        return f"{x:.2f} * {y:.2f} + {z:.2f}", None, None

    def implicit_const(rng):
        return f"{rng.randint(2, 9)}pi", None, None

    def tau_div(rng):
        return f"tau / {rng.choice([2, 3, 4, 5, 6, 8])}", None, None

    def phi_mul(rng):
        return f"phi * {rng.randint(2, 5)}", None, None

    def e_power(rng):
        return f"e^{rng.randint(2, 4)}", None, None

    def implicit_num_paren(rng):
        a, b, c = rng.randint(2, 9), rng.randint(1, 12), rng.randint(1, 12)
        return f"{a}({b} + {c})", None, None

    def implicit_parens(rng):
        a, b, c, d = (rng.randint(1, 9) for _ in range(4))
        return f"({a} + {b})({c} + {d})", None, None

    def implicit_trig(rng):
        return f"{rng.randint(2, 9)}sin(pi/2)", None, None

    def implicit_e(rng):
        return f"{rng.randint(2, 9)}e + {rng.randint(1, 9)}", None, None

    def sqrt_fn(rng):
        return f"sqrt({rng.randint(2, 200)})", None, None

    def cbrt_fn(rng):
        return f"cbrt({rng.randint(2, 200)})", None, None

    def abs_fn(rng):
        a, b = rng.randint(1, 50), rng.randint(1, 50)
        if a == b:
            b += 7
        return f"abs({a} - {b})", None, None

    def ln_fn(rng):
        return f"ln({rng.randint(2, 50)})", None, None

    def log_fn(rng):
        return f"log({rng.randint(2, 1000)})", None, None

    def log2_fn(rng):
        return f"log2({rng.randint(2, 256)})", None, None

    def exp_fn(rng):
        return f"exp({round(rng.uniform(0.1, 4.0), 2):.2f})", None, None

    def rounding_fn(rng):
        fn = rng.choice(["floor", "ceil", "round"])
        return f"{fn}({round(rng.uniform(0.1, 20.9), 2):.2f}) + {rng.randint(1, 20)}", None, None

    def hyperbolic(rng):
        fn = rng.choice(["sinh", "cosh", "tanh"])
        return f"{fn}({round(rng.uniform(0.1, 2.5), 2):.2f})", None, None

    def inv_hyperbolic(rng):
        fn = rng.choice(["asinh", "acosh", "atanh"])
        if fn == "asinh":
            return f"asinh({round(rng.uniform(-2.5, 2.5), 2):.2f})", None, None
        if fn == "acosh":
            return f"acosh({round(rng.uniform(1.0, 10.0), 2):.2f})", None, None
        x = round(rng.uniform(-0.9, 0.9), 2)
        if abs(x) < 0.05:
            x = 0.25
        return f"atanh({x:.2f})", None, None

    def trig_rad(rng):
        kind = rng.choice(["sin", "cos", "tan", "inv"])
        if kind == "inv":
            fn = rng.choice(["asin", "acos", "atan"])
            x = round(rng.uniform(-1.5, 1.5), 2) if fn == "atan" else round(rng.uniform(-0.95, 0.95), 2)
            return f"{fn}({x:.2f})", None, None
        angle = rng.choice(_RAD_TAN_ANGLES if kind == "tan" else _RAD_ANGLES)
        return f"{kind}({angle})", None, None

    def trig_deg(rng):
        kind = rng.choice(["sin", "cos", "tan", "inv"])
        if kind == "inv":
            fn = rng.choice(["asin", "acos", "atan"])
            x = round(rng.uniform(-1.5, 1.5), 2) if fn == "atan" else round(rng.uniform(-0.95, 0.95), 2)
            return f"{fn}({x:.2f})", "deg", None
        d = rng.choice(_DEG_TAN_ANGLES if kind == "tan" else _DEG_ANGLES)
        return f"{kind}({d})", "deg", None

    def postfix_fact(rng):
        return f"{rng.randint(0, 10)}!", None, None

    def postfix_percent(rng):
        x = rng.choice(["50", "25", "12.5", "75", "100", "200", "5", "150", "33.5", "80"])
        return f"{x}%", None, None

    def postfix_mix(rng):
        return f"{rng.randint(0, 8)}! + {rng.randint(0, 8)}! * 2", None, None

    def postfix_expr(rng):
        a, b = rng.randint(1, 10), rng.randint(1, 10)
        return f"({a} + {b})% * {rng.randint(2, 8)}", None, None

    def power(rng):
        return f"{rng.randint(2, 6)}^{rng.randint(2, 4)}", None, None

    def power_neg(rng):
        return f"{rng.randint(2, 5)}^-{rng.randint(1, 4)} + 1", None, None

    def power_prec(rng):
        return f"-{rng.randint(2, 5)}^{rng.randint(2, 4)} + {rng.randint(1, 20)}", None, None

    def power_nested(rng):
        return ("2^3^2" if rng.random() < 0.5 else "3^2^2"), None, None

    def ans_add(rng):
        ans = rng.choice([1, 2, 5, 10, 42, -3, 3.5, 7.25])
        return f"ans + {rng.randint(1, 20)}", None, ans

    def ans_mul(rng):
        ans = rng.choice([2, 4, 5, 10, 1.5, -2.5, 12])
        return f"ans * {rng.randint(2, 9)}", None, ans

    def ans_trig_deg(rng):
        ans = rng.choice([30, 45, 60, 90, 0, 120, 180])
        return "sin(ans)", "deg", ans

    def ans_sqrt(rng):
        ans = rng.choice([4, 9, 16, 25, 36, 49, 2])
        return "sqrt(ans) + 1", None, ans

    def ans_power(rng):
        ans = rng.choice([2, 3, 4, 5, 0.5, 1.5])
        return "ans^2", None, ans

    def pythagoras(rng):
        return f"sqrt({rng.randint(2, 12)}^2 + {rng.randint(2, 12)}^2)", None, None

    def compound(rng):
        a, b, c = rng.randint(1, 20), rng.randint(1, 20), rng.randint(2, 9)
        d, e, f = rng.randint(1, 12), rng.randint(2, 9), rng.randint(1, 10)
        return f"({a} + {b}) / {c} + {d} * {e} - {f}", None, None

    def abs_sin(rng):
        x = round(rng.uniform(0.1, 1.2), 2)
        return f"abs(sin({x:.2f})) + {rng.randint(1, 5)}", None, None

    def exp_ln(rng):
        return f"exp(ln({rng.randint(2, 30)}))", None, None

    return [
        arith, parens, div, neg, mod, decimals,
        implicit_const, tau_div, phi_mul, e_power,
        implicit_num_paren, implicit_parens, implicit_trig, implicit_e,
        sqrt_fn, cbrt_fn, abs_fn, ln_fn, log_fn, log2_fn, exp_fn, rounding_fn,
        hyperbolic, inv_hyperbolic, trig_rad, trig_deg,
        postfix_fact, postfix_percent, postfix_mix, postfix_expr,
        power, power_neg, power_prec, power_nested,
        ans_add, ans_mul, ans_trig_deg, ans_sqrt, ans_power,
        pythagoras, compound, abs_sin, exp_ln,
    ]


def _gen_mixed(rng: random.Random, count: int) -> list[dict]:
    # min_abs=1e-6 rejects near-zero cancellation noise; exact zeros are allowed.
    return _generate_from_builders(rng, count, _mixed_builders(),
                                   min_abs=1e-6, max_abs=1e8, allow_zero=True)


# ---------------------------------------------------------------------------
# Kind: trig
# ---------------------------------------------------------------------------

def _trig_builders() -> list:
    def rad_sin(rng):
        return f"sin({rng.choice(_RAD_ANGLES)})", None, None

    def rad_cos(rng):
        return f"cos({rng.choice(_RAD_ANGLES)})", None, None

    def rad_tan(rng):
        return f"tan({rng.choice(_RAD_TAN_ANGLES)})", None, None

    def rad_inv(rng):
        fn = rng.choice(["asin", "acos", "atan"])
        if fn == "atan":
            x = rng.choice([-1.5, -1.0, -0.5, 0.25, 0.5, 1.0, 1.5])
        else:
            x = rng.choice([-1.0, -0.75, -0.5, -0.25, 0.0, 0.25, 0.5, 0.75, 1.0])
        return f"{fn}({x})", None, None

    def rad_random(rng):
        fn = rng.choice(["sin", "cos", "tan"])
        if fn == "tan":
            x = round(rng.uniform(0.1, 1.3) if rng.random() < 0.5 else rng.uniform(1.9, 4.4), 2)
        else:
            x = round(rng.uniform(0.1, 6.2), 2)
        return f"{fn}({x:.2f})", None, None

    def deg_sin(rng):
        return f"sin({rng.choice(_DEG_ANGLES)})", "deg", None

    def deg_cos(rng):
        return f"cos({rng.choice(_DEG_ANGLES)})", "deg", None

    def deg_tan(rng):
        return f"tan({rng.choice(_DEG_TAN_ANGLES)})", "deg", None

    def deg_inv(rng):
        fn = rng.choice(["asin", "acos", "atan"])
        if fn == "atan":
            x = rng.choice([-1.5, -1.0, -0.5, 0.25, 0.5, 1.0, 1.5])
        else:
            x = rng.choice([-1.0, -0.75, -0.5, -0.25, 0.0, 0.25, 0.5, 0.75, 1.0])
        return f"{fn}({x})", "deg", None

    def hyperbolic(rng):
        fn = rng.choice(["sinh", "cosh", "tanh"])
        return f"{fn}({round(rng.uniform(0.1, 2.5), 2):.2f})", None, None

    def inv_hyperbolic(rng):
        fn = rng.choice(["asinh", "acosh", "atanh"])
        if fn == "asinh":
            return f"asinh({round(rng.uniform(-2.5, 2.5), 2):.2f})", None, None
        if fn == "acosh":
            return f"acosh({round(rng.uniform(1.0, 10.0), 2):.2f})", None, None
        x = round(rng.uniform(-0.9, 0.9), 2)
        if abs(x) < 0.05:
            x = 0.25
        return f"atanh({x:.2f})", None, None

    return [
        rad_sin, rad_cos, rad_tan, rad_inv, rad_random,
        deg_sin, deg_cos, deg_tan, deg_inv, hyperbolic, inv_hyperbolic,
    ]


def _gen_trig(rng: random.Random, count: int) -> list[dict]:
    # Reject near-zero values (e.g. sin(pi) ~ 1e-16) in the trig workload;
    # exact zeros such as sin(0) / tan(0) are kept.
    return _generate_from_builders(rng, count, _trig_builders(),
                                   min_abs=1e-9, max_abs=1e6, allow_zero=True)


# ---------------------------------------------------------------------------
# Kind: nested
# ---------------------------------------------------------------------------

def _nested_builders() -> list:
    def deep_parens(rng):
        s = str(rng.randint(1, 9))
        depth = rng.randint(5, 9)
        for _ in range(depth):
            op = rng.choice(["+", "-", "*", "/", "+", "-"])
            b = rng.randint(1, 9) if op in ("+", "-") else rng.randint(2, 3)
            s = f"({s} {op} {b})"
        return s, None, None

    def nested_func(rng):
        a, b = rng.randint(2, 15), rng.randint(2, 15)
        if a == b:
            b += 5
        return f"sqrt(abs({a} - {b}) + {rng.randint(1, 10)} * 4)", None, None

    def sqrt_sqrt(rng):
        n = rng.choice([16, 81, 256, 625, 1296, 2401, 4096, 10000])
        return f"sqrt(sqrt({n}))", None, None

    def pythagoras(rng):
        a, b, c = rng.randint(2, 12), rng.randint(2, 12), rng.randint(1, 15)
        d = c + rng.randint(1, 10)
        return f"sqrt(({a} + {b})^2 + ({c} - {d})^2)", None, None

    def trig_nested(rng):
        x = round(rng.uniform(0.1, 1.2), 3) if rng.random() < 0.5 else round(rng.uniform(1.9, 3.0), 3)
        return f"sin(cos({x}))", None, None

    def exp_ln(rng):
        return f"exp(ln({rng.randint(2, 20)}) + ln({rng.randint(2, 20)}))", None, None

    def ln_exp(rng):
        a = round(rng.uniform(0.5, 4.0), 2)
        return f"ln(exp({a:.2f}) + {rng.randint(1, 10)})", None, None

    def frac_power(rng):
        a, b = rng.randint(1, 9), rng.randint(1, 9)
        c, d = rng.randint(2, 12), rng.randint(1, 11)
        if c <= d:
            c, d = d + 1, d
        e, f = rng.randint(1, 9), rng.randint(1, 9)
        return f"((({a} + {b}) * ({c} - {d})) / ({e} + {f}))^2 + {rng.randint(1, 5)}", None, None

    def nested_deg(rng):
        d = rng.choice([15, 30, 45, 60, 75, 105, 120, 135, 150])
        return f"sin(sin({d}))", "deg", None

    return [deep_parens, nested_func, sqrt_sqrt, pythagoras, trig_nested,
            exp_ln, ln_exp, frac_power, nested_deg]


def _gen_nested(rng: random.Random, count: int) -> list[dict]:
    return _generate_from_builders(rng, count, _nested_builders(),
                                   min_abs=1e-4, max_abs=1e8, allow_zero=False)


# ---------------------------------------------------------------------------
# Kind: precision
# ---------------------------------------------------------------------------

PRECISION_CASES: list[tuple[str, str | None]] = [
    ("0.1 + 0.2", None),
    ("0.1 * 3", None),
    ("0.3 - 0.1", None),
    ("0.7 + 0.1", None),
    ("0.1 + 0.2 + 0.3", None),
    ("1 / 3", None),
    ("2 / 3", None),
    ("1 / 7", None),
    ("10 / 3", None),
    ("1e-3 * 1000", None),
    ("1.5e2 + 50", None),
    ("2e-3", None),
    ("2e+3", None),
    (".5 + .25", None),
    ("0.1 * 10", None),
    ("0.2 * 5", None),
    ("0.3 * 10", None),
    ("1.0000001 * 1.0000001", None),
    ("sqrt(2)", None),
    ("sqrt(2) * sqrt(2)", None),
    ("sqrt(3)", None),
    ("sqrt(5)", None),
    ("cbrt(2)", None),
    ("cbrt(27)", None),
    ("2^0.5", None),
    ("2^-3", None),
    ("3^0.5", None),
    ("sin(pi/2)", None),
    ("cos(pi)", None),
    ("sin(pi)", None),
    ("cos(pi/2)", None),
    ("tan(pi/4)", None),
    ("sin(pi/6)", None),
    ("cos(pi/3)", None),
    ("sin(1)", None),
    ("cos(1)", None),
    ("tan(1)", None),
    ("asin(1)", None),
    ("acos(1)", None),
    ("atan(1)", None),
    ("sin(30)", "deg"),
    ("cos(60)", "deg"),
    ("tan(45)", "deg"),
    ("sin(90)", "deg"),
    ("asin(0.5)", "deg"),
    ("acos(0.5)", "deg"),
    ("atan(1)", "deg"),
    ("pi", None),
    ("e", None),
    ("tau", None),
    ("phi", None),
    ("pi * 2", None),
    ("e^1", None),
    ("ln(e)", None),
    ("exp(1)", None),
    ("log(1000)", None),
    ("log2(1024)", None),
    ("log(2)", None),
    ("ln(2)", None),
    ("sinh(1)", None),
    ("cosh(1)", None),
    ("tanh(1)", None),
    ("asinh(1)", None),
    ("acosh(2)", None),
    ("atanh(0.5)", None),
    ("exp(2)", None),
    ("exp(-1)", None),
    ("12.5%", None),
    ("50% * 2", None),
    ("100% - 1", None),
    ("round(2.5)", None),
    ("round(-2.5)", None),
    ("floor(2.9999999999999996)", None),
    ("ceil(0.0000000001)", None),
    ("abs(-0.1 - 0.2)", None),
    ("1 / 3 * 3", None),
    ("sqrt(1e-8)", None),
    ("sqrt(1e8)", None),
    ("ln(exp(3))", None),
    ("exp(ln(7))", None),
]


def _precision_builders() -> list:
    def sqrt_fn(rng):
        return f"sqrt({rng.randint(2, 500)})", None, None

    def ln_fn(rng):
        return f"ln({rng.randint(2, 500)})", None, None

    def log_fn(rng):
        return f"log({rng.randint(2, 5000)})", None, None

    def log2_fn(rng):
        return f"log2({rng.randint(2, 1024)})", None, None

    def exp_fn(rng):
        return f"exp({round(rng.uniform(0.1, 5.0), 2):.2f})", None, None

    def sin_fn(rng):
        return f"sin({round(rng.uniform(0.1, 3.0), 2):.2f})", None, None

    def cos_fn(rng):
        return f"cos({round(rng.uniform(0.1, 3.0), 2):.2f})", None, None

    def sin_deg(rng):
        return f"sin({rng.randint(5, 175)})", "deg", None

    def cos_deg(rng):
        return f"cos({rng.randint(5, 175)})", "deg", None

    def dec_add(rng):
        x = round(rng.uniform(0.01, 99.99), 2)
        y = round(rng.uniform(0.01, 99.99), 2)
        return f"{x:.2f} + {y:.2f}", None, None

    def recip(rng):
        return f"1 / {rng.randint(3, 97)}", None, None

    def percent(rng):
        return f"{round(rng.uniform(0.5, 99.5), 1):.1f}%", None, None

    def mul_dec(rng):
        x = round(rng.uniform(0.01, 20.0), 3)
        return f"{x:.3f} * {rng.randint(2, 12)}", None, None

    return [sqrt_fn, ln_fn, log_fn, log2_fn, exp_fn, sin_fn, cos_fn,
            sin_deg, cos_deg, dec_add, recip, percent, mul_dec]


def _gen_precision(rng: random.Random, count: int) -> list[dict]:
    cases: list[dict] = []
    for expr, mode in PRECISION_CASES[:count]:
        value = _ref(expr, mode)
        if not _numeric_ok(value, 0.0, 1e12, allow_zero=True):
            raise RuntimeError(f"precision case {expr!r} produced invalid value {value!r}")
        cases.append(_case(expr, value, mode))
    extra = count - len(cases)
    if extra > 0:
        cases.extend(_generate_from_builders(rng, extra, _precision_builders(),
                                             min_abs=0.0, max_abs=1e12, allow_zero=True))
    return cases


# ---------------------------------------------------------------------------
# Kind: errors
# ---------------------------------------------------------------------------

def _error_groups() -> dict[str, list[str]]:
    syntax = [
        "2 +",
        "(2 + 3",
        "2 + 3)",
        "2 3",
        "2 + * 3",
        "2 ** 3",
        "foo(2)",
        "x",
        "sqrt(4) extra",
        "1 +",
        "sin()",
        "sin(1, 2)",
        "2 + +",
        "((1)",
        "2..3",
        "sqrt 4",
        "pi(",
        "%",
        "!",
        "2 +",
    ]
    # de-duplicate while preserving order
    syntax = list(dict.fromkeys(syntax))
    div_zero = [
        "1/0",
        "1/(2-2)",
        "5 mod 0",
        "0/0",
        "-3/0",
        "1/(3-3)",
        "7 mod (5-5)",
        "(2+3)/(1-1)",
        "1/(sin(0))",
        "1/(pi - pi)",
    ]
    domain = [
        "sqrt(-1)",
        "ln(0)",
        "ln(-1)",
        "log(0)",
        "log2(-1)",
        "asin(2)",
        "acos(-2)",
        "acosh(0.5)",
        "atanh(1)",
        "atanh(-1)",
        "(-1)!",
        "3.5!",
        "0^-1",
        "atanh(2)",
        "sqrt(-4)",
        "log2(0)",
        "atanh(-2)",
        "asin(-1.5)",
        "2.5!",
    ]
    overflow = [
        "1e308 * 10",
        "exp(1000)",
        "10^400",
        "1e308 + 1e308",
        "exp(710)",
        "1e308 * 2",
        "10^309",
        "2^2000",
        "1e200 * 1e200",
        "exp(800)",
    ]
    return {
        "syntax": syntax,
        "division by zero": div_zero,
        "domain": domain,
        "overflow": overflow,
    }


def _interleave_errors() -> list[tuple[str, str]]:
    groups = _error_groups()
    order = ["syntax", "division by zero", "domain", "overflow"]
    cursors = {k: 0 for k in order}
    result: list[tuple[str, str]] = []
    while True:
        progressed = False
        for kind in order:
            idx = cursors[kind]
            items = groups[kind]
            if idx < len(items):
                result.append((items[idx], kind))
                cursors[kind] = idx + 1
                progressed = True
        if not progressed:
            break
    return result


ERROR_CASES: list[tuple[str, str]] = _interleave_errors()
# Keep the committed errors_50 workload at exactly 50 curated cases.
ERROR_CASES = ERROR_CASES[:50]


def _error_builders() -> list:
    def syn_trailing_op(rng):
        return f"{rng.randint(1, 99)} +", "syntax"

    def syn_unclosed(rng):
        return f"({rng.randint(1, 50)} + {rng.randint(1, 50)}", "syntax"

    def syn_extra_paren(rng):
        return f"{rng.randint(1, 50)} + {rng.randint(1, 50)})", "syntax"

    def syn_two_numbers(rng):
        return f"{rng.randint(1, 99)} {rng.randint(1, 99)}", "syntax"

    def syn_double_star(rng):
        return f"{rng.randint(2, 20)} ** {rng.randint(2, 9)}", "syntax"

    def syn_bad_ops(rng):
        return f"{rng.randint(1, 50)} + * {rng.randint(1, 50)}", "syntax"

    def syn_unknown_func(rng):
        return f"foo{rng.randint(1, 99)}({rng.randint(1, 9)})", "syntax"

    def syn_unknown_ident(rng):
        return f"x{rng.randint(1, 99)} + {rng.randint(1, 9)}", "syntax"

    def syn_missing_paren_call(rng):
        return f"sqrt({rng.randint(2, 99)}", "syntax"

    def syn_two_args(rng):
        return f"sin({rng.randint(1, 9)}, {rng.randint(1, 9)})", "syntax"

    def syn_empty_call(rng):
        return f"cos()", "syntax"

    def syn_trailing_token(rng):
        return f"sqrt({rng.randint(2, 99)}) extra", "syntax"

    def dz_div(rng):
        return f"{rng.randint(1, 99)}/0", "division by zero"

    def dz_paren(rng):
        a = rng.randint(2, 30)
        return f"{rng.randint(1, 99)}/({a} - {a})", "division by zero"

    def dz_mod(rng):
        return f"{rng.randint(1, 99)} mod 0", "division by zero"

    def dz_mul_zero(rng):
        return f"{rng.randint(1, 99)}/({rng.randint(2, 20)} * 0)", "division by zero"

    def dom_sqrt(rng):
        return f"sqrt(-{rng.randint(1, 99)})", "domain"

    def dom_ln(rng):
        return f"ln(-{rng.randint(1, 99)})", "domain"

    def dom_log2(rng):
        return f"log2(-{rng.randint(1, 99)})", "domain"

    def dom_asin(rng):
        return f"asin({round(rng.uniform(1.1, 9.9), 2):.2f})", "domain"

    def dom_acos(rng):
        return f"acos(-{round(rng.uniform(1.1, 9.9), 2):.2f})", "domain"

    def dom_acosh(rng):
        return f"acosh({round(rng.uniform(0.1, 0.9), 2):.2f})", "domain"

    def dom_atanh(rng):
        x = rng.choice([1.5, -1.5, 2.0, -2.0, 3.0])
        return f"atanh({x})", "domain"

    def dom_fact_neg(rng):
        return f"(-{rng.randint(1, 9)})!", "domain"

    def dom_fact_frac(rng):
        return f"{rng.randint(1, 9)}.5!", "domain"

    def dom_zero_neg_power(rng):
        return f"0^-{rng.randint(1, 9)}", "domain"

    def dom_atanh_out(rng):
        return f"atanh({rng.choice([2, -2, 3, -3, 4.5, -4.5])})", "domain"

    def ovf_mul(rng):
        return f"1e308 * {rng.randint(2, 10)}", "overflow"

    def ovf_exp(rng):
        return f"exp({rng.randint(800, 2000)})", "overflow"

    def ovf_pow10(rng):
        return f"10^{rng.randint(309, 1000)}", "overflow"

    def ovf_pow(rng):
        return f"{rng.randint(2, 10)}^2000", "overflow"

    def ovf_big_mul(rng):
        a = rng.randint(200, 308)
        return f"1e{a} * 1e{a}", "overflow"

    return [
        syn_trailing_op, syn_unclosed, syn_extra_paren, syn_two_numbers,
        syn_double_star, syn_bad_ops, syn_unknown_func, syn_unknown_ident,
        syn_missing_paren_call, syn_two_args, syn_empty_call, syn_trailing_token,
        dz_div, dz_paren, dz_mod, dz_mul_zero,
        dom_sqrt, dom_ln, dom_log2, dom_asin, dom_acos, dom_acosh, dom_atanh,
        dom_fact_neg, dom_fact_frac, dom_zero_neg_power, dom_atanh_out,
        ovf_mul, ovf_exp, ovf_pow10, ovf_pow, ovf_big_mul,
    ]


def _expect_error(expr: str, mode: str | None = None, ans: float | None = None) -> str:
    try:
        value = _ref(expr, mode, ans)
    except RefError as exc:
        return exc.kind
    raise AssertionError(f"expected an error for {expr!r}, got {value!r}")


def _gen_errors(rng: random.Random, count: int) -> list[dict]:
    cases: list[dict] = []
    for expr, intended in ERROR_CASES[:count]:
        kind = _expect_error(expr)
        if kind != intended:
            raise RuntimeError(
                f"error case {expr!r}: reference raised {kind!r}, expected {intended!r}"
            )
        cases.append(_case(expr, error=kind))
    extra = count - len(cases)
    if extra > 0:
        builders = _error_builders()
        for i in range(extra):
            builder = builders[i % len(builders)]
            for _ in range(80):
                expr, intended = builder(rng)
                try:
                    kind = _expect_error(expr)
                except AssertionError:
                    continue
                if kind == intended:
                    cases.append(_case(expr, error=kind))
                    break
            else:  # pragma: no cover - defensive
                raise RuntimeError(f"could not generate error case with {builder.__name__}")
    return cases


# ---------------------------------------------------------------------------
# Workload assembly
# ---------------------------------------------------------------------------

_GENERATORS = {
    "single": _gen_single,
    "mixed": _gen_mixed,
    "trig": _gen_trig,
    "nested": _gen_nested,
    "precision": _gen_precision,
    "errors": _gen_errors,
}


def _default_workload_id(kind: str, count: int) -> str:
    if kind == "single" and count == 1:
        return "single"
    return f"{kind}_{count}"


def _validate_cases(cases: list[dict]) -> None:
    for case in cases:
        expr = case["expr"]
        if not isinstance(expr, str) or not expr:
            raise ValueError(f"invalid empty expression in case {case!r}")
        if "\n" in expr or "\r" in expr:
            raise ValueError(f"expression must be single-line: {expr!r}")
        if expr.startswith("#"):
            raise ValueError(f"expression must not start with '#': {expr!r}")
        if "error" in case:
            if case["error"] not in ERROR_KINDS:
                raise ValueError(f"invalid error kind {case['error']!r} in {case!r}")
        else:
            value = case["expected"]
            if not isinstance(value, (int, float)) or not math.isfinite(float(value)):
                raise ValueError(f"invalid expected value in {case!r}")


def generate_workload(kind: str, count: int, seed: int = DEFAULT_SEED,
                      workload_id: str | None = None) -> dict:
    """Generate a deterministic workload dictionary."""
    if kind not in _GENERATORS:
        raise ValueError(f"unknown workload kind {kind!r}; expected one of {KINDS}")
    if not isinstance(count, int) or count < 1:
        raise ValueError("count must be a positive integer")
    rng = _rng(seed, kind, count)
    cases = _GENERATORS[kind](rng, count)
    if len(cases) != count:
        raise RuntimeError(f"generator produced {len(cases)} cases, expected {count}")
    width = max(4, len(str(count)))
    final_cases = []
    for i, case in enumerate(cases):
        final_cases.append({"id": f"{kind}-{i + 1:0{width}d}", **case})
    _validate_cases(final_cases)
    wid = workload_id or _default_workload_id(kind, count)
    return {
        "workload_id": wid,
        "version": WORKLOAD_SCHEMA_VERSION,
        "kind": kind,
        "seed": seed,
        "count": count,
        "cases": final_cases,
    }


def dumps_workload(workload: dict) -> str:
    """Serialize a workload with one compact case per line (stable ordering)."""
    lines = ["{"]
    for key in ("workload_id", "version", "kind", "seed", "count"):
        lines.append(f"  {json.dumps(key)}: {json.dumps(workload[key], ensure_ascii=False)},")
    lines.append('  "cases": [')
    cases = workload["cases"]
    for i, case in enumerate(cases):
        comma = "," if i + 1 < len(cases) else ""
        lines.append("    " + json.dumps(case, ensure_ascii=False, separators=(",", ":")) + comma)
    lines.append("  ]")
    lines.append("}")
    return "\n".join(lines) + "\n"


def write_defaults(out_dir: Path = DEFAULT_DIR, seed: int = DEFAULT_SEED,
                   quiet: bool = False) -> dict:
    """Generate all committed default workloads plus manifest.json."""
    out_dir.mkdir(parents=True, exist_ok=True)
    files_meta = []
    for kind, count in DEFAULT_SPECS:
        workload = generate_workload(kind, count, seed=seed)
        text = dumps_workload(workload)
        filename = f"{workload['workload_id']}.json"
        path = out_dir / filename
        path.write_text(text, encoding="utf-8", newline="\n")
        digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
        files_meta.append({
            "workload_id": workload["workload_id"],
            "kind": kind,
            "count": count,
            "path": filename,
            "sha256": digest,
        })
        if not quiet:
            print(f"wrote {path.relative_to(ROOT)} ({count} cases, {len(text)} bytes)")
    manifest = {
        "version": WORKLOAD_VERSION,
        "schema_version": WORKLOAD_SCHEMA_VERSION,
        "generator": "benchmarks/workloads/generate.py",
        "generator_version": GENERATOR_VERSION,
        "reference": "benchmarks/runner/reference.py",
        "seed": seed,
        "tolerance": TOLERANCE,
        "supported_kinds": KINDS,
        "supported_sizes": SUPPORTED_SIZES,
        "default_workloads": DEFAULT_WORKLOAD_IDS,
        "files": files_meta,
        "determinism": "Same (kind, count, seed) produces byte-identical cases; "
                       "expected values are computed by the high-precision reference.",
        "notes": "Committed files use seed 20261229. Generate larger workloads on "
                 "demand with --kind and --size/--count.",
    }
    manifest_path = out_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
                             encoding="utf-8", newline="\n")
    if not quiet:
        print(f"wrote {manifest_path.relative_to(ROOT)}")
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Generate deterministic Polycalc benchmark workloads (workloads.v1)."
    )
    parser.add_argument("--kind", choices=KINDS, help="workload kind to generate on demand")
    parser.add_argument("--count", "--size", dest="count", type=int,
                        help="number of cases to generate (alias: --size)")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED,
                        help=f"deterministic seed (default {DEFAULT_SEED})")
    parser.add_argument("--out", type=Path,
                        help="output path for on-demand generation (default: stdout)")
    parser.add_argument("--id", dest="workload_id",
                        help="override workload_id for on-demand generation")
    parser.add_argument("--write-defaults", action="store_true",
                        help="regenerate benchmarks/workloads/v1/*.json and manifest.json")
    parser.add_argument("--quiet", action="store_true", help="suppress progress messages")
    args = parser.parse_args(argv)

    if args.write_defaults or (args.kind is None and args.count is None):
        if args.kind is not None or args.count is not None:
            parser.error("--write-defaults cannot be combined with --kind/--count")
        write_defaults(seed=args.seed, quiet=args.quiet)
        return 0

    if args.kind is None:
        parser.error("--kind is required with --count/--size")
    if args.count is None:
        parser.error("--count/--size is required with --kind (e.g. --size 100000)")
    if args.count not in SUPPORTED_SIZES and not args.quiet:
        print(f"note: size {args.count} is not in the standard list {SUPPORTED_SIZES}; "
              "generating anyway", file=sys.stderr)

    workload = generate_workload(args.kind, args.count, seed=args.seed,
                                 workload_id=args.workload_id)
    text = dumps_workload(workload)
    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8", newline="\n")
        if not args.quiet:
            print(f"wrote {args.out} ({args.count} cases, {len(text)} bytes)", file=sys.stderr)
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
