#!/usr/bin/env python3
"""Generate Polycalc benchmark reports from latest results.

Reads ``benchmarks/results/latest.json``, optionally
``benchmarks/results/correctness.json`` and ``registry/progress.json``, and
writes:

  * ``benchmarks/README.md`` (overview + summary table)
  * ``benchmarks/reports/ranking_latency.md``
  * ``benchmarks/reports/ranking_throughput.md``
  * ``benchmarks/reports/memory.md``
  * ``benchmarks/reports/accuracy.md``
  * ``benchmarks/reports/coverage.md``
  * ``benchmarks/reports/tests.md``
  * ``benchmarks/reports/languages/<slug>.md``

Only verified results (overall status ``passed`` and metric status ``passed``)
enter rankings. Dev-mode runs are clearly labeled as indicative/development
and never presented as official records.

Engine 1.1.0 reports surface full statistics (n, mean, median, min, max,
stdev, variance, sem, CI95, percentiles, IQR, CV%), CPU time, startup launch
sequence, per-expression single-expression latency, batch repeats with
per-repeat verification and accuracy error statistics, runtime version probes,
measurement context, hardware/environment detail, and explicit unavailable
metrics with reasons. Older result files remain readable (missing fields show
as ``—``).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0,str(ROOT))
from benchmarks.v2.archive import atomic, slug as validate_slug  # noqa: E402
DEFAULT_RESULTS = ROOT / "benchmarks" / "results" / "latest.json"
DEFAULT_CORRECTNESS = ROOT / "benchmarks" / "results" / "correctness.json"
DEFAULT_PROGRESS = ROOT / "registry" / "progress.json"
DEFAULT_OUT_DIR = ROOT / "benchmarks"

METRIC_ORDER = [
    "build_time_ms", "cold_startup_ms", "warm_e2e_ms",
    "cpu_time_ms", "cpu_user_ms", "cpu_system_ms",
    "startup_only_ms", "ipc_overhead_ms",
    "in_process_computation_ms", "parsing_ms",
    "batch_throughput_expr_per_sec", "peak_memory_mb",
    "artifact_size_bytes", "source_size_bytes", "loc",
    "accuracy", "test_pass_rate", "feature_coverage",
]
METRIC_LABELS = {
    "build_time_ms": "Build time (ms)",
    "cold_startup_ms": "Cold startup (ms)",
    "warm_e2e_ms": "Warm e2e single (ms)",
    "cpu_time_ms": "CPU time, total (ms)",
    "cpu_user_ms": "CPU time, user (ms)",
    "cpu_system_ms": "CPU time, system (ms)",
    "startup_only_ms": "Startup only (ms)",
    "ipc_overhead_ms": "IPC overhead (ms)",
    "in_process_computation_ms": "In-process computation (ms)",
    "parsing_ms": "Parsing (ms)",
    "batch_throughput_expr_per_sec": "Batch throughput (expr/s)",
    "peak_memory_mb": "Peak memory (MB)",
    "artifact_size_bytes": "Artifact size (bytes)",
    "source_size_bytes": "Source size (bytes)",
    "loc": "Source LOC (lines)",
    "accuracy": "Accuracy (ratio)",
    "test_pass_rate": "Shared tests pass rate (ratio)",
    "feature_coverage": "Feature coverage (ratio)",
}
METRIC_UNITS = {
    "build_time_ms": "ms",
    "cold_startup_ms": "ms",
    "warm_e2e_ms": "ms",
    "cpu_time_ms": "ms",
    "cpu_user_ms": "ms",
    "cpu_system_ms": "ms",
    "startup_only_ms": "ms",
    "ipc_overhead_ms": "ms",
    "in_process_computation_ms": "ms",
    "parsing_ms": "ms",
    "batch_throughput_expr_per_sec": "expr/s",
    "peak_memory_mb": "MB",
    "artifact_size_bytes": "bytes",
    "source_size_bytes": "bytes",
    "loc": "lines",
    "accuracy": "ratio",
    "test_pass_rate": "ratio",
    "feature_coverage": "ratio",
}
CATEGORIES = [
    "arithmetic", "precedence", "implicit", "postfix", "functions",
    "trigonometry", "constants", "errors", "ans",
]


# ---------------------------------------------------------------------------
# Loading and formatting helpers
# ---------------------------------------------------------------------------

def load_json(path: Path) -> tuple[object | None, str | None]:
    try:
        return json.loads(path.read_text(encoding="utf-8")), None
    except FileNotFoundError:
        return None, f"file not found: {path}"
    except Exception as exc:
        return None, f"could not read {path}: {exc}"


def rel_link(target: Path, from_dir: Path) -> str:
    try:
        return os.path.relpath(str(target), str(from_dir)).replace("\\", "/")
    except Exception:
        return str(target).replace("\\", "/")


def esc(value) -> str:
    if value is None:
        return "—"
    return str(value).replace("|", "\\|").replace("\r", " ").replace("\n", " ")


def fmt_bytes(n) -> str:
    if n is None:
        return "—"
    try:
        val = float(n)
    except (TypeError, ValueError):
        return esc(n)
    if abs(val) < 1024:
        return f"{int(round(val)):,} B"
    for unit in ("KiB", "MiB", "GiB", "TiB"):
        val /= 1024.0
        if abs(val) < 1024 or unit == "TiB":
            return f"{val:,.1f} {unit}"
    return f"{val:,.1f} TiB"


def fmt_ms(v) -> str:
    if v is None:
        return "—"
    v = float(v)
    if abs(v) >= 100:
        return f"{v:,.1f}"
    if abs(v) >= 1:
        return f"{v:.2f}"
    return f"{v:.3f}"


def fmt_throughput(v) -> str:
    if v is None:
        return "—"
    v = float(v)
    if abs(v) >= 1000:
        return f"{v:,.1f}"
    return f"{v:,.2f}"


def fmt_mb(v) -> str:
    if v is None:
        return "—"
    return f"{float(v):,.1f}"


def fmt_rate(v) -> str:
    if v is None:
        return "—"
    return f"{float(v) * 100:.1f}%"


def fmt_int(v) -> str:
    if v is None:
        return "—"
    try:
        return f"{int(round(float(v))):,}"
    except (TypeError, ValueError):
        return esc(v)


def fmt_metric_value(metric: dict):
    status = metric.get("status")
    value = metric.get("value")
    if status != "passed" or value is None:
        return "—"
    unit = metric.get("unit")
    if unit == "ms":
        return fmt_ms(value)
    if unit == "expr/s":
        return fmt_throughput(value)
    if unit == "MB":
        return fmt_mb(value)
    if unit == "bytes":
        return fmt_bytes(value)
    if unit == "lines":
        return fmt_int(value)
    if unit == "ratio":
        return f"{float(value):.4f} ({float(value) * 100:.1f}%)"
    if isinstance(value, float):
        return f"{value:.4g}"
    return esc(value)


def md_table(headers: list[str], rows: list[list]) -> str:
    if not rows:
        return "_No rows._\n"
    out = ["| " + " | ".join(headers) + " |",
           "| " + " | ".join("---" for _ in headers) + " |"]
    for row in rows:
        out.append("| " + " | ".join(esc(c) for c in row) + " |")
    return "\n".join(out) + "\n"


def mode_banner(result: dict) -> str:
    mode = result.get("mode", "unknown")
    if mode == "dev":
        return (
            "> **Development-mode results (indicative only).** This run used dev-mode "
            "sample counts and is **not an official record**. Rankings in dev mode are "
            "development indicators only. Only official-mode runs on documented, dedicated "
            "hardware may be cited as official results."
        )
    if mode == "official":
        return (
            "> **Official-mode run.** Recorded on the hardware listed below. Even official "
            "results are specific to this machine, toolchain versions, load, and run "
            "conditions."
        )
    return f"> **Mode: {mode}.** Results are environment-specific."


def run_meta(result: dict) -> str:
    commit = str(result.get("git_commit") or "unavailable")
    short = commit[:12] if commit != "unavailable" else commit
    return (
        f"Run `{result.get('timestamp_utc', 'unknown')}` · mode `{result.get('mode', 'unknown')}` "
        f"· engine `{result.get('engine_version', 'unknown')}` · schema "
        f"`{result.get('schema_version', 'unknown')}` · workloads `{result.get('workload_version', 'unknown')}` "
        f"· git `{short}`"
    )


def mode_rank_note(result: dict) -> str:
    if result.get("mode") == "dev":
        return ("**Dev mode:** the ordering below is indicative/development data, "
                "not an official ranking.")
    return "**Official mode:** only passed, verified metrics are ranked."


# ---------------------------------------------------------------------------
# Data access helpers
# ---------------------------------------------------------------------------

def get_metric(lang: dict, name: str) -> dict:
    metrics = lang.get("metrics") or {}
    m = metrics.get(name)
    return m if isinstance(m, dict) else {}


def metric_passed(lang: dict, name: str) -> dict | None:
    m = get_metric(lang, name)
    if m.get("status") == "passed" and m.get("value") is not None:
        return m
    return None


def metric_stat(lang: dict, name: str, stat: str):
    m = metric_passed(lang, name)
    if not m:
        return None
    stats = m.get("stats") or {}
    return stats.get(stat)


def correctness_index(data) -> dict[str, dict]:
    idx: dict[str, dict] = {}
    if not isinstance(data, dict):
        return idx
    langs = data.get("languages")
    if isinstance(langs, dict):
        for slug, entry in langs.items():
            if isinstance(entry, dict):
                idx[str(slug)] = entry
    elif isinstance(langs, list):
        for entry in langs:
            if isinstance(entry, dict):
                slug = entry.get("slug") or str(entry.get("language", "")).lower()
                if slug:
                    idx[str(slug)] = entry
    return idx


def correctness_summary(entry) -> dict | None:
    if not isinstance(entry, dict):
        return None
    passed = entry.get("passed")
    failed = entry.get("failed")
    skipped = entry.get("skipped")
    timeouts = entry.get("timeouts")
    total = entry.get("tests_total")
    rate = None
    for key in ("pass_rate", "accuracy", "test_pass_rate"):
        val = entry.get(key)
        if isinstance(val, (int, float)) and not isinstance(val, bool):
            rate = float(val)
            break
    summary = entry.get("summary")
    if rate is None and isinstance(summary, dict):
        for key in ("pass_rate", "accuracy", "test_pass_rate"):
            val = summary.get(key)
            if isinstance(val, (int, float)) and not isinstance(val, bool):
                rate = float(val)
                break
        if rate is None and isinstance(summary.get("passed"), (int, float)):
            denom = (summary.get("passed", 0) + summary.get("failed", 0)
                     + summary.get("timeouts", 0))
            if denom > 0:
                rate = float(summary["passed"]) / denom
    if rate is None and isinstance(passed, (int, float)) and not isinstance(passed, bool):
        denom = float(passed) + float(failed or 0) + float(timeouts or 0)
        if denom > 0:
            rate = float(passed) / denom
        elif isinstance(total, (int, float)) and total > 0:
            rate = float(passed) / float(total)
    if rate is not None:
        rate = max(0.0, min(1.0, rate))
    return {
        "status": entry.get("status", "unknown"),
        "passed": passed,
        "failed": failed,
        "skipped": skipped,
        "timeouts": timeouts,
        "total": total,
        "rate": rate,
        "categories": entry.get("categories") if isinstance(entry.get("categories"), dict) else {},
        "failures": entry.get("failures") if isinstance(entry.get("failures"), list) else [],
        "feature_coverage": entry.get("feature_coverage"),
        "implementation_version": entry.get("implementation_version"),
        "reason": entry.get("reason") or "",
    }


def tests_rate_for(slug: str, lang: dict, corr_idx: dict[str, dict]) -> tuple[float | None, str | None]:
    cs = correctness_summary(corr_idx.get(slug))
    if cs and cs.get("rate") is not None:
        return cs["rate"], "correctness.json"
    for name in ("test_pass_rate", "accuracy"):
        m = metric_passed(lang, name)
        if m:
            return float(m["value"]), "latest.json"
    return None, None


def coverage_for(slug: str, lang: dict, corr_idx: dict[str, dict]) -> tuple[float | None, str | None]:
    m = metric_passed(lang, "feature_coverage")
    if m:
        return float(m["value"]), "latest.json"
    cs = correctness_summary(corr_idx.get(slug))
    if cs and isinstance(cs.get("feature_coverage"), (int, float)):
        return float(cs["feature_coverage"]), "correctness.json"
    return None, None


def summary_rows(result: dict, corr_idx: dict[str, dict]) -> list[dict]:
    rows = []
    langs = result.get("languages") or {}
    for slug, lang in sorted(
        langs.items(), key=lambda kv: str(kv[1].get("language", kv[0])).casefold()
    ):
        cold = metric_passed(lang, "cold_startup_ms")
        warm = metric_passed(lang, "warm_e2e_ms")
        thr = metric_passed(lang, "batch_throughput_expr_per_sec")
        mem = metric_passed(lang, "peak_memory_mb")
        loc = metric_passed(lang, "loc")
        cpu = metric_passed(lang, "cpu_time_ms")
        warm_stats = (warm.get("stats") or {}) if warm else {}
        ctx = lang.get("measurement_context") or {}
        rate, _ = tests_rate_for(slug, lang, corr_idx)
        cov, _ = coverage_for(slug, lang, corr_idx)
        rows.append({
            "slug": slug,
            "language": lang.get("language", slug),
            "status": lang.get("status", "unavailable"),
            "error": lang.get("error"),
            "cold": cold.get("value") if cold else None,
            "warm_p50": warm_stats.get("p50"),
            "warm_p25": warm_stats.get("p25"),
            "warm_p75": warm_stats.get("p75"),
            "warm_p95": warm_stats.get("p95"),
            "warm_p99": warm_stats.get("p99"),
            "warm_n": warm_stats.get("n"),
            "warm_mean": warm_stats.get("mean"),
            "warm_stdev": warm_stats.get("stdev"),
            "warm_ci95_low": warm_stats.get("ci95_low"),
            "warm_ci95_high": warm_stats.get("ci95_high"),
            "warm_min": warm_stats.get("min"),
            "warm_max": warm_stats.get("max"),
            "warm_iqr": warm_stats.get("iqr"),
            "warm_cv_percent": warm_stats.get("cv_percent"),
            "cpu_time": cpu.get("value") if cpu else None,
            "repeats": ctx.get("repeats_requested"),
            "samples_requested": ctx.get("samples_requested"),
            "throughput": thr.get("value") if thr else None,
            "throughput_workload": thr.get("workload") if thr else None,
            "throughput_ci95_low": ((thr.get("stats") or {}).get("ci95_low") if thr else None),
            "throughput_ci95_high": ((thr.get("stats") or {}).get("ci95_high") if thr else None),
            "throughput_repeats": (thr.get("repeats_completed") if thr else None),
            "memory": mem.get("value") if mem else None,
            "memory_workload": mem.get("workload") if mem else None,
            "loc": loc.get("value") if loc else None,
            "tests_rate": rate,
            "coverage": cov,
        })
    return rows


def hardware_rows(result: dict) -> list[list]:
    hw = result.get("hardware") or {}
    env = result.get("environment") or {}
    return [
        ["Platform", hw.get("platform")],
        ["OS version", hw.get("os_version")],
        ["OS build", hw.get("os_build")],
        ["Machine", hw.get("machine")],
        ["Architecture", hw.get("architecture")],
        ["CPU model", hw.get("cpu_model")],
        ["Processor", hw.get("processor")],
        ["CPU count (logical)", hw.get("cpu_count")],
        ["CPU count (physical)", hw.get("cpu_count_physical")],
        ["CPU frequency current (MHz)", hw.get("cpu_freq_current_mhz")],
        ["CPU frequency min (MHz)", hw.get("cpu_freq_min_mhz")],
        ["CPU frequency max (MHz)", hw.get("cpu_freq_max_mhz")],
        ["Total RAM (GB)", hw.get("total_ram_gb")],
        ["Available RAM (GB)", hw.get("available_ram_gb")],
        ["Swap total / used (GB)",
         f"{hw.get('swap_total_gb')} / {hw.get('swap_used_gb')}"
         if hw.get("swap_total_gb") is not None else None],
        ["Disk free / total (GB)",
         f"{hw.get('disk_free_gb')} / {hw.get('disk_total_gb')} ({hw.get('disk_path')})"
         if hw.get("disk_total_gb") is not None else None],
        ["Locale", hw.get("locale") or env.get("locale")],
        ["Timezone", hw.get("timezone") or env.get("timezone")],
        ["perf_counter resolution (ns)",
         hw.get("perf_counter_resolution_ns") or env.get("perf_counter_resolution_ns")],
        ["Benchmark concurrency",
         hw.get("benchmark_concurrency") or env.get("benchmark_concurrency")],
        ["Python", env.get("python_version") or hw.get("python_version")],
        ["Python implementation",
         env.get("python_implementation") or hw.get("python_implementation")],
        ["Python compiler",
         env.get("python_compiler") or hw.get("python_compiler")],
        ["psutil", env.get("psutil_version") or hw.get("psutil_version")],
        ["Measurement uncertainty notes",
         hw.get("measurement_uncertainty_notes") or env.get("measurement_uncertainty_notes")],
    ]


def doc_links(result: dict, out_dir: Path, results_path: Path,
              correctness_path: Path, from_dir: Path) -> str:
    links = [
        f"[Methodology]({rel_link(ROOT / 'docs' / 'BENCHMARK_METHODOLOGY.md', from_dir)})",
        f"[Limitations]({rel_link(ROOT / 'docs' / 'LIMITATIONS.md', from_dir)})",
        f"[Security model]({rel_link(ROOT / 'docs' / 'SECURITY.md', from_dir)})",
        f"[Latest JSON]({rel_link(results_path, from_dir)})",
    ]
    if correctness_path.is_file():
        links.append(f"[Correctness JSON]({rel_link(correctness_path, from_dir)})")
    return " · ".join(links)


# ---------------------------------------------------------------------------
# Reports
# ---------------------------------------------------------------------------

def build_latency_report(result: dict, out_dir: Path, results_path: Path,
                         correctness_path: Path) -> str:
    reports_dir = out_dir / "reports"
    rows = summary_rows(result, correctness_index({}))
    eligible = [r for r in rows if r["status"] == "passed" and r["warm_p50"] is not None]
    eligible.sort(key=lambda r: (r["warm_p50"], r["language"].casefold()))
    ranked_rows = []
    for i, r in enumerate(eligible, 1):
        lang = result["languages"][r["slug"]]
        cold = metric_passed(lang, "cold_startup_ms")
        ranked_rows.append([
            i,
            f"[{r['language']}](languages/{r['slug']}.md)",
            fmt_ms(r["warm_p50"]),
            fmt_ms(r["warm_ci95_low"]),
            fmt_ms(r["warm_ci95_high"]),
            fmt_ms(r["warm_p95"]),
            fmt_ms(r["warm_p99"]),
            fmt_ms(r["warm_iqr"]),
            fmt_ms(cold.get("value")) if cold else "—",
            fmt_int(r["warm_n"]),
        ])
    cold_eligible = [r for r in rows if r["status"] == "passed" and r["cold"] is not None]
    cold_eligible.sort(key=lambda r: (r["cold"], r["language"].casefold()))
    cold_rows = []
    for i, r in enumerate(cold_eligible, 1):
        cold_rows.append([
            i,
            f"[{r['language']}](languages/{r['slug']}.md)",
            fmt_ms(r["cold"]),
            fmt_ms(r["warm_p50"]),
            fmt_ms(r["warm_ci95_low"]),
            fmt_ms(r["warm_ci95_high"]),
        ])
    excluded = [r for r in rows if r["status"] != "passed" or r["warm_p50"] is None]
    excluded_rows = []
    for r in excluded:
        lang = result["languages"][r["slug"]]
        if r["status"] != "passed":
            reason = lang.get("error") or f"language status {r['status']}"
        else:
            m = get_metric(lang, "warm_e2e_ms")
            reason = m.get("reason") or f"metric status {m.get('status', 'unavailable')}"
        excluded_rows.append([f"[{r['language']}](languages/{r['slug']}.md)", r["status"], reason])

    lines = [
        "# Latency Ranking",
        "",
        mode_banner(result),
        "",
        run_meta(result),
        "",
        f"[Back to overview](../README.md) · {doc_links(result, out_dir, results_path, correctness_path, reports_dir)}",
        "",
        "## How to read",
        "",
        "- **Cold startup (ms):** first process launch + evaluation of `2 + 3 * 4` after the "
        "build step (one sample). Includes runtime startup; OS caches are not forcibly flushed.",
        "- **Warm e2e single (ms):** subsequent separate process launches + evaluation of "
        "`2 + 3 * 4`. Headline aggregate is p50; p95/p99 come from the raw samples (linear "
        "interpolation). CI95 is mean ± t(0.975, n-1)·SEM for n>=2 (older archives may approximate above n=31; undefined for n=1), so small dev intervals are wide "
        "and indicative only.",
        "- Neither metric is pure computation: both include process spawn, runtime startup, and I/O.",
        "- Per-expression single-expression latency (simple/trig/nested plus optional "
        "precision/error) is shown in each language report; startup warm-up is shown as "
        "`startup_sequence_ms` there.",
        "- Only languages with overall status `passed` and a `passed` metric are ranked. "
        + mode_rank_note(result),
        "",
        "## Warm single-expression end-to-end latency (p50, lower is better)",
        "",
        md_table(["Rank", "Language", "Warm p50 (ms)", "CI95 low (ms)", "CI95 high (ms)",
                  "p95 (ms)", "p99 (ms)", "IQR (ms)", "Cold startup (ms)",
                  "Samples (warm)"], ranked_rows),
        "## Cold startup latency (ms, lower is better)",
        "",
        md_table(["Rank", "Language", "Cold startup (ms)", "Warm p50 (ms)",
                  "Warm CI95 low (ms)", "Warm CI95 high (ms)"], cold_rows),
        "## Excluded from latency ranking",
        "",
        md_table(["Language", "Status", "Reason"], excluded_rows),
        "## Notes",
        "",
        "- Single-shot timings are dominated by interpreter/runtime startup for several "
        "languages; batch throughput is the metric that amortizes startup.",
        "- Dev-mode sample counts are small; percentiles and confidence intervals are coarse "
        "and indicative only.",
        "- CPU time is a lower bound sampled from the psutil process tree (~5 ms polling); "
        "it is reported per language in the detailed reports.",
        "",
    ]
    return "\n".join(lines)


def build_throughput_report(result: dict, out_dir: Path, results_path: Path,
                            correctness_path: Path) -> str:
    reports_dir = out_dir / "reports"
    rows = summary_rows(result, correctness_index({}))
    eligible = [r for r in rows if r["status"] == "passed" and r["throughput"] is not None]
    eligible.sort(key=lambda r: (-float(r["throughput"]), r["language"].casefold()))
    ranked = []
    for i, r in enumerate(eligible, 1):
        lang = result["languages"][r["slug"]]
        wid = r["throughput_workload"]
        wl = (lang.get("workloads") or {}).get(wid, {}) if wid else {}
        bt = wl.get("batch_time_ms") if isinstance(wl, dict) else {}
        bt_val = bt.get("value") if isinstance(bt, dict) and bt.get("status") == "passed" else None
        corr = wl.get("correctness") if isinstance(wl, dict) else {}
        verified = f"{corr.get('verified_outputs')}/{corr.get('total')}" if corr else "—"
        ranked.append([
            i,
            f"[{r['language']}](languages/{r['slug']}.md)",
            fmt_throughput(r["throughput"]),
            fmt_throughput(r["throughput_ci95_low"]),
            fmt_throughput(r["throughput_ci95_high"]),
            wid or "—",
            fmt_int(wl.get("count") if isinstance(wl, dict) else None),
            fmt_ms(bt_val),
            verified,
            f"{wl.get('repeats_completed', '—')}/{wl.get('repeats_requested', '—')}"
            if isinstance(wl, dict) else "—",
        ])

    # Per-workload throughput table for every passed workload.
    workload_rows = []
    for slug, lang in (result.get("languages") or {}).items():
        language = lang.get("language", slug)
        for wid, wl in (lang.get("workloads") or {}).items():
            tm = wl.get("throughput_expr_per_sec") or {}
            corr = wl.get("correctness") or {}
            cpu_m = wl.get("cpu_time_ms") or {}
            workload_rows.append([
                f"[{language}](languages/{slug}.md)", wid, wl.get("status"),
                fmt_throughput(tm.get("value")) if tm.get("status") == "passed" else "—",
                fmt_throughput((tm.get("stats") or {}).get("ci95_low")) if tm.get("status") == "passed" else "—",
                fmt_throughput((tm.get("stats") or {}).get("ci95_high")) if tm.get("status") == "passed" else "—",
                fmt_int(wl.get("count")),
                f"{corr.get('verified_outputs', '—')}/{corr.get('total', '—')}",
                f"{wl.get('repeats_completed', '—')}/{wl.get('repeats_requested', '—')}",
                fmt_ms(cpu_m.get("value")) if cpu_m.get("status") == "passed" else "—",
                corr.get("max_rel_error") if corr.get("max_rel_error") is not None else "—",
                tm.get("reason") if tm.get("status") != "passed" else "",
            ])
    workload_rows.sort(key=lambda row: (str(row[1]), str(row[0]).casefold()))

    excluded = [r for r in rows if r["status"] != "passed" or r["throughput"] is None]
    excluded_rows = []
    for r in excluded:
        lang = result["languages"][r["slug"]]
        if r["status"] != "passed":
            reason = lang.get("error") or f"language status {r['status']}"
        else:
            m = get_metric(lang, "batch_throughput_expr_per_sec")
            reason = m.get("reason") or f"metric status {m.get('status', 'unavailable')}"
        excluded_rows.append([f"[{r['language']}](languages/{r['slug']}.md)", r["status"], reason])

    lines = [
        "# Throughput Ranking",
        "",
        mode_banner(result),
        "",
        run_meta(result),
        "",
        f"[Back to overview](../README.md) · {doc_links(result, out_dir, results_path, correctness_path, reports_dir)}",
        "",
        "## How to read",
        "",
        "- **Batch throughput (expr/s):** one process evaluates a whole workload through the "
        "stdin protocol; throughput is `count / wall_seconds` and includes process startup "
        "and I/O (amortized over the batch). Each workload is repeated sequentially "
        "(`--repeats`; default quick 1 / dev 2 / official 5) and **every repeat is "
        "verified**. Headline value is the p50 across completed repeats; CI95 is shown "
        "where repeat count > 1 (t-distribution, small-sample caveat).",
        "- CPU time is the psutil process-tree user+system time sampled every ~5 ms "
        "(lower bound) and may exceed 100% utilization on multi-core runs.",
        "- The representative workload is `mixed_1000` when present, otherwise the largest "
        "verified workload.",
        "- Only languages with overall status `passed` and verified batch output are ranked; "
        "fast-but-wrong results are marked `failed` and excluded. " + mode_rank_note(result),
        "",
        "## Representative batch throughput (expr/s, higher is better)",
        "",
        md_table(["Rank", "Language", "Throughput (expr/s)", "CI95 low", "CI95 high",
                  "Workload", "Expressions", "Batch time (ms)", "Verified", "Repeats"],
                 ranked),
        "## Per-workload throughput",
        "",
        md_table(["Language", "Workload", "Status", "Throughput (expr/s)", "CI95 low",
                  "CI95 high", "Expressions", "Verified", "Repeats", "CPU (ms)",
                  "Max rel error", "Failure reason"], workload_rows),
        "## Excluded from throughput ranking",
        "",
        md_table(["Language", "Status", "Reason"], excluded_rows),
        "## Notes",
        "",
        "- Workloads differ in expression complexity; compare the same workload id across "
        "languages and treat the representative workload as a summary only.",
        "- Batch throughput still includes one process startup per workload, so startup-heavy "
        "runtimes are penalized more on small workloads than on large ones.",
        "- Repeats are sequential (never concurrent). Raw repeat summaries (duration, "
        "throughput, verified outputs, peak RSS, CPU time, exit code, status) are stored "
        "per workload in the JSON and per-language reports.",
        "",
    ]
    return "\n".join(lines)


def build_memory_report(result: dict, out_dir: Path, results_path: Path,
                        correctness_path: Path) -> str:
    reports_dir = out_dir / "reports"
    rows = summary_rows(result, correctness_index({}))
    eligible = [r for r in rows if r["status"] == "passed" and r["memory"] is not None]
    eligible.sort(key=lambda r: (float(r["memory"]), r["language"].casefold()))
    ranked = []
    for i, r in enumerate(eligible, 1):
        lang = result["languages"][r["slug"]]
        wid = r["memory_workload"]
        wl = (lang.get("workloads") or {}).get(wid, {}) if wid else {}
        mem = wl.get("memory") if isinstance(wl, dict) else {}
        ranked.append([
            i,
            f"[{r['language']}](languages/{r['slug']}.md)",
            fmt_mb(r["memory"]),
            wid or "—",
            fmt_int(wl.get("count") if isinstance(wl, dict) else None),
            fmt_int(mem.get("polls") if isinstance(mem, dict) else None),
        ])
    by_workload_rows = []
    for slug, lang in (result.get("languages") or {}).items():
        language = lang.get("language", slug)
        for wid, wl in (lang.get("workloads") or {}).items():
            mem = wl.get("memory") or {}
            mem_stats = mem.get("stats") if isinstance(mem.get("stats"), dict) else {}
            by_workload_rows.append([
                f"[{language}](languages/{slug}.md)", wid, wl.get("status"),
                fmt_mb(mem.get("peak_memory_mb")),
                fmt_mb(mem_stats.get("min")),
                fmt_mb(mem_stats.get("max")),
                fmt_mb(mem_stats.get("mean")),
                mem.get("repeats", "—"),
                fmt_int(mem.get("polls")),
                mem.get("reason") if mem.get("status") != "passed" else "psutil process-tree RSS (~5 ms polling); peak is max across repeats",
            ])
    by_workload_rows.sort(key=lambda row: (str(row[1]), str(row[0]).casefold()))

    size_rows = []
    for slug, lang in (result.get("languages") or {}).items():
        language = lang.get("language", slug)
        art = get_metric(lang, "artifact_size_bytes")
        src = get_metric(lang, "source_size_bytes")
        loc = get_metric(lang, "loc")
        size_rows.append([
            f"[{language}](languages/{slug}.md)",
            fmt_bytes(src.get("value")) if src.get("status") == "passed" else "—",
            fmt_int(loc.get("value")) if loc.get("status") == "passed" else "—",
            fmt_bytes(art.get("value")) if art.get("status") == "passed" else "—",
            art.get("artifact") if art.get("status") == "passed" else (art.get("reason") or "—"),
        ])
    size_rows.sort(key=lambda row: str(row[0]).casefold())

    excluded = [r for r in rows if r["status"] != "passed" or r["memory"] is None]
    excluded_rows = []
    for r in excluded:
        lang = result["languages"][r["slug"]]
        if r["status"] != "passed":
            reason = lang.get("error") or f"language status {r['status']}"
        else:
            m = get_metric(lang, "peak_memory_mb")
            reason = m.get("reason") or f"metric status {m.get('status', 'unavailable')}"
        excluded_rows.append([f"[{r['language']}](languages/{r['slug']}.md)", r["status"], reason])

    lines = [
        "# Memory Report",
        "",
        mode_banner(result),
        "",
        run_meta(result),
        "",
        f"[Back to overview](../README.md) · {doc_links(result, out_dir, results_path, correctness_path, reports_dir)}",
        "",
        "## How to read",
        "",
        "- **Peak memory (MB):** peak resident set size of the process tree (including child "
        "processes), sampled with `psutil` every ~5 ms during each batch workload run. "
        "Each workload is repeated sequentially; `peak_memory_mb` is the maximum across "
        "repeats and the per-workload stats describe repeat-level peaks.",
        "- Values are **lower bounds**: short-lived peaks between polls can be missed, and "
        "very short single-shot processes are too fast to sample reliably. The reported "
        "representative value is the peak of the representative batch workload "
        "(`mixed_1000` when present, else `mixed_100`, else the largest workload); all "
        "measured workload peaks are shown below.",
        "- Only languages with overall status `passed` and a `passed` memory metric are "
        "ranked. " + mode_rank_note(result),
        "",
        "## Peak memory ranking (MB, lower is better)",
        "",
        md_table(["Rank", "Language", "Peak RAM (MB)", "Workload", "Expressions", "RSS polls"],
                 ranked),
        "## Memory by workload",
        "",
        md_table(["Language", "Workload", "Status", "Peak RAM (MB)", "Repeat min (MB)",
                  "Repeat max (MB)", "Repeat mean (MB)", "Repeats", "Polls", "Notes"],
                 by_workload_rows),
        "## Source and artifact size",
        "",
        md_table(["Language", "Source size", "Source LOC", "Artifact size", "Artifact / reason"],
                 size_rows),
        "## Excluded from memory ranking",
        "",
        md_table(["Language", "Status", "Reason"], excluded_rows),
        "## Notes",
        "",
        "- Memory includes interpreter/runtime overhead and any child process spawned by the "
        "run command (for example the `py` launcher's child Python process).",
        "- `memory_limit_mb` is `null` in `runtimes/policy.json`: memory is monitored, not capped.",
        "",
    ]
    return "\n".join(lines)


def build_accuracy_report(result: dict, corr_data, corr_err: str | None, out_dir: Path,
                          results_path: Path, correctness_path: Path) -> str:
    reports_dir = out_dir / "reports"
    corr_idx = correctness_index(corr_data)
    langs = result.get("languages") or {}

    verified_rows = []
    other_rows = []
    for slug, lang in langs.items():
        language = lang.get("language", slug)
        status = lang.get("status", "unavailable")
        corr = lang.get("correctness") or {}
        verified = corr.get("workload_verified_outputs", 0)
        total = corr.get("workload_total_outputs", 0)
        rate = corr.get("workload_pass_rate")
        cold = corr.get("cold_single") or {}
        warm = corr.get("warm_single") or {}
        cs = correctness_summary(corr_idx.get(slug))
        tests_rate = cs.get("rate") if cs else None
        row = [
            f"[{language}](languages/{slug}.md)", status,
            f"{verified}/{total}", fmt_rate(rate),
            f"{cold.get('verified', '—')}/{cold.get('total', '—')}",
            f"{warm.get('verified', '—')}/{warm.get('total', '—')}",
            fmt_rate(tests_rate),
            (corr.get("accuracy_errors") or {}).get("max_abs_error", "—"),
            (corr.get("accuracy_errors") or {}).get("max_rel_error", "—"),
            (lang.get("error") or corr.get("reason") or ""),
        ]
        if status == "passed" and corr.get("status") == "passed":
            verified_rows.append((rate if rate is not None else -1, language.casefold(), row))
        else:
            other_rows.append(row)
    verified_rows.sort(key=lambda item: (-item[0], item[1]))
    ranked = [[i] + item[2] for i, item in enumerate(verified_rows, 1)]

    error_rows = []
    for slug, lang in (result.get("languages") or {}).items():
        language = lang.get("language", slug)
        for wid, wl in (lang.get("workloads") or {}).items():
            corr = wl.get("correctness") or {}
            error_rows.append([
                f"[{language}](languages/{slug}.md)", wid, corr.get("status"),
                corr.get("verified_outputs"), corr.get("total"),
                corr.get("numeric_cases"), corr.get("error_cases"),
                corr.get("numeric_compared"),
                corr.get("max_abs_error"), corr.get("max_rel_error"),
                corr.get("mean_abs_error"), corr.get("mean_rel_error"),
                corr.get("rmse"),
                f"{wl.get('repeats_completed', '—')}/{wl.get('repeats_requested', '—')}",
            ])
    error_rows.sort(key=lambda row: (str(row[0]).casefold(), str(row[1])))

    shared_rows = []
    for slug, entry in sorted(corr_idx.items(), key=lambda kv: str(kv[1].get("language", kv[0])).casefold()):
        cs = correctness_summary(entry)
        shared_rows.append([
            f"[{entry.get('language', slug)}](languages/{slug}.md)" if slug in langs else entry.get("language", slug),
            cs.get("status"),
            f"{cs.get('passed', '—')}/{cs.get('total', '—')}",
            fmt_rate(cs.get("rate")),
            fmt_int(cs.get("failed")),
            fmt_int(cs.get("skipped")),
            fmt_int(cs.get("timeouts")),
        ])

    lines = [
        "# Accuracy Report",
        "",
        mode_banner(result),
        "",
        run_meta(result),
        "",
        f"[Back to overview](../README.md) · {doc_links(result, out_dir, results_path, correctness_path, reports_dir)}",
        "",
        "## How to read",
        "",
        "- **Benchmark verification:** every benchmark workload output is compared to the "
        "high-precision reference with tolerance `1e-9` "
        "(`abs(actual - expected) <= 1e-9 * max(1, abs(expected))`); error cases must print "
        "exactly `Error: <kind>`. Stdin mode must exit 0 and print one line per expression. "
        "Every sequential repeat is verified; per-workload details come from the best repeat "
        "and aggregate counts sum all repeats.",
        "- **Numeric error statistics:** for each finite parsed numeric output, "
        "`abs_error = |actual - expected|`, `rel_error = abs_error / |expected|` when "
        "`|expected| >= 1e-12` (otherwise `abs_error`, a near-zero guard), and "
        "`rmse = sqrt(mean(abs_error^2))`. The language summary shows the maximum "
        "across workloads.",
        "- A language with wrong benchmark outputs gets overall status `failed` and is "
        "excluded from latency/throughput rankings.",
        "- **Shared tests pass rate** comes from `benchmarks/results/correctness.json` "
        "(the shared test vectors + optional randomized tests).",
        "",
        "## Verified benchmark accuracy ranking",
        "",
        md_table(["Rank", "Language", "Status", "Workload outputs verified", "Pass rate",
                  "Cold single", "Warm single", "Shared tests pass rate", "Max abs error",
                  "Max rel error", "Error"], ranked),
        "## Languages not ranked (failed or unverified)",
        "",
        md_table(["Language", "Status", "Workload outputs verified", "Pass rate",
                  "Cold single", "Warm single", "Shared tests pass rate", "Max abs error",
                  "Max rel error", "Reason"], other_rows),
        "## Workload numeric error statistics",
        "",
        md_table(["Language", "Workload", "Status", "Verified", "Total", "Numeric cases",
                  "Error cases", "Numeric compared", "Max abs error", "Max rel error",
                  "Mean abs error", "Mean rel error", "RMSE", "Repeats"], error_rows),
        "## Shared correctness tests",
        "",
    ]
    if corr_data is None:
        lines.append(f"_Correctness report unavailable: {esc(corr_err or 'not found')}._\n")
    else:
        lines.append(md_table(["Language", "Status", "Passed / total", "Pass rate",
                               "Failed", "Skipped", "Timeouts"], shared_rows))
    lines += [
        "## Notes",
        "",
        "- Workload correctness in this report is computed by the benchmark engine at run "
        "time; shared-test results are refreshed independently by `tests/engine.py`.",
        "- If the two sources disagree, the raw correctness report is the authority for "
        "shared test vectors.",
        "",
    ]
    return "\n".join(lines)


def build_coverage_report(result: dict, corr_data, out_dir: Path, results_path: Path,
                          correctness_path: Path) -> str:
    reports_dir = out_dir / "reports"
    corr_idx = correctness_index(corr_data)
    langs = result.get("languages") or {}
    ranked = []
    other = []
    for slug, lang in langs.items():
        language = lang.get("language", slug)
        fc = lang.get("feature_coverage") or {}
        cov = fc.get("value")
        if cov is None:
            m = metric_passed(lang, "feature_coverage")
            cov = m.get("value") if m else None
        if cov is None:
            cs = correctness_summary(corr_idx.get(slug))
            if cs and isinstance(cs.get("feature_coverage"), (int, float)):
                cov = float(cs["feature_coverage"])
        covered = fc.get("covered") if isinstance(fc.get("covered"), list) else None
        missing = fc.get("missing") if isinstance(fc.get("missing"), list) else None
        total_cat = fc.get("total_categories", len(CATEGORIES))
        supported_n = len(covered) if covered is not None else (
            round(float(cov) * total_cat) if cov is not None else None
        )
        features = "—"
        if fc.get("features_total"):
            features = f"{fc.get('features_true', 0)}/{fc.get('features_total')}"
        row = [
            f"[{language}](languages/{slug}.md)",
            fmt_rate(cov),
            f"{supported_n if supported_n is not None else '—'}/{total_cat}",
            ", ".join(covered) if covered is not None else "—",
            ", ".join(missing) if missing is not None else "—",
            features,
        ]
        if lang.get("status") == "passed" and cov is not None:
            ranked.append((float(cov), language.casefold(), row))
        else:
            other.append([lang.get("status", "unavailable")] + row)
    ranked.sort(key=lambda item: (-item[0], item[1]))
    ranked_rows = [[i] + item[2] for i, item in enumerate(ranked, 1)]

    matrix_rows = []
    for slug, lang in sorted(langs.items(), key=lambda kv: str(kv[1].get("language", kv[0])).casefold()):
        fc = lang.get("feature_coverage") or {}
        supported = fc.get("supported")
        covered = set(fc.get("covered") or []) if isinstance(fc.get("covered"), list) else None
        if covered is None and isinstance(supported, list):
            covered = set(supported)
        if covered is None:
            row = [f"[{lang.get('language', slug)}](languages/{slug}.md)"] + ["?" for _ in CATEGORIES]
        else:
            row = [f"[{lang.get('language', slug)}](languages/{slug}.md)"] + [
                "✓" if c in covered else "—" for c in CATEGORIES
            ]
        matrix_rows.append(row)

    lines = [
        "# Feature Coverage Report",
        "",
        mode_banner(result),
        "",
        run_meta(result),
        "",
        f"[Back to overview](../README.md) · {doc_links(result, out_dir, results_path, correctness_path, reports_dir)}",
        "",
        "## How to read",
        "",
        "- **Feature coverage** is the fraction of the 9 v1 spec test categories declared in "
        "the implementation manifest's `supported` list: "
        + ", ".join(f"`{c}`" for c in CATEGORIES) + ".",
        "- `features` counts true entries in the manifest `features` map versus the total "
        "declared feature ids (informational; mandatory features must be true for `done` "
        "manifests).",
        "- Only languages with overall benchmark status `passed` are ranked; others are "
        "listed separately. " + mode_rank_note(result),
        "",
        "## Coverage ranking",
        "",
        md_table(["Rank", "Language", "Coverage", "Supported categories", "Covered categories",
                  "Missing categories", "Features true/total"], ranked_rows),
        "## Other languages (not ranked)",
        "",
        md_table(["Status", "Language", "Coverage", "Supported categories",
                  "Covered categories", "Missing categories", "Features true/total"], other),
        "## Supported category matrix",
        "",
        md_table(["Language"] + CATEGORIES, matrix_rows),
        "## Notes",
        "",
        "- Coverage reflects declared manifest support, not per-case correctness; see the "
        "[accuracy report](accuracy.md) and [tests report](tests.md) for verified results.",
        "- Optional out-of-scope features (complex numbers, matrices, units, symbolic math, "
        "arbitrary precision) are declared `false` by the current implementations.",
        "",
    ]
    return "\n".join(lines)


def build_tests_report(corr_data, corr_err: str | None, corr_path: Path, out_dir: Path,
                       results_path: Path, known_slugs: set[str] | None = None) -> str:
    reports_dir = out_dir / "reports"
    known_slugs = known_slugs or set()
    lines = [
        "# Shared Correctness Tests Report",
        "",
        f"Source: `{rel_link(corr_path, reports_dir)}`"
        + ("" if corr_data is not None else " (unavailable)"),
        "",
        f"[Back to overview](../README.md) · [Accuracy report](accuracy.md) · "
        f"[Latest JSON]({rel_link(results_path, reports_dir)}) · "
        f"[Methodology]({rel_link(ROOT / 'docs' / 'BENCHMARK_METHODOLOGY.md', reports_dir)})",
        "",
    ]
    if corr_data is None or not isinstance(corr_data, dict):
        lines += [
            "## Unavailable",
            "",
            f"The correctness report could not be read: {esc(corr_err or 'not found')}.",
            "",
            "Run `py tests/engine.py --all` to generate `benchmarks/results/correctness.json`, "
            "then re-run `py benchmarks/runner/report.py`.",
            "",
        ]
        return "\n".join(lines)

    idx = correctness_index(corr_data)
    rows = []
    for slug, entry in sorted(idx.items(), key=lambda kv: str(kv[1].get("language", kv[0])).casefold()):
        cs = correctness_summary(entry)
        supported_cats = sum(
            1 for c in cs["categories"].values() if isinstance(c, dict) and c.get("supported")
        )
        rows.append([
            f"[{entry.get('language', slug)}](languages/{slug}.md)" if slug in known_slugs
            else entry.get("language", slug),
            cs.get("status"),
            cs.get("passed"),
            cs.get("failed"),
            cs.get("skipped"),
            cs.get("timeouts"),
            cs.get("total"),
            fmt_rate(cs.get("rate")),
            f"{supported_cats}/{len(cs['categories']) if cs['categories'] else '—'}",
            len(cs.get("failures") or []),
        ])
    summary = corr_data.get("summary") if isinstance(corr_data.get("summary"), dict) else {}
    lines += [
        f"Generated at `{corr_data.get('generated_at', 'unknown')}` · engine "
        f"`{corr_data.get('engine_version', 'unknown')}` · schema "
        f"`{corr_data.get('schema_version', 'unknown')}` · git "
        f"`{str(corr_data.get('git_commit') or 'unavailable')[:12]}` · seed "
        f"`{corr_data.get('seed', '—')}` · random cases `{corr_data.get('random_count', '—')}`",
        "",
    ]
    if corr_data.get("random_error"):
        lines += [f"> Random-case note: {esc(corr_data.get('random_error'))}", ""]
    lines += [
        "## Summary",
        "",
        md_table(["Language", "Status", "Passed", "Failed", "Skipped", "Timeouts", "Total",
                  "Pass rate", "Categories supported", "Failures listed"], rows),
    ]
    if summary:
        summary_rows_data = [[k, v] for k, v in summary.items()]
        lines += ["### Overall summary fields", "", md_table(["Field", "Value"], summary_rows_data)]

    lines += ["## Per-language category results", ""]
    for slug, entry in sorted(idx.items(), key=lambda kv: str(kv[1].get("language", kv[0])).casefold()):
        cs = correctness_summary(entry)
        language = entry.get("language", slug)
        lines += [
            f"### {language} (`{slug}`)",
            "",
            f"- Status: `{cs.get('status')}` · implementation version "
            f"`{entry.get('implementation_version', '—')}` · command "
            f"`{entry.get('command', '—')}` · feature coverage "
            f"`{entry.get('feature_coverage', '—')}`",
        ]
        if cs.get("reason"):
            lines.append(f"- Reason: {esc(cs['reason'])}")
        lines.append("")
        cat_rows = []
        for cat in CATEGORIES + [c for c in cs["categories"] if c not in CATEGORIES]:
            cdata = cs["categories"].get(cat)
            if not isinstance(cdata, dict):
                continue
            cat_rows.append([
                cat, "yes" if cdata.get("supported") else "no",
                cdata.get("total"), cdata.get("passed"), cdata.get("failed"),
                cdata.get("skipped"),
            ])
        lines.append(md_table(["Category", "Supported", "Total", "Passed", "Failed", "Skipped"],
                              cat_rows))
        failures = cs.get("failures") or []
        if failures:
            lines += ["**Failures (up to 10 shown):**", ""]
            for failure in failures[:10]:
                lines.append(f"- {esc(json.dumps(failure, ensure_ascii=False) if not isinstance(failure, str) else failure)}")
            lines.append("")
        else:
            lines += ["No failures recorded.", ""]
    lines += [
        "## Notes",
        "",
        "- This report is generated from `benchmarks/results/correctness.json`; it does not "
        "run tests itself. `tests/engine.py` owns that file.",
        "- Skipped tests are categories not claimed in the manifest `supported` list; pass "
        "rate is computed over executed tests (passed / (passed + failed + timeouts)).",
        "",
    ]
    return "\n".join(lines)


def build_language_report(slug: str, lang: dict, result: dict, out_dir: Path,
                          results_path: Path, correctness_path: Path,
                          corr_idx: dict[str, dict]) -> str:
    reports_dir = out_dir / "reports"
    lang_reports_dir = reports_dir / "languages"
    language = lang.get("language", slug)
    status = lang.get("status", "unavailable")
    runtime = lang.get("runtime") or {}
    cs = correctness_summary(corr_idx.get(slug))
    fc = lang.get("feature_coverage") or {}

    lines = [
        f"# {language} (`{slug}`) — Benchmark Report",
        "",
        mode_banner(result),
        "",
        run_meta(result),
        "",
        f"[Back to overview](../../README.md) · [Latency](../ranking_latency.md) · "
        f"[Throughput](../ranking_throughput.md) · [Memory](../memory.md) · "
        f"[Accuracy](../accuracy.md) · [Coverage](../coverage.md) · [Tests](../tests.md) · "
        f"{doc_links(result, out_dir, results_path, correctness_path, lang_reports_dir)}",
        "",
        "## Status",
        "",
        f"- **Overall status:** `{status}`",
        f"- **Error:** {esc(lang.get('error')) if lang.get('error') else '—'}",
        f"- **Implementation version:** `{lang.get('implementation_version') or '—'}`",
        f"- **Manifest status:** `{runtime.get('manifest_status') or '—'}` · manifest schema "
        f"`{runtime.get('manifest_schema_version') or '—'}`",
        f"- **Run command:** `{runtime.get('run_command') or lang.get('run_command') or '—'}`",
        f"- **Run flags:** {esc(json.dumps(runtime.get('run_flags'), ensure_ascii=False)) if runtime.get('run_flags') is not None else '—'}",
        f"- **Build command:** `{runtime.get('build_command') or lang.get('build_command') or '—'}`",
        f"- **Build flags:** {esc(json.dumps(runtime.get('build_flags'), ensure_ascii=False)) if runtime.get('build_flags') is not None else '—'}",
        f"- **Toolchain:** {', '.join(str(x) for x in (runtime.get('toolchain') or [])) or '—'}",
    ]
    compiler = runtime.get("compiler")
    if isinstance(compiler, dict):
        lines.append(f"- **Compiler/runtime metadata:** {esc(compiler.get('name', '—'))} "
                     f"({esc(compiler.get('kind', '—'))}, version "
                     f"{esc(compiler.get('version') or 'unpinned')})")
    deps = runtime.get("dependencies")
    if isinstance(deps, list):
        lines.append(f"- **Dependencies:** {', '.join(str(d) for d in deps) if deps else 'none (stdlib only)'}")
    lines.append(f"- **Manifest notes:** {esc(lang.get('notes') or runtime.get('manifest_notes') or '—')}")
    lines.append("")

    # Runtime / compiler versions.
    rv = runtime.get("runtime_versions") or {}
    rvd = runtime.get("runtime_version_details") or {}
    if rv or rvd:
        exe_names = sorted(set(rv) | set(rvd))
        version_rows = []
        for exe in exe_names:
            detail = rvd.get(exe) if isinstance(rvd.get(exe), dict) else {}
            version = detail.get("version") if detail else rv.get(exe)
            vstatus = detail.get("status") or ("passed" if version else "unavailable")
            cmd = detail.get("command_display") or "—"
            reason = detail.get("reason") or ""
            version_rows.append([exe, version or "—", vstatus, cmd, reason])
        probe = runtime.get("runtime_version_probe") or {}
        lines += [
            "### Runtime / compiler versions",
            "",
            f"- Probe timeout: {esc(probe.get('timeout_seconds', '—'))} s · env: "
            f"{esc(probe.get('env', '—'))}",
            "",
            md_table(["Executable", "Version", "Status", "Command", "Reason"], version_rows),
        ]
    else:
        lines += [
            "### Runtime / compiler versions",
            "",
            "_Runtime version probing was not recorded in this result file (engine < 1.1.0)._",
            "",
        ]

    # Measurement context.
    ctx = lang.get("measurement_context") or {}
    if ctx:
        ctx_rows = [
            ["Mode", ctx.get("mode")],
            ["Quick mode", ctx.get("quick")],
            ["Samples requested (per expression)", ctx.get("samples_requested")],
            ["Single-expression mode", ctx.get("single_expressions_mode")],
            ["Single expressions", ", ".join(ctx.get("single_expressions") or [])],
            ["Batch repeats requested", ctx.get("repeats_requested")],
            ["Per-process timeout (s)", ctx.get("timeout_seconds")],
            ["Build timeout (s)", ctx.get("build_timeout_seconds")],
            ["Output cap (bytes)", ctx.get("max_output_bytes")],
            ["Verification tolerance", ctx.get("tolerance")],
            ["Env policy", ctx.get("env_policy")],
            ["Working directory", ctx.get("working_dir")],
            ["Concurrency", ctx.get("benchmark_concurrency")],
            ["Clock", ctx.get("clock")],
            ["Memory sampling", ctx.get("memory_sampling")],
            ["CPU sampling", ctx.get("cpu_sampling")],
            ["Statistics", json.dumps(ctx.get("statistics"), ensure_ascii=False)
             if isinstance(ctx.get("statistics"), dict) else ctx.get("statistics")],
            ["Workloads", ", ".join(ctx.get("workloads") or [])],
        ]
        lines += [
            "## Measurement context",
            "",
            md_table(["Field", "Value"], ctx_rows),
        ]
    else:
        lines += [
            "## Measurement context",
            "",
            "_Measurement context was not recorded in this result file (engine < 1.1.0)._",
            "",
        ]

    # Environment summary for this language report.
    hw = result.get("hardware") or {}
    env = result.get("environment") or {}
    env_rows = [
        ["Run timestamp (UTC)", result.get("timestamp_utc")],
        ["Mode", result.get("mode")],
        ["Engine / schema / workloads",
         f"{result.get('engine_version', '—')} / {result.get('schema_version', '—')} / "
         f"{result.get('workload_version', '—')}"],
        ["Git commit", result.get("git_commit") or env.get("git_commit") or "unavailable"],
        ["Git branch", result.get("git_branch") or env.get("git_branch") or "unavailable"],
        ["Platform", hw.get("platform")],
        ["OS build", hw.get("os_build") or env.get("os_build")],
        ["CPU model", hw.get("cpu_model")],
        ["CPU logical / physical",
         f"{hw.get('cpu_count', '—')} / {hw.get('cpu_count_physical', '—')}"],
        ["CPU freq current / max (MHz)",
         f"{hw.get('cpu_freq_current_mhz', '—')} / {hw.get('cpu_freq_max_mhz', '—')}"],
        ["Total / available RAM (GB)",
         f"{hw.get('total_ram_gb', '—')} / {hw.get('available_ram_gb', '—')}"],
        ["Swap total / used (GB)",
         f"{hw.get('swap_total_gb', '—')} / {hw.get('swap_used_gb', '—')}"],
        ["Disk free / total (GB)",
         f"{hw.get('disk_free_gb', '—')} / {hw.get('disk_total_gb', '—')} "
         f"({hw.get('disk_path', '—')})"],
        ["Locale / timezone",
         f"{hw.get('locale') or env.get('locale') or '—'} / "
         f"{hw.get('timezone') or env.get('timezone') or '—'}"],
        ["perf_counter resolution (ns)",
         hw.get("perf_counter_resolution_ns") or env.get("perf_counter_resolution_ns")],
        ["Python / psutil",
         f"{env.get('python_version') or hw.get('python_version') or '—'} / "
         f"{env.get('psutil_version') or hw.get('psutil_version') or '—'}"],
        ["Python compiler", env.get("python_compiler") or hw.get("python_compiler")],
        ["Benchmark concurrency",
         hw.get("benchmark_concurrency") or env.get("benchmark_concurrency")],
        ["Measurement uncertainty notes",
         hw.get("measurement_uncertainty_notes") or env.get("measurement_uncertainty_notes")],
    ]
    lines += [
        "## Environment",
        "",
        md_table(["Field", "Value"], env_rows),
    ]

    # Metrics table.
    metric_rows = []
    for name in METRIC_ORDER:
        m = get_metric(lang, name)
        if not m:
            continue
        stats = m.get("stats") if isinstance(m.get("stats"), dict) else {}
        note = m.get("reason") or m.get("notes") or ""
        extra_bits = []
        if m.get("workload"):
            extra_bits.append(f"workload: {m['workload']}")
        if m.get("artifact"):
            extra_bits.append(f"artifact: {m['artifact']}")
        if m.get("source"):
            extra_bits.append(f"source: {m['source']}")
        if m.get("repeats_completed") is not None:
            extra_bits.append(f"repeats: {m.get('repeats_completed')}/"
                              f"{m.get('repeats_requested', '—')}")
        if extra_bits:
            note = (note + "; " if note else "") + "; ".join(extra_bits)
        metric_rows.append([
            METRIC_LABELS.get(name, name), m.get("status", "unavailable"),
            fmt_metric_value(m), m.get("unit", METRIC_UNITS.get(name, "—")),
            stats.get("p50"), stats.get("ci95_low"), stats.get("ci95_high"),
            stats.get("p95"), stats.get("p99"), stats.get("n"), note,
        ])
    lines += [
        "## Metrics",
        "",
        md_table(["Metric", "Status", "Value", "Unit", "p50", "CI95 low", "CI95 high",
                  "p95", "p99", "n", "Notes / reason"], metric_rows),
        "## Raw samples and aggregates",
        "",
    ]
    raw_rows = []
    dist_rows = []
    for name in METRIC_ORDER:
        m = get_metric(lang, name)
        if not m:
            continue
        stats = m.get("stats") if isinstance(m.get("stats"), dict) else {}
        samples = m.get("samples")
        if isinstance(samples, list):
            if len(samples) <= 30:
                samples_text = ", ".join(str(s) for s in samples)
            else:
                samples_text = ", ".join(str(s) for s in samples[:20]) + f", … ({len(samples)} total)"
        else:
            samples_text = "—"
        raw_rows.append([
            name, m.get("status"), stats.get("n", "—"), stats.get("mean", "—"),
            stats.get("median", "—"), stats.get("min", "—"), stats.get("max", "—"),
            stats.get("stdev", "—"), stats.get("variance", "—"),
            stats.get("p50", "—"), stats.get("p95", "—"),
            stats.get("p99", "—"), samples_text,
        ])
        dist_rows.append([
            name, stats.get("p25", "—"), stats.get("p50", "—"), stats.get("p75", "—"),
            stats.get("p90", "—"), stats.get("p95", "—"), stats.get("p99", "—"),
            stats.get("iqr", "—"), stats.get("cv_percent", "—"),
            stats.get("sem", "—"), stats.get("ci95_low", "—"),
            stats.get("ci95_high", "—"), stats.get("ci95_method", "—"),
        ])
    lines += [
        md_table(["Metric", "Status", "n", "mean", "median", "min", "max", "stdev",
                  "variance", "p50", "p95", "p99", "Samples"], raw_rows),
        "### Distribution and uncertainty",
        "",
        md_table(["Metric", "p25", "p50", "p75", "p90", "p95", "p99", "IQR",
                  "CV%", "SEM", "CI95 low", "CI95 high", "CI95 method"], dist_rows),
    ]

    # Explicit unavailable / non-passed metrics.
    non_passed_rows = []
    seen_metrics = set()
    for name in METRIC_ORDER:
        m = get_metric(lang, name)
        if not m:
            continue
        seen_metrics.add(name)
        if m.get("status") != "passed":
            non_passed_rows.append([
                METRIC_LABELS.get(name, name), name, m.get("status", "unavailable"),
                m.get("reason") or m.get("notes") or "—",
            ])
    for name, m in (lang.get("metrics") or {}).items():
        if name in seen_metrics or not isinstance(m, dict):
            continue
        if m.get("status") != "passed":
            non_passed_rows.append([
                METRIC_LABELS.get(name, name), name, m.get("status", "unavailable"),
                m.get("reason") or m.get("notes") or "—",
            ])
    lines += [
        "## Unavailable / non-passed metrics",
        "",
        md_table(["Metric", "Key", "Status", "Reason"], non_passed_rows),
    ]

    # Startup sequence.
    seq = lang.get("startup_sequence_ms") or []
    seq_details = lang.get("startup_sequence_details") or []
    lines += [
        "## Startup sequence (first launches after build)",
        "",
    ]
    if seq:
        lines.append(f"- Durations (ms): {', '.join(str(x) for x in seq)}")
        lines.append("")
        if seq_details:
            srows = [[d.get("launch_index"), d.get("expression_id"), d.get("phase"),
                      fmt_ms(d.get("duration_ms")), d.get("status"),
                      d.get("returncode"), fmt_ms(d.get("cpu_total_ms"))]
                     for d in seq_details]
            lines.append(md_table(["#", "Expression", "Phase", "Duration (ms)", "Status",
                                   "Exit", "CPU total (ms)"], srows))
    else:
        lines.append("_Startup sequence not recorded in this result file (engine < 1.1.0)._")
        lines.append("")

    # Per-expression single-expression latency.
    single = lang.get("single_expression_workloads") or {}
    lines += [
        "## Single-expression latency (separate processes)",
        "",
    ]
    if single:
        srows = []
        for sid, obj in single.items():
            stats = obj.get("stats") if isinstance(obj.get("stats"), dict) else {}
            cpu = ((obj.get("cpu_time_ms") or {}).get("stats")
                   if isinstance(obj.get("cpu_time_ms"), dict) else None) or {}
            expected = obj.get("expected")
            if obj.get("kind") == "error":
                expected_text = f"Error: {obj.get('expected_error')} (exit 1, stderr)"
            else:
                expected_text = expected
            errors = obj.get("errors") or []
            reason = obj.get("reason") or (errors[0] if errors else "")
            srows.append([
                sid, obj.get("expr"), obj.get("kind"), obj.get("status"),
                obj.get("n"), fmt_ms(stats.get("p50")),
                fmt_ms(stats.get("ci95_low")), fmt_ms(stats.get("ci95_high")),
                fmt_ms(stats.get("p95")), fmt_ms(stats.get("min")),
                fmt_ms(stats.get("max")), fmt_ms(cpu.get("p50")),
                f"{obj.get('verified', '—')}/{obj.get('total', '—')}",
                expected_text, reason,
            ])
        lines += [
            "Each expression is launched in separate processes; timings include process "
            "spawn, runtime startup and I/O (not pure computation). The `simple` expression "
            "reuses the warm samples; its cold launch is listed under `startup_sequence_ms` "
            "and `cold_startup_ms`.",
            "",
            md_table(["ID", "Expression", "Kind", "Status", "n", "p50 (ms)", "CI95 low",
                      "CI95 high", "p95 (ms)", "min (ms)", "max (ms)", "CPU p50 (ms)",
                      "Verified", "Expected", "Reason / errors"], srows),
        ]
    else:
        lines += ["_Single-expression workloads not recorded in this result file._", ""]

    # Workloads.
    wl_rows = []
    for wid, wl in (lang.get("workloads") or {}).items():
        corr = wl.get("correctness") or {}
        tm = wl.get("throughput_expr_per_sec") or {}
        bt = wl.get("batch_time_ms") or {}
        mem = wl.get("memory") or {}
        cpu_m = wl.get("cpu_time_ms") or {}
        wl_rows.append([
            wid, wl.get("kind"), wl.get("count"), wl.get("status"),
            f"{corr.get('verified_outputs', '—')}/{corr.get('total', '—')}",
            fmt_rate(corr.get("pass_rate")),
            fmt_ms(bt.get("value")) if bt.get("status") == "passed" else "—",
            fmt_throughput(tm.get("value")) if tm.get("status") == "passed" else "—",
            fmt_mb(mem.get("peak_memory_mb")),
            f"{wl.get('repeats_completed', '—')}/{wl.get('repeats_requested', '—')}",
            fmt_ms(cpu_m.get("value")) if cpu_m.get("status") == "passed" else "—",
            corr.get("max_abs_error") if corr.get("max_abs_error") is not None else "—",
            corr.get("max_rel_error") if corr.get("max_rel_error") is not None else "—",
            wl.get("error") or "",
        ])
    lines += [
        "## Workloads",
        "",
        md_table(["Workload", "Kind", "Count", "Status", "Verified", "Pass rate",
                  "Batch time (ms)", "Throughput (expr/s)", "Peak RAM (MB)", "Repeats",
                  "CPU (ms)", "Max abs err", "Max rel err", "Error"], wl_rows),
    ]
    mismatch_sections = []
    for wid, wl in (lang.get("workloads") or {}).items():
        corr = wl.get("correctness") or {}
        mismatches = corr.get("mismatches") or []
        if mismatches:
            mismatch_sections.append(f"### {wid} mismatches (first {len(mismatches)} of "
                                     f"{corr.get('mismatches_total', len(mismatches))})")
            mismatch_sections.append("")
            mrows = [[m.get("case_id"), m.get("expr"), m.get("expected"), m.get("actual"),
                      m.get("reason")] for m in mismatches]
            mismatch_sections.append(md_table(["Case", "Expression", "Expected", "Actual", "Reason"], mrows))
        if any(k in corr for k in ("max_abs_error", "max_rel_error", "rmse")):
            mismatch_sections.append(
                f"- **{wid} accuracy errors:** numeric cases {corr.get('numeric_cases', '—')} "
                f"(compared {corr.get('numeric_compared', '—')}), error cases "
                f"{corr.get('error_cases', '—')} · max abs {corr.get('max_abs_error', '—')} · "
                f"max rel {corr.get('max_rel_error', '—')} · mean abs "
                f"{corr.get('mean_abs_error', '—')} · mean rel {corr.get('mean_rel_error', '—')} · "
                f"RMSE {corr.get('rmse', '—')} · aggregate verified "
                f"{corr.get('aggregate_verified_outputs', '—')}/{corr.get('aggregate_total', '—')}"
            )
        repeats = wl.get("repeats") or []
        if repeats:
            rrows = []
            for rep in repeats:
                rrows.append([
                    rep.get("repeat"), rep.get("status"), fmt_ms(rep.get("duration_ms")),
                    fmt_throughput(rep.get("throughput_expr_per_sec")),
                    f"{rep.get('verified_outputs', '—')}/{rep.get('total', '—')}",
                    fmt_rate(rep.get("pass_rate")),
                    fmt_mb(rep.get("peak_rss_mb")), fmt_ms(rep.get("cpu_total_ms")),
                    rep.get("cpu_utilization_percent"), rep.get("exit_code"),
                    rep.get("correctness_status"),
                    rep.get("max_abs_error"), rep.get("max_rel_error"),
                    rep.get("error") or "",
                ])
            mismatch_sections.append("")
            mismatch_sections.append(f"#### {wid} repeats ({wl.get('repeats_completed', '—')} "
                                     f"completed of {wl.get('repeats_requested', '—')} requested)")
            mismatch_sections.append("")
            mismatch_sections.append(md_table(
                ["Repeat", "Status", "Duration (ms)", "Throughput (expr/s)", "Verified",
                 "Pass rate", "Peak RSS (MB)", "CPU total (ms)", "CPU util %", "Exit",
                 "Correctness", "Max abs err", "Max rel err", "Error"], rrows))
        mem = wl.get("memory") or {}
        if mem:
            mem_stats = mem.get("stats") if isinstance(mem.get("stats"), dict) else {}
            mismatch_sections.append(
                f"- **{wid} memory:** {fmt_mb(mem.get('peak_memory_mb'))} MB · status "
                f"`{mem.get('status')}` · polls {mem.get('polls', '—')} · repeats "
                f"{mem.get('repeats', '—')} · repeat min/max/mean "
                f"{mem_stats.get('min', '—')}/{mem_stats.get('max', '—')}/{mem_stats.get('mean', '—')} MB · "
                f"{mem.get('method') or 'method unavailable'}"
                + (f" · {mem.get('reason')}" if mem.get("reason") else "")
            )
    if mismatch_sections:
        lines += ["### Workload details", ""] + mismatch_sections + [""]

    # Correctness.
    corr = lang.get("correctness") or {}
    lines += [
        "## Correctness (benchmark run)",
        "",
        f"- Status: `{corr.get('status', '—')}`",
        f"- Batch outputs verified: {corr.get('workload_verified_outputs', '—')}/"
        f"{corr.get('workload_total_outputs', '—')} "
        f"(pass rate {fmt_rate(corr.get('workload_pass_rate'))})",
    ]
    if corr.get("aggregate_workload_total_outputs") is not None:
        lines.append(
            f"- Aggregate across repeats: {corr.get('aggregate_workload_verified_outputs', '—')}/"
            f"{corr.get('aggregate_workload_total_outputs', '—')} "
            f"(pass rate {fmt_rate(corr.get('aggregate_workload_pass_rate'))})"
        )
    cold = corr.get("cold_single") or {}
    warm = corr.get("warm_single") or {}
    lines.append(f"- Cold single (`2 + 3 * 4`): status `{cold.get('status', '—')}`, verified "
                 f"{cold.get('verified', '—')}/{cold.get('total', '—')}"
                 + (f", error: {esc(cold.get('error'))}" if cold.get("error") else ""))
    lines.append(f"- Warm single (`2 + 3 * 4`): status `{warm.get('status', '—')}`, verified "
                 f"{warm.get('verified', '—')}/{warm.get('total', '—')}")
    if warm.get("errors"):
        lines.append(f"- Warm single errors: {esc('; '.join(str(e) for e in warm['errors']))}")
    single_corr = corr.get("single_expressions") or {}
    if single_corr:
        bits = [f"{sid}: {entry.get('status')} ({entry.get('verified')}/{entry.get('total')})"
                for sid, entry in single_corr.items()]
        lines.append("- Single-expression workloads: " + "; ".join(bits))
    acc_errors = corr.get("accuracy_errors")
    if isinstance(acc_errors, dict):
        lines.append(
            f"- Accuracy error summary (max across workloads): max abs "
            f"{acc_errors.get('max_abs_error', '—')} · max rel "
            f"{acc_errors.get('max_rel_error', '—')} · max RMSE "
            f"{acc_errors.get('max_rmse', '—')} · numeric cases "
            f"{acc_errors.get('numeric_cases', '—')} (compared "
            f"{acc_errors.get('numeric_compared', '—')}) · error cases "
            f"{acc_errors.get('error_cases', '—')}"
        )
    if corr.get("reason"):
        lines.append(f"- Reason: {esc(corr.get('reason'))}")
    if corr.get("notes"):
        lines.append(f"- Notes: {esc(corr.get('notes'))}")
    shared = corr.get("shared_tests") if isinstance(corr.get("shared_tests"), dict) else None
    if shared:
        lines += [
            "",
            "### Shared test vectors (from correctness.json)",
            "",
            f"- Status: `{shared.get('status', '—')}` · passed {shared.get('passed', '—')}/"
            f"{shared.get('total', '—')} · pass rate {fmt_rate(shared.get('pass_rate'))} · "
            f"failed {shared.get('failed', '—')} · skipped {shared.get('skipped', '—')} · "
            f"timeouts {shared.get('timeouts', '—')} · categories "
            f"{shared.get('categories_supported', '—')}/{shared.get('categories_total', '—')}"
            + (f" · reason: {esc(shared.get('reason'))}" if shared.get("reason") else ""),
        ]
    elif cs:
        lines += [
            "",
            "### Shared test vectors (from correctness.json)",
            "",
            f"- Status: `{cs.get('status')}` · passed {cs.get('passed', '—')}/"
            f"{cs.get('total', '—')} · pass rate {fmt_rate(cs.get('rate'))} · failed "
            f"{cs.get('failed', '—')} · skipped {cs.get('skipped', '—')} · timeouts "
            f"{cs.get('timeouts', '—')}",
        ]
    lines.append("")

    # Feature coverage.
    lines += [
        "## Feature coverage",
        "",
        f"- Coverage: {fmt_rate(fc.get('value'))} ({len(fc.get('covered') or [])}/"
        f"{fc.get('total_categories', len(CATEGORIES))} spec categories)",
        f"- Category counts: covered {fc.get('categories_covered', len(fc.get('covered') or []))} · "
        f"missing {fc.get('categories_missing', len(fc.get('missing') or []))} · total "
        f"{fc.get('categories_total', fc.get('total_categories', len(CATEGORIES)))}",
        f"- Supported (manifest): {', '.join(fc.get('supported') or []) or '—'}",
        f"- Covered: {', '.join(fc.get('covered') or []) or '—'}",
        f"- Missing: {', '.join(fc.get('missing') or []) or 'none'}",
    ]
    if fc.get("features_total"):
        lines.append(f"- Features declared true: {fc.get('features_true', 0)}/{fc.get('features_total')}"
                     + (f" · false: {fc.get('features_false', fc.get('features_total', 0) - fc.get('features_true', 0))}"
                        if fc.get("features_false") is not None or fc.get("features_total") else "")
                     + (f" · mandatory tier {fc.get('mandatory_total')}"
                        if fc.get("mandatory_total") is not None else "")
                     + (f" · optional tier {fc.get('optional_total')}"
                        if fc.get("optional_total") is not None else ""))
    if fc.get("features_false_list"):
        lines.append(f"- Features declared false: {', '.join(fc.get('features_false_list') or [])}")
    if fc.get("reason"):
        lines.append(f"- Reason: {esc(fc.get('reason'))}")
    lines.append("")

    # Source and artifact.
    src = lang.get("source") or {}
    lines += [
        "## Source and artifact",
        "",
        f"- Source total: {fmt_bytes(src.get('source_size_bytes'))} · "
        f"{fmt_int(src.get('loc'))} non-empty/non-comment-ish lines · "
        f"{fmt_int(src.get('comments'))} comment-ish lines · "
        f"{fmt_int(src.get('blanks'))} blank lines · "
        f"{fmt_int(src.get('total_lines'))} total lines",
    ]
    src_files = src.get("files") or []
    if src_files:
        lines.append("")
        lines.append(md_table(
            ["Source file", "Bytes", "LOC", "Comments", "Blanks", "Total lines", "SHA-256"],
            [[f.get("path"), f.get("bytes"), f.get("loc"), f.get("comments", "—"),
              f.get("blanks", "—"), f.get("total_lines", "—"),
              (f.get("sha256") or "—")[:16] + ("…" if f.get("sha256") else "")]
             for f in src_files]))
    art = get_metric(lang, "artifact_size_bytes")
    if art.get("status") == "passed":
        lines += [
            "",
            f"- Artifact: `{art.get('artifact')}` · {fmt_bytes(art.get('value'))} · "
            f"{art.get('notes') or ''}",
        ]
        candidates = art.get("candidates") or []
        if candidates:
            lines.append("")
            lines.append(md_table(["Candidate artifact", "Bytes"],
                                  [[c.get("path"), c.get("bytes")] for c in candidates]))
    else:
        lines += ["", f"- Artifact: {art.get('status', 'unavailable')} — {esc(art.get('reason') or '—')}"]
    lines += [
        "",
        "## Limitations",
        "",
        "- Timings are end-to-end process wall times (spawn + runtime startup + I/O + "
        "evaluation); they are not pure computation latency.",
        "- `startup_only_ms`, `ipc_overhead_ms`, in-process parsing and computation latency "
        "are not separately measurable across the CLI process boundary (`unavailable`).",
        "- CPU time is a lower bound from ~5 ms psutil process-tree polling; utilization is "
        "summed across threads/processes and may exceed 100%.",
        "- Peak memory is a lower bound from ~5 ms psutil polling of the process tree; "
        "workload peaks are the max across sequential repeats.",
        "- Percentiles use linear interpolation; CI95 uses t(df=n-1) for n>=2, subject to the stored ci95_method (small-sample intervals are wide/indicative).",
        "- Dev-mode results are indicative only and are not official records.",
        f"- See [docs/LIMITATIONS.md]({rel_link(ROOT / 'docs' / 'LIMITATIONS.md', lang_reports_dir)}) "
        f"and [docs/BENCHMARK_METHODOLOGY.md]({rel_link(ROOT / 'docs' / 'BENCHMARK_METHODOLOGY.md', lang_reports_dir)}).",
        "",
    ]
    return "\n".join(lines)


def progress_section(progress, progress_path: Path, out_dir: Path) -> str:
    if progress is None:
        return (
            "## Project progress\n\n"
            "_`registry/progress.json` is not present in this checkout; see "
            "`registry/` when the progress tracker has run._\n"
        )
    lines = ["## Project progress", ""]
    if progress_path.is_file():
        lines.append(f"Source: [{rel_link(progress_path, out_dir)}]({rel_link(progress_path, out_dir)}).")
        lines.append("")
    summary = None
    if isinstance(progress, dict) and isinstance(progress.get("counts"), dict):
        summary = progress["counts"]
    elif isinstance(progress, dict) and isinstance(progress.get("summary"), dict):
        summary = progress["summary"]
    if not isinstance(summary, dict):
        summary = ({k: v for k, v in progress.items() if isinstance(v, (str, int, float, bool))}
                   if isinstance(progress, dict) else {})
    if isinstance(progress, dict):
        meta_bits = []
        for key in ("schema_version", "generated_at", "git_commit"):
            if progress.get(key) is not None:
                meta_bits.append(f"`{key}`: {progress.get(key)}")
        if isinstance(progress.get("languages"), list):
            meta_bits.append(f"tracked languages: {len(progress['languages'])}")
        if meta_bits:
            lines.append("- " + " · ".join(str(b) for b in meta_bits))
            lines.append("")
    if summary:
        lines.append(md_table(["Field", "Value"], [[k, v] for k, v in summary.items()]))
    else:
        lines.append("_No scalar summary fields found in `registry/progress.json`._\n")
    return "\n".join(lines)


def build_readme(result: dict, corr_data, corr_err: str | None, corr_path: Path,
                 progress, progress_path: Path, out_dir: Path,
                 results_path: Path) -> str:
    corr_idx = correctness_index(corr_data)
    rows = summary_rows(result, corr_idx)
    summary_table_rows = []
    for r in rows:
        summary_table_rows.append([
            f"[{r['language']}](reports/languages/{r['slug']}.md)",
            f"`{r['status']}`",
            fmt_ms(r["cold"]),
            fmt_ms(r["warm_p50"]),
            f"{fmt_ms(r['warm_ci95_low'])} – {fmt_ms(r['warm_ci95_high'])}"
            if r["warm_ci95_low"] is not None or r["warm_ci95_high"] is not None else "—",
            fmt_ms(r["cpu_time"]),
            fmt_throughput(r["throughput"]),
            fmt_mb(r["memory"]),
            fmt_int(r["loc"]),
            fmt_rate(r["tests_rate"]),
            fmt_rate(r["coverage"]),
        ])
    hw_rows = hardware_rows(result)
    env = result.get("environment") or {}
    manifest = env.get("workload_manifest") if isinstance(env.get("workload_manifest"), dict) else {}
    checksums = env.get("workload_checksums") if isinstance(env.get("workload_checksums"), dict) else {}
    env_rows = [
        ["Timestamp (UTC)", result.get("timestamp_utc")],
        ["Mode", result.get("mode")],
        ["Engine version", result.get("engine_version")],
        ["Schema version", result.get("schema_version")],
        ["Workload version", result.get("workload_version")],
        ["Workload manifest version", manifest.get("version") or env.get("workload_version")],
        ["Workload manifest SHA-256", manifest.get("sha256") or "unavailable"],
        ["Workload checksums recorded",
         f"{len(checksums)} file(s)" if checksums else "unavailable"],
        ["Git commit", result.get("git_commit") or "unavailable"],
        ["Git branch", result.get("git_branch") or env.get("git_branch") or "unavailable"],
        ["Quick mode", env.get("quick")],
        ["Warm samples requested (per expression)", env.get("samples_requested")],
        ["Batch repeats requested", env.get("repeats_requested")],
        ["Single-expression set", env.get("single_expressions_mode")],
        ["Single expressions", ", ".join(env.get("single_expressions") or []) or "—"],
        ["Benchmark concurrency", env.get("benchmark_concurrency")],
        ["Per-process timeout (s)", env.get("timeout_seconds")],
        ["Build timeout (s)", env.get("build_timeout_seconds")],
        ["Output cap (bytes)", env.get("max_output_bytes")],
        ["Workloads", ", ".join(env.get("workload_ids") or [])],
    ]
    langs = result.get("languages") or {}
    lang_links = []
    for slug, lang in sorted(langs.items(), key=lambda kv: str(kv[1].get("language", kv[0])).casefold()):
        lang_links.append([
            f"[{lang.get('language', slug)}](reports/languages/{slug}.md)",
            f"`{lang.get('status', 'unavailable')}`",
            lang.get("implementation_version") or "—",
            lang.get("error") or "",
        ])

    csv_path = results_path.parent / "latest.csv"
    if not csv_path.is_file():
        csv_path = out_dir / "results" / "latest.csv"
    manifest_path = ROOT / "benchmarks" / "workloads" / "v1" / "manifest.json"

    lines = [
        "# Polycalc Benchmarks",
        "",
        mode_banner(result),
        "",
        run_meta(result),
        "",
        "## Overview",
        "",
        "This directory is the generated home of the Polycalc benchmark platform. "
        "Deterministic workloads (`workloads.v1`) are evaluated by the centralized engine "
        "(`benchmarks/runner/bench.py`) against the independent high-precision reference "
        "(`benchmarks/runner/reference.py`), with reporting in "
        "`benchmarks/runner/report.py`.",
        "",
        "Every timing is an end-to-end subprocess measurement. Unavailable metrics are "
        "shown as `—` here and carry an explicit status and reason in the per-language "
        "reports; values are never fabricated. Only verified results (overall status "
        "`passed` and metric status `passed`) are ranked.",
        "",
        "## Methodology",
        "",
        f"- [Benchmark methodology]({rel_link(ROOT / 'docs' / 'BENCHMARK_METHODOLOGY.md', out_dir)})",
        f"- [Known limitations]({rel_link(ROOT / 'docs' / 'LIMITATIONS.md', out_dir)})",
        f"- [Security model]({rel_link(ROOT / 'docs' / 'SECURITY.md', out_dir)})",
        f"- [Workload manifest]({rel_link(manifest_path, out_dir)}) — version "
        f"`{result.get('workload_version', 'unknown')}`, deterministic seed and sizes",
        f"- [Benchmark engine source]({rel_link(ROOT / 'benchmarks' / 'runner' / 'bench.py', out_dir)}) · "
        f"[workload generator]({rel_link(ROOT / 'benchmarks' / 'workloads' / 'generate.py', out_dir)}) · "
        f"[report generator]({rel_link(ROOT / 'benchmarks' / 'runner' / 'report.py', out_dir)})",
        "- [Correctness test report](reports/tests.md)"
        + (f" and [correctness.json]({rel_link(corr_path, out_dir)})"
           if corr_data is not None else " (correctness report currently unavailable)"),
        "",
        "### Metric definitions (short)",
        "",
        "- **Cold startup (ms):** first process launch + evaluation of `2 + 3 * 4` after the "
        "build step (one sample). Includes runtime startup; OS caches are not forcibly flushed.",
        "- **Warm e2e p50 (ms):** subsequent separate process launches + evaluation of "
        "`2 + 3 * 4`; the headline aggregate is the p50 of the warm samples. Full statistics "
        "(mean, median, min/max, stdev, variance, SEM, CI95, p25/p50/p75/p90/p95/p99, IQR, "
        "CV%) are stored in JSON and per-language reports. CI95 uses t(df=n-1) for n>=2 in engine 1.1.1 (n=1 dispersion fields are null).",
        "- **Single-expression workloads:** separate-process end-to-end latency for "
        "`simple`, `trig`, `nested` (core) plus `precision` and an `error` case when "
        "`--single-expressions all` (default in official mode). Error cases expect exit 1 "
        "and `Error: <kind>` on stderr.",
        "- **Startup sequence (ms):** durations of the first up to 5 launches after build "
        "(including the cold launch) so warm-up is visible.",
        "- **CPU time (ms):** psutil process-tree user+system CPU time sampled every ~5 ms "
        "(lower bound; final exit time between polls may be missed). Utilization may exceed "
        "100% on multi-core runs.",
        "- **Batch throughput (expr/s):** each workload is evaluated through the stdin "
        "protocol by sequential repeated processes (`--repeats`; default quick 1 / dev 2 / "
        "official 5); every repeat is verified. Includes process startup and I/O. The "
        "representative workload is `mixed_1000` when present, else `mixed_100`, else the "
        "largest verified workload; headline value is p50 across repeats.",
        "- **Peak RAM (MB):** peak process-tree RSS sampled with `psutil` every ~5 ms during "
        "batch runs; a lower bound, not an exact peak. Workload values are the max across "
        "repeats (repeat-level stats stored); the representative value is the peak of the "
        "representative batch workload (`mixed_1000`, else `mixed_100`, else the largest "
        "workload).",
        "- **Accuracy errors:** every verified workload records numeric/error case counts, "
        "max/mean absolute and relative error, and RMSE against the high-precision reference.",
        "- **Source LOC:** non-empty, non-comment-ish lines of manifest source files "
        "(heuristic; per-file bytes/LOC/comments/blanks/total lines and SHA-256 are stored). "
        "**Coverage:** fraction of the 9 spec categories declared supported.",
        "- **In-process computation / parsing / startup-only / IPC latency:** not separately "
        "measurable across the CLI process boundary; reported as `unavailable` with reasons "
        "in per-language reports.",
        "",
        "## Hardware and environment",
        "",
        md_table(["Field", "Value"], hw_rows),
        "### Run environment",
        "",
        md_table(["Field", "Value"], env_rows),
        "### Environment policy",
        "",
        f"- Run commands: {esc((env.get('env_policy') or {}).get('run_env'))}.",
        f"- Build commands: {esc((env.get('env_policy') or {}).get('build_env'))}.",
        f"- Denied environment variables present and stripped: "
        f"{', '.join((env.get('env_policy') or {}).get('denied_env_vars_present') or []) or 'none'}.",
        f"- Working directory: {esc(env.get('working_dir_policy'))}.",
        f"- Network isolation: `{env.get('network_isolation')}` (policy intent only; see docs/SECURITY.md).",
        "",
        "## Summary",
        "",
    ]
    if result.get("mode") == "dev":
        lines += [
            "> **Indicative/development numbers.** This summary is from a dev-mode run; do "
            "not cite it as an official ranking. See the mode warning at the top.",
            "",
        ]
    lines += [
        md_table(["Language", "Status", "Cold startup (ms)", "Warm e2e p50 (ms)",
                  "Warm 95% CI (ms)", "CPU time (ms)", "Batch throughput (expr/s)",
                  "Peak RAM (MB)", "Source LOC", "Tests pass rate", "Coverage"],
                 summary_table_rows),
        "`—` means unavailable or not passed; check the per-language report for the status "
        "and reason. Warm p50 is over `samples_requested` separate process launches; CPU "
        "time is the p50 of warm single-expression process-tree CPU samples (lower bound); "
        "batch throughput is the p50 across `repeats_requested` sequential verified repeats "
        "(see environment rows above). Tests pass rate prefers "
        "`benchmarks/results/correctness.json` and falls back to the benchmark run snapshot. "
        "Coverage comes from the manifest `supported` categories (or correctness data as "
        "fallback).",
        "",
        "## Rankings and detailed reports",
        "",
        "- [Latency ranking](reports/ranking_latency.md) — cold startup and warm single-expression "
        "end-to-end latency (p50/p95/p99).",
        "- [Throughput ranking](reports/ranking_throughput.md) — batch throughput per representative "
        "workload and per workload id.",
        "- [Memory report](reports/memory.md) — peak RSS (lower bound), source and artifact sizes.",
        "- [Accuracy report](reports/accuracy.md) — benchmark output verification and shared-test "
        "pass rates.",
        "- [Coverage report](reports/coverage.md) — feature/category coverage ranking and matrix.",
        "- [Tests report](reports/tests.md) — shared correctness test results and category breakdown.",
        "",
        "### Language reports",
        "",
        md_table(["Language", "Status", "Implementation version", "Error"], lang_links),
        "## Project progress",
        "",
    ]
    progress_text = progress_section(progress, progress_path, out_dir)
    # progress_section includes its own heading; strip it since we already emitted one.
    if progress_text.startswith("## Project progress"):
        progress_text = progress_text.split("\n", 1)[1].lstrip("\n")
    lines.append(progress_text.rstrip())
    lines += [
        "",
        "## Results files",
        "",
        f"- [latest.json]({rel_link(results_path, out_dir)}) — latest raw result "
        f"(full raw samples, aggregates, statuses, hardware/environment metadata)",
    ]
    if csv_path.is_file():
        lines.append(f"- [latest.csv]({rel_link(csv_path, out_dir)}) — flat rows per "
                     "language × metric/workload")
    else:
        lines.append("- `latest.csv` — not written yet (the benchmark engine writes it with "
                     "`--latest`)")
    raw_dir = results_path.parent / "raw"
    if raw_dir.is_dir():
        raw_files = sorted(p.name for p in raw_dir.glob("*.json"))
        if raw_files:
            lines.append(f"- Raw result history: `{rel_link(raw_dir, out_dir)}/` "
                         f"({len(raw_files)} run file(s), timestamped filenames)")
    if corr_data is not None:
        lines.append(f"- [correctness.json]({rel_link(corr_path, out_dir)}) — shared correctness "
                     "test results")
    else:
        lines.append(f"- `correctness.json` — unavailable ({esc(corr_err or 'not found')})")
    if progress_path.is_file():
        lines.append(f"- [registry/progress.json]({rel_link(progress_path, out_dir)}) — project "
                     "progress tracker output")
    lines += [
        "",
        "## Limitations",
        "",
        "- Single-expression numbers include process spawn/runtime startup and are dominated "
        "by interpreter startup for several languages; use batch throughput to compare "
        "amortized evaluation speed.",
        "- Peak memory is a sampled lower bound; short-lived peaks may be missed. CPU time "
        "is likewise a lower bound sampled from the process tree (~5 ms polling).",
        "- Confidence intervals and percentiles from small dev/quick sample counts are coarse "
        "and indicative only. CI95 uses the t distribution for n>=2 in engine 1.1.1; "
        "n=1 dispersion fields are null.",
        "- Batch repeats are sequential (never concurrent); every repeat's outputs are "
        "verified against the reference.",
        "- Dev-mode sample counts are small; dev results are indicative only and are never "
        "official records. CI runners are shared and noisy and never produce official records.",
        "- Subprocesses run with a sanitized environment and timeouts/output caps, but no "
        "OS-level filesystem or network sandbox on Windows.",
        f"- Full list: [docs/LIMITATIONS.md]({rel_link(ROOT / 'docs' / 'LIMITATIONS.md', out_dir)}).",
        "",
        "## Regenerating",
        "",
        "```powershell",
        "py benchmarks/workloads/generate.py --write-defaults",
        "py tests/engine.py --all",
        "py benchmarks/runner/bench.py --all --mode dev",
        "py benchmarks/runner/report.py",
        "```",
        "",
    ]
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic(path, text)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate Polycalc benchmark reports")
    parser.add_argument("--results", type=Path, default=DEFAULT_RESULTS,
                        help="benchmark result JSON (default benchmarks/results/latest.json)")
    parser.add_argument("--correctness", type=Path, default=DEFAULT_CORRECTNESS,
                        help="correctness report JSON (default benchmarks/results/correctness.json)")
    parser.add_argument("--progress", type=Path, default=DEFAULT_PROGRESS,
                        help="progress tracker JSON (default registry/progress.json)")
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR,
                        help="output directory for README.md and reports/ (default benchmarks/)")
    args = parser.parse_args(argv)

    results_path = args.results if args.results.is_absolute() else (Path.cwd() / args.results).resolve()
    correctness_path = (args.correctness if args.correctness.is_absolute()
                        else (Path.cwd() / args.correctness).resolve())
    progress_path = args.progress if args.progress.is_absolute() else (Path.cwd() / args.progress).resolve()
    out_dir = args.out_dir if args.out_dir.is_absolute() else (Path.cwd() / args.out_dir).resolve()

    result, err = load_json(results_path)
    if result is None or not isinstance(result, dict):
        print(f"error: could not load benchmark results from {results_path}: {err or 'invalid JSON'}",
              file=sys.stderr)
        return 1
    if not isinstance(result.get("languages"), dict):
        print(f"error: results file {results_path} has no languages object", file=sys.stderr)
        return 1

    for key in result["languages"]:
        validate_slug(key)
    corr_data, corr_err = load_json(correctness_path)
    progress_data, progress_err = load_json(progress_path)
    if progress_data is None and progress_err and "not found" not in progress_err:
        print(f"warning: {progress_err}", file=sys.stderr)
    corr_idx = correctness_index(corr_data)

    reports_dir = out_dir / "reports"
    lang_dir = reports_dir / "languages"

    written: list[Path] = []
    readme = build_readme(result, corr_data, corr_err, correctness_path, progress_data,
                          progress_path, out_dir, results_path)
    write_text(out_dir / "README.md", readme)
    written.append(out_dir / "README.md")

    reports = {
        "ranking_latency.md": build_latency_report(result, out_dir, results_path, correctness_path),
        "ranking_throughput.md": build_throughput_report(result, out_dir, results_path, correctness_path),
        "memory.md": build_memory_report(result, out_dir, results_path, correctness_path),
        "accuracy.md": build_accuracy_report(result, corr_data, corr_err, out_dir,
                                             results_path, correctness_path),
        "coverage.md": build_coverage_report(result, corr_data, out_dir, results_path, correctness_path),
        "tests.md": build_tests_report(corr_data, corr_err, correctness_path, out_dir, results_path,
                                       set((result.get("languages") or {}).keys())),
    }
    for name, text in reports.items():
        path = reports_dir / name
        write_text(path, text)
        written.append(path)

    for slug, lang in (result.get("languages") or {}).items():
        text = build_language_report(slug, lang, result, out_dir, results_path,
                                     correctness_path, corr_idx)
        path = lang_dir / f"{slug}.md"
        write_text(path, text)
        written.append(path)

    print(f"Generated {len(written)} report file(s) from {results_path}:")
    for path in written:
        try:
            shown = path.relative_to(Path.cwd())
        except ValueError:
            shown = path
        print(f"  wrote {shown}")
    if not (results_path.parent / "latest.csv").is_file():
        print("note: benchmarks/results/latest.csv not found (bench writes it with --latest)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
