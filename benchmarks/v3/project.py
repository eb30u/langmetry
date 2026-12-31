"""One-way public projection. Never copy diagnostics, arbitrary labels or commands."""

import re
from datetime import datetime, timezone
from functools import lru_cache

from benchmarks.v2 import archive as ar
from benchmarks.v2 import engine
from benchmarks.v2.workloads import ROOT

from . import measurement
from . import LEGACY, PROTOCOL, VERSION
from .analysis import describe
from .runs import locked_dependencies, frames, read_json, tool_version
from .science import clock_ok, evaluate_pass
from .store import Writer

TOOLS = set(
    "gcc g++ clang clang++ cl python python3 pypy pypy3 py node bun deno java javac dotnet rustc go ruby php lua julia swift swiftc ghc kotlinc".split()
)
SYSTEM = {"Windows", "Linux", "Darwin", "FreeBSD"}
ARCH = {
    "amd64": "x86-64",
    "x86_64": "x86-64",
    "x86-64": "x86-64",
    "aarch64": "arm64",
    "arm64": "arm64",
    "riscv64": "riscv64",
    "riscv32": "riscv32",
}
LABELS = {
    "language",
    "dialect",
    "runtime_variant",
    "esolang",
    "transpiled_wrapper",
    "unregistered",
}
STATIC = set(
    "core_bytes core_nonblank dependency_count runtime_bytes deployment_bytes complexity maintainability comment_ratio sloc".split()
) | {
    r + s
    for r in ("compiler", "support", "generated", "dependency")
    for s in ("_bytes", "_nonblank")
}
FLAGS = re.compile(
    r"(-O[0123sgz]|-Ofast|/O[12dx]|-flto|-march=native|-ffast-math|-O|Release|Debug|-Copt-level=[0-3])"
)
HASH = r"[0-9a-f]{64}"


@lru_cache(maxsize=1)
def language_ids():
    return {x["slug"] for x in read_json(ROOT / "registry/languages.json")["languages"]}


def public_name(slug):
    return slug if slug in language_ids() else "unlisted-" + ar.digest(slug)[:16]


def utc(text):
    date = datetime.fromisoformat(text.replace("Z", "+00:00"))
    ar.require(date.tzinfo is not None, "UTC timestamp required")
    return date.astimezone(timezone.utc).isoformat()


def number(value):
    if value is not None:
        ar.require(ar.number(value) and abs(value) < 1e300, "invalid numeric metadata")
    return value


def hardware(h):
    cpu = dict(
        architecture=ARCH.get(str(h.get("architecture")).lower(), "other"),
        cores=number(h.get("cpu_count_physical")),
        threads=number(h.get("cpu_count")),
        ram_bytes=number(h.get("total_ram_bytes")),
    )
    return {**cpu, "fingerprint": ar.digest([cpu, h.get("cpu_model")])}


def unit(k):
    if k.endswith("_ms"):
        return "ms"
    if k.endswith("throughput"):
        return "expr/s"
    if k == "growth_per_expression":
        return "bytes/expr"
    if "bytes" in k or "rss" in k or k == "private_peak":
        return "bytes"
    if k.endswith(("rate", "ratio")) or k in {
        "accuracy",
        "spec_compliance",
        "error_handling",
    }:
        return "fraction"
    if k.endswith(("max_abs", "rmse", "numeric_stability")):
        return "calculator value"
    if k.endswith("max_rel"):
        return "ratio"
    if k in {"complexity", "maintainability"}:
        return "index"
    return "count"


def tool(row, job, role):
    variant = job.get("variant", {})
    command = row.get("build_command" if role == "compiler" else "command", [])
    name = variant.get(role) or (command[0] if command else None)
    if not name:
        return None, None, False
    version = tool_version(row["versions"].get(name))
    pinned = bool(version and variant.get("pins", {}).get(name) == version)
    return name if name in TOOLS else "other-" + ar.digest(name)[:12], version, pinned


