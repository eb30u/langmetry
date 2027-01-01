#!/usr/bin/env python3
"""Centralized Polycalc benchmark engine (stdlib + psutil).

Engine version 1.1.1 (schema 1.0.0, additive fields only). Measures every
implementation discovered under ``implementations/*/meta.json`` with the same
deterministic workloads (``benchmarks/workloads/v1``), verifies outputs against
the high-precision reference, and writes raw JSON + flat CSV.

Measurement naming (important):
  * ``cold_startup_ms``  - first process launch + evaluation of "2 + 3 * 4"
    after the build step (one sample). OS caches are not forcibly flushed.
  * ``warm_e2e_ms``      - subsequent separate process launches + evaluation of
    "2 + 3 * 4" (``--samples`` samples, default: quick 3 / dev 5 / official 7).
  * ``single_expression_workloads`` - per-expression end-to-end latency for a
    set of representative expressions (simple/trig/nested core; precision and
    error cases added with ``--single-expressions all`` or in official mode).
    Each expression is measured in separate processes; error cases expect exit
    code 1 and ``Error: <kind>`` on stderr.
  * ``startup_sequence_ms`` - wall durations of the first up to 5 process
    launches after the build step (including the cold launch), so warm-up is
    visible.
  * Neither single-expression metric is pure computation: both include process
    spawn, runtime startup and I/O. ``startup_only_ms`` and ``ipc_overhead_ms``
    are therefore reported as explicit ``unavailable`` with reasons.
  * ``batch_throughput_expr_per_sec`` - a whole workload evaluated through the
    stdin protocol; the batch process is repeated ``--repeats`` times
    (default: quick 1 / dev 2 / official 5), sequentially, and every repeat's
    outputs are verified. Aggregates carry full statistics and raw samples.
  * CPU time (``cpu_time_ms`` / ``cpu_user_ms`` / ``cpu_system_ms``) is sampled
    from the psutil process tree (user + system) during execution. It is a
    lower bound when a process exits between polls; utilization may exceed
    100% on multi-core/multi-thread runs.
  * In-process parsing/computation latency is NOT separately measurable across
    the CLI process boundary and is reported as ``unavailable``.

Statistics:
  Every metric ``stats`` block contains n, mean, median, min, max, stdev,
  variance, sem, ci95_low/ci95_high, p25/p50/p75/p90/p95/p99, iqr and
  cv_percent. Percentiles use linear interpolation between closest ranks.
  For n=1, dispersion fields (stdev, variance, sem, ci95, cv_percent) are
  ``null``. The 95% confidence interval is mean +/- t(0.975, n-1) * sem for
  n >= 2; small-sample intervals
  are wide and should be read as indicative.

Working-directory / environment policy:
  * Subprocesses run in the implementation directory (no temp copy) with a
    sanitized environment: run commands get only the ``runtimes/policy.json``
    allowlist; build commands additionally get a small set of non-secret
    Windows OS/toolchain variables required by MSVC/dotnet/rustc. Denylisted
    secret patterns always win. No OS-level filesystem/network sandbox is
    applied; see docs/SECURITY.md and docs/LIMITATIONS.md.
"""
from __future__ import annotations

import argparse
import csv
import fnmatch
import hashlib
import io
import json
import locale
import math
import os
import platform
import re
import shutil
import statistics
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

try:
    import psutil  # type: ignore
except ImportError:  # pragma: no cover - psutil is expected to be installed
    psutil = None

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

ENGINE_VERSION = "1.1.1"
SCHEMA_VERSION = "1.0.0"
WORKLOAD_VERSION = "workloads.v1"
TOLERANCE = 1e-9
SINGLE_EXPR = "2 + 3 * 4"
SINGLE_EXPECTED = 14.0

# Representative single-expression end-to-end workloads. Expected numeric
# values were verified against benchmarks/runner/reference.py (evaluate()).
# ``core`` expressions run in quick/dev mode; ``all`` (core + precision +
# error) runs in official mode or with --single-expressions all.
SINGLE_EXPRESSION_WORKLOADS = [
    {
        "id": "simple",
        "expr": "2 + 3 * 4",
        "kind": "numeric",
        "expected": 14.0,
        "core": True,
        "description": "precedence / arithmetic",
    },
    {
        "id": "trig",
        "expr": "sin(pi/2) + log(100)",
        "kind": "numeric",
        "expected": 3.0,
        "core": True,
        "description": "trigonometry + base-10 log",
    },
    {
        "id": "nested",
        "expr": "((2 + 3) * (4 - 1)) ^ 2 / 3",
        "kind": "numeric",
        "expected": 75.0,
        "core": True,
        "description": "nested parentheses, power, division",
    },
    {
        "id": "precision",
        "expr": "sqrt(2) + 0.1 + 0.2",
        "kind": "numeric",
        "expected": 1.714213562373095,
        "core": False,
        "description": "irrational + decimal precision",
    },
    {
        "id": "error",
        "expr": "1 / 0",
        "kind": "error",
        "expected_error": "division by zero",
        "core": False,
        "description": "error path: exit 1 + 'Error: division by zero' on stderr",
    },
]

# Cross-check the fixed expected constants against the independent reference.
try:  # pragma: no cover - constants are verified here at import time
    from benchmarks.runner.reference import RefError as _RefError, evaluate as _ref_evaluate

    for _spec in SINGLE_EXPRESSION_WORKLOADS:
        if _spec["kind"] == "numeric":
            _ref_value = float(_ref_evaluate(_spec["expr"]))
            if abs(_ref_value - float(_spec["expected"])) > 1e-12:
                _spec["expected"] = _ref_value
            _spec["reference_verified"] = True
        else:
            try:
                _ref_evaluate(_spec["expr"])
                _spec["reference_verified"] = False
            except _RefError as _exc:
                _spec["reference_verified"] = (_exc.kind == _spec["expected_error"])
                _spec["reference_error_kind"] = _exc.kind
except Exception:  # pragma: no cover - keep fixed constants if reference fails
    pass

WORKLOAD_DIR = ROOT / "benchmarks" / "workloads" / "v1"
RESULTS_DIR = ROOT / "benchmarks" / "results"
RAW_DIR = RESULTS_DIR / "raw"
LATEST_JSON = RESULTS_DIR / "latest.json"
LATEST_CSV = RESULTS_DIR / "latest.csv"
CORRECTNESS_JSON = RESULTS_DIR / "correctness.json"
REPORT_PY = ROOT / "benchmarks" / "runner" / "report.py"
POLICY_PATH = ROOT / "runtimes" / "policy.json"
IMPLEMENTATIONS_DIR = ROOT / "implementations"

CATEGORIES = [
    "arithmetic",
    "precedence",
    "implicit",
    "postfix",
    "functions",
    "trigonometry",
    "constants",
    "errors",
    "ans",
]

DEFAULT_WORKLOADS = [
    "single",
    "mixed_100",
    "mixed_1000",
    "trig_100",
    "nested_100",
    "precision_50",
    "errors_50",
]
QUICK_WORKLOADS = [
    "single",
    "mixed_100",
    "trig_100",
    "nested_100",
    "precision_50",
    "errors_50",
]

DEFAULT_POLICY = {
    "timeouts": {"build_seconds": 120, "test_seconds": 20, "benchmark_seconds": 20},
    "max_output_bytes": 1048576,
    "env_allowlist": [
        "SystemRoot", "PATH", "PATHEXT", "APPDATA", "LOCALAPPDATA", "ELM_HOME", "JAVA_HOME", "GOCACHE", "GOPATH", "GOROOT", "XDG_CACHE_HOME", "R_HOME", "TEMP", "TMP", "HOME", "USERPROFILE", "LANG", "LC_ALL",
        "DOTNET_CLI_TELEMETRY_OPTOUT", "DOTNET_NOLOGO",
    ],
    "env_denylist": [
        "GITHUB_TOKEN", "GH_TOKEN", "*KEY*", "*SECRET*", "*TOKEN*", "*PASSWORD*",
        "AWS_*", "AZURE_*",
    ],
}

# Non-secret OS/toolchain variables needed by MSVC/dotnet/rustc builds on
# Windows. Only added to the build environment; never include secrets.
ESSENTIAL_BUILD_ENV = [
    "APPDATA", "LOCALAPPDATA", "HOMEDRIVE", "HOMEPATH", "ProgramFiles",
    "ProgramFiles(x86)", "ProgramData", "ComSpec", "PATHEXT", "SystemDrive",
    "windir", "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE", "USERNAME", "OS",
]

CSV_COLUMNS = [
    "language", "slug", "metric", "workload", "status", "value", "unit",
    "p50", "p95", "p99", "samples_n", "notes",
    # Added in engine 1.1.0 (appended for backward compatibility).
    "n", "mean", "median", "min", "max", "stdev", "variance", "sem",
    "ci95_low", "ci95_high", "p25", "p75", "p90", "iqr", "cv_percent",
    "cpu_total_ms", "cpu_user_ms", "cpu_system_ms", "cpu_utilization_percent",
    "peak_threads", "repeats", "repeats_requested", "repeats_completed",
    "verified_outputs", "total", "pass_rate",
    "max_abs_error", "max_rel_error", "mean_abs_error", "mean_rel_error", "rmse",
    "numeric_cases", "error_cases",
]


# ---------------------------------------------------------------------------
# Small utilities
# ---------------------------------------------------------------------------

def _rel(path: Path | str) -> str:
    try:
        return str(Path(path).resolve().relative_to(ROOT)).replace("\\", "/")
    except Exception:
        return str(path)


def _round6(value):
    if value is None:
        return None
    return round(float(value), 6)


def percentile(sorted_values: list[float], p: float) -> float | None:
    """Percentile with linear interpolation between closest ranks."""
    if not 0 <= p <= 100:
        raise ValueError("invalid percentile")
    n = len(sorted_values)
    if n == 0:
        return None
    if n == 1:
        return float(sorted_values[0])
    rank = (n - 1) * (p / 100.0)
    lo = int(math.floor(rank))
    hi = int(math.ceil(rank))
    if lo == hi:
        return float(sorted_values[lo])
    frac = rank - lo
    return float(sorted_values[lo] + (sorted_values[hi] - sorted_values[lo]) * frac)


def _round_sig(value, digits: int = 12):
    """Round to significant digits (keeps very small error values meaningful)."""
    if value is None:
        return None
    try:
        f = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(f):
        return None
    if f == 0.0:
        return 0.0
    return float(f"{f:.{digits}g}")


def t_critical_95(df: int) -> float:
    """Use the same Student quantile as V2, including above df=30."""
    from benchmarks.v2.stats import _student_t_critical_95
    return _student_t_critical_95(df) if df >= 1 else float("nan")


def compute_stats(samples: list) -> dict | None:
    """Full descriptive statistics for a list of numeric samples.

    Returns ``None`` for an empty list. For n=1, fields that require at least
    two observations (variance, stdev, sem, ci95_low/high, cv_percent) are
    ``None`` (undefined) rather than fabricated. Percentiles use linear
    interpolation between closest ranks. ``ci95_low``/``ci95_high`` use
    mean +/- t(0.975, n-1) * sem for n >= 2; small samples produce wide, indicative intervals.
    """
    if any(type(x) not in (int, float) or not math.isfinite(x) for x in samples):
        raise ValueError("statistics require complete finite numeric observations")
    vals = [float(x) for x in samples]
    n = len(vals)
    if n == 0:
        return None
    ordered = sorted(vals)
    mean = statistics.fmean(vals)
    p25 = percentile(ordered, 25)
    p50 = percentile(ordered, 50)
    p75 = percentile(ordered, 75)
    p90 = percentile(ordered, 90)
    p95 = percentile(ordered, 95)
    p99 = percentile(ordered, 99)
    variance = None
    stdev = None
    sem = None
    ci_low = None
    ci_high = None
    cv_percent = None
    if n >= 2:
        variance = statistics.variance(vals)
        stdev = math.sqrt(variance)
        sem = stdev / math.sqrt(n)
        tcrit = t_critical_95(n - 1)
        ci_low = mean - tcrit * sem
        ci_high = mean + tcrit * sem
        if mean != 0:
            cv_percent = (stdev / abs(mean)) * 100.0
    return {
        "n": n,
        "mean": _round6(mean),
        "median": _round6(p50),
        "min": _round6(ordered[0]),
        "max": _round6(ordered[-1]),
        "stdev": _round6(stdev),
        "variance": _round6(variance),
        "sem": _round6(sem),
        "ci95_low": _round6(ci_low),
        "ci95_high": _round6(ci_high),
        "p25": _round6(p25),
        "p50": _round6(p50),
        "p75": _round6(p75),
        "p90": _round6(p90),
        "p95": _round6(p95),
        "p99": _round6(p99),
        "iqr": _round6(p75 - p25),
        "cv_percent": _round6(cv_percent),
        "ci95_method": ("t-distribution df=n-1 (two-sided 95%)" if n >= 2 else "undefined (n=1)"),
    }


def _rounded_samples(samples: list) -> list:
    out = []
    for x in samples:
        if isinstance(x, float):
            out.append(_round6(x))
        else:
            out.append(x)
    return out


def metric_problem(status: str, reason: str, unit: str | None = None,
                   samples: list | None = None) -> dict:
    m: dict = {"status": status, "value": None, "reason": reason}
    if unit:
        m["unit"] = unit
    if samples:
        m["samples"] = _rounded_samples(samples)
        st = compute_stats(samples)
        if st:
            m["stats"] = st
    return m


def metric_unavailable(reason: str, unit: str | None = None) -> dict:
    return metric_problem("unavailable", reason, unit)


def metric_unsupported(reason: str, unit: str | None = None) -> dict:
    return metric_problem("unsupported", reason, unit)


def metric_failed(reason: str, unit: str | None = None, samples: list | None = None) -> dict:
    return metric_problem("failed", reason, unit, samples)


def metric_timed_out(reason: str, unit: str | None = None, samples: list | None = None) -> dict:
    return metric_problem("timed_out", reason, unit, samples)


def metric_ok(samples: list, unit: str, aggregate: str = "p50",
              value=None, notes: str | None = None, **extra) -> dict:
    st = compute_stats(samples)
    if value is None and st is not None:
        if aggregate == "max":
            value = st["max"]
        elif aggregate == "min":
            value = st["min"]
        elif aggregate == "mean":
            value = st["mean"]
        else:
            value = st["p50"]
    m: dict = {
        "status": "passed",
        "value": value,
        "unit": unit,
        "aggregate": aggregate,
        "samples": _rounded_samples(samples),
        "stats": st,
    }
    if notes:
        m["notes"] = notes
    m.update(extra)
    return m


# ---------------------------------------------------------------------------
# Policy, environment and command discovery
# ---------------------------------------------------------------------------

