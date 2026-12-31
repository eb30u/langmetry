"""V3.5.1 descriptive statistics over unfiltered raw samples.

Pure stdlib implementation. Quantiles use Hyndman-Fan type 7 (linear
interpolation), under which Q(0.5) equals statistics.median exactly.
MAD is the unscaled median absolute deviation (also exposing the
normal-consistent 1.4826 scaling). CV uses sample stdev (ddof=1), matching
benchmarks.v3.validation35.cv. Inferential confidence intervals are not
computed (policy 3.5.0 keeps intervals unavailable); empirical range,
IQR and MAD are reported instead. Outliers are never removed here.
"""
from __future__ import annotations

import math
import statistics as st
from typing import Sequence

MAD_NORMAL_SCALE = 1.4826

USER_METRICS = [
    {"metric": "cold_e2e_ms", "user_group": "Cold startup", "unit": "ms", "graded": True},
    {"metric": "warm_e2e_ms", "user_group": "Warm latency", "unit": "ms", "graded": True},
    {"metric": "persistent_ms", "user_group": "Persistent-process latency", "unit": "ms", "graded": True},
    {"metric": "throughput", "user_group": "Batch throughput", "unit": "expressions/s", "graded": True},
    {"metric": "numeric", "user_group": "Numerical accuracy", "unit": "fraction_of_required_passes", "graded": True},
    {"metric": "accuracy", "user_group": "Protocol accuracy", "unit": "fraction", "graded": True},
    {"metric": "peak_rss", "user_group": "Peak memory", "unit": "bytes", "graded": True},
    {"metric": "average_rss", "user_group": "Average memory", "unit": "bytes", "graded": True},
    {"metric": "cpu_ms", "user_group": "CPU usage", "unit": "ms", "graded": True},
    {"metric": "clean_ms", "user_group": "Build time (clean)", "unit": "ms", "graded": True},
    {"metric": "core_bytes", "user_group": "Source size (core)", "unit": "bytes", "graded": True},
    {"metric": "executable_bytes", "user_group": "Artifact size", "unit": "bytes", "graded": True},
    {"metric": "complexity", "user_group": "Complexity", "unit": "count", "graded": True},
    {"metric": "incremental_ms", "user_group": "Build time (incremental command run)", "unit": "ms", "graded": False},
    {"metric": "user_ms", "user_group": "CPU user time (replay)", "unit": "ms", "graded": False},
    {"metric": "system_ms", "user_group": "CPU system time (replay)", "unit": "ms", "graded": False},
]

METRIC_UNITS = {m["metric"]: m["unit"] for m in USER_METRICS}


def quantile_type7(values: Sequence[float], p: float) -> float | None:
    """Type-7 empirical quantile; returns float or None for empty input."""
    if not 0.0 <= p <= 1.0:
        raise ValueError("p must be in [0, 1]")
    if len(values) == 0:
        return None
    x = sorted(values)
    n = len(x)
    h = (n - 1) * p
    i = math.floor(h)
    j = math.ceil(h)
    if i == j:
        return float(x[i])
    return float(x[i] + (h - i) * (x[j] - x[i]))


def describe_samples(values: Sequence[float], metric: str = "", unit: str = "") -> dict:
    vals = [v for v in values]
    for v in vals:
        if not isinstance(v, (int, float)) or not math.isfinite(v):
            raise ValueError(f"non-finite sample in metric {metric!r}: {v!r}")
    vals = [float(v) for v in vals]
    n = len(vals)
    unit_val = unit or METRIC_UNITS.get(metric, "")
    out = {
        "metric": metric,
        "unit": unit_val,
        "n": n,
        "mean": None,
        "minimum": None,
        "maximum": None,
        "median": None,
        "p50": None,
        "p95": None,
        "p99": None,
        "iqr": None,
        "mad": None,
        "mad_scaled": None,
        "cv": None,
        "ci_low": None,
        "ci_high": None,
        "ci_status": "unavailable",
        "uncertainty_method": "empirical range, IQR and MAD (inferential CI unavailable per policy 3.5.0)",
        "assumptions": "same host, serial dependence/autocorrelation possible, no outlier removal",
    }
    if n == 0:
        return out
    med = float(st.median(vals))
    mean = float(st.mean(vals))
    out["mean"] = mean
    out["minimum"] = min(vals)
    out["maximum"] = max(vals)
    out["median"] = med
    out["p50"] = quantile_type7(vals, 0.5)
    out["p95"] = quantile_type7(vals, 0.95)
    out["p99"] = quantile_type7(vals, 0.99)
    if n >= 2:
        q25 = quantile_type7(vals, 0.25)
        q75 = quantile_type7(vals, 0.75)
        out["iqr"] = q75 - q25
        mad = float(st.median([abs(v - med) for v in vals]))
        out["mad"] = mad
        out["mad_scaled"] = MAD_NORMAL_SCALE * mad
        if mean != 0.0:
            out["cv"] = st.stdev(vals) / mean
    return out