def metric_rows(w, metrics, r, *, descriptive=False):
    for key, m in sorted(metrics.items()):
        s = m.get("stats", {})
        raw = m.get("raw", [])
        method = (
            "tree-poll"
            if key
            in {
                "peak_rss",
                "average_rss",
                "private_peak",
                "growth_bytes",
                "growth_per_expression",
                "idle_rss",
                "user_ms",
                "system_ms",
            }
            else (
                "perf"
                if key in {"cycles", "instructions"}
                else (
                    "inventory"
                    if key in STATIC or key == "executable_bytes"
                    else (
                        "pipe-roundtrip"
                        if key == "persistent_ms"
                        else (
                            "process"
                            if key.endswith("_ms") or key.endswith("throughput")
                            else "oracle"
                        )
                    )
                )
            )
        )
        if m["status"] != "ok":
            method = "unavailable"
        stats = (
            describe(raw, independent=not descriptive and s.get("ci95") is not None)
            if 3 <= len(raw) <= 10000
            else {}
        )
        ci = s.get("ci95") or [None, None]
        boot = stats.get("mean_ci") if s.get("ci95") is not None else None
        uid = w.add(
            "aggregated_metrics",
            metric=key,
            unit=unit(key),
            method=method,
            status=m["status"],
            n=len(raw),
            mean=s.get("mean"),
            median=s.get("median"),
            minimum=s.get("min"),
            maximum=s.get("max"),
            p95=s.get("p95"),
            p99=s.get("p99"),
            mad=s.get("mad"),
            cv=s.get("cv"),
            skew=stats.get("skew"),
            stability=stats.get("stability"),
            split_index=stats.get("change_point"),
            converged=stats.get("convergence") if key == "persistent_ms" else None,
        )
        for i, x in enumerate(raw):
            w.add(
                "raw_samples",
                metric=key,
                aggregate_id=uid,
                ordinal=i,
                value=x,
                unit=unit(key),
            )
        polls = gap = None
        if method == "tree-poll" and key != "idle_rss":
            group = r["runs"]["L8" if key.startswith("growth") else "L7"]
            polls = sum(len(a["trace"]) for a in group)
            gap = max(
                (
                    b["ms"] - a["ms"]
                    for item in group
                    for a, b in zip(item["trace"], item["trace"][1:])
                ),
                default=None,
            )
        if method == "pipe-roundtrip" or descriptive:
            boot = None
            ci = [None, None]
        w.add(
            "measurement_uncertainty",
            metric=key,
            aggregate_id=uid,
            ci_low=ci[0],
            ci_high=ci[1],
            bootstrap_low=boot[0] if boot else None,
            bootstrap_high=boot[1] if boot else None,
            outliers=len(s["outliers"]) if s else None,
            max_poll_gap_ms=gap,
            polls=polls,
        )