def load_policy() -> dict:
    policy = dict(DEFAULT_POLICY)
    try:
        raw = json.loads(POLICY_PATH.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            policy.update(raw)
    except Exception:
        pass
    return policy


def _denied(name: str, patterns: list) -> bool:
    low = name.lower()
    return any(fnmatch.fnmatch(low, str(p).lower()) for p in patterns)


def build_env(policy: dict, purpose: str) -> tuple[dict[str, str], list[str]]:
    """Build a sanitized environment.

    ``purpose`` is "run" (strict policy allowlist) or "build" (allowlist plus
    ESSENTIAL_BUILD_ENV). Denylisted patterns always win.
    """
    allow = {str(x).lower() for x in policy.get("env_allowlist", [])}
    if purpose == "build":
        allow.update(x.lower() for x in ESSENTIAL_BUILD_ENV)
    deny = policy.get("env_denylist", [])
    env: dict[str, str] = {}
    stripped: list[str] = []
    for key, value in os.environ.items():
        if _denied(key, deny):
            stripped.append(key)
            continue
        if key.lower() in allow:
            env[key] = value
    env["DOTNET_CLI_TELEMETRY_OPTOUT"] = "1"
    env["DOTNET_NOLOGO"] = "1"
    return env, sorted(set(stripped))


def _alts(value) -> list[list]:
    if not value:
        return []
    if isinstance(value, list) and value and isinstance(value[0], str):
        return [list(value)]
    if isinstance(value, list):
        return [list(a) for a in value if a]
    return []


def is_available(argv: list, cwd: Path) -> bool:
    if not argv:
        return False
    first = str(argv[0])
    if "/" in first or "\\" in first or first.lower().endswith((".exe", ".bat", ".cmd")):
        candidate = Path(first)
        if not candidate.is_absolute():
            candidate = cwd / candidate
        return candidate.exists()
    return shutil.which(first) is not None


def resolve_command(argv: list, cwd: Path) -> list[str]:
    first = str(argv[0])
    if "/" in first or "\\" in first or first.lower().endswith((".exe", ".bat", ".cmd")):
        candidate = Path(first)
        if not candidate.is_absolute():
            candidate = cwd / candidate
        if candidate.exists():
            return [str(candidate)] + [str(x) for x in argv[1:]]
    return [str(x) for x in argv]


def pick_command(alternatives, cwd: Path) -> list[str] | None:
    for alt in _alts(alternatives):
        if is_available(alt, cwd):
            return resolve_command(alt, cwd)
    return None


def cmd_display(argv: list | None) -> str | None:
    if argv is None:
        return None
    try:
        return subprocess.list2cmdline([str(x) for x in argv])
    except Exception:
        return " ".join(str(x) for x in argv)


# ---------------------------------------------------------------------------
# Subprocess runner: timeout, output cap, psutil memory sampling
# ---------------------------------------------------------------------------

def _sample_tree_rss(root) -> int | None:
    if psutil is None or root is None:
        return None
    try:
        total = int(root.memory_info().rss)
    except Exception:
        return None
    try:
        for child in root.children(recursive=True):
            try:
                total += int(child.memory_info().rss)
            except Exception:
                pass
    except Exception:
        pass
    return total


def _sample_tree_usage(root) -> dict | None:
    """Sample CPU times, thread count and open files for a process tree.

    CPU is the sum of user+system over the live tree; the root's reaped-child
    CPU counters (children_user/children_system) are included where available.
    Returns ``None`` if the process vanished or psutil is unavailable.
    """
    if psutil is None or root is None:
        return None
    try:
        procs = [root] + list(root.children(recursive=True))
    except Exception:
        procs = [root]
    user = 0.0
    system = 0.0
    threads = 0
    open_files = 0
    open_files_ok = True
    any_ok = False
    for idx, proc in enumerate(procs):
        try:
            ct = proc.cpu_times()
        except Exception:
            continue
        any_ok = True
        u = float(getattr(ct, "user", 0.0) or 0.0)
        s = float(getattr(ct, "system", 0.0) or 0.0)
        if idx == 0:
            u += float(getattr(ct, "children_user", 0.0) or 0.0)
            s += float(getattr(ct, "children_system", 0.0) or 0.0)
        user += u
        system += s
        try:
            threads += int(proc.num_threads())
        except Exception:
            pass
        if open_files_ok:
            try:
                open_files += int(proc.num_files())
            except Exception:
                open_files_ok = False
    if not any_ok:
        return None
    return {
        "user_s": user,
        "system_s": system,
        "threads": threads,
        "open_files": open_files if open_files_ok else None,
    }


def _kill_tree(proc: subprocess.Popen, root_proc=None) -> None:
    if psutil is not None:
        try:
            root = root_proc or psutil.Process(proc.pid)
            for child in root.children(recursive=True):
                try:
                    child.kill()
                except Exception:
                    pass
        except Exception:
            pass
    try:
        proc.kill()
    except Exception:
        pass


def run_process(argv: list[str], cwd: Path, env: dict[str, str],
                input_text: str | None = None, timeout: float = 20.0,
                max_output_bytes: int = 1048576, measure_memory: bool = False,
                poll_interval: float = 0.005) -> dict:
    """Run one subprocess with a wall-clock timer, output cap and RSS/CPU sampler.

    CPU time, thread count and (where available) open-file counts are sampled
    from the psutil process tree while the process runs. CPU time is a lower
    bound when the process exits between polls; ``cpu_utilization_percent`` is
    cpu_total_ms / duration_ms * 100 and may exceed 100% on multi-core runs.
    """
    result = {
        "returncode": None,
        "stdout": "",
        "stderr": "",
        "duration_ms": 0.0,
        "duration_seconds": 0.0,
        "timed_out": False,
        "launch_error": None,
        "stdout_truncated": False,
        "stderr_truncated": False,
        "peak_rss_bytes": None,
        "memory_polls": 0,
        "cpu_user_ms": None,
        "cpu_system_ms": None,
        "cpu_total_ms": None,
        "cpu_utilization_percent": None,
        "cpu_polls": 0,
        "cpu_time_is_lower_bound": None,
        "peak_threads": None,
        "peak_open_files": None,
        "cpu_sampling_method": "psutil process-tree cpu_times (user+system) polled "
                               f"every ~{poll_interval * 1000:.0f} ms; lower bound when the "
                               "process exits between polls",
        "cpu_sampling_note": None,
        "cpu_utilization_note": "cpu_total_ms / duration_ms * 100; may exceed 100% when "
                                "multiple threads/processes run in parallel (sum across "
                                "the process tree, not capped)",
    }
    out_buf = bytearray()
    err_buf = bytearray()
    counts = {"out": 0, "err": 0}
    threads: list[threading.Thread] = []

    start = time.perf_counter()
    try:
        proc = subprocess.Popen(
            [str(x) for x in argv],
            cwd=str(cwd),
            env=env,
            stdin=subprocess.PIPE if input_text is not None else subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
    except OSError as exc:
        elapsed = time.perf_counter() - start
        result["launch_error"] = f"{type(exc).__name__}: {exc}"
        result["duration_seconds"] = elapsed
        result["duration_ms"] = elapsed * 1000.0
        return result

    def reader(stream, buf: bytearray, key: str) -> None:
        try:
            while True:
                chunk = stream.read(4096)
                if not chunk:
                    break
                counts[key] += len(chunk)
                if len(buf) < max_output_bytes:
                    buf.extend(chunk[: max_output_bytes - len(buf)])
        except Exception:
            pass
        finally:
            try:
                stream.close()
            except Exception:
                pass

    def writer(stream, data: bytes) -> None:
        try:
            stream.write(data)
            stream.flush()
        except Exception:
            pass
        finally:
            try:
                stream.close()
            except Exception:
                pass

    t_out = threading.Thread(target=reader, args=(proc.stdout, out_buf, "out"), daemon=True)
    t_err = threading.Thread(target=reader, args=(proc.stderr, err_buf, "err"), daemon=True)
    t_out.start()
    t_err.start()
    threads.extend([t_out, t_err])
    if input_text is not None:
        t_in = threading.Thread(target=writer, args=(proc.stdin, input_text.encode("utf-8")), daemon=True)
        t_in.start()
        threads.append(t_in)

    peak_holder = {
        "peak": None,
        "polls": 0,
        "cpu_polls": 0,
        "cpu_user_s": 0.0,
        "cpu_system_s": 0.0,
        "cpu_total_s": 0.0,
        "peak_threads": None,
        "peak_open_files": None,
        "open_files_available": False,
    }
    stop_event = threading.Event()

    def _update_usage(sample: dict | None) -> None:
        if not sample:
            return
        peak_holder["cpu_polls"] += 1
        user_s = float(sample.get("user_s") or 0.0)
        system_s = float(sample.get("system_s") or 0.0)
        total_s = user_s + system_s
        if total_s > peak_holder["cpu_total_s"]:
            peak_holder["cpu_total_s"] = total_s
            peak_holder["cpu_user_s"] = user_s
            peak_holder["cpu_system_s"] = system_s
        threads = sample.get("threads")
        if threads is not None:
            if peak_holder["peak_threads"] is None or threads > peak_holder["peak_threads"]:
                peak_holder["peak_threads"] = threads
        open_files = sample.get("open_files")
        if open_files is not None:
            peak_holder["open_files_available"] = True
            if (peak_holder["peak_open_files"] is None
                    or open_files > peak_holder["peak_open_files"]):
                peak_holder["peak_open_files"] = open_files

    def sampler(root_pid: int) -> None:
        root = None
        if psutil is not None:
            try:
                root = psutil.Process(root_pid)
            except Exception:
                root = None
        while not stop_event.is_set():
            if root is not None:
                _update_usage(_sample_tree_usage(root))
            if measure_memory:
                rss = _sample_tree_rss(root)
                if rss is not None:
                    peak_holder["polls"] += 1
                    if peak_holder["peak"] is None or rss > peak_holder["peak"]:
                        peak_holder["peak"] = rss
            stop_event.wait(poll_interval)

    sampler_thread = None
    if psutil is not None:
        sampler_thread = threading.Thread(target=sampler, args=(proc.pid,), daemon=True)
        sampler_thread.start()

    timed_out = False
    try:
        returncode = proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
        root_proc = None
        if psutil is not None:
            try:
                root_proc = psutil.Process(proc.pid)
            except Exception:
                root_proc = None
        _kill_tree(proc, root_proc)
        try:
            returncode = proc.wait(timeout=5)
        except Exception:
            returncode = proc.poll()
    end = time.perf_counter()
    # Best-effort final CPU capture before the sampler stops (the root may
    # already have been reaped by proc.wait(); try anyway).
    if psutil is not None:
        try:
            final_root = psutil.Process(proc.pid)
            _update_usage(_sample_tree_usage(final_root))
        except Exception:
            pass
    stop_event.set()
    if sampler_thread is not None:
        sampler_thread.join(timeout=2)
    for t in threads:
        t.join(timeout=5)

    elapsed = end - start
    result["returncode"] = returncode
    result["timed_out"] = timed_out
    result["duration_seconds"] = elapsed
    result["duration_ms"] = elapsed * 1000.0
    incomplete = any(t.is_alive() for t in threads)
    result["stdout"] = "" if incomplete else bytes(out_buf).decode("utf-8", errors="replace")
    result["stderr"] = "" if incomplete else bytes(err_buf).decode("utf-8", errors="replace")
    result["stdout_truncated"] = incomplete or counts["out"] > max_output_bytes
    result["stderr_truncated"] = incomplete or counts["err"] > max_output_bytes
    result["peak_rss_bytes"] = peak_holder["peak"]
    result["memory_polls"] = peak_holder["polls"]
    result["cpu_polls"] = peak_holder["cpu_polls"]
    if peak_holder["cpu_polls"] > 0:
        cpu_user_ms = peak_holder["cpu_user_s"] * 1000.0
        cpu_system_ms = peak_holder["cpu_system_s"] * 1000.0
        cpu_total_ms = peak_holder["cpu_total_s"] * 1000.0
        result["cpu_user_ms"] = _round6(cpu_user_ms)
        result["cpu_system_ms"] = _round6(cpu_system_ms)
        result["cpu_total_ms"] = _round6(cpu_total_ms)
        result["cpu_time_is_lower_bound"] = True
        duration_ms = result["duration_ms"]
        if duration_ms > 0:
            result["cpu_utilization_percent"] = _round6(
                cpu_total_ms / duration_ms * 100.0)
        result["peak_threads"] = peak_holder["peak_threads"]
        result["peak_open_files"] = peak_holder["peak_open_files"]
        result["cpu_sampling_note"] = (
            "lower bound: CPU time sampled while the process tree was alive; "
            "final exit time between polls may be missed")
        if not peak_holder["open_files_available"]:
            result["peak_open_files_note"] = (
                "open-file count unavailable on this platform/process (psutil num_files failed)")
    else:
        result["cpu_sampling_note"] = (
            "psutil not installed" if psutil is None else
            "CPU time could not be sampled (process exited before the first poll)")
    return result


# ---------------------------------------------------------------------------
# Metadata helpers
# ---------------------------------------------------------------------------

def read_git_commit(root: Path = ROOT) -> str | None:
    """Read the current commit from .git files without invoking git."""
    git = root / ".git"
    try:
        if git.is_dir():
            head = (git / "HEAD").read_text(encoding="utf-8").strip()
            if not head.startswith("ref:"):
                return head or None
            ref = head.split(":", 1)[1].strip()
            ref_file = git / ref
            if ref_file.is_file():
                return ref_file.read_text(encoding="utf-8").strip() or None
            packed = git / "packed-refs"
            if packed.is_file():
                for line in packed.read_text(encoding="utf-8").splitlines():
                    if line and not line.startswith("#") and line.endswith(" " + ref):
                        return line.split()[0]
            return None
        if git.is_file():
            text = git.read_text(encoding="utf-8").strip()
            if text.startswith("gitdir:"):
                gitdir = Path(text.split(":", 1)[1].strip())
                if not gitdir.is_absolute():
                    gitdir = (root / gitdir).resolve()
                head = (gitdir / "HEAD").read_text(encoding="utf-8").strip()
                if head.startswith("ref:"):
                    ref = head.split(":", 1)[1].strip()
                    candidates = [gitdir / ref, gitdir.parent / ref]
                    for cand in candidates:
                        if cand.is_file():
                            return cand.read_text(encoding="utf-8").strip() or None
                    common = gitdir / "commondir"
                    if common.is_file():
                        base = (gitdir / common.read_text(encoding="utf-8").strip()).resolve()
                        ref_file = base / ref
                        if ref_file.is_file():
                            return ref_file.read_text(encoding="utf-8").strip() or None
                    return None
                return head or None
    except Exception:
        return None
    return None


def read_git_branch(root: Path = ROOT) -> str | None:
    """Read the current branch from .git/HEAD without invoking git."""
    git = root / ".git"
    try:
        gitdir = git
        if git.is_file():
            text = git.read_text(encoding="utf-8").strip()
            if text.startswith("gitdir:"):
                gitdir = Path(text.split(":", 1)[1].strip())
                if not gitdir.is_absolute():
                    gitdir = (root / gitdir).resolve()
            else:
                return None
        if not gitdir.is_dir():
            return None
        head = (gitdir / "HEAD").read_text(encoding="utf-8").strip()
        if head.startswith("ref:"):
            ref = head.split(":", 1)[1].strip()
            if ref.startswith("refs/heads/"):
                return ref[len("refs/heads/"):]
            return ref
        return "(detached)" if head else None
    except Exception:
        return None


def _windows_cpu_model() -> str | None:
    if platform.system() != "Windows":
        return None
    try:
        import winreg  # type: ignore
        with winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE,
            r"HARDWARE\DESCRIPTION\System\CentralProcessor\0",
        ) as key:
            value, _ = winreg.QueryValueEx(key, "ProcessorNameString")
            text = str(value).strip()
            return text or None
    except Exception:
        return None


def _linux_cpu_model() -> str | None:
    try:
        cpuinfo = Path("/proc/cpuinfo")
        if cpuinfo.is_file():
            for line in cpuinfo.read_text(encoding="utf-8", errors="replace").splitlines():
                if line.lower().startswith("model name"):
                    parts = line.split(":", 1)
                    if len(parts) == 2 and parts[1].strip():
                        return parts[1].strip()
    except Exception:
        pass
    return None


def _safe_locale() -> str | None:
    try:
        loc = locale.getlocale()
        if loc and any(loc):
            return ".".join(str(x) for x in loc if x)
    except Exception:
        pass
    try:
        return locale.getdefaultlocale()[0]
    except Exception:
        return None


def hardware_info() -> dict:
    vm = None
    swap = None
    freq_current = None
    freq_max = None
    freq_min = None
    disk = None
    cpu_physical = None
    load_avg = None
    boot_time = None
    if psutil is not None:
        try:
            vm = psutil.virtual_memory()
        except Exception:
            vm = None
        try:
            swap = psutil.swap_memory()
        except Exception:
            swap = None
        try:
            freq = psutil.cpu_freq()
            if freq is not None:
                freq_current = round(float(freq.current), 1) if freq.current else None
                freq_max = round(float(freq.max), 1) if freq.max else None
                freq_min = round(float(freq.min), 1) if freq.min else None
        except Exception:
            pass
        try:
            cpu_physical = psutil.cpu_count(logical=False)
        except Exception:
            cpu_physical = None
        try:
            disk = psutil.disk_usage(str(ROOT.anchor or ROOT))
        except Exception:
            try:
                disk = psutil.disk_usage(str(ROOT))
            except Exception:
                disk = None
        try:
            load_avg = [round(float(x), 3) for x in os.getloadavg()]
        except Exception:
            load_avg = None
        try:
            boot_time = datetime.fromtimestamp(psutil.boot_time(), timezone.utc).strftime(
                "%Y-%m-%dT%H:%M:%SZ")
        except Exception:
            boot_time = None
    try:
        uname = platform.uname()
        uname_info = {
            "system": uname.system, "node": uname.node, "release": uname.release,
            "version": uname.version, "machine": uname.machine, "processor": uname.processor,
        }
    except Exception:
        uname_info = None
    try:
        clock_perf = time.get_clock_info("perf_counter")
        perf_resolution_ns = round(float(clock_perf.resolution) * 1e9, 6)
    except Exception:
        perf_resolution_ns = None
    try:
        monotonic_resolution_ns = round(
            float(time.get_clock_info("monotonic").resolution) * 1e9, 6)
    except Exception:
        monotonic_resolution_ns = None
    try:
        time_resolution_ns = round(float(time.get_clock_info("time").resolution) * 1e9, 6)
    except Exception:
        time_resolution_ns = None
    try:
        local_now = datetime.now().astimezone()
        timezone_name = local_now.tzname()
        timezone_offset_minutes = round(local_now.utcoffset().total_seconds() / 60.0, 1)
    except Exception:
        timezone_name = None
        timezone_offset_minutes = None
    try:
        architecture_bits = platform.architecture()[0]
    except Exception:
        architecture_bits = None
    cpu_model = _windows_cpu_model() or _linux_cpu_model() or platform.processor() or None
    return {
        "platform": platform.platform(),
        "system": platform.system(),
        "os_version": platform.version(),
        "os_build": platform.version(),
        "release": platform.release(),
        "machine": platform.machine(),
        "architecture": platform.machine(),
        "architecture_bits": architecture_bits,
        "processor": platform.processor() or None,
        "cpu_model": cpu_model,
        "cpu_count": os.cpu_count(),
        "cpu_count_physical": cpu_physical,
        "cpu_freq_current_mhz": freq_current,
        "cpu_freq_max_mhz": freq_max,
        "cpu_freq_min_mhz": freq_min,
        "cpu_freq_source": "psutil.cpu_freq()" if freq_max is not None or freq_current is not None else None,
        "load_average": load_avg,
        "boot_time_utc": boot_time,
        "total_ram_gb": round(vm.total / (1024 ** 3), 2) if vm is not None else None,
        "total_ram_bytes": int(vm.total) if vm is not None else None,
        "available_ram_gb": round(vm.available / (1024 ** 3), 2) if vm is not None else None,
        "available_ram_bytes": int(vm.available) if vm is not None else None,
        "ram_percent_used": round(float(vm.percent), 2) if vm is not None else None,
        "swap_total_gb": round(swap.total / (1024 ** 3), 2) if swap is not None else None,
        "swap_used_gb": round(swap.used / (1024 ** 3), 2) if swap is not None else None,
        "swap_free_gb": round(swap.free / (1024 ** 3), 2) if swap is not None else None,
        "swap_percent_used": round(float(swap.percent), 2) if swap is not None else None,
        "disk_path": str(ROOT.anchor or ROOT),
        "disk_total_gb": round(disk.total / (1024 ** 3), 2) if disk is not None else None,
        "disk_used_gb": round(disk.used / (1024 ** 3), 2) if disk is not None else None,
        "disk_free_gb": round(disk.free / (1024 ** 3), 2) if disk is not None else None,
        "disk_percent_used": round(float(disk.percent), 2) if disk is not None else None,
        "python_version": platform.python_version(),
        "python_implementation": platform.python_implementation(),
        "python_compiler": platform.python_compiler(),
        "python_build": list(platform.python_build()) if hasattr(platform, "python_build") else None,
        "python_executable": sys.executable,
        "psutil_version": getattr(psutil, "__version__", None) if psutil is not None else None,
        "locale": _safe_locale(),
        "timezone": timezone_name,
        "timezone_offset_minutes": timezone_offset_minutes,
        "tzname": list(time.tzname) if hasattr(time, "tzname") else None,
        "perf_counter_resolution_ns": perf_resolution_ns,
        "monotonic_resolution_ns": monotonic_resolution_ns,
        "time_resolution_ns": time_resolution_ns,
        "uname": uname_info,
        "benchmark_concurrency": "sequential (single benchmark process at a time)",
        "measurement_uncertainty_notes": (
            "Wall times include process spawn, runtime startup and I/O; OS caches are not "
            "flushed before cold startup. CPU time and peak RSS are sampled from the psutil "
            "process tree every ~5 ms and are lower bounds (short peaks/exit time between "
            "polls can be missed). CPU utilization is summed across threads/processes and may "
            "exceed 100%. Percentiles use linear interpolation; 95% CI uses t(df=n-1) for "
            "n>=2; small-sample intervals are wide/indicative. "
            "Repeats are sequential, never concurrent. Dev/quick modes have few samples."
        ),
    }


# ---------------------------------------------------------------------------
# Runtime version probing and workload checksums
# ---------------------------------------------------------------------------

_VERSION_PROBE_TIMEOUT = 5.0
_VERSION_PROBE_CACHE: dict[tuple[str, str], dict] = {}


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path) -> tuple[str | None, int | None]:
    try:
        data = path.read_bytes()
        return _sha256_bytes(data), len(data)
    except Exception:
        return None, None


