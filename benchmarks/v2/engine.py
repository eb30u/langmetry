"""Collect raw evidence first. All checks follow the timed call."""

import hashlib
import shutil
import tempfile
import tokenize
from io import BytesIO
from pathlib import Path

from . import adapters as a
from .stats import summary
from .workloads import Suite, check

PLUGINS = {}
SINGLE = Suite("single", (("2+3*4", 14),), 1)
EMPTY = Suite("empty", (("", "syntax"),), 1)
UNAVAILABLE = {
    "parse_ms": "requires parser instrumentation",
    "evaluation_ms": "requires evaluator instrumentation",
    "ipc_ms": "needs matching no-op endpoint",
    "startup_only_ms": "CLI has no ready marker",
    "jit_ms": "no runtime compilation events",
    "compilation_ms": "build includes other steps",
    "cycles": "requires --counters and full perf coverage on L7",
    "instructions": "requires --counters and full perf coverage on L7",
    "allocated_bytes_per_expression": "requires allocator instrumentation",
    "dependency_count": "needs a complete dependency inventory",
    "runtime_bytes": "needs deployment inventory",
    "deployment_bytes": "needs deployment inventory",
    "complexity": "no supported analyzer",
    "maintainability": "no supported analyzer",
    "comment_ratio": "no supported lexer",
    "sloc": "no supported lexer",
    "executable_bytes": "no local native artifact",
    "clean_ms": "no build",
    "incremental_ms": "no build",
    "persistent_ms": "no verified line protocol",
    "idle_rss": "missing post-response poll",
    "growth_bytes": "needs two L8 observations",
    "growth_per_expression": "needs two L8 observations",
    "numeric_stability": "L5 omitted",
    "edge_rate": "L6 omitted",
    "throughput": "L7 omitted",
    "peak_rss": "no L7 polls",
    "average_rss": "no L7 polls",
    "private_peak": "private bytes unavailable",
    "user_ms": "no L7 CPU polls",
    "system_ms": "no L7 CPU polls",
}


def enough(values, c):
    n = len(values)
    if n >= c["maximum"]:
        return True
    if n < max(2, c["samples"]) or not c["precision"]:
        return False
    if n != c["samples"] and n % 5:
        return False
    s = summary(values)
    return s["ci95"][1] - s["mean"] <= c["precision"] * s["mean"]


def analyze(folder, row, profile, lexer=None):
    static = row["static"]
    core = [k for k, v in row["files"].items() if v["role"] == "core"]
    static["core_bytes"] = sum(row["files"][k]["bytes"] for k in core)
    static["core_nonblank"] = sum(row["files"][k]["nonblank"] for k in core)
    if not core:
        raise ValueError("no core source declared")
    for role in ("dependency", "compiler", "generated", "support"):
        parts = [v for v in row["files"].values() if v["role"] == role]
        if parts:
            static[role + "_bytes"] = sum(v["bytes"] for v in parts)
            static[role + "_nonblank"] = sum(v["nonblank"] for v in parts)
    if core and all(k.endswith(".py") for k in core):
        comments = 0
        code = set()
        for name in core:
            for t in tokenize.tokenize(BytesIO((folder / name).read_bytes()).readline):
                if t.type == tokenize.COMMENT and not t.line[: t.start[1]].strip():
                    comments += 1
                elif t.type not in (
                    tokenize.ENCODING,
                    tokenize.ENDMARKER,
                    tokenize.COMMENT,
                    tokenize.NL,
                    tokenize.NEWLINE,
                    tokenize.INDENT,
                    tokenize.DEDENT,
                ):
                    code.update((name, n) for n in range(t.start[0], t.end[0] + 1))
        static["sloc"] = len(code)
        if static["core_nonblank"]:
            static["comment_ratio"] = comments / static["core_nonblank"]
        if len(core) == 1:
            try:
                import radon
                from radon.complexity import cc_visit
                from radon.metrics import mi_visit

                text = (folder / core[0]).read_text(encoding="utf-8-sig")
                row["analyzer"] = "radon " + radon.__version__
                static["complexity"] = max(
                    (b.complexity for b in cc_visit(text)), default=1
                )
                static["maintainability"] = mi_visit(text, True)
            except ImportError:
                pass
    elif lexer:
        counts = a.optional(lambda: lexer(folder, core))
        if counts:
            code, comments, version = counts
            row["analyzer"] = "cloc " + str(version)
            static["sloc"] = code
            if code + comments:
                static["comment_ratio"] = comments / (code + comments)
    if "dependencies" in profile:
        static["dependency_count"] = len(set(profile["dependencies"]))


