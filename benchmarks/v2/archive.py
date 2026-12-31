"""Immutable run identity, one atomic checkpoint per implementation."""

import hashlib
import json
import math
import os
import re
import tempfile
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from . import ENGINE, SCHEMA
from .adapters import GROUPS, classify
from .engine import enough, metrics, valid_call
from .workloads import config, suites


def utc():
    return datetime.now(timezone.utc).isoformat()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def slug(value):
    require(
        re.fullmatch("[a-z0-9][a-z0-9_-]*", value)
        and not re.fullmatch(r"con|prn|aux|nul|(?:com|lpt)[1-9]", value),
        "invalid slug",
    )
    return value


def dump(obj):
    return json.dumps(
        obj, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")
    )


def digest(obj):
    return hashlib.sha256(dump(obj).encode()).hexdigest()


def atomic(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf8", newline="") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        Path(tmp).unlink(missing_ok=True)


@contextmanager
def lock(folder):
    with (folder / ".writer").open("a+b") as fp:
        fp.seek(0)
        if os.name == "nt":
            import msvcrt

            msvcrt.locking(fp.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(fp, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def save(path, obj):
    atomic(path, dump(dict(payload=obj, sha256=digest(obj))))


def unique_json(text):
    def unique(pairs):
        obj = dict(pairs)
        require(len(obj) == len(pairs), "duplicate JSON key")
        return obj

    return json.loads(text, object_pairs_hook=unique)


def decode(text):
    d = unique_json(text)
    require(digest(d["payload"]) == d["sha256"], "checkpoint checksum mismatch")
    return d["payload"]


def read(path):
    return decode(path.read_bytes())


def stable(host):
    return {
        k: v
        for k, v in host.items()
        if k not in ("available_ram_bytes", "cpu_freq_current_mhz", "commit")
    }


def validate_plan(plan):
    require(
        plan["schema"] == SCHEMA and plan["engine"] in ("2.0.0", ENGINE),
        "wrong result schema or engine",
    )
    require(plan["origin"] in ("synthetic", "measured"), "unknown provenance")
    require(plan["config"] == config(**plan["config"]), "invalid configuration")
    require(
        plan["workloads"] == [s.manifest() for s in suites(plan["config"])],
        "workload mismatch",
    )
    require(
        plan["inputs"] and all(slug(k) for k in plan["inputs"]),
        "missing implementations",
    )
    require(sorted(plan["order"]) == sorted(plan["inputs"]), "invalid execution order")
    require(isinstance(plan["host"], dict) and "commit" in plan["host"], "invalid host")
    dump(plan)


def number(n):
    return type(n) in (int, float) and math.isfinite(n)


def validate_call(r, count, code=0, errors=0):
    require(number(r["ms"]) and r["ms"] > 0, "invalid elapsed time")
    require(re.fullmatch("[0-9a-f]{64}", r["output_sha256"]), "invalid output digest")
    v = r["check"]
    require(
        type(v["count"]) is int
        and v["count"] == count
        and v["errors"] == errors
        and bool(v["failures"]) == (v["passed"] < count)
        and all(
            type(v[k]) is int and 0 <= v[k] <= count
            for k in ("passed", "errors", "error_pass", "numeric")
        )
        and v["error_pass"] <= v["errors"]
        and v["numeric"] + v["errors"] <= count
        and v["passed"] <= v["numeric"] + v["error_pass"]
        and type(v["extra"]) is int
        and v["extra"] >= 0,
        "invalid verification counts",
    )
    for k in ("max_abs", "max_rel", "rmse"):
        require(v[k] is None or number(v[k]) and v[k] >= 0, "invalid error measure")
    ok = (
        not r["reason"]
        and type(r["code"]) is int
        and r["code"] == code
        and (r["stdout_empty"] if code else not r["stderr"])
    )
    require(
        type(r["protocol"]) is bool and r["protocol"] == ok,
        "inconsistent process status",
    )
    require(isinstance(r["trace"], list), "invalid trace")
    previous = 0
    for t in r["trace"]:
        require(
            all(
                number(t[k]) and t[k] >= 0
                for k in ("rss", "user_ms", "system_ms", "ms")
            )
            and previous <= t["ms"] <= r["ms"]
            and (t["private"] is None or number(t["private"]) and t["private"] >= 0),
            "invalid telemetry",
        )
        previous = t["ms"]


def validate(plan, key, row):
    dump(row)
    require(
        row["slug"] == key
        and key in plan["inputs"]
        and row["group"] in {*GROUPS, "unknown"},
        "wrong implementation",
    )
    require(
        all(number(n) and n >= 0 for n in row["static"].values()),
        "invalid source measurements",
    )
    require(len(row["observations"]) == 2, "missing environment")
    for obs in row["observations"]:
        require(
            obs["load"] is None or number(obs["load"]) and 0 <= obs["load"] <= 100,
            "invalid load",
        )
        require(
            obs["mhz"] is None or number(obs["mhz"]) and obs["mhz"] > 0,
            "invalid frequency",
        )
    job = plan["inputs"][key]
    require(
        row["classification"] == job["classification"]
        and row["group"] == classify(key, job["classification"], job["profile"]),
        "invalid classification",
    )
    if row["error"]:
        return
    require(row["files"] == plan["inputs"][key]["files"], "changed source")
    require(
        row["static"]["core_bytes"]
        == sum(v["bytes"] for v in row["files"].values() if v["role"] == "core")
        > 0,
        "invalid core",
    )
    require(
        bool(row["command"]) and isinstance(row["versions"], dict), "missing command"
    )
    if "executable_bytes" in row:
        require(
            type(row["executable_bytes"]) is int and row["executable_bytes"] > 0,
            "invalid artifact",
        )
    if plan["inputs"][key]["build"]:
        for k in ("clean", "incremental"):
            b = row["builds"][k]
            require(
                not b["reason"] and b["code"] == 0 and number(b["ms"]) and b["ms"] > 0,
                "invalid build",
            )
    runs = row["runs"]
    c = plan["config"]
    if "counters" in row:
        require(c["counters"] and "L7" in runs, "unexpected counters")
        validate_call(row["counters"]["call"], c["size"])
        counts = row["counters"]["counts"]
        require(
            not counts
            or set(counts) == {"cycles", "instructions"}
            and all(type(v) is int and v >= 0 for v in counts.values()),
            "invalid hardware counts",
        )
    n = len(runs["warm"])
    require(
        c["samples"] <= n <= c["maximum"]
        and enough([r["ms"] for r in runs["warm"]], c),
        "missing warm samples",
    )
    expected = {"cold": (1, 1), "warm": (n, 1), "empty": (1, 1)}
    errors = {"empty": 1}
    if c["warmup"]:
        expected["warmup"] = (c["warmup"], 1)
    for s in plan["workloads"]:
        errors[s["name"]] = s["errors"]
        expected[s["name"]] = (
            c["repeats"] if s["name"].startswith("L") else 1,
            s["count"],
        )
    require(runs.keys() == expected.keys(), "incomplete workloads")
    for name, (repeats, count) in expected.items():
        require(len(runs[name]) == repeats, "invalid repeat count")
        for r in runs[name]:
            validate_call(r, count, int(name == "empty"), errors.get(name, 0))
    if "series" in row:
        s = row["series"]
        count = 1 + c["warmup"] + c["samples"]
        require(
            len(s["times"]) == count and all(number(x) and x > 0 for x in s["times"]),
            "invalid persistent samples",
        )
        validate_call(s["call"], count)


def status(plan, row, m):
    if row["error"]:
        return "failed", [row["error"]]
    runs = [r for group in row["runs"].values() for r in group]
    if "series" in row:
        runs.append(row["series"]["call"])
    if not all(r["protocol"] and not r["check"]["extra"] for r in runs):
        return "failed", ["protocol or execution failure"]
    if not all(valid_call(r) for r in runs):
        return "incorrect", ["output mismatch"]
    issues = []
    obs = row["observations"]
    if any((o["load"] or 0) > 20 for o in obs):
        issues.append("background load >20%")
    freq = [o["mhz"] for o in obs if o["mhz"]]
    if freq and max(freq) > 1.15 * min(freq):
        issues.append("frequency drift >15%")
    if any(
        (v["stats"]["cv"] or 0) > 0.2
        for k, v in m.items()
        if v["status"] == "ok"
        and (k.endswith("e2e_ms") or k in ("throughput", "persistent_ms"))
    ):
        issues.append("CV >20%")
    if plan["config"]["mode"] == "official":
        c = plan["config"]
        if (
            not all(o["load"] is not None and o["mhz"] for o in obs)
            or not plan["host"]["commit"]
        ):
            issues.append("missing controls")
        if (
            c["samples"] < 30
            or c["warmup"] < 3
            or c["repeats"] < 5
            or c["maximum"] != c["samples"]
        ):
            issues.append("insufficient fixed samples")
        if (
            row["group"] == "unknown"
            or not row["versions"]
            or not all(row["versions"].values())
        ):
            issues.append("incomplete toolchain")
        if issues:
            return "uncontrolled", issues
    return (
        "indicative" if issues or plan["config"]["mode"] != "official" else "controlled"
    ), issues


def load(folder):
    plan = read(folder / "plan.json")
    validate_plan(plan)
    results = {}
    token = digest(plan)
    for key in plan["inputs"]:
        envelope = read(folder / "records" / (key + ".json"))
        require(envelope["plan"] == token, "cross-run checkpoint")
        row = envelope["record"]
        validate(plan, key, row)
        m = metrics(row, plan["config"])
        state, warnings = status(plan, row, m)
        results[key] = dict(record=row, metrics=m, status=state, warnings=warnings)
    return dict(plan=plan, results=results)