def workload_manifest_info(workloads: list[dict]) -> dict:
    """SHA-256 checksums of selected workload file bytes + manifest metadata."""
    manifest_path = WORKLOAD_DIR / "manifest.json"
    manifest_info: dict = {
        "path": _rel(manifest_path) if manifest_path.is_file() else None,
        "version": WORKLOAD_VERSION,
        "schema_version": None,
        "seed": None,
        "sha256": None,
        "bytes": None,
    }
    if manifest_path.is_file():
        try:
            raw = manifest_path.read_bytes()
            manifest_info["sha256"] = _sha256_bytes(raw)
            manifest_info["bytes"] = len(raw)
            manifest = json.loads(raw.decode("utf-8"))
            manifest_info["version"] = manifest.get("version", WORKLOAD_VERSION)
            manifest_info["schema_version"] = manifest.get("schema_version")
            manifest_info["seed"] = manifest.get("seed")
            manifest_info["generator_version"] = manifest.get("generator_version")
            manifest_info["reference"] = manifest.get("reference")
            manifest_info["tolerance"] = manifest.get("tolerance")
        except Exception as exc:
            manifest_info["error"] = f"{type(exc).__name__}: {exc}"
    files: dict[str, dict] = {}
    checksums: dict[str, str | None] = {}
    for workload in workloads:
        wid = str(workload.get("workload_id"))
        path = WORKLOAD_DIR / f"{wid}.json"
        digest, size = _sha256_file(path)
        checksums[wid] = digest
        files[wid] = {
            "path": _rel(path),
            "sha256": digest,
            "bytes": size,
            "workload_id": wid,
            "workload_schema_version": workload.get("version"),
            "kind": workload.get("kind"),
            "seed": workload.get("seed"),
            "count": len(workload.get("cases") or []),
        }
    return {
        "manifest": manifest_info,
        "checksums": checksums,
        "files": files,
        "version": manifest_info.get("version") or WORKLOAD_VERSION,
    }


def _version_probe_commands(token: str, resolved: str) -> list[list[str]]:
    base = Path(str(token)).name.lower()
    stem = base[:-4] if base.endswith(".exe") else base
    if stem == "py":
        candidates = [[resolved, "-3", "--version"], [resolved, "--version"],
                      [resolved, "-version"], [resolved, "version"]]
    elif stem == "dotnet":
        candidates = [[resolved, "--version"], [resolved, "-version"], [resolved, "version"]]
    elif stem == "java":
        candidates = [[resolved, "-version"], [resolved, "--version"], [resolved, "version"]]
    elif stem in ("pwsh", "powershell"):
        candidates = [
            [resolved, "-NoProfile", "-Command", "$PSVersionTable.PSVersion.ToString()"],
            [resolved, "--version"], [resolved, "-version"], [resolved, "version"],
        ]
    else:
        candidates = [[resolved, "--version"], [resolved, "-version"], [resolved, "version"]]
        if stem == "cl":
            # cl.exe prints its version banner and exits non-zero with no args.
            candidates.append([resolved])
    seen = set()
    unique = []
    for cmd in candidates:
        key = tuple(cmd)
        if key not in seen:
            seen.add(key)
            unique.append(cmd)
    return unique


REBOL_WINDOWS_PROBE_SUPPRESSED_REASON = (
    "REBOL_PROBE_SUPPRESSED_WINDOWS: direct Windows REBOL version probe suppressed "
    "by incident quarantine (REBOL stdio host dialog risk on version probes); version unavailable"
)


def _is_rebol_probe_token(value) -> bool:
    if value is None:
        return False
    text = str(value).strip()
    if not text:
        return False
    name = text.replace("\\", "/").rsplit("/", 1)[-1].lower()
    stem = name
    for ext in (".exe", ".com", ".bat", ".cmd"):
        if stem.endswith(ext):
            stem = stem[:-len(ext)]
            break
    return stem.startswith("rebol") or stem == "r3"


def probe_tool_version(token: str, lang_dir: Path, env: dict[str, str],
                       timeout: float = _VERSION_PROBE_TIMEOUT) -> dict:
    """Best-effort version probe for one toolchain executable (sanitized env)."""
    token = str(token)
    if sys.platform.startswith("win") and _is_rebol_probe_token(token):
        return {
            "executable": token,
            "resolved_executable": None,
            "status": "unavailable",
            "version": None,
            "command": None,
            "command_display": None,
            "returncode": None,
            "reason": REBOL_WINDOWS_PROBE_SUPPRESSED_REASON,
            "attempts": [],
            "timeout_seconds": timeout,
        }
    if not is_available([token], lang_dir):
        return {
            "executable": token,
            "resolved_executable": None,
            "status": "unavailable",
            "version": None,
            "command": None,
            "command_display": None,
            "returncode": None,
            "reason": "executable not found on PATH or in the implementation directory",
            "attempts": [],
            "timeout_seconds": timeout,
        }
    resolved_argv = resolve_command([token], lang_dir)
    resolved = resolved_argv[0]
    if not (("/" in token) or ("\\" in token)
            or token.lower().endswith((".exe", ".bat", ".cmd"))):
        resolved = shutil.which(token) or resolved
    base = Path(token).name.lower()
    stem = base[:-4] if base.endswith(".exe") else base
    cache_key = (str(resolved), stem)
    if cache_key in _VERSION_PROBE_CACHE:
        cached = dict(_VERSION_PROBE_CACHE[cache_key])
        cached["executable"] = token
        cached["cached"] = True
        return cached
    attempts: list[dict] = []
    detail: dict = {
        "executable": token,
        "resolved_executable": resolved,
        "status": "unavailable",
        "version": None,
        "command": None,
        "command_display": None,
        "returncode": None,
        "reason": None,
        "attempts": attempts,
        "timeout_seconds": timeout,
    }
    last_reason = "version probe failed"
    for cmd in _version_probe_commands(token, resolved):
        attempt: dict = {"command": cmd, "command_display": cmd_display(cmd)}
        try:
            proc = subprocess.run(
                cmd, cwd=str(lang_dir), env=env, stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                timeout=timeout,
            )
            out = (proc.stdout or b"") + b"\n" + (proc.stderr or b"")
            text = out.decode("utf-8", errors="replace")
            lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
            first = lines[0][:300] if lines else None
            attempt["returncode"] = proc.returncode
            attempt["first_line"] = first
            if first is None:
                attempt["error"] = "empty output"
            ok = (proc.returncode == 0 and first is not None)
            if not ok and first is not None and stem == "cl" and re.search(
                    r"(?i)version", first):
                ok = True
            if ok:
                detail["status"] = "passed"
                detail["version"] = first
                detail["command"] = cmd
                detail["command_display"] = cmd_display(cmd)
                detail["returncode"] = proc.returncode
                detail["reason"] = None
                attempts.append(attempt)
                break
            last_reason = (f"exit {proc.returncode}: {first}" if first is not None
                           else f"exit {proc.returncode} with empty output")
        except subprocess.TimeoutExpired:
            attempt["error"] = f"timed out after {timeout:g}s"
            last_reason = attempt["error"]
        except Exception as exc:
            attempt["error"] = f"{type(exc).__name__}: {exc}"
            last_reason = attempt["error"]
        attempts.append(attempt)
    if detail["status"] != "passed":
        detail["reason"] = last_reason
    _VERSION_PROBE_CACHE[cache_key] = dict(detail)
    return detail


def probe_runtime_versions(executables: list[str], lang_dir: Path,
                           env: dict[str, str]) -> tuple[dict, dict]:
    """Probe each executable; returns (versions mapping, details mapping)."""
    versions: dict[str, str | None] = {}
    details: dict[str, dict] = {}
    for token in executables:
        if token in versions:
            continue
        detail = probe_tool_version(token, lang_dir, env)
        details[token] = detail
        versions[token] = detail.get("version") if detail.get("status") == "passed" else None
    return versions, details


def collect_version_executables(meta: dict, run_argv: list[str] | None,
                                build_argv: list[str] | None) -> list[str]:
    ordered: list[str] = []

    def add(tok) -> None:
        if not tok:
            return
        s = str(tok)
        if s and s not in ordered:
            ordered.append(s)

    for item in meta.get("toolchain") or []:
        if isinstance(item, str):
            add(item)
    shell_wrappers = {"cmd", "cmd.exe", "sh", "sh.exe", "bash", "bash.exe",
                      "/bin/sh", "/bin/bash"}
    for argv in (run_argv, build_argv):
        if not argv:
            continue
        tok = str(argv[0])
        low = Path(tok).name.lower()
        if "/" in tok or "\\" in tok or low.endswith((".exe", ".bat", ".cmd")):
            # Compiled artifact or script path, not a toolchain executable.
            continue
        if low in shell_wrappers:
            continue
        add(tok)
    return ordered


def _correctness_entry(data, slug: str) -> dict | None:
    if not isinstance(data, dict):
        return None
    langs = data.get("languages")
    if isinstance(langs, dict):
        entry = langs.get(slug)
        if isinstance(entry, dict):
            return entry
    if isinstance(langs, list):
        for entry in langs:
            if isinstance(entry, dict) and entry.get("slug") == slug:
                return entry
    return None


def load_correctness_report(path: Path = CORRECTNESS_JSON) -> tuple[dict | None, str | None]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data, None
    except FileNotFoundError:
        return None, f"correctness report not found at {_rel(path)}"
    except Exception as exc:
        return None, f"could not read correctness report: {exc}"


def extract_correctness_metrics(data, load_err: str | None, slug: str) -> dict:
    source_name = "benchmarks/results/correctness.json"
    if data is None:
        reason = load_err or "correctness report unavailable"
        return {
            "accuracy": metric_unavailable(reason, "ratio"),
            "test_pass_rate": metric_unavailable(reason, "ratio"),
            "source": None,
        }
    entry = _correctness_entry(data, slug)
    if entry is None:
        reason = f"language {slug!r} not present in {source_name}"
        return {
            "accuracy": metric_unavailable(reason, "ratio"),
            "test_pass_rate": metric_unavailable(reason, "ratio"),
            "source": None,
        }
    passed = entry.get("passed")
    failed = entry.get("failed")
    skipped = entry.get("skipped")
    timeouts = entry.get("timeouts")
    total = entry.get("tests_total")
    rate = None
    for key in ("pass_rate", "accuracy", "test_pass_rate"):
        if isinstance(entry.get(key), (int, float)) and not isinstance(entry.get(key), bool):
            rate = float(entry[key])
            break
    summary = entry.get("summary")
    if rate is None and isinstance(summary, dict):
        for key in ("pass_rate", "accuracy", "test_pass_rate"):
            if isinstance(summary.get(key), (int, float)) and not isinstance(summary.get(key), bool):
                rate = float(summary[key])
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
    if rate is None:
        reason = f"correctness entry for {slug!r} has no pass-rate data"
        return {
            "accuracy": metric_unavailable(reason, "ratio"),
            "test_pass_rate": metric_unavailable(reason, "ratio"),
            "source": entry,
        }
    rate = max(0.0, min(1.0, rate))
    extra = {
        "source": source_name,
        "correctness_status": entry.get("status"),
        "tests_passed": passed,
        "tests_failed": failed,
        "tests_skipped": skipped,
        "tests_timeouts": timeouts,
        "tests_total": total,
    }
    total_display = total if total is not None else "?"
    accuracy = metric_ok(
        [rate], "ratio", aggregate="value", value=_round6(rate),
        notes=f"accuracy from correctness report pass rate ({passed}/{total_display} tests passed)",
        **extra,
    )
    test_pass_rate = metric_ok(
        [rate], "ratio", aggregate="value", value=_round6(rate),
        notes=f"{passed}/{total_display} shared tests passed (correctness report); "
              f"skipped={skipped}, timeouts={timeouts}",
        **extra,
    )
    return {"accuracy": accuracy, "test_pass_rate": test_pass_rate, "source": entry}


# ---------------------------------------------------------------------------
# Static metrics: source, LOC, feature coverage, artifact
# ---------------------------------------------------------------------------

_COMMENT_LINE_LANGS = {".c", ".cpp", ".cc", ".cxx", ".h", ".hpp", ".rs", ".java",
                       ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".cs", ".go",
                       ".kt", ".swift"}


def _is_comment_line(stripped: str, ext: str) -> bool:
    if ext in (".py", ".ps1", ".psm1", ".psd1", ".sh", ".rb"):
        return stripped.startswith("#") or stripped.startswith("<#")
    if ext in _COMMENT_LINE_LANGS:
        return (stripped.startswith("//") or stripped.startswith("/*")
                or stripped.startswith("*") or stripped.startswith("*/"))
    if ext in (".cmd", ".bat"):
        low = stripped.lower()
        return low.startswith("rem ") or low.startswith("::")
    return stripped.startswith("#") or stripped.startswith("//")


def source_metrics(meta: dict, lang_dir: Path) -> tuple[dict, dict, dict]:
    names = meta.get("source_files")
    if not isinstance(names, list) or not names:
        src = meta.get("source")
        names = [src] if isinstance(src, str) and src else []
    files = []
    total_bytes = 0
    total_loc = 0
    total_comments = 0
    total_blanks = 0
    total_lines = 0
    for name in names:
        if not isinstance(name, str) or not name:
            continue
        path = Path(name)
        if not path.is_absolute():
            path = lang_dir / path
        if not path.is_file():
            continue
        try:
            raw = path.read_bytes()
            text = raw.decode("utf-8", errors="replace")
        except OSError:
            continue
        ext = path.suffix.lower()
        loc = 0
        comments = 0
        blanks = 0
        lines = text.splitlines()
        for line in lines:
            stripped = line.strip()
            if not stripped:
                blanks += 1
                continue
            if _is_comment_line(stripped, ext):
                comments += 1
                continue
            loc += 1
        size = len(raw)
        files.append({
            "path": name.replace("\\", "/"),
            "bytes": size,
            "loc": loc,
            "comments": comments,
            "blanks": blanks,
            "total_lines": len(lines),
            "sha256": _sha256_bytes(raw),
        })
        total_bytes += size
        total_loc += loc
        total_comments += comments
        total_blanks += blanks
        total_lines += len(lines)
    if not files:
        reason = "source files not found (manifest source/source_files)"
        source_obj = {
            "status": "unavailable",
            "reason": reason,
            "files": [],
            "source_size_bytes": None,
            "loc": None,
            "comments": None,
            "blanks": None,
            "total_lines": None,
        }
        return (source_obj,
                metric_unavailable(reason, "bytes"),
                metric_unavailable(reason, "lines"))
    source_obj = {
        "status": "passed",
        "files": files,
        "source_size_bytes": total_bytes,
        "loc": total_loc,
        "comments": total_comments,
        "blanks": total_blanks,
        "total_lines": total_lines,
        "breakdown_note": "loc = non-empty, non-comment-ish lines (heuristic); "
                          "comments/blanks counted from the same heuristic; "
                          "per-file sha256 over file bytes",
    }
    size_metric = metric_ok(
        [total_bytes], "bytes", aggregate="value", value=total_bytes,
        notes=f"sum of {len(files)} source/build file(s) listed in manifest: "
              + ", ".join(f["path"] for f in files),
        files=[f["path"] for f in files],
        per_file=[{"path": f["path"], "bytes": f["bytes"], "loc": f["loc"],
                   "comments": f["comments"], "blanks": f["blanks"],
                   "total_lines": f["total_lines"], "sha256": f["sha256"]}
                  for f in files],
        totals={"bytes": total_bytes, "loc": total_loc, "comments": total_comments,
                "blanks": total_blanks, "total_lines": total_lines},
    )
    loc_metric = metric_ok(
        [total_loc], "lines", aggregate="value", value=total_loc,
        notes="non-empty, non-comment-ish lines across source files (heuristic)",
        files=[f["path"] for f in files],
        comments=total_comments,
        blanks=total_blanks,
        total_lines=total_lines,
    )
    return source_obj, size_metric, loc_metric


def feature_coverage_metrics(meta: dict) -> tuple[dict, dict]:
    if "supported" not in meta or not isinstance(meta.get("supported"), list):
        reason = "manifest has no supported categories"
        cov = {
            "status": "unavailable",
            "reason": reason,
            "supported": [],
            "covered": [],
            "missing": list(CATEGORIES),
            "total_categories": len(CATEGORIES),
            "categories_total": len(CATEGORIES),
            "categories_covered": 0,
            "categories_missing": len(CATEGORIES),
        }
        return metric_unavailable(reason, "ratio"), cov
    supported = [str(x) for x in meta.get("supported") or []]
    covered = [c for c in CATEGORIES if c in supported]
    missing = [c for c in CATEGORIES if c not in supported]
    ratio = len(covered) / len(CATEGORIES)
    cov = {
        "status": "passed",
        "value": _round6(ratio),
        "ratio": _round6(ratio),
        "supported": supported,
        "covered": covered,
        "missing": missing,
        "total_categories": len(CATEGORIES),
        "categories_total": len(CATEGORIES),
        "categories_covered": len(covered),
        "categories_missing": len(missing),
        "supported_categories_total": len(supported),
        "supported_unknown_categories": [c for c in supported if c not in CATEGORIES],
    }
    if isinstance(meta.get("features"), dict):
        features = meta["features"]
        true_features = sorted(k for k, v in features.items() if v is True)
        false_features = sorted(k for k, v in features.items() if v is not True)
        cov["features_total"] = len(features)
        cov["features_true"] = len(true_features)
        cov["features_false"] = len(false_features)
        cov["features_true_list"] = true_features
        cov["features_false_list"] = false_features
    if isinstance(meta.get("feature_tiers"), dict):
        tiers = meta["feature_tiers"]
        if isinstance(tiers.get("mandatory"), list):
            cov["mandatory_total"] = len(tiers["mandatory"])
            cov["mandatory_features"] = list(tiers["mandatory"])
        if isinstance(tiers.get("optional"), list):
            cov["optional_total"] = len(tiers["optional"])
            cov["optional_features"] = list(tiers["optional"])
    metric = metric_ok(
        [ratio], "ratio", aggregate="value", value=_round6(ratio),
        notes=f"{len(covered)}/{len(CATEGORIES)} spec categories supported; "
              f"missing: {', '.join(missing) if missing else 'none'}",
        supported=supported, covered=covered, missing=missing,
        total_categories=len(CATEGORIES),
        categories_total=len(CATEGORIES),
        categories_covered=len(covered),
        categories_missing=len(missing),
    )
    return metric, cov


