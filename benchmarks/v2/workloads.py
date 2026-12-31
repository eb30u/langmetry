"""Versioned stdin cases. No calculator imports or runtime probes."""

import hashlib
import json
import math
import random
import re
from dataclasses import dataclass
from io import StringIO
from itertools import cycle, islice, zip_longest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SIZES = (100, 1000, 10000, 100000, 1000000)
VERSION = "stdin/2.0"
# mode: min launches, repeats, warmup, timeout seconds, levels, batch size
MODES = {
    "smoke": (1, 1, 0, 10, [1], 100),
    "dev": (5, 2, 1, 20, [1, 2, 3, 6, 7], 1000),
    "standard": (30, 5, 3, 60, list(range(1, 9)), 10000),
    "official": (60, 10, 5, 120, list(range(1, 9)), 100000),
    "stress": (50, 10, 5, 600, [7, 8], 1000000),
    "custom": (10, 3, 2, 30, [1, 7], 1000),
}


def config(mode, **kwargs):
    c = dict(
        zip(("samples", "repeats", "warmup", "timeout", "levels", "size"), MODES[mode])
    )
    c.update(mode=mode, seed=1500, precision=0.0, counters=False)
    if set(kwargs) - set(c) - {"maximum"}:
        raise ValueError("unknown configuration field")
    c.update({k: v for k, v in kwargs.items() if v is not None})
    c.setdefault("maximum", c["samples"])
    if type(c["counters"]) is not bool or type(c["seed"]) is not int:
        raise ValueError("invalid counter or seed option")
    if any(
        type(c[k]) is not int or c[k] < int(k != "warmup")
        for k in ("samples", "maximum", "repeats", "warmup", "timeout")
    ):
        raise ValueError("invalid count or timeout")
    if (
        c["maximum"] < c["samples"]
        or not 0 <= c["precision"] < 1
        or c["size"] not in SIZES
    ):
        raise ValueError("invalid sampling or size")
    if (
        not c["levels"]
        or len(set(c["levels"])) != len(c["levels"])
        or not set(c["levels"]) <= LEVELS.keys()
    ):
        raise ValueError("unknown or duplicate levels")
    return c


# Each pair contains an input (including any directives) and one exact oracle.
BASE = {
    1: [("2+3", 5), ("81/9", 9), ("12-19", -7), ("7*8", 56)],
    2: [("2+3*4", 14), ("2^3^2", 512), ("(8-3)*2", 10)],
    3: [("sqrt(81)+cos(0)", 10), ("sin(pi/2)", 1), ("log(100)", 2), ("ln(e)", 1)],
    4: [("(" * 32 + "2+3" + ")" * 32, 5), ("sqrt((2+(3*(4-1)))^2)", 11)],
    5: [
        ("0.1+0.2-0.3", 0),
        ("1e-8*1e8", 1),
        ("sqrt(2)^2", 2),
        ("1/(1+1e-8)", 0.9999999900000001),
    ],
    6: [
        ("1/0", "division by zero"),
        ("sqrt(-1)", "domain"),
        ("2 3", "syntax"),
        ("(" * 48 + "1", "syntax"),
    ],
}


def random_cases(seed):
    rng = random.Random(seed)
    for _ in range(32):
        a, b, c = (rng.randrange(1, 1000) for _ in range(3))
        yield f"{a}+{b}*{c}", a + b * c


def properties(seed):
    for expr, value in random_cases(seed):
        yield f"({expr})-({expr})", 0
        yield f"({expr})*1", value


def fuzz(seed):
    for expr, _ in random_cases(seed):
        yield f"({expr}@", "syntax"


def vectors():
    for path in sorted((ROOT / "tests/vectors").glob("*.json")):
        for row in json.loads(path.read_text(encoding="utf-8-sig")):
            if row["expr"].strip():
                yield (
                    "#"
                    + row.get("mode", "rad").lower()
                    + "\n#ans "
                    + str(row.get("ans", 0))
                    + "\n"
                    + row["expr"],
                    row.get("error", row.get("expected")),
                )


LEVELS = {k: lambda seed, k=k: BASE[k] for k in BASE}
LEVELS[7] = lambda seed: (
    list(random_cases(seed)) + sum([BASE[i] for i in range(1, 6)], [])
)
LEVELS[8] = lambda seed: BASE[5] + BASE[3] + BASE[1]


@dataclass(frozen=True)
class Suite:
    name: str
    pool: tuple
    count: int

    def cases(self):
        return islice(cycle(self.pool), self.count)

    def payload(self):
        block = "".join(x + "\n" for x, _ in self.pool).encode()
        rounds, tail = divmod(self.count, len(self.pool))
        return block * rounds + "".join(x + "\n" for x, _ in self.pool[:tail]).encode()

    def manifest(self):
        rounds, tail = divmod(self.count, len(self.pool))
        errors = [isinstance(value, str) for _, value in self.pool]
        return dict(
            name=self.name,
            errors=rounds * sum(errors) + sum(errors[:tail]),
            count=self.count,
            version=VERSION,
            sha256=hashlib.sha256(self.payload()).hexdigest(),
            oracle=hashlib.sha256(json.dumps(self.pool).encode()).hexdigest(),
        )


def suites(c):
    seed = c["seed"]
    for level in c["levels"]:
        pool = tuple(LEVELS[level](seed))
        yield Suite(f"L{level}", pool, c["size"] if level in (7, 8) else len(pool))
    for name, cases in (
        ("random", random_cases(seed)),
        ("property", properties(seed)),
        ("fuzz", fuzz(seed)),
        ("spec", vectors()),
    ):
        pool = tuple(cases)
        yield Suite(name, pool, len(pool))


NUMBER = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[Ee][+-]?[0-9]+)?")


def check(suite, output):
    passed = numeric = errors = error_pass = extra = 0
    norm = max_abs = max_rel = 0.0
    relative = 0
    failures = []
    for idx, (case, line) in enumerate(zip_longest(suite.cases(), StringIO(output))):
        if case is None:
            extra += 1
            continue
        expr, expected = case
        actual = (line or "").rstrip("\r\n")
        ok = False
        if isinstance(expected, str):
            errors += 1
            ok = actual == "Error: " + expected
            error_pass += ok
        elif (
            len(actual) < 128
            and NUMBER.fullmatch(actual)
            and math.isfinite(x := float(actual))
        ):
            diff = abs(x - expected)
            ok = diff <= 1e-9 * max(1, abs(expected))
            numeric += 1
            if diff > max_abs:
                norm = 1.0 + norm * (max_abs / diff) ** 2
            elif max_abs and math.isfinite(diff):
                norm += (diff / max_abs) ** 2
            max_abs = max(max_abs, diff)
            if expected:
                relative += 1
                max_rel = max(max_rel, diff / abs(expected))
        passed += ok
        if not ok and len(failures) < 5:
            failures.append([idx, expr, expected, actual[:128]])
    return dict(
        count=suite.count,
        passed=passed,
        extra=extra,
        failures=failures,
        numeric=numeric,
        errors=errors,
        error_pass=error_pass,
        max_abs=max_abs if numeric and math.isfinite(max_abs) else None,
        max_rel=max_rel if relative and math.isfinite(max_rel) else None,
        rmse=max_abs * math.sqrt(norm / numeric)
        if numeric and math.isfinite(max_abs)
        else None,
    )