def emit_evidence(w, row, plan):
    for spec in plan["workloads"]:
        w.add(
            "workloads",
            workload=spec["name"],
            version=spec["version"],
            count=spec["count"],
            checksum=spec["sha256"],
            oracle_hash=spec["oracle"],
        )
    for v in [*row["files"].values(), *row.get("generated_outputs", {}).values()]:
        role = v.get("role", "generated")
        ar.require(
            role in {"core", "generated", "compiler", "dependency", "support"}
            and re.fullmatch(HASH, v["sha256"]),
            "bad source",
        )
        w.add(
            "source_metrics",
            role=role,
            file_hash=v["sha256"],
            bytes=number(v["bytes"]),
            nonblank=number(v["nonblank"]),
        )
    for phase, b in row["builds"].items():
        ar.require(phase in ("clean", "incremental"), "invalid phase")
        w.add(
            "build_metrics",
            phase=phase,
            elapsed_ms=number(b["ms"]),
            successful=int(not b["reason"] and b["code"] == 0),
        )
    if row["error"]:
        w.add("failures", phase="collection", category="incomplete")
        return
    groups = dict(row["runs"])
    replay = measurement.groups(row["resource"]) if "resource" in row else None
    if replay is not None:
        cfg = plan["measurement"]
        passes = [
            ("performance", "perf-counter-ns", "none", None, None),
            (
                "resource",
                "tree-poll",
                "psutil",
                cfg["interval"],
                sum(
                    item["observer_cpu_ms"]
                    for calls in replay.values()
                    for item in calls
                ),
            ),
        ]
        if row.get("profile_pass"):
            passes.append(("profile", "root-probes", "psutil", 20, None))
        for name, method, observer, interval, cost in passes:
            w.add(
                "measurement_passes",
                engine=name,
                method=method,
                observer=observer,
                interval_ms=interval,
                observer_cpu_ms=cost,
                adapter=cfg["adapter"],
                calibration_ref=cfg["calibration_ref"],
                statistic="descriptive",
                independence="unestablished",
                uncertainty="CI unavailable",
            )
    if "series" in row:
        series = row["series"]
        groups["persistent"] = [series["call"]]
        for i, t in enumerate(series["times"]):
            w.add(
                "process_samples",
                phase="response",
                ordinal=i,
                elapsed_ms=t,
                included=int(i > plan["config"]["warmup"]),
                verified=int(engine.valid_call(series["call"])),
            )
    for name, calls in groups.items():
        for i, call in enumerate(calls):
            w.add(
                "process_samples",
                phase=name,
                ordinal=i,
                elapsed_ms=call["ms"],
                included=int(name in ("cold", "warm") or name.startswith("L")),
                verified=int(engine.valid_call(call)),
            )
            check = call["check"]
            w.add(
                "correctness_results",
                workload=name,
                ordinal=i,
                protocol_ok=int(call["protocol"]),
                output_hash=call["output_sha256"],
                **{
                    k: check[k]
                    for k in (
                        "count",
                        "passed",
                        "extra",
                        "errors",
                        "error_pass",
                        "max_abs",
                        "max_rel",
                        "rmse",
                    )
                },
            )
            if not engine.valid_call(call):
                w.add(
                    "failures",
                    phase=name,
                    category="protocol" if not call["protocol"] else "wrong-answer",
                    ordinal=i,
                )
            sample = replay[name][i] if replay is not None else call
            if replay is not None:
                w.add(
                    "observer_cost",
                    workload=name,
                    ordinal=i,
                    cpu_ms=number(sample["observer_cpu_ms"]),
                    rss_bytes=number(sample["observer_rss"]),
                )
            for j, t in enumerate(sample["trace"]):
                if replay is not None:
                    for part in ("root", "console", "children"):
                        v = t["parts"][part]
                        w.add(
                            "resource_components",
                            workload=name,
                            ordinal=i,
                            poll=j,
                            component=part,
                            rss_bytes=number(v["rss"]),
                            private_bytes=number(v["private"]),
                            user_ms=number(v["user_ms"]),
                            system_ms=number(v["system_ms"]),
                            scan_ms=number(t["scan_ms"]),
                        )
                w.add(
                    "resource_trace",
                    workload=name,
                    ordinal=i,
                    poll=j,
                    elapsed_ms=t["ms"],
                    rss_bytes=t["rss"],
                    private_bytes=t["private"],
                    user_ms=t["user_ms"],
                    system_ms=t["system_ms"],
                )