_ARTIFACT_EXTS = {".exe", ".dll", ".class", ".jar", ".wasm", ".so", ".dylib", ".bin"}


def detect_artifact(meta: dict, lang_dir: Path) -> dict | None:
    """Find the largest compiled artifact in the implementation directory."""
    candidates: dict[str, Path] = {}

    def add(path: Path) -> None:
        try:
            if path.is_file() and path.suffix.lower() in _ARTIFACT_EXTS:
                candidates[str(path.resolve())] = path
        except OSError:
            pass

    # Files referenced by run commands (e.g. calc.exe, out/calc.exe, out/calc.dll)
    for alt in _alts(meta.get("run")):
        for token in alt:
            text = str(token)
            low = text.lower()
            if "/" in text or "\\" in text or low.endswith(tuple(_ARTIFACT_EXTS)):
                cand = Path(text)
                if not cand.is_absolute():
                    cand = lang_dir / cand
                add(cand)

    # Scan implementation directory; skip intermediates / caches.
    try:
        for path in lang_dir.rglob("*"):
            if not path.is_file():
                continue
            rel_parts = {p.lower() for p in path.relative_to(lang_dir).parts[:-1]}
            if rel_parts & {"obj", "node_modules", "__pycache__", ".git", "bin"}:
                continue
            if path.suffix.lower() in _ARTIFACT_EXTS:
                add(path)
    except OSError:
        pass

    if not candidates:
        return None
    items = sorted(candidates.values(), key=lambda p: (-p.stat().st_size, str(p)))
    primary = items[0]
    related = []
    for path in items[:20]:
        try:
            related.append({
                "path": str(path.relative_to(lang_dir)).replace("\\", "/"),
                "bytes": path.stat().st_size,
            })
        except OSError:
            continue
    return {
        "path": str(primary.relative_to(lang_dir)).replace("\\", "/"),
        "bytes": primary.stat().st_size,
        "candidates": related,
        "candidates_total": len(items),
    }


def artifact_metric(meta: dict, lang_dir: Path, build_ok: bool,
                    not_implemented: bool) -> dict:
    if not_implemented:
        return metric_unavailable("not implemented (manifest status is todo)", "bytes")
    if not build_ok:
        return metric_unavailable("artifact not measured because the build did not succeed", "bytes")
    found = detect_artifact(meta, lang_dir)
    if found is None:
        return metric_unavailable(
            "no compiled artifact found (interpreted implementation or build produced no artifact)",
            "bytes",
        )
    return metric_ok(
        [found["bytes"]], "bytes", aggregate="value", value=found["bytes"],
        notes=f"largest compiled artifact: {found['path']} "
              f"({found['candidates_total']} candidate artifact file(s); "
              "excludes obj/ intermediates and debug symbols)",
        artifact=found["path"],
        candidates=found["candidates"],
    )


# ---------------------------------------------------------------------------
# Workloads and verification
# ---------------------------------------------------------------------------

def discover_workload_ids() -> list[str]:
    manifest_path = WORKLOAD_DIR / "manifest.json"
    ids: list[str] = []
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        for item in manifest.get("files", []):
            if not isinstance(item, dict):
                continue
            wid = item.get("workload_id")
            rel = item.get("path") or f"{wid}.json"
            if wid and (WORKLOAD_DIR / rel).is_file():
                ids.append(str(wid))
    except Exception:
        ids = []
    if not ids:
        ids = sorted(p.stem for p in WORKLOAD_DIR.glob("*.json") if p.stem != "manifest")
    return ids


def load_workload(wid: str) -> dict:
    path = WORKLOAD_DIR / f"{wid}.json"
    if not path.is_file():
        raise FileNotFoundError(f"workload {wid!r} not found at {_rel(path)}")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("cases"), list):
        raise ValueError(f"workload {wid!r} has invalid structure")
    cases = data["cases"]
    if data.get("count") != len(cases):
        raise ValueError(f"workload {wid!r} count does not match cases length")
    for case in cases:
        if not isinstance(case, dict):
            raise ValueError(f"workload {wid!r} has a non-object case")
        expr = case.get("expr")
        if (not isinstance(expr, str) or not expr or "\n" in expr or "\r" in expr
                or expr.startswith("#")):
            raise ValueError(f"workload {wid!r} has unsupported expression {expr!r}")
        if "error" not in case and "expected" not in case:
            raise ValueError(f"workload {wid!r} case lacks expected/error: {case!r}")
    return data


def _fmt_num(value) -> str:
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        if value.is_integer() and abs(value) < 1e16:
            return str(int(value))
        return repr(value)
    return str(value)


def build_stdin_payload(workload: dict) -> str:
    lines: list[str] = []
    current_mode = "rad"
    for case in workload["cases"]:
        mode = str(case.get("mode") or "rad").lower()
        if mode not in ("rad", "deg"):
            raise ValueError(f"invalid mode {mode!r} in workload {workload.get('workload_id')!r}")
        if mode != current_mode:
            lines.append("#deg" if mode == "deg" else "#rad")
            current_mode = mode
        if case.get("ans") is not None:
            lines.append(f"#ans {_fmt_num(case['ans'])}")
        lines.append(case["expr"])
    return "\n".join(lines) + "\n"


def _num_close(actual: float, expected: float) -> bool:
    if not math.isfinite(actual):
        return False
    return abs(actual - expected) <= TOLERANCE * max(1.0, abs(expected))


def verify_single_result(res: dict, expected: float = SINGLE_EXPECTED) -> tuple[bool, str, str]:
    if res["timed_out"]:
        return False, "timed_out", f"timed out after {res['duration_seconds']:.2f}s"
    if res["launch_error"]:
        return False, "failed", f"launch error: {res['launch_error']}"
    if res["returncode"] != 0:
        detail = (res["stderr"] or "").strip()[:200]
        return False, "failed", f"exit code {res['returncode']}" + (f"; stderr={detail!r}" if detail else "")
    lines = res["stdout"].splitlines()
    if len(lines)!=1 or res["stderr"] or res.get("stdout_truncated") or res.get("stderr_truncated"):
        return False, "failed", "single result must contain exactly one complete stdout line"
    try:
        actual = float(lines[0].strip())
    except ValueError:
        return False, "failed", f"not a number: {lines[0]!r}"
    if not math.isfinite(actual) or not _num_close(actual, expected):
        return False, "failed", f"expected {expected}, got {actual!r}"
    return True, "passed", ""


def verify_single_expression_result(res: dict, spec: dict) -> tuple[bool, str, str]:
    """Verify one single-expression process result against a workload spec."""
    if spec.get("kind") == "error":
        expected_line = f"Error: {spec.get('expected_error', 'syntax')}"
        if res["timed_out"]:
            return False, "timed_out", f"timed out after {res['duration_seconds']:.2f}s"
        if res["launch_error"]:
            return False, "failed", f"launch error: {res['launch_error']}"
        if res["returncode"] != 1:
            detail = (res["stderr"] or res["stdout"] or "").strip()[:200]
            return (False, "failed",
                    f"expected exit code 1, got {res['returncode']}"
                    + (f"; output={detail!r}" if detail else ""))
        stderr_lines = [ln.strip() for ln in (res["stderr"] or "").splitlines()]
        if (stderr_lines == [expected_line] and not res["stdout"]
                and not res.get("stderr_truncated") and not res.get("stdout_truncated")):
            return True, "passed", ""
        detail = (res["stderr"] or "").strip()[:200]
        return (False, "failed",
                f"expected {expected_line!r} on stderr, got {detail!r}")
    expected = float(spec.get("expected", SINGLE_EXPECTED))
    return verify_single_result(res, expected)


def verify_batch(workload: dict, res: dict, max_mismatches: int = 5) -> dict:
    cases = workload["cases"]
    total = len(cases)
    lines = res["stdout"].splitlines()
    mismatches: list[dict] = []
    mismatches_total = 0
    verified = 0
    numeric_cases = 0
    error_cases = 0
    numeric_compared = 0
    abs_errors: list[float] = []
    rel_errors: list[float] = []

    def add_mismatch(case_id, expr, expected, actual, reason) -> None:
        nonlocal mismatches_total
        mismatches_total += 1
        if len(mismatches) < max_mismatches:
            mismatches.append({
                "case_id": case_id,
                "expr": expr,
                "expected": expected,
                "actual": actual,
                "reason": reason,
            })

    for i, case in enumerate(cases):
        cid = case.get("id", f"#{i + 1}")
        expr = case.get("expr", "")
        is_error_case = "error" in case
        if is_error_case:
            error_cases += 1
        else:
            numeric_cases += 1
        if i >= len(lines):
            expected = (f"Error: {case['error']}" if is_error_case
                        else case.get("expected"))
            add_mismatch(cid, expr, expected, None, "missing output line")
            continue
        raw = lines[i].strip()
        if is_error_case:
            expected = f"Error: {case['error']}"
            if raw == expected:
                verified += 1
            else:
                add_mismatch(cid, expr, expected, raw[:200], "error mismatch")
        else:
            expected = float(case["expected"])
            try:
                actual = float(raw)
            except (ValueError, TypeError):
                add_mismatch(cid, expr, expected, raw[:200], "not a number")
                continue
            if math.isfinite(actual):
                numeric_compared += 1
                abs_err = abs(actual - expected)
                abs_errors.append(abs_err)
                if expected != 0:
                    rel_errors.append(abs_err / abs(expected))
            if _num_close(actual, expected):
                verified += 1
            else:
                reason = "non-finite result" if not math.isfinite(actual) else "value mismatch"
                add_mismatch(cid, expr, expected, actual if math.isfinite(actual) else raw[:200], reason)

    if len(lines) > total:
        add_mismatch("_extra_lines", "", total, len(lines),
                     f"{len(lines) - total} extra output line(s)")
    exit_code = res["returncode"]
    if exit_code != 0:
        add_mismatch("_exit_code", "", 0, exit_code,
                     f"stdin mode must exit 0, got {exit_code}")
    if res["stdout_truncated"]:
        add_mismatch("_stdout_truncated", "", None, None,
                     "stdout truncated at output cap")

    if res["stderr"] or res.get("stderr_truncated") or res.get("timed_out") or res.get("launch_error"):
        add_mismatch("_protocol", "", None, None, "unexpected stderr or incomplete execution")
    pass_rate = verified / total if total else None
    ok = bool(total and verified == total and mismatches_total == 0)
    max_abs_error = max(abs_errors) if abs_errors else None
    max_rel_error = max(rel_errors) if rel_errors else None
    mean_abs_error = statistics.fmean(e / max_abs_error for e in abs_errors) * max_abs_error if max_abs_error else max_abs_error
    mean_rel_error = statistics.fmean(e / max_rel_error for e in rel_errors) * max_rel_error if max_rel_error else max_rel_error
    rmse = math.sqrt(statistics.fmean((e / max_abs_error)**2 for e in abs_errors)) * max_abs_error if max_abs_error else max_abs_error
    return {
        "status": "passed" if ok else "failed",
        "verified_outputs": verified,
        "total": total,
        "pass_rate": _round6(pass_rate),
        "mismatches": mismatches,
        "mismatches_total": mismatches_total,
        "exit_code": exit_code,
        "output_lines": len(lines),
        "stdout_truncated": bool(res["stdout_truncated"]),
        "stderr_preview": (res["stderr"] or "")[:300],
        "numeric_cases": numeric_cases,
        "error_cases": error_cases,
        "numeric_compared": numeric_compared,
        "max_abs_error": _round_sig(max_abs_error),
        "max_rel_error": _round_sig(max_rel_error),
        "mean_abs_error": _round_sig(mean_abs_error),
        "mean_rel_error": _round_sig(mean_rel_error),
        "rmse": _round_sig(rmse),
        "error_statistics_note": (
            "abs_error = |actual - expected| over finite parsed numeric outputs; "
            "rel_error = abs_error / |expected| excluding zero references; "
            "rmse = sqrt(mean(abs_error^2)); error cases "
            "are verified by exact stdout 'Error: <kind>' text and are excluded from "
            "numeric error stats"
        ),
    }


# ---------------------------------------------------------------------------
# Per-language benchmark
# ---------------------------------------------------------------------------

def _status_summary(mapping: dict) -> dict:
    counts = {
        "passed": 0, "failed": 0, "unavailable": 0, "unsupported": 0,
        "timed_out": 0, "not_implemented": 0,
    }
    if isinstance(mapping, dict):
        for item in mapping.values():
            if isinstance(item, dict):
                status = str(item.get("status") or "unavailable")
                counts[status] = counts.get(status, 0) + 1
    return counts


def _shared_tests_summary(correctness_data, correctness_err: str | None, slug: str) -> dict:
    source = "benchmarks/results/correctness.json"
    if correctness_data is None:
        return {
            "status": "unavailable", "source": source,
            "reason": correctness_err or "correctness report unavailable",
        }
    entry = _correctness_entry(correctness_data, slug)
    if entry is None:
        return {
            "status": "unavailable", "source": source,
            "reason": f"language {slug!r} not present in {source}",
        }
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
    categories = entry.get("categories") if isinstance(entry.get("categories"), dict) else {}
    supported_cats = sum(
        1 for c in categories.values() if isinstance(c, dict) and c.get("supported")
    )
    failures = entry.get("failures")
    return {
        "status": entry.get("status", "unknown"),
        "source": source,
        "passed": passed,
        "failed": failed,
        "skipped": skipped,
        "timeouts": timeouts,
        "total": total,
        "pass_rate": _round6(rate) if rate is not None else None,
        "implementation_version": entry.get("implementation_version"),
        "feature_coverage": entry.get("feature_coverage"),
        "categories_supported": supported_cats,
        "categories_total": len(categories),
        "categories": categories,
        "failures_total": len(failures) if isinstance(failures, list) else None,
        "reason": entry.get("reason") or "",
    }


def _sample_record(res: dict, ok: bool, status: str, msg: str, phase: str) -> dict:
    return {
        "phase": phase,
        "status": status,
        "verified": bool(ok),
        "error": None if ok else msg,
        "duration_ms": _round6(res.get("duration_ms")),
        "duration_seconds": _round6(res.get("duration_seconds")),
        "returncode": res.get("returncode"),
        "timed_out": bool(res.get("timed_out")),
        "launch_error": res.get("launch_error"),
        "cpu_user_ms": res.get("cpu_user_ms"),
        "cpu_system_ms": res.get("cpu_system_ms"),
        "cpu_total_ms": res.get("cpu_total_ms"),
        "cpu_utilization_percent": res.get("cpu_utilization_percent"),
        "cpu_polls": res.get("cpu_polls"),
        "peak_threads": res.get("peak_threads"),
        "peak_open_files": res.get("peak_open_files"),
        "peak_rss_bytes": res.get("peak_rss_bytes"),
        "memory_polls": res.get("memory_polls"),
        "stdout_truncated": bool(res.get("stdout_truncated")),
        "stderr_truncated": bool(res.get("stderr_truncated")),
        "stdout_preview": (res.get("stdout") or "")[:200],
        "stderr_preview": (res.get("stderr") or "")[:200],
    }


def _aggregate_metric(values: list, unit: str, status: str,
                      reason: str | None = None, aggregate: str = "p50",
                      notes: str | None = None, **extra) -> dict:
    vals = [float(v) for v in values if v is not None]
    if status == "passed":
        if vals:
            metric = metric_ok(vals, unit, aggregate=aggregate, notes=notes)
        else:
            metric = metric_unavailable(
                reason or "no samples recorded (process exited before sampling)", unit)
    elif status == "timed_out":
        metric = metric_timed_out(reason or "timed out", unit, samples=vals or None)
    elif status == "unsupported":
        metric = metric_unsupported(reason or "unsupported", unit)
    elif status == "unavailable":
        metric = metric_unavailable(reason or "unavailable", unit)
    else:
        metric = metric_failed(reason or "failed", unit, samples=vals or None)
    metric.update(extra)
    return metric


def _cpu_metric_bundle(runs: list[dict], overall_status: str, reason: str | None,
                       aggregate: str = "p50") -> dict:
    def values(key: str) -> list:
        return [r.get(key) for r in runs
                if isinstance(r, dict) and r.get(key) is not None]

    total = values("cpu_total_ms")
    user = values("cpu_user_ms")
    system = values("cpu_system_ms")
    base_note = (
        "CPU time (user+system) of the psutil process tree sampled every ~5 ms; "
        "lower bound (process exit between polls may be missed); includes child "
        "processes; utilization may exceed 100% on multi-core runs"
    )
    if overall_status == "passed":
        status = "passed"
    elif overall_status in ("failed", "timed_out", "unsupported", "unavailable"):
        status = overall_status
    else:
        status = "failed"

    def make(vals: list, label: str) -> dict:
        if status == "passed":
            if vals:
                return metric_ok(vals, "ms", aggregate=aggregate,
                                 notes=f"{label}: {base_note}")
            return metric_unavailable(
                f"{label} not sampled (psutil unavailable or process exited before first poll)",
                "ms")
        if status == "timed_out":
            return metric_timed_out(reason or "timed out", "ms", samples=vals or None)
        if status == "unsupported":
            return metric_unsupported(reason or "unsupported", "ms")
        if status == "unavailable":
            return metric_unavailable(reason or "unavailable", "ms")
        return metric_failed(reason or "failed", "ms", samples=vals or None)

    return {
        "cpu_time_ms": make(total, "total CPU time"),
        "cpu_user_ms": make(user, "user CPU time"),
        "cpu_system_ms": make(system, "system CPU time"),
    }


