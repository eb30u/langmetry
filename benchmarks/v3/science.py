"""Independent decimal diagnostics and platform-neutral clock checks."""

import math
import statistics
import struct
import time
from decimal import Decimal, InvalidOperation, localcontext

from benchmarks.runner.reference import evaluate_decimal
from benchmarks.v2.archive import digest, require
from benchmarks.v2.workloads import NUMBER

# A separate untimed pass. Literal nonfinite tokens have no numeric oracle.
CASES = {
    "boundary": ("1.0000000000000002-1", "exploratory"),
    "round_pos": ("round(2.5)", "required"),
    "round_neg": ("round(-2.5)", "required"),
    "overflow": ("1e308 * 10", "required"),
    "underflow": ("1e-300*1e-30", "exploratory"),
    "cancellation": ("(1e16+1)-1e16", "exploratory"),
    "decimal": ("0.1+0.2", "required"),
    "root": ("sqrt(2)", "required"),
    "infinity": ("Infinity", "exploratory"),
    "nan": ("NaN", "exploratory"),
}


def ordered(x):
    bits = struct.unpack(">Q", struct.pack(">d", abs(x)))[0]
    return -bits if x < 0 else bits


def numeric(name, line):
    expr, scope = CASES[name]
    y = None if name in ("infinity", "nan", "overflow") else evaluate_decimal(expr)
    x = None
    if len(line) <= 96 and NUMBER.fullmatch(line):
        try:
            candidate = Decimal(line)
            if -1000 <= candidate.adjusted() <= 308 and math.isfinite(float(candidate)):
                x = candidate
        except InvalidOperation:
            pass
    kind = (
        "finite"
        if x is not None
        else "error"
        if line
        in {
            "Error: syntax",
            "Error: domain",
            "Error: division by zero",
            "Error: overflow",
        }
        else "nonfinite"
        if line.lower().strip("+-") in {"inf", "infinity", "nan"}
        else "other"
    )
    ok = line == "Error: overflow" if name == "overflow" else False
    absolute = relative = ulp = None
    if x is not None and y is not None:
        with localcontext() as ctx:
            ctx.prec = 110
            absolute = abs(x - y)
            relative = absolute / abs(y) if y else None
            ok = absolute <= Decimal("1e-9") * max(1, abs(y))
            if abs(y) >= Decimal.from_float(math.ulp(0.0)) or y == 0:
                ulp = str(abs(ordered(float(x)) - ordered(float(y))))
    return dict(
        case_name=name,
        scope=scope,
        behavior=kind,
        reference=str(y) if y is not None else None,
        observed=str(x) if x is not None else None,
        absolute_error=str(absolute) if absolute is not None else None,
        relative_error=str(relative) if relative is not None else None,
        ulp=ulp,
        passed=int(ok) if scope == "required" else None,
    )


def numeric_hash():
    return digest(list(CASES.items()))


def numerical_pass(runtime):
    payload = "".join(expr + "\n" for expr, _ in CASES.values()).encode()
    raw = runtime.call(data=payload, count=len(CASES))
    lines = raw["stdout"].splitlines()
    if (
        raw.get("stdout_truncated")
        or raw.get("stderr_truncated")
        or raw["code"] != 0
        or raw["reason"]
        or raw["stderr"]
        or len(lines) != len(CASES)
    ):
        return None
    return dict(hash=numeric_hash(), lines=lines)


def evaluate_pass(evidence, legacy=False):
    if evidence is None:
        return []
    require(
        evidence["hash"] == (digest(CASES) if legacy else numeric_hash())
        and isinstance(evidence["lines"], list)
        and all(isinstance(x, str) for x in evidence["lines"])
        and len(evidence["lines"]) == len(CASES),
        "numeric workload mismatch",
    )
    return [numeric(k, line) for k, line in zip(CASES, evidence["lines"])]


def calibration(tick=time.perf_counter_ns, info=None):
    info = info or time.get_clock_info("perf_counter")
    readings = [tick() for _ in range(257)]
    gaps = [b - a for a, b in zip(readings, readings[1:])]
    positive = [g for g in gaps if g > 0]
    return dict(
        monotone=bool(info.monotonic and min(gaps) >= 0),
        resolution_ns=info.resolution * 1e9,
        min_tick_ns=min(positive, default=None),
        overhead_ns=statistics.median(gaps),
        accuracy_ns=None,
    )


def clock_ok(cal, values):
    return bool(
        cal
        and cal["monotone"] is True
        and cal["min_tick_ns"]
        and cal["min_tick_ns"] > 0
        and cal["resolution_ns"] > 0
        and cal["overhead_ns"] >= 0
        and values
        and min(values) * 1e6
        >= 100 * max(cal[k] for k in ("resolution_ns", "min_tick_ns", "overhead_ns"))
    )


def thermal_counter(root):
    """Linux kernel package counters only. Missing sensors return None."""
    try:
        paths = sorted(root.glob("cpu[0-9]*/thermal_throttle/package_throttle_count"))
        return {p.parents[1].name: int(p.read_text()) for p in paths} or None
    except (OSError, ValueError):
        return None


def throttle(start, end):
    if (
        not start
        or not end
        or start.keys() != end.keys()
        or any(end[k] < v for k, v in start.items())
    ):
        return None
    return int(any(end[k] > v for k, v in start.items()))
