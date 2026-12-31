"""Deterministic random test-case generator for Polycalc.

Expected values are computed with the independent high-precision reference
evaluator in ``benchmarks.runner.reference``.
"""
from __future__ import annotations

import math
import os
import random
import sys

try:
    from benchmarks.runner.reference import RefError, evaluate
except ImportError:  # pragma: no cover - allow direct execution / odd sys.path
    _ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if _ROOT not in sys.path:
        sys.path.insert(0, _ROOT)
    from benchmarks.runner.reference import RefError, evaluate

# ---------------------------------------------------------------------------
# Static data
# ---------------------------------------------------------------------------

_DEG_ANGLES = [
    "15", "20", "25", "30", "35", "40", "45", "50", "55", "60", "65", "70",
    "75", "100", "105", "110", "115", "120", "125", "130", "135", "140",
    "145", "150", "155", "160", "165", "200", "210", "220", "225", "230",
    "240", "250", "255", "260", "300", "310", "315", "320", "330", "340",
    "350", "-30", "-45", "-60", "-120", "-135", "-150", "-210", "-315",
]

_RAD_TRIG_ARGS = [
    "0.25", "0.3", "0.5", "0.7", "0.75", "1", "1.2", "1.5", "2", "2.5",
    "3", "-0.25", "-0.5", "-0.75", "-1", "-1.2", "-1.5", "-2", "-2.5",
]

_SIN_PI = [
    "pi/6", "pi/4", "pi/3", "pi/2", "2pi/3", "3pi/4", "5pi/6",
    "7pi/6", "5pi/4", "4pi/3", "3pi/2", "5pi/3", "7pi/4",
]
_COS_PI = [
    "pi/6", "pi/4", "pi/3", "2pi/3", "3pi/4", "5pi/6", "pi",
    "7pi/6", "5pi/4", "4pi/3", "5pi/3", "7pi/4",
]
_TAN_PI = [
    "pi/6", "pi/4", "pi/3", "2pi/3", "3pi/4", "5pi/6",
    "7pi/6", "5pi/4", "4pi/3", "5pi/3", "7pi/4",
]

_INV_TRIG_ARGS = [
    "-0.9", "-0.75", "-0.5", "-0.25", "0.25", "0.5", "0.75", "0.9",
]

_ATAN_ARGS = ["-3", "-2", "-1", "-0.5", "-0.25", "0.25", "0.5", "1", "1.5", "2", "3"]

# Error cases: (expression, expected kind)
_ERROR_CASES = [
    # syntax
    ("2 +", "syntax"),
    ("(2 + 3", "syntax"),
    ("2 + 3)", "syntax"),
    ("2 3", "syntax"),
    ("2 + * 3", "syntax"),
    ("2 ** 3", "syntax"),
    ("foo(2)", "syntax"),
    ("x + 1", "syntax"),
    ("sqrt(4) extra", "syntax"),
    ("sin 30", "syntax"),
    ("2 ^", "syntax"),
    ("(1 + 2)) * 3", "syntax"),
    # division by zero
    ("1 / 0", "division by zero"),
    ("(3 + 4) / (5 - 5)", "division by zero"),
    ("2 / (3 * 0)", "division by zero"),
    ("7 mod 0", "division by zero"),
    ("(10 - 10) mod 3", "division by zero"),
    ("sqrt(4) / (2 - 2)", "division by zero"),
    ("5 / (1 - 1) + 2", "division by zero"),
    # domain
    ("sqrt(-4)", "domain"),
    ("ln(0)", "domain"),
    ("ln(-2)", "domain"),
    ("log(0)", "domain"),
    ("log2(-3)", "domain"),
    ("asin(2)", "domain"),
    ("acos(-1.5)", "domain"),
    ("acosh(0.5)", "domain"),
    ("atanh(1)", "domain"),
    ("atanh(-1)", "domain"),
    ("(-2)!", "domain"),
    ("3.5!", "domain"),
    ("0 ^ -2", "domain"),
    ("(-2) ^ 0.5", "domain"),
    ("(-8) ^ (1/3)", "domain"),
    ("(-3.5)!", "domain"),
]