def _workload_error_result(wid: str, kind, count: int, status: str, reason: str,
                           repeats_requested: int,
                           repeat_summaries: list[dict] | None = None,
                           memory_polls: int = 0) -> dict:
    repeat_summaries = repeat_summaries or []
    if status == "timed_out":
        batch_metric = metric_timed_out(reason, "ms")
        thr_metric = metric_timed_out(reason, "expr/s")
        cpu_metric = metric_timed_out(reason, "ms")
        corr_status = "timed_out"
    else:
        batch_metric = metric_failed(reason, "ms")
        thr_metric = metric_failed(reason, "expr/s")
        cpu_metric = metric_failed(reason, "ms")
        corr_status = "failed"
    for m in (batch_metric, thr_metric, cpu_metric):
        m["repeats_requested"] = repeats_requested
        m["repeats_completed"] = 0
    corr = {
        "status": corr_status,
        "verified_outputs": 0,
        "total": count,
        "pass_rate": 0.0,
        "mismatches": [],
        "mismatches_total": 0,
        "exit_code": None,
        "reason": reason,
        "numeric_cases": count,
        "error_cases": 0,
        "numeric_compared": 0,
        "max_abs_error": None,
        "max_rel_error": None,
        "mean_abs_error": None,
        "mean_rel_error": None,
        "rmse": None,
        "repeats_requested": repeats_requested,
        "repeats_completed": 0,
        "repeats_attempted": len(repeat_summaries),
        "repeats_passed": 0,
        "aggregate_verified_outputs": 0,
        "aggregate_total": count * len(repeat_summaries),
        "aggregate_pass_rate": 0.0 if repeat_summaries else None,
    }
    return {
        "workload_id": wid,
        "kind": kind,
        "count": count,
        "status": status,
        "error": reason,
        "batch_time_ms": batch_metric,
        "throughput_expr_per_sec": thr_metric,
        "cpu_time_ms": cpu_metric,
        "cpu_user_ms": metric_problem(corr_status, reason, "ms"),
        "cpu_system_ms": metric_problem(corr_status, reason, "ms"),
        "correctness": corr,
        "memory": {
            "status": "unavailable",
            "reason": reason,
            "peak_memory_mb": None,
            "peak_rss_bytes": None,
            "polls": memory_polls,
        },
        "output_lines": None,
        "repeats_requested": repeats_requested,
        "repeats_completed": 0,
        "repeats_attempted": len(repeat_summaries),
        "repeats": repeat_summaries,
    }