def deployment(folder, row, profile):
    if "deployment" not in profile:
        return
    files = {}
    for role in ("application", "runtime"):
        for name in profile["deployment"][role]:
            path = a.safe_file(folder, name)
            if path in files:
                raise ValueError("overlapping deployment roles")
            files[path] = (role, path.stat().st_size)
    if not any(role == "application" for role, _ in files.values()):
        raise ValueError("empty deployment")
    row["static"]["runtime_bytes"] = sum(
        n for role, n in files.values() if role == "runtime"
    )
    row["static"]["deployment_bytes"] = sum(n for _, n in files.values())


def verify(raw, suite, empty=False):
    out = raw.pop("stdout")
    raw["stdout_empty"] = not out
    raw["check"] = check(suite, raw["stderr"] if empty else out)
    raw["protocol"] = (
        not raw["reason"]
        and raw["code"] == int(empty)
        and not (out if empty else raw["stderr"])
    )
    return raw


def valid_call(call):
    v = call["check"]
    return call["protocol"] and v["passed"] == v["count"] and v["extra"] == 0


def collect(runtime, row, c, suites, *, prepare=True):
    if prepare:
        runtime.prepare(row)
    for phase, n in (("cold", 1), ("warmup", c["warmup"]), ("warm", c["maximum"])):
        times = []
        for _ in range(n):
            call = verify(runtime.call(["2+3*4"]), SINGLE)
            row["runs"].setdefault(phase, []).append(call)
            times.append(call["ms"])
            if phase == "warm" and enough(times, c):
                break
    row["runs"]["empty"] = [verify(runtime.call([""]), EMPTY, True)]
    n = 1 + c["warmup"] + c["samples"]
    try:
        times, idle, raw = runtime.persistent(n)
        call = verify(raw, Suite("series", SINGLE.pool, n))
        row["series"] = dict(times=times, idle=idle, call=call)
    except (TimeoutError, OSError) as exc:
        row["persistent_reason"] = str(exc)
    for suite in suites:
        data = suite.payload()
        calls = row["runs"][suite.name] = []
        for _ in range(c["repeats"] if suite.name.startswith("L") else 1):
            calls.append(verify(runtime.call(data=data, count=suite.count), suite))
        if c["counters"] and suite.name == "L7":
            counter_pass = a.optional(lambda: runtime.counters(data, suite.count))
            if counter_pass:
                raw, counts = counter_pass
                row["counters"] = dict(call=verify(raw, suite), counts=counts)


def measure(
    source,
    meta,
    kind,
    profile,
    policy,
    c,
    suites,
    runtime=a.CLI,
    observe=a.snapshot,
    *,
    after_collect=None,
    lexer=None,
):
    row = dict(
        slug=meta["slug"],
        group=a.classify(meta["slug"], kind, profile),
        classification=kind,
        implementation=meta.get("implementation_version"),
        runs={},
        builds={},
        static={},
        files={},
        versions={},
        observations=[observe()],
        error=None,
    )
    try:
        row["files"] = a.inventory(source, meta, profile)
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / meta["slug"]
            folder.mkdir()
            for name, info in row["files"].items():
                dest = folder / name
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(a.safe_file(source, name), dest)
                if hashlib.sha256(dest.read_bytes()).hexdigest() != info["sha256"]:
                    raise ValueError("source changed during copy")
            analyze(folder, row, profile, a.cloc if runtime is a.CLI else lexer)
            adapter = runtime(folder, meta, policy, c)
            collect(adapter, row, c, suites)
            if after_collect is not None:
                after_collect(adapter, row)
            for name in profile.get("generated_outputs", []):
                if name in row["files"]:
                    raise ValueError("generated output overlaps input")
                data = a.safe_file(folder, name).read_bytes()
                row.setdefault("generated_outputs", {})[name] = dict(
                    bytes=len(data),
                    sha256=hashlib.sha256(data).hexdigest(),
                    nonblank=sum(bool(line.strip()) for line in data.splitlines()),
                )
            deployment(folder, row, profile)
            for key, plugin in PLUGINS.items():
                row["static"]["plugin." + key] = plugin(folder, row)
    except (OSError, ValueError, RuntimeError, KeyError, tokenize.TokenError) as exc:
        row["error"] = str(exc) or type(exc).__name__
    row["observations"].append(observe())
    return row