# ---------------------------------------------------------------------------
# Category generators.  Each returns (expr, mode_or_None, ans_or_None).
# ---------------------------------------------------------------------------

def _gen_arithmetic(rng: random.Random):
    if rng.random() < 0.10:
        # Exercise the ans constant occasionally
        a = rng.randint(1, 50)
        b = rng.randint(1, 30)
        ans_val = rng.randint(1, 40)
        expr = rng.choice([f"ans + {a}", f"ans * {b}", f"{a} - ans", f"2 * ans + {a}"])
        return expr, None, float(ans_val)

    op = rng.choice(["+", "-", "*", "/", "mod"])
    if rng.random() < 0.35:
        a = f"{rng.randint(1, 60)}.{rng.randint(1, 99):02d}"
        b = f"{rng.randint(1, 30)}.{rng.randint(1, 99):02d}"
    else:
        a = str(rng.randint(1, 200))
        b = str(rng.randint(1, 50))

    if op == "+":
        return f"{a} + {b}", None, None
    if op == "-":
        return f"{a} - {b}", None, None
    if op == "*":
        return f"{a} * {b}", None, None
    if op == "/":
        return f"{a} / {b}", None, None
    if rng.random() < 0.3:
        return f"-{a} mod {b}", None, None
    return f"{a} mod {b}", None, None


def _gen_precedence(rng: random.Random):
    a, b, c, d = (rng.randint(1, 30) for _ in range(4))
    t = rng.randrange(13)
    if t == 0:
        return f"{a} + {b} * {c}", None, None
    if t == 1:
        return f"({a} + {b}) * {c}", None, None
    if t == 2:
        return f"{a} * {b} + {c} * {d}", None, None
    if t == 3:
        return f"{a} - {b} - {c}", None, None
    if t == 4:
        return f"{a} / {b} / {c}", None, None
    if t == 5:
        return f"{a} + {b} * {c} ^ 2", None, None
    if t == 6:
        # Ensure denominator is nonzero
        while d == c:
            d = rng.randint(1, 20)
        return f"({a} + {b}) / ({c} - {d})", None, None
    if t == 7:
        return f"{a} * ({b} + {c}) - {d}", None, None
    if t == 8:
        return f"{a} ^ 2 + {b} * {c}", None, None
    if t == 9:
        base = rng.randint(2, 3)
        p1 = rng.randint(2, 3)
        p2 = rng.randint(1, 2)
        return f"{base} ^ {p1} ^ {p2}", None, None
    if t == 10:
        x = rng.randint(2, 10)
        y = rng.randint(1, 100)
        return f"-{x} ^ 2 + {y}", None, None
    if t == 11:
        x = rng.randint(2, 10)
        p = rng.choice([2, 3])
        return f"(-{x}) ^ {p}", None, None
    # t == 12
    return f"{a} / {b} + {c} mod {d}", None, None


def _gen_unary(rng: random.Random):
    a = rng.randint(1, 30)
    b = rng.randint(1, 30)
    t = rng.randrange(12)
    if t == 0:
        return f"-{a}", None, None
    if t == 1:
        return f"+{a}", None, None
    if t == 2:
        return f"--{a}", None, None
    if t == 3:
        return f"+-{a}", None, None
    if t == 4:
        return f"-{rng.randint(1, 50)}.{rng.randint(1, 99):02d}", None, None
    if t == 5:
        return f"-({a} + {b})", None, None
    if t == 6:
        return f"2 + -{a}", None, None
    if t == 7:
        return f"{a} - -{b}", None, None
    if t == 8:
        return f"-{a} * -{b}", None, None
    if t == 9:
        return f"-{a} ^ 2", None, None
    if t == 10:
        return f"(-{a}) ^ 3", None, None
    return f"-sqrt({a})", None, None