def bench_language(slug: str, lang_dir: Path, meta: dict, args, policy: dict,
                   run_env: dict, build_env: dict, workloads: list[dict],
                   correctness_data, correctness_err: str | None) -> dict:
    language = meta.get("language", slug)
    implementation_version = meta.get("implementation_version") or meta.get("version")
    cap = int(policy.get("max_output_bytes", 1048576))
    timeout = float(args.timeout)
    build_timeout = float(policy.get("timeouts", {}).get("build_seconds", 120))
    repeats_requested = int(getattr(args, "effective_repeats", 1))
    single_mode = str(getattr(args, "effective_single_expressions", "core"))
    selected_single_specs = getattr(args, "single_expression_specs", None)
    if not selected_single_specs:
        selected_single_specs = [
            spec for spec in SINGLE_EXPRESSION_WORKLOADS
            if single_mode == "all" or spec.get("core")
        ]

    source_obj, source_size_metric, loc_metric = source_metrics(meta, lang_dir)
    feature_metric, feature_cov = feature_coverage_metrics(meta)
    corr_metrics = extract_correctness_metrics(correctness_data, correctness_err, slug)
    shared_tests = _shared_tests_summary(correctness_data, correctness_err, slug)

    measurement_context = {
        "mode": args.mode,
        "quick": bool(args.quick),
        "samples_requested": int(args.effective_samples),
        "single_expressions_mode": single_mode,
        "single_expressions": [spec["id"] for spec in selected_single_specs],
        "repeats_requested": repeats_requested,
        "timeout_seconds": timeout,
        "build_timeout_seconds": build_timeout,
        "max_output_bytes": cap,
        "tolerance": TOLERANCE,
        "env_policy": "run commands: policy allowlist + denylist stripped; build commands: "
                      "allowlist + essential non-secret toolchain variables; denylist stripped",
        "working_dir": _rel(lang_dir),
        "benchmark_concurrency": "sequential (single benchmark process at a time)",
        "clock": "time.perf_counter (monotonic high-resolution)",
        "memory_sampling": "psutil process-tree RSS every ~5 ms during batch repeats",
        "cpu_sampling": "psutil process-tree cpu_times (user+system) every ~5 ms during "
                        "all runs; lower bound",
        "statistics": {
            "ci95_method": "t-distribution df=n-1 (two-sided 95%) for n>=2; "
                           "null for n=1",
            "percentile_method": "linear interpolation between closest ranks",
        },
        "workloads": [w["workload_id"] for w in workloads],
    }

    status = "passed"
    error_message: str | None = None
    runnable = True
    build_argv: list[str] | None = None
    run_argv: list[str] | None = None
    build_command: str | None = None
    run_command: str | None = None
    build_time_metric: dict
    cold_metric: dict | None = None
    warm_metric: dict | None = None
    cold_corr: dict | None = None
    warm_corr: dict | None = None
    workloads_results: dict[str, dict] = {}
    single_expression_workloads: dict[str, dict] = {}
    startup_sequence_ms: list[float] = []
    startup_sequence_details: list[dict] = []
    failures: list[str] = []
    timeouts: list[str] = []
    launches: list[str] = []
    not_implemented = False
    runtime_versions: dict = {}
    runtime_version_details: dict = {}
    version_executables: list[str] = []
    cpu_top: dict | None = None

    def record_launch(expr_id: str, phase: str, res: dict, sample_status: str,
                      verified: bool) -> None:
        if len(startup_sequence_details) >= 5:
            return
        detail = {
            "launch_index": len(startup_sequence_details) + 1,
            "expression_id": expr_id,
            "phase": phase,
            "duration_ms": _round6(res.get("duration_ms")),
            "status": sample_status,
            "verified": bool(verified),
            "returncode": res.get("returncode"),
            "timed_out": bool(res.get("timed_out")),
            "cpu_total_ms": res.get("cpu_total_ms"),
            "peak_rss_bytes": res.get("peak_rss_bytes"),
        }
        startup_sequence_details.append(detail)
        if res.get("duration_ms") is not None and not res.get("launch_error"):
            startup_sequence_ms.append(_round6(res.get("duration_ms")))

    if "_error" in meta:
        status = "failed"
        error_message = str(meta["_error"])
        runnable = False
        build_time_metric = metric_unavailable("manifest could not be read", "ms")
    elif meta.get("status") == "todo":
        status = "not_implemented"
        error_message = "manifest status is todo (not implemented)"
        runnable = False
        not_implemented = True
        build_time_metric = metric_unavailable("not implemented (manifest status is todo)", "ms")
    else:
        build_time_metric = metric_unavailable("no build step (manifest build is null)", "ms")
        build_alts = _alts(meta.get("build"))
        if build_alts:
            build_argv = pick_command(build_alts, lang_dir)
            if build_argv is None:
                runnable = False
                status = "unsupported"
                toolchain = ", ".join(str(x) for x in meta.get("toolchain", [])) or "unknown"
                error_message = f"build toolchain not found: {toolchain}"
                build_time_metric = metric_unsupported(error_message, "ms")
            else:
                build_command = cmd_display(build_argv)
                bres = run_process(
                    build_argv, lang_dir, build_env, input_text=None,
                    timeout=build_timeout, max_output_bytes=cap,
                    measure_memory=False,
                )
                if bres["timed_out"]:
                    runnable = False
                    status = "timed_out"
                    error_message = f"build timed out after {build_timeout:g}s"
                    build_time_metric = metric_timed_out(error_message, "ms")
                elif bres["launch_error"]:
                    runnable = False
                    status = "failed"
                    error_message = f"build launch error: {bres['launch_error']}"
                    build_time_metric = metric_failed(error_message, "ms")
                elif bres["returncode"] != 0:
                    runnable = False
                    status = "failed"
                    detail = ((bres["stderr"] or "") + "\n" + (bres["stdout"] or "")).strip()[:300]
                    error_message = f"build failed (exit {bres['returncode']})" + (
                        f": {detail}" if detail else "")
                    build_time_metric = metric_failed(error_message, "ms")
                else:
                    build_time_metric = metric_ok(
                        [bres["duration_ms"]], "ms", aggregate="value",
                        notes="wall time around manifest build command "
                              "(depends on toolchain/OS caches)",
                        cpu_time_ms=bres.get("cpu_total_ms"),
                        cpu_user_ms=bres.get("cpu_user_ms"),
                        cpu_system_ms=bres.get("cpu_system_ms"),
                        cpu_utilization_percent=bres.get("cpu_utilization_percent"),
                        peak_threads=bres.get("peak_threads"),
                    )
        if runnable:
            run_argv = pick_command(meta.get("run"), lang_dir)
            if run_argv is None:
                runnable = False
                status = "unsupported"
                toolchain = ", ".join(str(x) for x in meta.get("toolchain", [])) or "unknown"
                error_message = f"toolchain not found: {toolchain}"
            else:
                run_command = cmd_display(run_argv)

    # Runtime/compiler version probes (best effort, sanitized env, 5 s timeout).
    if "_error" not in meta:
        version_executables = collect_version_executables(meta, run_argv, build_argv)
        runtime_versions, runtime_version_details = probe_runtime_versions(
            version_executables, lang_dir, run_env)

    # ------------------------------------------------------------------
    # Measurements
    # ------------------------------------------------------------------
    if runnable:
        simple_spec = next(
            (spec for spec in SINGLE_EXPRESSION_WORKLOADS if spec["id"] == "simple"),
            SINGLE_EXPRESSION_WORKLOADS[0],
        )

        # Cold startup: first process launch after build (simple expression).
        cold_res = run_process(
            run_argv + [SINGLE_EXPR], lang_dir, run_env, input_text=None,
            timeout=timeout, max_output_bytes=cap, measure_memory=False,
        )
        cold_ok, cold_status, cold_msg = verify_single_result(cold_res, float(simple_spec["expected"]))
        if cold_ok:
            cold_metric = metric_ok(
                [cold_res["duration_ms"]], "ms", aggregate="value",
                notes="first process launch + eval of '2 + 3 * 4' after build; "
                      "includes runtime startup; OS caches not forcibly flushed; "
                      "not pure computation",
                cpu_time_ms=cold_res.get("cpu_total_ms"),
                cpu_user_ms=cold_res.get("cpu_user_ms"),
                cpu_system_ms=cold_res.get("cpu_system_ms"),
                cpu_utilization_percent=cold_res.get("cpu_utilization_percent"),
                peak_threads=cold_res.get("peak_threads"),
            )
        elif cold_status == "timed_out":
            cold_metric = metric_timed_out(cold_msg, "ms")
        else:
            samples = [cold_res["duration_ms"]] if cold_res["returncode"] is not None else None
            cold_metric = metric_failed(cold_msg, "ms", samples=samples)
        cold_corr = {
            "status": cold_status,
            "verified": 1 if cold_ok else 0,
            "total": 1,
            "error": None if cold_ok else cold_msg,
        }
        if cold_status == "timed_out":
            timeouts.append(f"cold startup: {cold_msg}")
        elif not cold_ok:
            failures.append(f"cold startup: {cold_msg}")
        record_launch("simple", "cold", cold_res, cold_status, cold_ok)

        # Warm end-to-end single-expression samples (separate process each).
        n_samples = int(args.effective_samples)
        warm_durations: list[float] = []
        warm_runs: list[dict] = []
        warm_process_samples: list[dict] = []
        warm_ok = 0
        warm_fail_msgs: list[str] = []
        warm_timeout_msgs: list[str] = []
        for idx in range(n_samples):
            res = run_process(
                run_argv + [SINGLE_EXPR], lang_dir, run_env, input_text=None,
                timeout=timeout, max_output_bytes=cap, measure_memory=False,
            )
            ok, mstatus, msg = verify_single_result(res, float(simple_spec["expected"]))
            if ok:
                warm_ok += 1
            elif mstatus == "timed_out":
                warm_timeout_msgs.append(f"sample {idx + 1}: {msg}")
            else:
                warm_fail_msgs.append(f"sample {idx + 1}: {msg}")
            if res["returncode"] is not None and not res["timed_out"]:
                warm_durations.append(res["duration_ms"])
            warm_runs.append(res)
            warm_process_samples.append(
                _sample_record(res, ok, mstatus, msg, f"warm_sample_{idx + 1}"))
            record_launch("simple", f"warm_sample_{idx + 1}", res, mstatus, ok)
        if warm_ok == n_samples and n_samples > 0:
            warm_status = "passed"
            warm_metric = metric_ok(
                warm_durations, "ms", aggregate="p50",
                notes=f"{n_samples} subsequent separate process launches + eval of "
                      "'2 + 3 * 4'; includes process spawn and I/O; not pure "
                      "computation; headline aggregate is p50",
            )
        else:
            warm_status = "failed" if warm_fail_msgs else "timed_out"
            warm_reason = "; ".join((warm_fail_msgs or warm_timeout_msgs)[:3]) or "no samples"
            warm_metric = metric_problem(warm_status, warm_reason, "ms",
                                         samples=warm_durations if warm_durations else None)
        warm_corr = {
            "status": warm_status,
            "verified": warm_ok,
            "total": n_samples,
            "errors": (warm_fail_msgs + warm_timeout_msgs)[:5],
        }
        if warm_fail_msgs:
            failures.append("warm e2e: " + warm_fail_msgs[0])
        if warm_timeout_msgs:
            timeouts.append("warm e2e: " + warm_timeout_msgs[0])

        simple_cpu_bundle = _cpu_metric_bundle(
            warm_runs, warm_status,
            "; ".join((warm_fail_msgs or warm_timeout_msgs)[:3]) or "no samples")
        cpu_top = simple_cpu_bundle
        single_expression_workloads["simple"] = {
            "id": "simple",
            "expr": simple_spec["expr"],
            "kind": "numeric",
            "expected": float(simple_spec["expected"]),
            "description": simple_spec.get("description"),
            "reference_verified": simple_spec.get("reference_verified"),
            "status": warm_status,
            "samples": _rounded_samples(warm_durations),
            "stats": compute_stats(warm_durations) if warm_durations else None,
            "n": len(warm_durations),
            "verified": warm_ok,
            "total": n_samples,
            "errors": (warm_fail_msgs + warm_timeout_msgs)[:5],
            "cold_startup_ms": _round6(cold_res["duration_ms"]) if cold_ok else None,
            "cold_sample": _sample_record(cold_res, cold_ok, cold_status, cold_msg, "cold"),
            "process_samples": warm_process_samples,
            "cpu_time_ms": simple_cpu_bundle["cpu_time_ms"],
            "cpu_user_ms": simple_cpu_bundle["cpu_user_ms"],
            "cpu_system_ms": simple_cpu_bundle["cpu_system_ms"],
            "notes": "stats are over warm samples; the cold launch is recorded separately "
                     "in cold_startup_ms/cold_sample and in startup_sequence_ms",
        }

        # Additional representative single-expression workloads (separate processes).
        for spec in selected_single_specs:
            sid = str(spec["id"])
            if sid == "simple":
                continue
            durations: list[float] = []
            runs: list[dict] = []
            process_samples: list[dict] = []
            ok_count = 0
            fail_msgs: list[str] = []
            timeout_msgs: list[str] = []
            for idx in range(n_samples):
                res = run_process(
                    run_argv + [str(spec["expr"])], lang_dir, run_env, input_text=None,
                    timeout=timeout, max_output_bytes=cap, measure_memory=False,
                )
                ok, mstatus, msg = verify_single_expression_result(res, spec)
                if ok:
                    ok_count += 1
                elif mstatus == "timed_out":
                    timeout_msgs.append(f"sample {idx + 1}: {msg}")
                else:
                    fail_msgs.append(f"sample {idx + 1}: {msg}")
                if res["returncode"] is not None and not res["timed_out"]:
                    durations.append(res["duration_ms"])
                runs.append(res)
                process_samples.append(
                    _sample_record(res, ok, mstatus, msg, f"sample_{idx + 1}"))
                record_launch(sid, f"sample_{idx + 1}", res, mstatus, ok)
            if ok_count == n_samples and n_samples > 0:
                expr_status = "passed"
                expr_reason = None
            else:
                expr_status = "failed" if fail_msgs else "timed_out"
                expr_reason = "; ".join((fail_msgs or timeout_msgs)[:3]) or "no samples"
            expr_cpu_bundle = _cpu_metric_bundle(runs, expr_status, expr_reason)
            expr_obj = {
                "id": sid,
                "expr": spec["expr"],
                "kind": spec.get("kind"),
                "expected": spec.get("expected"),
                "expected_error": spec.get("expected_error"),
                "description": spec.get("description"),
                "reference_verified": spec.get("reference_verified"),
                "status": expr_status,
                "samples": _rounded_samples(durations),
                "stats": compute_stats(durations) if durations else None,
                "n": len(durations),
                "verified": ok_count,
                "total": n_samples,
                "errors": (fail_msgs + timeout_msgs)[:5],
                "reason": expr_reason,
                "process_samples": process_samples,
                "cpu_time_ms": expr_cpu_bundle["cpu_time_ms"],
                "cpu_user_ms": expr_cpu_bundle["cpu_user_ms"],
                "cpu_system_ms": expr_cpu_bundle["cpu_system_ms"],
                "notes": ("error case: expected exit code 1 and exact 'Error: "
                          + str(spec.get("expected_error")) + "' on stderr"
                          if spec.get("kind") == "error" else
                          "separate process launches of this expression; includes "
                          "spawn + runtime startup + I/O; not pure computation"),
            }
            single_expression_workloads[sid] = expr_obj
            if timeout_msgs:
                timeouts.append(f"single expression {sid}: {timeout_msgs[0]}")
            if fail_msgs:
                failures.append(f"single expression {sid}: {fail_msgs[0]}")

        # Batch throughput: ``repeats`` sequential stdin-process runs per workload.
        for workload in workloads:
            wid = workload["workload_id"]
            count = len(workload["cases"])
            kind = workload.get("kind")
            try:
                payload = build_stdin_payload(workload)
            except ValueError as exc:
                reason = f"invalid workload: {exc}"
                workloads_results[wid] = _workload_error_result(
                    wid, kind, count, "failed", reason, repeats_requested)
                failures.append(f"{wid}: {reason}")
                continue

            repeat_summaries: list[dict] = []
            verify_results: list[tuple[dict, dict, dict]] = []
            repeat_durations: list[float] = []
            repeat_throughputs: list[float] = []
            repeat_cpu_total: list[float] = []
            repeat_cpu_user: list[float] = []
            repeat_cpu_system: list[float] = []
            repeat_mem_mb: list[float] = []
            repeat_mem_bytes: list[int] = []
            repeat_polls = 0
            launch_reason: str | None = None
            timeout_reason: str | None = None

            for r in range(1, repeats_requested + 1):
                res = run_process(
                    run_argv, lang_dir, run_env, input_text=payload, timeout=timeout,
                    max_output_bytes=cap, measure_memory=True,
                )
                if res["launch_error"]:
                    launch_reason = f"launch error: {res['launch_error']}"
                    repeat_summaries.append({
                        "repeat": r, "status": "failed", "error": launch_reason,
                        "duration_ms": _round6(res["duration_ms"]),
                        "duration_seconds": _round6(res["duration_seconds"]),
                        "throughput_expr_per_sec": None, "verified_outputs": 0,
                        "total": count, "pass_rate": 0.0, "exit_code": None,
                        "peak_rss_mb": None, "peak_rss_bytes": None,
                        "memory_polls": res.get("memory_polls", 0),
                        "cpu_total_ms": res.get("cpu_total_ms"),
                        "cpu_user_ms": res.get("cpu_user_ms"),
                        "cpu_system_ms": res.get("cpu_system_ms"),
                        "cpu_utilization_percent": res.get("cpu_utilization_percent"),
                        "peak_threads": res.get("peak_threads"),
                        "peak_open_files": res.get("peak_open_files"),
                        "correctness_status": "failed",
                    })
                    break
                if res["timed_out"]:
                    timeout_reason = f"timed out after {timeout:g}s"
                    repeat_polls += res.get("memory_polls", 0) or 0
                    repeat_summaries.append({
                        "repeat": r, "status": "timed_out", "error": timeout_reason,
                        "duration_ms": _round6(res["duration_ms"]),
                        "duration_seconds": _round6(res["duration_seconds"]),
                        "throughput_expr_per_sec": None, "verified_outputs": 0,
                        "total": count, "pass_rate": 0.0, "exit_code": res["returncode"],
                        "peak_rss_mb": None, "peak_rss_bytes": None,
                        "memory_polls": res.get("memory_polls", 0),
                        "cpu_total_ms": res.get("cpu_total_ms"),
                        "cpu_user_ms": res.get("cpu_user_ms"),
                        "cpu_system_ms": res.get("cpu_system_ms"),
                        "cpu_utilization_percent": res.get("cpu_utilization_percent"),
                        "peak_threads": res.get("peak_threads"),
                        "peak_open_files": res.get("peak_open_files"),
                        "correctness_status": "timed_out",
                    })
                    break

                verify = verify_batch(workload, res)
                duration_ms = res["duration_ms"]
                seconds = res["duration_seconds"]
                throughput = (count / seconds) if seconds > 0 else None
                peak_bytes = res["peak_rss_bytes"]
                peak_mb = _round6(peak_bytes / (1024 * 1024)) if peak_bytes is not None else None
                summary = {
                    "repeat": r,
                    "status": verify["status"],
                    "error": None if verify["status"] == "passed" else (
                        f"verification failed ({verify['verified_outputs']}/{count} "
                        f"verified, exit {verify['exit_code']}, "
                        f"mismatches {verify['mismatches_total']})"),
                    "duration_ms": _round6(duration_ms),
                    "duration_seconds": _round6(seconds),
                    "throughput_expr_per_sec": _round6(throughput) if throughput is not None else None,
                    "verified_outputs": verify["verified_outputs"],
                    "total": verify["total"],
                    "pass_rate": verify["pass_rate"],
                    "exit_code": verify["exit_code"],
                    "peak_rss_mb": peak_mb,
                    "peak_rss_bytes": peak_bytes,
                    "memory_polls": res["memory_polls"],
                    "cpu_total_ms": res.get("cpu_total_ms"),
                    "cpu_user_ms": res.get("cpu_user_ms"),
                    "cpu_system_ms": res.get("cpu_system_ms"),
                    "cpu_utilization_percent": res.get("cpu_utilization_percent"),
                    "peak_threads": res.get("peak_threads"),
                    "peak_open_files": res.get("peak_open_files"),
                    "correctness_status": verify["status"],
                    "max_abs_error": verify.get("max_abs_error"),
                    "max_rel_error": verify.get("max_rel_error"),
                }
                repeat_summaries.append(summary)
                verify_results.append((verify, res, summary))
                repeat_durations.append(duration_ms)
                if throughput is not None:
                    repeat_throughputs.append(throughput)
                if res.get("cpu_total_ms") is not None:
                    repeat_cpu_total.append(res["cpu_total_ms"])
                if res.get("cpu_user_ms") is not None:
                    repeat_cpu_user.append(res["cpu_user_ms"])
                if res.get("cpu_system_ms") is not None:
                    repeat_cpu_system.append(res["cpu_system_ms"])
                if peak_mb is not None and peak_bytes is not None:
                    repeat_mem_mb.append(peak_mb)
                    repeat_mem_bytes.append(int(peak_bytes))
                repeat_polls += res.get("memory_polls", 0) or 0

            repeats_attempted = len(repeat_summaries)
            repeats_completed = sum(
                1 for s in repeat_summaries
                if s.get("exit_code") is not None and s.get("status") != "timed_out"
            )

            if not verify_results:
                err_status = "timed_out" if timeout_reason else "failed"
                err_reason = timeout_reason or launch_reason or "no repeat completed"
                obj = _workload_error_result(
                    wid, kind, count, err_status, err_reason, repeats_requested,
                    repeat_summaries, memory_polls=repeat_polls)
                obj["repeats_completed"] = repeats_completed
                obj["repeats_attempted"] = repeats_attempted
                obj["memory"]["polls"] = repeat_polls
                workloads_results[wid] = obj
                if err_status == "timed_out":
                    timeouts.append(f"{wid}: {err_reason}")
                else:
                    launches.append(f"{wid}: {err_reason}")
                continue

            passed_verifies = [item for item in verify_results if item[0]["status"] == "passed"]
            if passed_verifies:
                best_verify, best_res, best_summary = min(
                    passed_verifies, key=lambda item: (item[1]["duration_ms"], item[2]["repeat"]))
            else:
                best_verify, best_res, best_summary = verify_results[-1]

            all_passed = (
                len(verify_results) == repeats_requested
                and timeout_reason is None
                and launch_reason is None
                and all(v["status"] == "passed" for v, _, _ in verify_results)
            )
            if timeout_reason:
                wl_status = "timed_out"
                reason = timeout_reason
            elif not all_passed:
                wl_status = "failed"
                if launch_reason and all(v["status"] == "passed" for v, _, _ in verify_results):
                    reason = launch_reason
                else:
                    failed_item = next(
                        (item for item in verify_results if item[0]["status"] != "passed"),
                        verify_results[-1])
                    fv = failed_item[0]
                    reason = (f"verification failed ({fv['verified_outputs']}/{count} "
                              f"verified, exit {fv['exit_code']}, "
                              f"mismatches {fv['mismatches_total']})")
            else:
                wl_status = "passed"
                reason = None

            agg = "p50" if len(repeat_durations) > 1 else "value"
            batch_time_metric = _aggregate_metric(
                repeat_durations, "ms", wl_status, reason, agg,
                notes=f"wall time for one stdin process evaluating {count} expressions; "
                      f"{len(repeat_durations)}/{repeats_requested} repeat(s) completed; "
                      "includes process startup and I/O",
                repeats_requested=repeats_requested,
                repeats_completed=repeats_completed,
                repeats=len(repeat_durations),
            )
            throughput_metric = _aggregate_metric(
                repeat_throughputs, "expr/s", wl_status, reason, agg,
                notes=f"one process per repeat, {count} expressions via stdin; "
                      f"{len(repeat_throughputs)}/{repeats_requested} repeat(s); "
                      "includes process startup and I/O",
                repeats_requested=repeats_requested,
                repeats_completed=repeats_completed,
                repeats=len(repeat_throughputs),
            )
            cpu_bundle = _cpu_metric_bundle(
                [res for _, res, _ in verify_results], wl_status, reason, aggregate=agg)
            for m in cpu_bundle.values():
                m["repeats_requested"] = repeats_requested
                m["repeats_completed"] = repeats_completed

            if repeat_mem_mb:
                mem_stats = compute_stats(repeat_mem_mb)
                memory = {
                    "status": "passed",
                    "peak_memory_mb": _round6(max(repeat_mem_mb)),
                    "peak_rss_bytes": max(repeat_mem_bytes),
                    "polls": repeat_polls,
                    "samples_mb": _rounded_samples(repeat_mem_mb),
                    "stats": mem_stats,
                    "repeats": len(repeat_mem_mb),
                    "method": "psutil process-tree RSS sampled every ~5 ms in a monitor thread",
                    "limitations": "lower bound: short-lived peaks between polls may be "
                                   "missed; includes runtime and child process tree; "
                                   "peak_memory_mb is the max across repeats and stats "
                                   "describe repeat-level peaks",
                }
            else:
                memory = {
                    "status": "unavailable",
                    "reason": ("psutil not installed" if psutil is None else
                               "process exited before RSS could be sampled"),
                    "peak_memory_mb": None,
                    "peak_rss_bytes": None,
                    "polls": repeat_polls,
                    "repeats": len(repeat_mem_mb),
                    "method": "psutil process-tree RSS sampled every ~5 ms in a monitor thread",
                    "limitations": "lower bound: short-lived peaks between polls may be "
                                   "missed; includes runtime and child process tree",
                }

            agg_verified = sum(s.get("verified_outputs", 0) for s in repeat_summaries)
            agg_total = sum(s.get("total", count) for s in repeat_summaries)
            agg_rate = _round6(agg_verified / agg_total) if agg_total else None
            corr = dict(best_verify)
            corr.update({
                "repeats_requested": repeats_requested,
                "repeats_completed": repeats_completed,
                "repeats_attempted": repeats_attempted,
                "repeats_passed": sum(1 for v, _, _ in verify_results
                                      if v["status"] == "passed"),
                "best_repeat": best_summary["repeat"] if best_summary else None,
                "aggregate_verified_outputs": agg_verified,
                "aggregate_total": agg_total,
                "aggregate_pass_rate": agg_rate,
                "correctness_source": (
                    f"best repeat #{best_summary['repeat']} (lowest duration among passed "
                    "repeats, else last completed repeat); aggregate counts sum all repeats"
                ),
            })
            max_abs_list = [v.get("max_abs_error") for v, _, _ in verify_results
                            if v.get("max_abs_error") is not None]
            max_rel_list = [v.get("max_rel_error") for v, _, _ in verify_results
                            if v.get("max_rel_error") is not None]
            rmse_list = [v.get("rmse") for v, _, _ in verify_results
                         if v.get("rmse") is not None]
            corr["aggregate_max_abs_error"] = _round_sig(max(max_abs_list)) if max_abs_list else None
            corr["aggregate_max_rel_error"] = _round_sig(max(max_rel_list)) if max_rel_list else None
            corr["aggregate_rmse_max"] = _round_sig(max(rmse_list)) if rmse_list else None

            workloads_results[wid] = {
                "workload_id": wid,
                "kind": kind,
                "count": count,
                "status": wl_status,
                "error": reason,
                "batch_time_ms": batch_time_metric,
                "throughput_expr_per_sec": throughput_metric,
                "cpu_time_ms": cpu_bundle["cpu_time_ms"],
                "cpu_user_ms": cpu_bundle["cpu_user_ms"],
                "cpu_system_ms": cpu_bundle["cpu_system_ms"],
                "correctness": corr,
                "memory": memory,
                "output_lines": best_verify.get("output_lines"),
                "repeats_requested": repeats_requested,
                "repeats_completed": repeats_completed,
                "repeats_attempted": repeats_attempted,
                "repeats": repeat_summaries,
            }
            if wl_status == "timed_out":
                timeouts.append(f"{wid}: {reason}")
            elif wl_status == "failed":
                failures.append(f"{wid}: {reason}")
    else:
        not_run = "not run: " + (error_message or "unavailable")
        cold_metric = metric_unavailable(not_run, "ms")
        warm_metric = metric_unavailable(not_run, "ms")
        cold_corr = {"status": "unavailable", "verified": 0, "total": 1, "error": not_run}
        warm_corr = {"status": "unavailable", "verified": 0,
                     "total": int(args.effective_samples), "errors": [not_run]}
        cpu_top = _cpu_metric_bundle([], "unavailable", not_run)
        for spec in selected_single_specs:
            sid = str(spec["id"])
            single_expression_workloads[sid] = {
                "id": sid,
                "expr": spec["expr"],
                "kind": spec.get("kind"),
                "expected": spec.get("expected"),
                "expected_error": spec.get("expected_error"),
                "description": spec.get("description"),
                "reference_verified": spec.get("reference_verified"),
                "status": "unavailable",
                "reason": not_run,
                "samples": [],
                "stats": None,
                "n": 0,
                "verified": 0,
                "total": int(args.effective_samples),
                "errors": [not_run],
                "process_samples": [],
                "cpu_time_ms": metric_unavailable(not_run, "ms"),
                "cpu_user_ms": metric_unavailable(not_run, "ms"),
                "cpu_system_ms": metric_unavailable(not_run, "ms"),
            }

    # ------------------------------------------------------------------
    # Aggregate status, correctness, throughput and memory
    # ------------------------------------------------------------------
    if runnable and status == "passed":
        if failures:
            status = "failed"
            error_message = failures[0]
        elif timeouts:
            status = "timed_out"
            error_message = timeouts[0]
        elif launches:
            status = "failed"
            error_message = launches[0]

    if runnable:
        wl_verified = sum(w["correctness"].get("verified_outputs", 0)
                          for w in workloads_results.values())
        wl_total = sum(w["correctness"].get("total", 0)
                       for w in workloads_results.values())
        wl_rate = _round6(wl_verified / wl_total) if wl_total else None
        agg_wl_verified = sum(w["correctness"].get("aggregate_verified_outputs", 0)
                              for w in workloads_results.values())
        agg_wl_total = sum(w["correctness"].get("aggregate_total", 0)
                           for w in workloads_results.values())
        agg_wl_rate = _round6(agg_wl_verified / agg_wl_total) if agg_wl_total else None
        single_ok = all(obj.get("status") == "passed"
                        for obj in single_expression_workloads.values())
        all_ok = (cold_corr["status"] == "passed" and warm_corr["status"] == "passed"
                  and single_ok
                  and all(w["status"] == "passed" for w in workloads_results.values()))
        if all_ok:
            corr_status = "passed"
        elif failures:
            corr_status = "failed"
        else:
            corr_status = "timed_out"

        by_workload_errors: dict[str, dict] = {}
        max_abs_vals: list[float] = []
        max_rel_vals: list[float] = []
        mean_abs_vals: list[float] = []
        mean_rel_vals: list[float] = []
        rmse_vals: list[float] = []
        numeric_cases_total = 0
        numeric_compared_total = 0
        error_cases_total = 0
        for wid, w in workloads_results.items():
            c = w["correctness"]
            by_workload_errors[wid] = {
                "max_abs_error": c.get("max_abs_error"),
                "max_rel_error": c.get("max_rel_error"),
                "mean_abs_error": c.get("mean_abs_error"),
                "mean_rel_error": c.get("mean_rel_error"),
                "rmse": c.get("rmse"),
                "numeric_cases": c.get("numeric_cases"),
                "numeric_compared": c.get("numeric_compared"),
                "error_cases": c.get("error_cases"),
            }
            if c.get("max_abs_error") is not None:
                max_abs_vals.append(float(c["max_abs_error"]))
            if c.get("max_rel_error") is not None:
                max_rel_vals.append(float(c["max_rel_error"]))
            if c.get("mean_abs_error") is not None:
                mean_abs_vals.append(float(c["mean_abs_error"]))
            if c.get("mean_rel_error") is not None:
                mean_rel_vals.append(float(c["mean_rel_error"]))
            if c.get("rmse") is not None:
                rmse_vals.append(float(c["rmse"]))
            numeric_cases_total += int(c.get("numeric_cases") or 0)
            numeric_compared_total += int(c.get("numeric_compared") or 0)
            error_cases_total += int(c.get("error_cases") or 0)
        accuracy_errors = {
            "max_abs_error": _round_sig(max(max_abs_vals)) if max_abs_vals else None,
            "max_rel_error": _round_sig(max(max_rel_vals)) if max_rel_vals else None,
            "max_mean_abs_error": _round_sig(max(mean_abs_vals)) if mean_abs_vals else None,
            "max_mean_rel_error": _round_sig(max(mean_rel_vals)) if mean_rel_vals else None,
            "max_rmse": _round_sig(max(rmse_vals)) if rmse_vals else None,
            "numeric_cases": numeric_cases_total,
            "numeric_compared": numeric_compared_total,
            "error_cases": error_cases_total,
            "by_workload": by_workload_errors,
            "note": "max across workloads (best-repeat verification per workload); "
                    "per-workload error stats from verify_batch over finite parsed "
                    "numeric outputs; rel_error = abs_error / |expected| when "
                    "|expected| >= 1e-12, otherwise abs_error (near-zero guard)",
        }
        correctness_obj = {
            "status": corr_status,
            "workload_verified_outputs": wl_verified,
            "workload_total_outputs": wl_total,
            "workload_pass_rate": wl_rate,
            "aggregate_workload_verified_outputs": agg_wl_verified,
            "aggregate_workload_total_outputs": agg_wl_total,
            "aggregate_workload_pass_rate": agg_wl_rate,
            "cold_single": cold_corr,
            "warm_single": warm_corr,
            "single_expressions": {
                sid: {
                    "status": obj.get("status"),
                    "verified": obj.get("verified"),
                    "total": obj.get("total"),
                    "expr": obj.get("expr"),
                    "kind": obj.get("kind"),
                    "stats": obj.get("stats"),
                    "errors": obj.get("errors", []),
                }
                for sid, obj in single_expression_workloads.items()
            },
            "accuracy_errors": accuracy_errors,
            "shared_tests": shared_tests,
            "workloads": {
                wid: {
                    "status": w["correctness"].get("status"),
                    "verified_outputs": w["correctness"].get("verified_outputs"),
                    "total": w["correctness"].get("total"),
                    "pass_rate": w["correctness"].get("pass_rate"),
                    "mismatches": w["correctness"].get("mismatches", []),
                    "mismatches_total": w["correctness"].get("mismatches_total", 0),
                    "exit_code": w["correctness"].get("exit_code"),
                    "numeric_cases": w["correctness"].get("numeric_cases"),
                    "error_cases": w["correctness"].get("error_cases"),
                    "numeric_compared": w["correctness"].get("numeric_compared"),
                    "max_abs_error": w["correctness"].get("max_abs_error"),
                    "max_rel_error": w["correctness"].get("max_rel_error"),
                    "mean_abs_error": w["correctness"].get("mean_abs_error"),
                    "mean_rel_error": w["correctness"].get("mean_rel_error"),
                    "rmse": w["correctness"].get("rmse"),
                    "repeats_requested": w["correctness"].get("repeats_requested"),
                    "repeats_completed": w["correctness"].get("repeats_completed"),
                    "aggregate_verified_outputs": w["correctness"].get("aggregate_verified_outputs"),
                    "aggregate_total": w["correctness"].get("aggregate_total"),
                    "aggregate_pass_rate": w["correctness"].get("aggregate_pass_rate"),
                }
                for wid, w in workloads_results.items()
            },
            "notes": "batch outputs verified against the high-precision reference; "
                     "tolerance 1e-9 (abs(actual-expected) <= 1e-9 * max(1, abs(expected))); "
                     "stdin mode must exit 0 and print one line per expression; every "
                     "repeat is verified; per-workload correctness details are from the "
                     "best repeat with aggregate verified counts across repeats",
        }
    else:
        reason = error_message or "not run"
        correctness_obj = {
            "status": "unavailable",
            "reason": reason,
            "workload_verified_outputs": 0,
            "workload_total_outputs": 0,
            "workload_pass_rate": None,
            "aggregate_workload_verified_outputs": 0,
            "aggregate_workload_total_outputs": 0,
            "aggregate_workload_pass_rate": None,
            "cold_single": cold_corr,
            "warm_single": warm_corr,
            "single_expressions": {
                sid: {
                    "status": obj.get("status"),
                    "verified": obj.get("verified"),
                    "total": obj.get("total"),
                    "expr": obj.get("expr"),
                    "kind": obj.get("kind"),
                    "stats": obj.get("stats"),
                    "errors": obj.get("errors", []),
                }
                for sid, obj in single_expression_workloads.items()
            },
            "accuracy_errors": None,
            "shared_tests": shared_tests,
            "workloads": {},
        }

    # Representative batch throughput.
    passed_wl = [
        (wid, w) for wid, w in workloads_results.items()
        if w["status"] == "passed"
        and w["throughput_expr_per_sec"].get("status") == "passed"
        and w["throughput_expr_per_sec"].get("value") is not None
    ]
    if passed_wl:
        by_id = dict(passed_wl)
        if "mixed_1000" in by_id:
            chosen_id = "mixed_1000"
        elif "mixed_100" in by_id:
            chosen_id = "mixed_100"
        else:
            chosen_id = max(passed_wl, key=lambda item: (item[1]["count"], item[0]))[0]
        chosen = by_id[chosen_id]
        chosen_metric = chosen["throughput_expr_per_sec"]
        value = chosen_metric["value"]
        top_samples = chosen_metric.get("samples") or [value]
        top_throughput = metric_ok(
            top_samples, "expr/s",
            aggregate=chosen_metric.get("aggregate", "value"), value=value,
            workload=chosen_id,
            notes=f"representative workload '{chosen_id}' ({chosen['count']} expressions "
                  "in one process via stdin; includes process startup and I/O; "
                  f"{chosen.get('repeats_completed', 1)} repeat(s) completed)",
            repeats_requested=chosen.get("repeats_requested"),
            repeats_completed=chosen.get("repeats_completed"),
            cpu_time_ms=(chosen.get("cpu_time_ms") or {}).get("value"),
            peak_memory_mb=(chosen.get("memory") or {}).get("peak_memory_mb"),
        )
    elif not runnable:
        top_throughput = metric_unavailable("not run: " + (error_message or "unavailable"),
                                            "expr/s")
    elif any(w["status"] == "timed_out" for w in workloads_results.values()):
        top_throughput = metric_timed_out("no workload completed within timeout", "expr/s")
    else:
        top_throughput = metric_failed("no workload passed verification", "expr/s")

    # Representative peak memory across batch runs.
    mem_runs = [
        (wid, w["memory"].get("peak_memory_mb"))
        for wid, w in workloads_results.items()
        if isinstance(w.get("memory"), dict) and w["memory"].get("peak_memory_mb") is not None
    ]
    if mem_runs:
        mem_by_id = dict(mem_runs)
        if "mixed_1000" in mem_by_id:
            rep_wid = "mixed_1000"
        elif "mixed_100" in mem_by_id:
            rep_wid = "mixed_100"
        else:
            rep_wid = max(
                mem_runs,
                key=lambda item: (workloads_results[item[0]]["count"], item[0]),
            )[0]
        rep_mb = float(mem_by_id[rep_wid])
        max_wid, max_mb = max(mem_runs, key=lambda item: (item[1], item[0]))
        samples_mb = [round(float(mb), 6) for _, mb in mem_runs]
        rep_mem_obj = workloads_results[rep_wid].get("memory") or {}
        top_memory = metric_ok(
            samples_mb, "MB", aggregate="value", value=_round6(rep_mb), workload=rep_wid,
            notes=f"representative batch workload '{rep_wid}': peak RSS of process tree "
                  "sampled via psutil every ~5 ms; lower bound (short-lived peaks may be "
                  f"missed); max across measured workloads {max_mb} MB ({max_wid}); "
                  "single-shot processes are too short to sample reliably; "
                  f"repeat-level stats for {rep_wid} stored in workloads.{rep_wid}.memory",
            method="psutil process-tree RSS polled every ~5 ms in a monitor thread",
            limitations="lower bound: peaks between samples can be missed; includes "
                        "interpreter/runtime and child process tree",
            by_workload={wid: round(float(mb), 6) for wid, mb in mem_runs},
            max_across_workloads_mb=_round6(max_mb),
            max_workload=max_wid,
            representative_repeat_stats=rep_mem_obj.get("stats"),
            representative_repeat_samples_mb=rep_mem_obj.get("samples_mb"),
        )
    elif not runnable:
        top_memory = metric_unavailable("not run: " + (error_message or "unavailable"), "MB")
    elif psutil is None:
        top_memory = metric_unavailable("psutil is not installed; memory sampling unavailable", "MB")
    else:
        top_memory = metric_unavailable("process exited before RSS could be sampled", "MB")

    # Artifact size.
    build_alts = _alts(meta.get("build"))
    build_ok = (not build_alts) or build_time_metric.get("status") == "passed"
    artifact = artifact_metric(meta, lang_dir, build_ok, not_implemented)
    if artifact.get("status") == "passed":
        artifact_obj = {
            "status": "passed",
            "path": artifact.get("artifact"),
            "bytes": artifact.get("value"),
            "candidates": artifact.get("candidates") or [],
            "candidates_total": len(artifact.get("candidates") or []),
            "notes": artifact.get("notes"),
        }
    else:
        artifact_obj = {
            "status": artifact.get("status", "unavailable"),
            "path": None,
            "bytes": None,
            "reason": artifact.get("reason"),
        }

    if cpu_top is None:
        cpu_top = _cpu_metric_bundle([], "unavailable", error_message or "not run")

    metrics = {
        "build_time_ms": build_time_metric,
        "cold_startup_ms": cold_metric,
        "warm_e2e_ms": warm_metric,
        "cpu_time_ms": cpu_top["cpu_time_ms"],
        "cpu_user_ms": cpu_top["cpu_user_ms"],
        "cpu_system_ms": cpu_top["cpu_system_ms"],
        "startup_only_ms": metric_unavailable(
            "CLI process boundary; runtime/process startup cannot be isolated from "
            "expression evaluation without in-process instrumentation", "ms"),
        "ipc_overhead_ms": metric_unavailable(
            "CLI process boundary; spawn/pipe/stdin-stdout IPC overhead cannot be "
            "separated from total wall time", "ms"),
        "in_process_computation_ms": metric_unavailable(
            "CLI process boundary; not separately measurable", "ms"),
        "parsing_ms": metric_unavailable(
            "CLI process boundary; not separately measurable", "ms"),
        "batch_throughput_expr_per_sec": top_throughput,
        "peak_memory_mb": top_memory,
        "artifact_size_bytes": artifact,
        "source_size_bytes": source_size_metric,
        "loc": loc_metric,
        "accuracy": corr_metrics["accuracy"],
        "test_pass_rate": corr_metrics["test_pass_rate"],
        "feature_coverage": feature_metric,
    }

    runtime = {
        "resolved_run_argv": run_argv,
        "resolved_build_argv": build_argv,
        "run_command": run_command,
        "build_command": build_command,
        "run_flags": run_argv[1:] if run_argv else None,
        "build_flags": build_argv[1:] if build_argv else None,
        "toolchain": meta.get("toolchain", []),
        "compiler": meta.get("compiler"),
        "dependencies": meta.get("dependencies"),
        "manifest_schema_version": meta.get("schema_version"),
        "manifest_status": meta.get("status"),
        "manifest_notes": meta.get("notes") or "",
        "runtime_versions": runtime_versions,
        "runtime_version_details": runtime_version_details,
        "runtime_version_probe": {
            "executables": version_executables,
            "timeout_seconds": _VERSION_PROBE_TIMEOUT,
            "env": "sanitized run environment (policy allowlist; denylist stripped)",
            "method": "best-effort <tool> --version / -version / version fallbacks; "
                      "py uses 'py -3 --version', dotnet '--version', java '-version', "
                      "powershell/pwsh $PSVersionTable",
        },
    }

    return {
        "language": language,
        "slug": slug,
        "implementation_version": implementation_version,
        "runtime": runtime,
        "build_command": build_command,
        "run_command": run_command,
        "status": status,
        "error": error_message if status != "passed" else None,
        "metrics": metrics,
        "metric_status_summary": _status_summary(metrics),
        "workload_status_summary": _status_summary(workloads_results),
        "workloads": workloads_results,
        "single_expression_workloads": single_expression_workloads,
        "startup_sequence_ms": startup_sequence_ms,
        "startup_sequence_details": startup_sequence_details,
        "measurement_context": measurement_context,
        "source": source_obj,
        "artifact": artifact_obj,
        "correctness": correctness_obj,
        "feature_coverage": feature_cov,
        "notes": meta.get("notes") or "",
    }