def metrics(row, c):
    """Recompute every report from the raw record; never trust stored ranks."""
    result = {k: dict(status="unavailable", reason=v) for k, v in UNAVAILABLE.items()}
    result["first_response_ms"] = dict(
        status="unavailable", reason="no verified line protocol"
    )
    if "persistent_reason" in row:
        result["persistent_ms"]["reason"] = row["persistent_reason"]

    def add(key, values):
        if values and None not in values:
            result[key] = dict(status="ok", raw=values, stats=summary(values))

    for k, v in row["static"].items():
        add(k, [v])
    add("executable_bytes", [row.get("executable_bytes")])
    for phase, run in row["builds"].items():
        if not run["reason"] and run["code"] == 0:
            add(phase + "_ms", [run["ms"]])
    if row["error"]:
        for name in (
            "cold_e2e_ms",
            "warm_e2e_ms",
            "accuracy",
            "spec_compliance",
            "error_handling",
        ):
            result[name] = dict(status="unavailable", reason=row["error"])
        return result
    if "counters" in row and valid_call(row["counters"]["call"]):
        for key in ("cycles", "instructions"):
            add(key, [row["counters"]["counts"].get(key)])
    runs = row["runs"]
    for key in ("cold", "warm"):
        label = key + "_e2e_ms"
        if all(valid_call(r) for r in runs[key]):
            add(label, [r["ms"] for r in runs[key]])
            if key == "warm" and c["maximum"] != c["samples"]:
                result[label]["stats"]["ci95"] = None
        else:
            result[label] = dict(status="unavailable", reason="failed verification")
    if "series" in row and valid_call(row["series"]["call"]):
        series = row["series"]
        add("first_response_ms", [series["times"][0]])
        add("persistent_ms", series["times"][1 + c["warmup"] :])
        result["persistent_ms"]["stats"]["ci95"] = None
        if series["idle"]:
            add("idle_rss", [series["idle"]["rss"]])
    checks = []
    for key, items in runs.items():
        if key in ("cold", "warm", "warmup"):
            continue
        first = items[0]["check"]
        checks.append(first)
        rate = first["passed"] / first["count"]
        add(key + ".pass_rate", [rate])
        for metric in ("max_abs", "max_rel", "rmse"):
            result[key + "." + metric] = dict(
                status="unavailable", reason="no defined numeric value"
            )
            add(key + "." + metric, [first[metric]])
        if key.startswith("L"):
            if all(valid_call(r) for r in items):
                add(key + ".e2e_ms", [r["ms"] for r in items])
                add(
                    key + ".throughput",
                    [1000 * first["count"] / r["ms"] for r in items],
                )
            else:
                for suffix in (".e2e_ms", ".throughput"):
                    result[key + suffix] = dict(
                        status="unavailable",
                        reason="one or more repeats failed verification",
                    )
        if key == "L6":
            add("edge_rate", [rate])
        if key == "L5":
            add("numeric_stability", [first["max_abs"]])
    for key, subset in (
        ("accuracy", checks),
        ("spec_compliance", [runs[k][0]["check"] for k in ("spec", "empty")]),
    ):
        add(key, [sum(x["passed"] for x in subset) / sum(x["count"] for x in subset)])
    add(
        "error_handling",
        [sum(v["error_pass"] for v in checks) / sum(v["errors"] for v in checks)],
    )
    if "L7" in runs:
        result["throughput"] = result["L7.throughput"]
        traces = [item["trace"] for item in runs["L7"]]
        if all(traces) and all(valid_call(r) for r in runs["L7"]):
            for name, key in (
                ("peak_rss", "rss"),
                ("private_peak", "private"),
                ("user_ms", "user_ms"),
                ("system_ms", "system_ms"),
            ):
                if all(t[key] is not None for trace in traces for t in trace):
                    add(name, [max(t[key] for t in trace) for trace in traces])
            add(
                "average_rss",
                [sum(t["rss"] for t in trace) / len(trace) for trace in traces],
            )
    traces = [r["trace"] for r in runs.get("L8", [])]
    if (
        traces
        and all(valid_call(r) for r in runs["L8"])
        and all(t and len(t) >= 2 for t in traces)
    ):
        growth = [t[-1]["rss"] - t[0]["rss"] for t in traces]
        add("growth_bytes", growth)
        add("growth_per_expression", [v / c["size"] for v in growth])
    return result