def _gen_postfix(rng: random.Random):
    if rng.random() < 0.5:
        # Factorial (keep <= 12! to stay well below 1e12)
        t = rng.randrange(4)
        if t == 0:
            return f"{rng.randint(0, 12)}!", None, None
        if t == 1:
            a = rng.randint(1, 5)
            b = rng.randint(1, 10 - a)
            return f"({a} + {b})!", None, None
        if t == 2:
            n = rng.randint(2, 4)
            return f"2 ^ {n}!", None, None
        n = rng.randint(1, 10)
        m = rng.randint(1, 50)
        return f"{n}! + {m}", None, None
    # Percent
    t = rng.randrange(6)
    a = rng.randint(1, 500)
    if t == 0:
        return f"{a}%", None, None
    if t == 1:
        return f"{rng.randint(1, 200)}.{rng.randint(1, 99):02d}%", None, None
    if t == 2:
        return f"{rng.randint(1, 200)} * {rng.randint(1, 100)}%", None, None
    if t == 3:
        return f"({rng.randint(1, 100)} + {rng.randint(1, 100)})%", None, None
    if t == 4:
        return f"{rng.randint(1, 300)} + {rng.randint(1, 100)}%", None, None
    return f"{rng.randint(1, 500)}%%", None, None


def _gen_function(rng: random.Random):
    name = rng.choice([
        "sqrt", "cbrt", "abs", "ln", "log", "log2", "exp",
        "floor", "ceil", "round",
    ])
    if name == "sqrt":
        if rng.random() < 0.5:
            k = rng.randint(1, 20)
            arg = str(k * k)
        else:
            arg = str(rng.randint(1, 400))
        return f"sqrt({arg})", None, None
    if name == "cbrt":
        if rng.random() < 0.5:
            k = rng.randint(-10, 10)
            if k == 0:
                k = 3
            arg = str(k * k * k)
        else:
            arg = str(rng.randint(-500, 500) or 7)
        return f"cbrt({arg})", None, None
    if name == "abs":
        if rng.random() < 0.5:
            return f"abs(-{rng.randint(1, 500)})", None, None
        return f"abs({rng.randint(1, 99)}.{rng.randint(1, 99):02d})", None, None
    if name == "ln":
        choice = rng.randrange(3)
        if choice == 0:
            arg = str(rng.randint(2, 500))
        elif choice == 1:
            arg = f"0.{rng.randint(1, 99):02d}"
        else:
            arg = f"{rng.randint(1, 99)}.{rng.randint(1, 99):02d}"
        return f"ln({arg})", None, None
    if name == "log":
        if rng.random() < 0.5:
            arg = rng.choice(["10", "100", "1000", "0.1", "0.01", "10000"])
        else:
            arg = str(rng.randint(2, 999))
        return f"log({arg})", None, None
    if name == "log2":
        if rng.random() < 0.6:
            arg = rng.choice([
                "2", "4", "8", "16", "32", "64", "128", "256", "512", "1024",
                "0.5", "0.25",
            ])
        else:
            arg = str(rng.randint(2, 1000))
        return f"log2({arg})", None, None
    if name == "exp":
        sign = rng.choice(["", "-"])
        whole = rng.randint(0, 3)
        frac = rng.randint(0, 99)
        arg = f"{sign}{whole}.{frac:02d}"
        return f"exp({arg})", None, None
    # floor / ceil / round
    if name == "round" and rng.random() < 0.4:
        whole = rng.randint(-50, 50)
        arg = f"{whole}.5"
    else:
        whole = rng.randint(-99, 99)
        frac = rng.randint(1, 99)
        arg = f"{whole}.{frac:02d}"
    return f"{name}({arg})", None, None