# ---------------------------------------------------------------------------
# Language discovery, CSV, main
# ---------------------------------------------------------------------------

def discover_languages() -> dict[str, tuple[Path, dict]]:
    found: dict[str, tuple[Path, dict]] = {}
    if not IMPLEMENTATIONS_DIR.is_dir():
        return found
    for lang_dir in sorted(p for p in IMPLEMENTATIONS_DIR.iterdir() if p.is_dir()):
        meta_path = lang_dir / "meta.json"
        if not meta_path.is_file():
            continue
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            if not isinstance(meta, dict):
                raise ValueError("manifest root is not an object")
        except Exception as exc:
            meta = {"_error": f"invalid manifest: {exc}", "language": lang_dir.name,
                    "slug": lang_dir.name, "status": "todo"}
        slug = str(meta.get("slug") or lang_dir.name)
        found[slug] = (lang_dir, meta)
    return found


def _csv_value(value) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float):
        return repr(value)
    return str(value)


def _metric_csv_row(language: str, slug: str, metric_name: str,
                    workload: str, m: dict, extra: dict | None = None) -> dict:
    stats = m.get("stats") if isinstance(m.get("stats"), dict) else {}
    notes = m.get("reason") or m.get("notes") or ""
    notes = str(notes).replace("\r", " ").replace("\n", " ")[:300]
    row = {col: "" for col in CSV_COLUMNS}
    row.update({
        "language": language,
        "slug": slug,
        "metric": metric_name,
        "workload": workload or "",
        "status": m.get("status", "unavailable"),
        "value": _csv_value(m.get("value")),
        "unit": m.get("unit", ""),
        "p50": _csv_value(stats.get("p50")),
        "p95": _csv_value(stats.get("p95")),
        "p99": _csv_value(stats.get("p99")),
        "samples_n": _csv_value(stats.get("n")),
        "notes": notes,
        "n": _csv_value(stats.get("n")),
    })
    for key in ("mean", "median", "min", "max", "stdev", "variance", "sem",
                "ci95_low", "ci95_high", "p25", "p75", "p90", "iqr", "cv_percent"):
        row[key] = _csv_value(stats.get(key))
    extra = extra or {}
    for key in ("cpu_total_ms", "cpu_user_ms", "cpu_system_ms",
                "cpu_utilization_percent", "peak_threads", "repeats",
                "repeats_requested", "repeats_completed", "verified_outputs",
                "total", "pass_rate", "max_abs_error", "max_rel_error",
                "mean_abs_error", "mean_rel_error", "rmse", "numeric_cases",
                "error_cases"):
        val = m.get(key)
        if val is None:
            val = extra.get(key)
        if val is None and key == "cpu_total_ms":
            if metric_name == "cpu_time_ms":
                val = m.get("value")
            else:
                val = m.get("cpu_time_ms")
        row[key] = _csv_value(val)
    return row


def write_latest_csv(path: Path, result: dict) -> None:
    metric_order = [
        "build_time_ms", "cold_startup_ms", "warm_e2e_ms",
        "cpu_time_ms", "cpu_user_ms", "cpu_system_ms",
        "startup_only_ms", "ipc_overhead_ms",
        "in_process_computation_ms", "parsing_ms",
        "batch_throughput_expr_per_sec", "peak_memory_mb",
        "artifact_size_bytes", "source_size_bytes", "loc",
        "accuracy", "test_pass_rate", "feature_coverage",
    ]
    rows: list[dict] = []
    for slug, lang in (result.get("languages") or {}).items():
        language = lang.get("language", slug)
        metrics = lang.get("metrics") or {}
        for name in metric_order:
            m = metrics.get(name)
            if isinstance(m, dict):
                rows.append(_metric_csv_row(language, slug, name,
                                            str(m.get("workload") or ""), m))
        for expr_id, expr in (lang.get("single_expression_workloads") or {}).items():
            stats = expr.get("stats") if isinstance(expr.get("stats"), dict) else None
            cpu_stats = ((expr.get("cpu_time_ms") or {}).get("stats")
                         if isinstance(expr.get("cpu_time_ms"), dict) else None)
            pseudo = {
                "status": expr.get("status", "unavailable"),
                "value": stats.get("p50") if stats else None,
                "unit": "ms",
                "stats": stats,
                "notes": f"single expression '{expr.get('expr')}' ({expr.get('kind')}); "
                         f"verified {expr.get('verified')}/{expr.get('total')}",
            }
            rows.append(_metric_csv_row(
                language, slug, "single_expression_e2e_ms", str(expr_id), pseudo,
                {
                    "cpu_total_ms": (cpu_stats or {}).get("p50"),
                    "verified_outputs": expr.get("verified"),
                    "total": expr.get("total"),
                    "pass_rate": (expr.get("verified") / expr.get("total")
                                  if expr.get("total") else None),
                }))
        for wid, w in (lang.get("workloads") or {}).items():
            corr = w.get("correctness") or {}
            cpu_m = w.get("cpu_time_ms") if isinstance(w.get("cpu_time_ms"), dict) else {}
            common_extra = {
                "repeats": w.get("repeats_completed"),
                "repeats_requested": w.get("repeats_requested"),
                "repeats_completed": w.get("repeats_completed"),
                "cpu_total_ms": cpu_m.get("value"),
                "cpu_user_ms": (w.get("cpu_user_ms") or {}).get("value"),
                "cpu_system_ms": (w.get("cpu_system_ms") or {}).get("value"),
                "verified_outputs": corr.get("verified_outputs"),
                "total": corr.get("total"),
                "pass_rate": corr.get("pass_rate"),
                "max_abs_error": corr.get("max_abs_error"),
                "max_rel_error": corr.get("max_rel_error"),
                "mean_abs_error": corr.get("mean_abs_error"),
                "mean_rel_error": corr.get("mean_rel_error"),
                "rmse": corr.get("rmse"),
                "numeric_cases": corr.get("numeric_cases"),
                "error_cases": corr.get("error_cases"),
            }
            for name, key in (("batch_throughput_expr_per_sec", "throughput_expr_per_sec"),
                              ("batch_time_ms", "batch_time_ms"),
                              ("cpu_time_ms", "cpu_time_ms"),
                              ("cpu_user_ms", "cpu_user_ms"),
                              ("cpu_system_ms", "cpu_system_ms")):
                m = w.get(key)
                if isinstance(m, dict):
                    rows.append(_metric_csv_row(language, slug, name, wid, m, common_extra))
            mem = w.get("memory") or {}
            if mem.get("peak_memory_mb") is not None:
                rows.append(_metric_csv_row(
                    language, slug, "peak_memory_mb", wid,
                    {
                        "status": mem.get("status", "passed"),
                        "value": mem.get("peak_memory_mb"),
                        "unit": "MB",
                        "stats": mem.get("stats"),
                        "notes": "peak RSS of process tree (lower bound; psutil ~5 ms polling); "
                                 "value is max across repeats; stats describe repeat peaks",
                    },
                    common_extra,
                ))
            if corr:
                rows.append(_metric_csv_row(
                    language, slug, "batch_correctness_pass_rate", wid,
                    {
                        "status": corr.get("status", "unavailable"),
                        "value": corr.get("pass_rate"),
                        "unit": "ratio",
                        "notes": f"verified {corr.get('verified_outputs')}/{corr.get('total')}; "
                                 f"aggregate {corr.get('aggregate_verified_outputs')}/"
                                 f"{corr.get('aggregate_total')}; "
                                 f"mismatches {corr.get('mismatches_total', 0)}",
                    },
                    common_extra,
                ))
    path.parent.mkdir(parents=True, exist_ok=True)
    from benchmarks.v2.archive import atomic
    with io.StringIO(newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)
        atomic(path, fh.getvalue())