def project(db, p, key, row, finished, plan_hash):
    job = p["inputs"][key]
    modern = p["schema"] in (PROTOCOL, LEGACY)
    slug = row["slug"]
    lang = public_name(slug)
    cfg = p["config"]
    h = p["host"]
    hw = hardware(h)
    v = job["variant"] if modern else {}
    kind = v.get("kind", "unclassified")
    variant = ar.digest([slug, key])[:20]
    source = ar.digest({k: v for k, v in job["files"].items() if v["role"] == "core"})
    batch = ar.digest([p["schema"], p["id"]])
    run = ar.digest([batch, key])
    evidence = ar.digest([plan_hash, key, row, finished])
    previous = db.execute(
        "SELECT evidence_hash FROM benchmark_runs WHERE run_id=?", (run,)
    ).fetchone()
    if previous:
        ar.require(previous[0] == evidence, "conflicting duplicate")
        return False
    existing = db.execute(
        "SELECT origin FROM benchmark_runs WHERE origin<>? LIMIT 1", (p["origin"],)
    ).fetchone()
    ar.require(not existing or existing[0] == p["origin"], "mixed provenance")
    ar.require(
        set(row["static"]) <= STATIC and set(row["builds"]) <= {"clean", "incremental"},
        "unapproved fields",
    )
    ar.require(row["classification"] in LABELS, "unknown classification")
    for b in row["builds"].values():
        number(b["ms"])
    number(row.get("executable_bytes"))
    if not row["error"] and row.get("series", {}).get("idle"):
        number(row["series"]["idle"]["rss"])
    metrics = measurement.metrics(row, cfg)
    state, issues = ar.status(p, row, metrics)
    numbers = (
        evaluate_pass(row.get("numeric"), legacy=p["schema"] == LEGACY)
        if modern
        else []
    )
    correct = state not in ("failed", "incorrect") and not any(
        item["passed"] == 0 for item in numbers
    )
    cal = row.get("calibration") if modern else None
    warm = metrics["warm_e2e_ms"].get("raw", [])
    statistical = bool(
        clock_ok(cal, warm)
        and len(warm) >= 30
        and cfg["maximum"] == cfg["samples"]
        and cfg["repeats"] >= 5
        and cfg["warmup"] >= 3
    )
    first, last = row["observations"]
    system = (
        h.get("system")
        if h.get("system") in SYSTEM
        else next(
            (os for os in SYSTEM if str(h.get("platform")).startswith(os)), "other"
        )
    )
    release = tool_version(h.get("release")) or tool_version(h.get("os_version"))
    if release is None and re.fullmatch("[0-9]{1,3}", str(h.get("release"))):
        release = str(h["release"])
    env_ok = (
        not issues
        and all(o["mhz"] and o["load"] is not None for o in (first, last))
        and row.get("throttled") != 1
        and system != "other"
        and hw["architecture"] != "other"
        and bool(release and h.get("cpu_model") and hw["threads"] and hw["ram_bytes"])
    )
    commit = h.get("commit")
    if not isinstance(commit, str) or not re.fullmatch("[a-f0-9]{40}|" + HASH, commit):
        commit = None
    compiler = tool(row, {"variant": v}, "compiler")
    native = (
        row["group"] == "native"
        and job["build"]
        and "executable_bytes" in row
        and not v.get("runtime")
        and row.get("command")
        and ("/" in row["command"][0] or chr(92) in row["command"][0])
    )
    runtime = (None, None, False) if native else tool(row, {"variant": v}, "runtime")
    flags = row.get("build_arguments", row.get("build_command", [])[1:])
    clean_flags = [x for x in flags if isinstance(x, str) and FLAGS.fullmatch(x)]
    locked = bool(
        commit
        and p["schema"] == PROTOCOL
        and p.get("dependencies") == locked_dependencies()
        and (not job["build"] or compiler[2])
        and (native or runtime[2])
    )
    workload = ar.digest([p["workloads"], p.get("numeric_hash")])
    policy = ar.digest(p.get("policy"))
    deps = {
        k: tool_version(val)
        for k, val in p.get("dependencies", {}).items()
        if k in {"numpy", "scipy", "psutil", "pyarrow"}
    }
    image = p.get("recipe", {}).get("oci_digest") if modern else None
    ar.require(image is None or re.fullmatch("sha256:" + HASH, image), "bad image")
    power, affinity = ar.digest(h.get("power_plan")), ar.digest(h.get("affinity"))
    os_context = ar.digest(
        [
            h.get(k)
            for k in (
                "system",
                "platform",
                "os_version",
                "release",
                "virtualization",
                "python_version",
                "psutil_version",
            )
        ]
    )
    cohort = ar.digest(
        [
            hw,
            system,
            release,
            os_context,
            p.get("sandbox"),
            policy,
            cfg,
            workload,
            kind,
            p["schema"],
            p["engine"],
            p["origin"],
            power,
            affinity,
            deps,
            image,
            *([p["measurement"]] if p["engine"] == VERSION else []),
        ]
    )
    status = "Invalid" if not correct else "Development"
    if (
        correct
        and p["schema"] == PROTOCOL
        and p["origin"] == "measured"
        and statistical
        and env_ok
        and numbers
    ):
        status = "Experimental"
    start, end = utc(p["started"]), utc(finished)
    ar.require(
        start <= end and (not modern or row.get("throttled") in (None, 0, 1)),
        "invalid observation",
    )
    w = Writer(db, run)
    w.add(
        "benchmark_runs",
        batch=batch,
        language=lang,
        variant=variant,
        kind=kind,
        engine=p["engine"],
        protocol=p["schema"],
        origin=p["origin"],
        started=start,
        finished=end,
        git_commit=commit,
        source_hash=source,
        workload_hash=workload,
        method=(
            "split-cli+decimal"
            if p["engine"] == VERSION
            else "v2-cli+decimal" if modern else "v2-cli"
        ),
        cohort=cohort,
        verification=status,
        evidence_hash=evidence,
        parent=(
            ar.digest([p["schema"], p["parent"]])
            if modern and p.get("parent")
            else None
        ),
    )
    w.add("languages", language=lang, classification=row["classification"])
    w.add(
        "implementations",
        language=lang,
        variant=variant,
        kind=kind,
        group_name=row["group"],
        source_hash=source,
        implementation_version=tool_version(row.get("implementation")),
        recipe_hash=ar.digest(
            [
                variant,
                kind,
                runtime,
                compiler,
                clean_flags,
                source,
                ar.digest(job["files"]),
            ]
        ),
    )
    w.add("runtimes", tool=runtime[0], version=runtime[1], pinned=int(runtime[2]))
    w.add(
        "compilers",
        tool=compiler[0],
        version=compiler[1],
        pinned=int(compiler[2]),
        flags=ar.dump(clean_flags),
        flags_hash=ar.digest(clean_flags),
    )
    w.add("hardware", **hw)
    cal = cal or {}
    w.add(
        "environments",
        system=system,
        os_release=release,
        config=ar.dump(cfg),
        policy_hash=policy,
        deps=ar.dump(deps),
        image_digest=image,
        power_hash=power,
        affinity_hash=affinity,
        load_before=first["load"],
        load_after=last["load"],
        mhz_before=first["mhz"],
        mhz_after=last["mhz"],
        temperature_before=number(first.get("temperature_c")),
        temperature_after=number(last.get("temperature_c")),
        throttled=row.get("throttled") if modern else None,
        **{
            k: number(cal.get(k))
            for k in ("resolution_ns", "min_tick_ns", "overhead_ns")
        },
    )
    for k, ok in {
        "schema": True,
        "integrity": True,
        "correctness": None if modern and not numbers and correct else correct,
        "statistics": statistical,
        "environment": env_ok,
        "reproducibility": locked,
        "cross_machine": None,
        "independent": None,
    }.items():
        w.add(
            "validation",
            layer=k,
            status="pending" if ok is None else "pass" if ok else "fail",
            evidence_hash=evidence if ok is not None else None,
        )
    emit_evidence(w, row, p)
    for item in numbers:
        w.add("numerical_accuracy", **item)
        if item["passed"] == 0:
            w.add("failures", phase="numeric", category=item["case_name"])
    metric_rows(
        w,
        metrics,
        row.get("resource", row),
        descriptive=p["engine"] in ("3.3.0", VERSION),
    )
    return True


def ingest(db, folder):
    inserted = skipped = 0
    for frame in frames(folder):
        with db:
            db.execute("BEGIN IMMEDIATE")
            if project(db, *frame):
                inserted += 1
            else:
                skipped += 1
    return dict(inserted=inserted, duplicates_skipped=skipped)