def _gen_trig(rng: random.Random):
    deg = rng.random() < 0.5
    mode = "deg" if deg else None
    if deg:
        t = rng.randrange(10)
        if t < 4:
            fn = rng.choice(["sin", "cos", "tan"])
            angle = rng.choice(_DEG_ANGLES)
            return f"{fn}({angle})", mode, None
        if t < 8:
            fn = rng.choice(["asin", "acos", "atan"])
            if fn == "atan":
                arg = rng.choice(_ATAN_ARGS)
            elif fn == "asin" and rng.random() < 0.2:
                arg = rng.choice(["1", "-1"])
            elif fn == "acos" and rng.random() < 0.2:
                arg = "0"
            else:
                arg = rng.choice(_INV_TRIG_ARGS)
            return f"{fn}({arg})", mode, None
        if t == 8:
            a = rng.choice(_DEG_ANGLES)
            b = rng.choice(_DEG_ANGLES)
            return f"sin({a}) + cos({b})", mode, None
        k = rng.randint(2, 5)
        a = rng.choice(_DEG_ANGLES)
        return f"{k} * sin({a})", mode, None

    t = rng.randrange(10)
    if t < 4:
        fn = rng.choice(["sin", "cos", "tan"])
        arg = rng.choice(_RAD_TRIG_ARGS)
        return f"{fn}({arg})", mode, None
    if t < 7:
        fn = rng.choice(["sin", "cos", "tan"])
        if fn == "sin":
            arg = rng.choice(_SIN_PI)
        elif fn == "cos":
            arg = rng.choice(_COS_PI)
        else:
            arg = rng.choice(_TAN_PI)
        return f"{fn}({arg})", mode, None
    if t < 9:
        fn = rng.choice(["asin", "acos", "atan"])
        if fn == "atan":
            arg = rng.choice(_ATAN_ARGS)
        elif fn == "asin" and rng.random() < 0.2:
            arg = rng.choice(["1", "-1"])
        elif fn == "acos" and rng.random() < 0.2:
            arg = "0"
        else:
            arg = rng.choice(_INV_TRIG_ARGS)
        return f"{fn}({arg})", mode, None
    k = rng.randint(2, 5)
    arg = rng.choice(_RAD_TRIG_ARGS)
    return f"{k} * sin({arg})", mode, None


def _gen_constant(rng: random.Random):
    k = rng.randint(2, 9)
    m = rng.randint(1, 5)
    templates = [
        "pi",
        "e",
        "tau",
        "phi",
        f"{k}pi",
        f"{k}e",
        f"{k} * pi",
        f"pi / {k}",
        f"tau / {k}",
        f"phi ^ {rng.choice([2, 3])}",
        f"e ^ {rng.randint(2, 4)}",
        f"sqrt({rng.choice([2, 3, 5, 7])})",
        f"{k} + pi",
        f"pi * {k} / {m}",
        f"2pi + {k}",
        f"e * {k}",
        f"pi({k})",
        f"{k}(pi)",
        f"tau - pi",
    ]
    return rng.choice(templates), None, None


def _gen_nested(rng: random.Random):
    def atom() -> str:
        return rng.choice([
            str(rng.randint(1, 9)),
            str(rng.randint(2, 12)),
            "pi",
            "e",
            "sqrt(2)",
            "sqrt(3)",
            f"abs(-{rng.randint(1, 9)})",
            f"{rng.randint(1, 5)}.{rng.randint(1, 9)}",
        ])

    def build(depth: int) -> str:
        if depth <= 0:
            return atom()
        t = rng.randrange(5)
        if t == 0:
            return f"({build(depth - 1)} + {build(depth - 1)})"
        if t == 1:
            return f"({build(depth - 1)} * {build(depth - 1)})"
        if t == 2:
            return f"({build(depth - 1)} - {build(depth - 1)})"
        if t == 3:
            return f"({build(depth - 1)} / {build(depth - 1)})"
        return f"sqrt(abs({build(depth - 1)}) + 1)"

    depth = 2 if rng.random() < 0.7 else 3
    return build(depth), None, None


def _gen_precision(rng: random.Random):
    a = rng.randint(1, 50)
    b = rng.randint(1, 20)
    c = rng.randint(2, 9)
    t = rng.randrange(10)
    if t == 0:
        return "pi * e", None, None
    if t == 1:
        p = rng.choice([2, 3, 5, 7, 11, 13])
        return f"sqrt({p}) * {a}", None, None
    if t == 2:
        return f"ln({rng.randint(2, 50)}) * {b}", None, None
    if t == 3:
        return f"e ^ {rng.choice([2, 3, 4, 5])} / {b}", None, None
    if t == 4:
        x = rng.choice(_RAD_TRIG_ARGS)
        y = rng.choice(_RAD_TRIG_ARGS)
        return f"sin({x}) + cos({y})", None, None
    if t == 5:
        return (
            f"({rng.randint(1, 50)}.{rng.randint(1, 99):02d} * "
            f"{rng.randint(1, 20)}.{rng.randint(1, 99):02d}) / {c}",
            None,
            None,
        )
    if t == 6:
        return (
            f"log({rng.choice([10, 100, 1000])}) + "
            f"log2({rng.choice([8, 16, 32, 64])})",
            None,
            None,
        )
    if t == 7:
        return f"phi ^ {rng.randint(2, 5)}", None, None
    if t == 8:
        return f"exp({rng.randint(1, 4)}) - {a}", None, None
    return f"({a} / {b}) ^ 2 * pi", None, None