def _unique_output_path(path: Path) -> Path:
    if not path.exists():
        return path
    stem, suffix = path.stem, path.suffix
    for i in range(2, 1000):
        cand = path.with_name(f"{stem}-{i}{suffix}")
        if not cand.exists():
            return cand
    return path


def _print_language_summary(slug: str, res: dict) -> None:
    status = str(res.get("status", "?")).upper()
    metrics = res.get("metrics") or {}
    parts = [f"[{status}] {slug}"]
    cold = metrics.get("cold_startup_ms") or {}
    warm = metrics.get("warm_e2e_ms") or {}
    thr = metrics.get("batch_throughput_expr_per_sec") or {}
    mem = metrics.get("peak_memory_mb") or {}
    if cold.get("status") == "passed":
        parts.append(f"cold={cold.get('value')}ms")
    else:
        parts.append(f"cold={cold.get('status')}")
    if warm.get("status") == "passed":
        p50 = (warm.get("stats") or {}).get("p50")
        parts.append(f"warm_p50={p50}ms")
    else:
        parts.append(f"warm={warm.get('status')}")
    if thr.get("status") == "passed":
        parts.append(f"throughput={thr.get('value')}expr/s({thr.get('workload')})")
    else:
        parts.append(f"throughput={thr.get('status')}")
    cpu = metrics.get("cpu_time_ms") or {}
    if cpu.get("status") == "passed":
        parts.append(f"cpu_p50={cpu.get('value')}ms")
    if mem.get("status") == "passed":
        parts.append(f"peak_ram={mem.get('value')}MB({mem.get('workload')})")
    else:
        parts.append(f"peak_ram={mem.get('status')}")
    print("  ".join(parts), flush=True)
    for wid, w in (res.get("workloads") or {}).items():
        corr = w.get("correctness") or {}
        tm = w.get("throughput_expr_per_sec") or {}
        value = tm.get("value")
        tstr = f"{value:.1f} expr/s" if isinstance(value, (int, float)) else str(tm.get("status"))
        reps = f"  repeats={w.get('repeats_completed', 1)}/{w.get('repeats_requested', 1)}"
        print(f"    {wid}: {w.get('status')}  verified={corr.get('verified_outputs')}/"
              f"{corr.get('total')}  throughput={tstr}{reps}", flush=True)
    for sid, expr in (res.get("single_expression_workloads") or {}).items():
        stats = expr.get("stats") or {}
        p50 = stats.get("p50")
        print(f"    single[{sid}]: {expr.get('status')}  p50="
              f"{p50 if p50 is not None else '—'}ms  verified={expr.get('verified')}/"
              f"{expr.get('total')}", flush=True)
    if res.get("error"):
        print(f"    error: {res['error']}", flush=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Polycalc centralized benchmark engine")
    parser.add_argument("--lang", action="append", default=[],
                        help="language slug to benchmark (repeatable)")
    parser.add_argument("--all", action="store_true", help="benchmark all discovered languages")
    parser.add_argument("--mode", choices=["dev", "official"], default="dev",
                        help="benchmark mode (default dev; official is for dedicated runs)")
    parser.add_argument("--quick", action="store_true",
                        help="smaller sample counts and default workload list for CI/dev")
    parser.add_argument("--workloads", default=None,
                        help="comma-separated workload ids or 'all' (default: "
                             + ",".join(DEFAULT_WORKLOADS) + ")")
    parser.add_argument("--samples", type=int, default=None,
                        help="warm single-shot sample count per expression "
                             "(default: quick 3, dev 5, official 7)")
    parser.add_argument("--repeats", type=int, default=None,
                        help="sequential batch repeats per workload (default: quick 1, "
                             "dev 2, official 5)")
    parser.add_argument("--single-expressions", choices=["core", "all"], default=None,
                        help="single-expression workload set: 'core' (simple, trig, nested) "
                             "or 'all' (adds precision + error); default: core in "
                             "quick/dev, all in official")
    parser.add_argument("--output", type=Path, default=None,
                        help="raw result JSON path (default benchmarks/results/raw/bench-<UTC>.json)")
    parser.add_argument("--latest", action=argparse.BooleanOptionalAction, default=True,
                        help="also write benchmarks/results/latest.json and latest.csv (default true)")
    parser.add_argument("--no-report", action="store_true",
                        help="do not invoke report.py after writing results")
    parser.add_argument("--timeout", type=float, default=20.0,
                        help="per-process timeout in seconds for benchmark runs (default 20)")
    args = parser.parse_args(argv)

    if args.timeout <= 0:
        parser.error("--timeout must be positive")
    if args.samples is not None and args.samples < 1:
        parser.error("--samples must be >= 1")
    if args.repeats is not None and args.repeats < 1:
        parser.error("--repeats must be >= 1")
    if args.samples is not None:
        effective_samples = args.samples
    elif args.quick:
        effective_samples = 3
    elif args.mode == "dev":
        effective_samples = 5
    else:
        effective_samples = 7
    args.effective_samples = effective_samples
    if args.repeats is not None:
        effective_repeats = args.repeats
    elif args.quick:
        effective_repeats = 1
    elif args.mode == "dev":
        effective_repeats = 2
    else:
        effective_repeats = 5
    args.effective_repeats = effective_repeats
    if args.single_expressions is not None:
        effective_single_expressions = args.single_expressions
    elif args.mode == "official" and not args.quick:
        effective_single_expressions = "all"
    else:
        effective_single_expressions = "core"
    args.effective_single_expressions = effective_single_expressions
    args.single_expression_specs = [
        spec for spec in SINGLE_EXPRESSION_WORKLOADS
        if effective_single_expressions == "all" or spec.get("core")
    ]

    # Workload selection.
    available_ids = discover_workload_ids()
    if args.workloads is None:
        requested_ids = list(QUICK_WORKLOADS if args.quick else DEFAULT_WORKLOADS)
    elif args.workloads.strip().lower() == "all":
        requested_ids = list(available_ids)
    else:
        requested_ids = []
        for item in args.workloads.split(","):
            wid = item.strip()
            if wid and wid not in requested_ids:
                requested_ids.append(wid)
    if not requested_ids:
        parser.error("no workloads selected")
    workloads: list[dict] = []
    for wid in requested_ids:
        try:
            workloads.append(load_workload(wid))
        except Exception as exc:
            print(f"error: {exc}", file=sys.stderr)
            print(f"available workloads: {', '.join(available_ids)}", file=sys.stderr)
            return 2

    # Language selection.
    discovered = discover_languages()
    if args.lang or args.all:
        selected: list[str] = []
        for slug in args.lang:
            if slug not in selected:
                selected.append(slug)
        if args.all:
            for slug in sorted(discovered):
                if slug not in selected:
                    selected.append(slug)
        if args.lang and not args.all:
            selected = [s for s in selected if s in discovered or True]
    else:
        selected = sorted(discovered)
    if not selected:
        print("error: no languages selected", file=sys.stderr)
        return 2
    unknown = [s for s in selected if s not in discovered]
    if unknown:
        print(f"error: unknown language slug(s): {', '.join(unknown)}", file=sys.stderr)
        print(f"available: {', '.join(sorted(discovered))}", file=sys.stderr)
        return 2

    policy = load_policy()
    run_env, run_stripped = build_env(policy, "run")
    build_env_map, build_stripped = build_env(policy, "build")
    cap = int(policy.get("max_output_bytes", 1048576))
    correctness_data, correctness_err = load_correctness_report()

    now = datetime.now(timezone.utc)
    timestamp = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    stamp_compact = now.strftime("%Y%m%dT%H%M%SZ")
    git_commit = read_git_commit()
    git_branch = read_git_branch()
    hardware = hardware_info()
    workload_info = workload_manifest_info(workloads)

    environment = {
        "python_version": platform.python_version(),
        "python_implementation": platform.python_implementation(),
        "python_compiler": platform.python_compiler(),
        "python_executable": sys.executable,
        "python_version_full": sys.version,
        "psutil_version": getattr(psutil, "__version__", None) if psutil is not None else None,
        "engine_version": ENGINE_VERSION,
        "schema_version": SCHEMA_VERSION,
        "schema_changes": "1.1.0 engine is additive to schema 1.0.0: all existing keys and "
                          "CLI flags are preserved; new metrics/fields/columns are added",
        "workload_version": WORKLOAD_VERSION,
        "workload_ids": requested_ids,
        "workload_manifest": workload_info["manifest"],
        "workload_checksums": workload_info["checksums"],
        "workload_files": workload_info["files"],
        "mode": args.mode,
        "quick": bool(args.quick),
        "samples_requested": effective_samples,
        "repeats_requested": effective_repeats,
        "single_expressions_mode": effective_single_expressions,
        "single_expressions": [spec["id"] for spec in args.single_expression_specs],
        "timeout_seconds": args.timeout,
        "build_timeout_seconds": float(policy.get("timeouts", {}).get("build_seconds", 120)),
        "max_output_bytes": cap,
        "git_branch": git_branch,
        "git_commit": git_commit,
        "benchmark_concurrency": "sequential (single benchmark process at a time)",
        "measurement_uncertainty_notes": hardware.get("measurement_uncertainty_notes"),
        "os_build": hardware.get("os_build"),
        "architecture": hardware.get("architecture"),
        "locale": hardware.get("locale"),
        "timezone": hardware.get("timezone"),
        "perf_counter_resolution_ns": hardware.get("perf_counter_resolution_ns"),
        "env_policy": {
            "policy_file": _rel(POLICY_PATH) if POLICY_PATH.is_file() else None,
            "run_env": "policy allowlist; denylist stripped",
            "build_env": "policy allowlist + essential non-secret Windows toolchain variables; denylist stripped",
            "denied_env_vars_present": sorted(set(run_stripped) | set(build_stripped)),
            "note": "secret-like variable values are never passed to subprocesses or recorded",
        },
        "working_dir_policy": "subprocesses run in each implementation directory with a "
                              "sanitized environment; no temp copy and no OS-level "
                              "filesystem/network sandbox",
        "network_isolation": False,
        "reference": "benchmarks/runner/reference.py",
        "statistics_notes": {
            "percentiles": "linear interpolation between closest ranks",
            "ci95": "mean +/- t(0.975, n-1) * sem for n>=2; null for n=1 (small-sample intervals "
                    "are wide and indicative)",
            "n1": "dispersion fields (stdev, variance, sem, ci95, cv_percent) are null",
        },
        "notes": [
            "cold_startup_ms = first process launch + eval of '2 + 3 * 4' after build "
            "(one sample); OS caches are not forcibly flushed.",
            "warm_e2e_ms = subsequent separate process launches + eval of '2 + 3 * 4' "
            "(p50 headline); full stats include CI95, IQR, percentiles.",
            "single_expression_workloads = per-expression separate-process latency for "
            "simple/trig/nested (core) plus precision/error when --single-expressions all.",
            "startup_sequence_ms = durations of the first up to 5 launches after build.",
            "Single-expression metrics are end-to-end process wall times, not pure computation.",
            "startup_only_ms, ipc_overhead_ms, in_process_computation_ms and parsing_ms are "
            "unavailable across the CLI process boundary.",
            "cpu_time_ms/cpu_user_ms/cpu_system_ms = psutil process-tree CPU time sampled "
            "every ~5 ms (lower bound; utilization may exceed 100% on multi-core).",
            "Batch workloads repeat sequentially (--repeats) and every repeat is verified; "
            "batch_time_ms/throughput stats are over repeat samples.",
            "peak_memory_mb is a lower bound from psutil process-tree RSS polling (~5 ms); "
            "workload peak_memory_mb is the max across repeats.",
            "verify_batch records absolute/relative error, RMSE, and numeric/error case "
            "counts; language accuracy_errors aggregates max across workloads.",
            "Dev-mode results are indicative only and are not official records.",
        ],
    }

    results: dict[str, dict] = {}
    print(f"Polycalc benchmark engine {ENGINE_VERSION}  mode={args.mode}  "
          f"samples={effective_samples}  repeats={effective_repeats}  "
          f"single_expressions={effective_single_expressions}  "
          f"workloads={','.join(requested_ids)}", flush=True)
    for slug in selected:
        lang_dir, meta = discovered[slug]
        print(f"==> {slug} ({lang_dir.name})", flush=True)
        try:
            lang_result = bench_language(
                slug, lang_dir, meta, args, policy, run_env, build_env_map,
                workloads, correctness_data, correctness_err,
            )
        except Exception as exc:  # defensive: keep the run alive
            reason = f"benchmark engine error: {type(exc).__name__}: {exc}"
            lang_result = {
                "language": meta.get("language", slug),
                "slug": slug,
                "implementation_version": meta.get("implementation_version"),
                "runtime": {"resolved_run_argv": None, "resolved_build_argv": None,
                            "run_command": None, "build_command": None,
                            "run_flags": None, "build_flags": None,
                            "toolchain": meta.get("toolchain", []),
                            "compiler": meta.get("compiler"),
                            "dependencies": meta.get("dependencies"),
                            "manifest_schema_version": meta.get("schema_version"),
                            "manifest_status": meta.get("status"),
                            "manifest_notes": meta.get("notes") or "",
                            "runtime_versions": {},
                            "runtime_version_details": {}},
                "build_command": None,
                "run_command": None,
                "status": "failed",
                "error": reason,
                "metrics": {
                    key: metric_unavailable(reason, unit)
                    for key, unit in (
                        ("build_time_ms", "ms"), ("cold_startup_ms", "ms"),
                        ("warm_e2e_ms", "ms"), ("cpu_time_ms", "ms"),
                        ("cpu_user_ms", "ms"), ("cpu_system_ms", "ms"),
                        ("startup_only_ms", "ms"), ("ipc_overhead_ms", "ms"),
                        ("in_process_computation_ms", "ms"),
                        ("parsing_ms", "ms"), ("batch_throughput_expr_per_sec", "expr/s"),
                        ("peak_memory_mb", "MB"), ("artifact_size_bytes", "bytes"),
                        ("source_size_bytes", "bytes"), ("loc", "lines"),
                        ("accuracy", "ratio"), ("test_pass_rate", "ratio"),
                        ("feature_coverage", "ratio"),
                    )
                },
                "metric_status_summary": {"passed": 0, "failed": 0, "unavailable": 18,
                                          "unsupported": 0, "timed_out": 0,
                                          "not_implemented": 0},
                "workload_status_summary": {"passed": 0, "failed": 0, "unavailable": 0,
                                            "unsupported": 0, "timed_out": 0,
                                            "not_implemented": 0},
                "workloads": {},
                "single_expression_workloads": {},
                "startup_sequence_ms": [],
                "startup_sequence_details": [],
                "measurement_context": {
                    "mode": args.mode, "quick": bool(args.quick),
                    "samples_requested": effective_samples,
                    "repeats_requested": effective_repeats,
                    "single_expressions_mode": effective_single_expressions,
                    "timeout_seconds": args.timeout,
                    "max_output_bytes": cap,
                },
                "source": {"status": "unavailable", "reason": reason, "files": []},
                "artifact": {"status": "unavailable", "reason": reason},
                "correctness": {"status": "unavailable", "reason": reason, "workloads": {}},
                "feature_coverage": {"status": "unavailable", "reason": reason},
                "notes": meta.get("notes") or "",
            }
        results[slug] = lang_result
        _print_language_summary(slug, lang_result)

    language_status_counts: dict[str, int] = {}
    metric_status_counts: dict[str, int] = {}
    for lang_result in results.values():
        st = str(lang_result.get("status") or "unavailable")
        language_status_counts[st] = language_status_counts.get(st, 0) + 1
        for key, val in (lang_result.get("metric_status_summary") or {}).items():
            metric_status_counts[key] = metric_status_counts.get(key, 0) + int(val or 0)

    result = {
        "schema_version": SCHEMA_VERSION,
        "engine_version": ENGINE_VERSION,
        "mode": args.mode,
        "workload_version": WORKLOAD_VERSION,
        "timestamp_utc": timestamp,
        "git_commit": git_commit,
        "git_branch": git_branch,
        "hardware": hardware,
        "environment": environment,
        "summary": {
            "languages_total": len(results),
            "language_status_counts": language_status_counts,
            "metric_status_counts": metric_status_counts,
            "samples_requested": effective_samples,
            "repeats_requested": effective_repeats,
            "single_expressions_mode": effective_single_expressions,
        },
        "languages": results,
    }

    if args.output is not None:
        output_path = args.output
        if not output_path.is_absolute():
            output_path = (Path.cwd() / output_path).resolve()
    else:
        output_path = _unique_output_path(RAW_DIR / f"bench-{stamp_compact}.json")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(result, indent=2, ensure_ascii=False) + "\n"
    from benchmarks.v2.archive import atomic
    atomic(output_path, text)
    print(f"wrote raw results: {_rel(output_path)}", flush=True)

    if args.latest:
        RESULTS_DIR.mkdir(parents=True, exist_ok=True)
        atomic(LATEST_JSON, text)
        write_latest_csv(LATEST_CSV, result)
        print(f"wrote latest: {_rel(LATEST_JSON)} and {_rel(LATEST_CSV)}", flush=True)

    report_ok = True
    if args.no_report:
        print("report generation skipped (--no-report)", flush=True)
    elif not args.latest:
        print("report generation skipped because --no-latest was given "
              "(report.py reads benchmarks/results/latest.json)", flush=True)
    else:
        if not REPORT_PY.is_file():
            print(f"warning: report generator not found at {_rel(REPORT_PY)}", file=sys.stderr)
            report_ok = False
        else:
            print("running report generator...", flush=True)
            proc = subprocess.run(
                [sys.executable, str(REPORT_PY), "--results", str(LATEST_JSON)],
                cwd=str(ROOT), capture_output=True, text=True,
                encoding="utf-8", errors="replace",
            )
            if proc.stdout.strip():
                print(proc.stdout.rstrip(), flush=True)
            if proc.returncode != 0:
                report_ok = False
                print("report generator failed:", file=sys.stderr)
                if proc.stderr.strip():
                    print(proc.stderr.rstrip(), file=sys.stderr)

    failed = any(res.get("status") in ("failed", "timed_out") for res in results.values())
    return 1 if (failed or not report_ok) else 0


if __name__ == "__main__":
    sys.exit(main())
