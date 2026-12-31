"""Metric-level admission, separate from legacy release adjudication."""

import hashlib
import math
import statistics as st
from pathlib import Path
from . import measurement, runs, science, analysis
from ..v2 import archive as ar, engine

VERSION = "3.5.0"
POLICY = hashlib.sha256(
    (Path(__file__).resolve().parents[2] / "docs/v3/METRIC_VALIDATION.md").read_bytes()
).hexdigest()
REPLAY = {"peak_rss", "average_rss", "cpu_ms"}
TIMED = {"throughput", "cold_e2e_ms", "warm_e2e_ms", "persistent_ms", "clean_ms"}
COUNTS = {"accuracy", "numeric", "core_bytes", "complexity", "executable_bytes"}
KEYS = sorted(REPLAY | TIMED | COUNTS)
STATUSES = (
    "Unavailable",
    "Unsupported",
    "Invalid",
    "Insufficient Evidence",
    "Experimental",
    "Stable",
    "Verified",
    "Independently Reproduced",
)


def cv(x):
    if len(x) < 2:
        return None
    if not any(x):
        return 0.0
    return st.stdev(x) / st.mean(x)


def warnings(obs, throttle):
    reasons = []
    if len(obs) != 2 or not all(
        o.get("mhz") and o.get("load") is not None for o in obs
    ):
        reasons.append("missing endpoints")
    else:
        f = [o["mhz"] for o in obs]
        if max(f) > 1.15 * min(f):
            reasons.append("frequency drift")
        if max(o["load"] for o in obs) > 20:
            reasons.append("background load")
    if throttle:
        reasons.append("throttling")
    if throttle is None:
        reasons.append("thermal unknown")
    return reasons


def grade(metric, sessions, *, replay=False):
    """No untrusted raw commands or summary statistics are executed on replay."""
    if metric not in KEYS:
        raise ValueError("metric")
    values = [s["samples"].get(metric, []) for s in sessions]
    flat = [v for x in values for v in x]
    ids = [s["id"] for s in sessions]
    env = sorted(
        {
            w
            for s in sessions
            for w in (
                s["resource"]
                if metric in REPLAY
                else s["timing"] if metric in TIMED else []
            )
        }
    )
    reasons = [x for x in env if x != "thermal unknown"]
    invalid = any(
        type(v) not in (int, float) or not math.isfinite(v) or v < 0 for v in flat
    )
    if (
        len(set(ids)) != len(ids)
        or len({s["cohort"] for s in sessions}) > 1
        or len({s["evidence"] for s in sessions}) != len(sessions)
    ):
        reasons.append("duplicate or mixed cohort")
        invalid = True
    if any(not s["valid"] for s in sessions):
        reasons.append("integrity or correctness")
        invalid = True
    if metric in TIMED and any(not s["clock"] for s in sessions):
        reasons.append("clock")
        invalid = True
    if metric in TIMED and any(v <= 0 for v in flat):
        invalid = True
    if metric in ("accuracy", "numeric") and any(v != 1 for v in flat):
        invalid = True
        reasons.append("required case failed")
    if invalid:
        status = "Invalid"
        if not reasons:
            reasons.append("invalid observation")
    elif not flat:
        status = (
            "Unsupported"
            if sessions and all(metric in s["unsupported"] for s in sessions)
            else "Unavailable"
        )
        reasons.append(
            "no applicable values" if status == "Unsupported" else "no observations"
        )
    elif replay or any(s["policy"] != POLICY for s in sessions):
        status = "Experimental"
        reasons.append("replay only")
    elif len(sessions) < 3 or any(
        len(x)
        < (
            1
            if metric in COUNTS
            else 30 if metric in {"warm_e2e_ms", "persistent_ms"} else 5
        )
        for x in values
    ):
        status = "Insufficient Evidence"
        reasons.append("sample or session minimum")
    else:
        if metric in REPLAY:
            if min(s["polls"] for s in sessions) < 2:
                reasons.append("undersampled")
            reasons.append("tree accuracy uncalibrated")
        if metric == "persistent_ms" and not all(
            analysis.describe(x, independent=False)["convergence"] for x in values
        ):
            reasons.append("convergence")
        if metric in COUNTS:
            if len(set(flat)) != 1:
                reasons.append("changed value")
        else:
            if any(cv(x) > 0.2 for x in values):
                reasons.append("within CV")
            if cv([st.mean(x) for x in values]) > 0.15:
                reasons.append("between CV")
        status = "Experimental" if reasons else "Stable"
    method = (
        "tree replay"
        if metric in REPLAY
        else (
            "monotonic CLI"
            if metric in TIMED
            else (
                "reference checks" if metric in ("numeric", "accuracy") else "inventory"
            )
        )
    )
    return dict(
        metric=metric,
        status=status,
        method=method,
        n=len(flat),
        sessions=len(sessions),
        mean=st.mean(flat) if flat and not invalid else None,
        minimum=min(flat) if flat and not invalid else None,
        maximum=max(flat) if flat and not invalid else None,
        max_cv=(
            max((cv(x) for x in values if len(x) > 1), default=None)
            if not invalid
            else None
        ),
        between_cv=(
            cv([st.mean(x) for x in values]) if all(values) and not invalid else None
        ),
        uncertainty="range only, no CI",
        assumptions="same host, independence unknown",
        reasons=" | ".join(reasons),
        warnings=" | ".join(env),
        evidence=" ".join(s["evidence"] for s in sessions),
        protocol=VERSION,
        policy_sha256=POLICY,
        collect_next=status == "Stable",
        publish=False,
    )


def extract(folder):
    for p, k, row, end, token in runs.frames(folder):
        cfg = p["config"]
        m = measurement.metrics(row, cfg)
        samples = {key: m.get(key, {}).get("raw", []) for key in KEYS}
        nums = science.evaluate_pass(row.get("numeric"))
        samples["numeric"] = [n["passed"] for n in nums if n["passed"] is not None]
        samples["cpu_ms"] = [
            x + y
            for x, y in zip(m["user_ms"].get("raw", []), m["system_ms"].get("raw", []))
        ]
        valid = (
            not row["error"]
            and all(
                engine.valid_call(v)
                for group in measurement.groups(row).values()
                for v in group
            )
            and bool(samples["numeric"])
            and all(samples["numeric"])
        )
        unsupported = []
        if "persistent_reason" in row:
            unsupported.append("persistent_ms")
        if not p["inputs"][k]["build"]:
            unsupported.extend(["clean_ms", "executable_bytes"])
        resource = row.get("resource", {})
        yield k, dict(
            id=ar.digest([p["schema"], p["id"], k]),
            cohort=ar.digest(
                [
                    p["inputs"][k],
                    cfg,
                    p["workloads"],
                    p["measurement"],
                    p["dependencies"],
                    p["policy"],
                    row["versions"],
                    p["host"].get("cpu_model"),
                    p["host"].get("release"),
                ]
            ),
            policy=(
                p["recipe"].get("validation35")
                if p["origin"] == "measured" and cfg["mode"] == "standard"
                else None
            ),
            samples=samples,
            valid=valid,
            unsupported=unsupported,
            clock=science.clock_ok(row["calibration"], samples["warm_e2e_ms"]),
            resource=warnings(resource.get("observations", []), row.get("throttled")),
            timing=warnings(row["observations"], row.get("throttled")),
            polls=min(
                (len(c["trace"]) for c in resource.get("runs", {}).get("L7", [])),
                default=0,
            ),
            evidence=ar.digest([token, k, row, end]),
        )