_GENERATORS = {
    "arithmetic": _gen_arithmetic,
    "precedence": _gen_precedence,
    "unary": _gen_unary,
    "postfix": _gen_postfix,
    "functions": _gen_function,
    "trig": _gen_trig,
    "constants": _gen_constant,
    "nested": _gen_nested,
    "precision": _gen_precision,
}

_CATEGORIES = [
    "arithmetic",
    "precedence",
    "unary",
    "postfix",
    "functions",
    "trig",
    "constants",
    "nested",
]


# ---------------------------------------------------------------------------
# Case builders
# ---------------------------------------------------------------------------

def _make_numeric_case(rng: random.Random, cid: str, gen) -> dict:
    for _ in range(500):
        expr, mode, ans = gen(rng)
        try:
            value = evaluate(
                expr,
                mode=mode if mode is not None else "rad",
                ans=ans if ans is not None else 0.0,
            )
        except RefError:
            continue
        if not math.isfinite(value):
            continue
        magnitude = abs(value)
        # Keep expected values in a well-conditioned range
        if magnitude < 1e-4 or magnitude > 1e12:
            continue
        case = {"id": cid, "expr": expr, "expected": float(value)}
        if mode == "deg":
            case["mode"] = "deg"
        if ans is not None:
            case["ans"] = ans
        return case
    # Deterministic fallback (should never be reached in practice)
    return {"id": cid, "expr": "1 + 1", "expected": 2.0}


def _make_error_case(rng: random.Random, cid: str) -> dict:
    for _ in range(200):
        expr, expected_kind = rng.choice(_ERROR_CASES)
        try:
            evaluate(expr)
        except RefError as exc:
            if exc.kind == expected_kind:
                return {"id": cid, "expr": expr, "error": exc.kind}
            continue
        # If it did not raise, try another candidate
    return {"id": cid, "expr": "1 / 0", "error": "division by zero"}


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def generate_cases(n: int, seed: int = 20261229) -> list[dict]:
    """Generate *n* deterministic valid calculator test cases."""
    if n <= 0:
        return []
    rng = random.Random(seed)
    err_count = int(round(n * 0.10))
    non_err = n - err_count

    base = _CATEGORIES * (non_err // len(_CATEGORIES))
    base += _CATEGORIES[: non_err % len(_CATEGORIES)]
    labels = base + ["error"] * err_count
    rng.shuffle(labels)

    cases = []
    for i, label in enumerate(labels):
        cid = f"rand-{seed}-{i}"
        if label == "error":
            cases.append(_make_error_case(rng, cid))
        else:
            cases.append(_make_numeric_case(rng, cid, _GENERATORS[label]))
    return cases


def generate_workload_cases(kind: str, count: int, seed: int = 20261229) -> list[dict]:
    """Generate workload cases of a single *kind*.

    Supported kinds: ``mixed``, ``trig``, ``nested``, ``precision``,
    ``errors``, plus any individual category name (``arithmetic``,
    ``precedence``, ``unary``, ``postfix``, ``functions``, ``constants``).
    """
    if count <= 0:
        return []
    if kind == "mixed":
        return generate_cases(count, seed)
    rng = random.Random(seed)
    cases = []
    if kind in ("errors", "error"):
        for i in range(count):
            cid = f"rand-{seed}-{i}"
            cases.append(_make_error_case(rng, cid))
        return cases
    gen = _GENERATORS.get(kind)
    if gen is None:
        raise ValueError(f"unknown workload kind: {kind!r}")
    for i in range(count):
        cid = f"rand-{seed}-{i}"
        cases.append(_make_numeric_case(rng, cid, gen))
    return cases


__all__ = ["generate_cases", "generate_workload_cases"]
