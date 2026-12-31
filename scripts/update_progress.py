#!/usr/bin/env python3
"""Compute Polycalc progress from the registry and result reports.

Reads:
  registry/languages.json            (curated registry, schema 1.0.0)
  implementations/*/meta.json        (discovered implementations)
  benchmarks/results/correctness.json (optional, written by tests/engine.py)
  benchmarks/results/latest.json      (optional, written by benchmark engine)

Writes:
  registry/progress.json

Usage:
  py scripts/update_progress.py            # compute and write progress.json
  py scripts/update_progress.py --check    # exit 1 if progress.json is stale/missing
  py scripts/update_progress.py --write    # explicit write (default)

Standard library only. Never fabricates results: missing reports yield null
statuses/counts rather than assumed passes.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

SCHEMA_VERSION = "1.0.0"
TARGET_LANGUAGES = 1500
ROOT = Path(__file__).resolve().parent.parent
REGISTRY_PATH = ROOT / "registry" / "languages.json"
OUTPUT_PATH = ROOT / "registry" / "progress.json"
IMPLEMENTATIONS_DIR = ROOT / "implementations"
CORRECTNESS_PATH = ROOT / "benchmarks" / "results" / "correctness.json"
BENCHMARK_PATH = ROOT / "benchmarks" / "results" / "latest.json"

META_KEYS = {
    "schema_version", "generated_at", "git_commit", "name", "description",
    "updated_at", "mode", "target_languages", "counts", "summary", "metadata",
    "version", "timestamp", "host", "platform",
}
CONTAINER_KEYS = (
    "languages", "results", "entries", "implementations", "correctness",
    "benchmarks", "per_language", "by_language", "reports",
)
NESTED_KEYS = (
    "summary", "correctness", "benchmark", "bench", "result", "details",
    "tests", "test", "metrics", "stats", "statistics",
)
PASS_WORDS = {"passed", "pass", "ok", "success", "succeeded", "done", "verified", "complete", "completed"}
FAIL_WORDS = {"failed", "fail", "error", "errored", "timeout", "timed_out", "mismatch"}
UNAVAILABLE_WORDS = {
    "unavailable", "skipped", "skip", "missing", "missing_toolchain",
    "no_toolchain", "not_run", "notrun", "not_available",
    "toolchain_unavailable", "not_found", "unrunnable",
}
PARTIAL_WORDS = {"partial", "incomplete", "flaky"}
NUMERIC_METRIC_KEYS = (
    "ops_per_sec", "ops_per_second", "throughput", "median_ms", "mean_ms",
    "p50_ms", "p95_ms", "p99_ms", "elapsed_ms", "duration_ms", "total_ms",
    "wall_ms", "cpu_ms", "score", "ns_per_op", "runs_per_sec", "avg_ms",
    "min_ms", "max_ms", "operations", "workload_count",
)
TOOLCHAIN_HINTS = (
    "toolchain", "runtime", "not found", "missing", "not installed",
    "unavailable", "no such", "cannot find", "not on path", "command not",
)
EXTRA_ALIASES = {
    "c++": "cpp", "cplusplus": "cpp", "c#": "csharp", "cs": "csharp",
    "f#": "fsharp", "vb.net": "vbnet", "vbnet": "vbnet", "js": "javascript",
    "ts": "typescript", "py": "python", "pwsh": "powershell",
    "asm": "assembly", "wasm": "webassembly", "objc": "objective-c",
    "sml": "standard-ml", "perl6": "raku", "perl 6": "raku",
    "golang": "go", "dlang": "d", "vlang": "v", "commonlisp": "common-lisp",
    "modula2": "modula-2", "algol68": "algol", "algol 68": "algol",
}


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def read_json(path: Path) -> Tuple[Any, Optional[str]]:
    if not path.is_file():
        return None, None
    try:
        with path.open("r", encoding="utf-8") as fh:
            return json.load(fh), None
    except (OSError, ValueError) as exc:
        return None, f"{path.relative_to(ROOT) if path.is_relative_to(ROOT) else path}: {exc}"


def get_git_commit() -> Optional[str]:
    try:
        proc = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=5,
        )
        if proc.returncode == 0:
            sha = proc.stdout.strip()
            if re.fullmatch(r"[0-9a-fA-F]{7,64}", sha):
                return sha
    except (OSError, subprocess.SubprocessError):
        pass
    return None


def as_int(value: Any) -> Optional[int]:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value) if value.is_integer() else None
    if isinstance(value, str):
        text = value.strip()
        if re.fullmatch(r"-?\d+", text):
            return int(text)
    return None


def as_bool(value: Any) -> Optional[bool]:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        low = value.strip().lower()
        if low in ("true", "yes", "1"):
            return True
        if low in ("false", "no", "0"):
            return False
    return None


def get_field(entry: Dict[str, Any], names: Tuple[str, ...], default: Any = None) -> Any:
    for name in names:
        if name in entry and entry[name] is not None:
            return entry[name]
    for nested_key in NESTED_KEYS:
        sub = entry.get(nested_key)
        if isinstance(sub, dict):
            for name in names:
                if name in sub and sub[name] is not None:
                    return sub[name]
    return default


def extract_entries(data: Any) -> List[Tuple[Optional[str], Dict[str, Any]]]:
    """Return (key_hint, entry_dict) pairs from a report with a tolerant schema."""
    if isinstance(data, list):
        return [(None, item) for item in data if isinstance(item, dict)]
    if not isinstance(data, dict):
        return []
    for container in CONTAINER_KEYS:
        if container not in data:
            continue
        value = data[container]
        if isinstance(value, list):
            return [(None, item) for item in value if isinstance(item, dict)]
        if isinstance(value, dict):
            pairs: List[Tuple[Optional[str], Dict[str, Any]]] = []
            for key, item in value.items():
                if isinstance(item, dict):
                    pairs.append((str(key), item))
            if pairs:
                return pairs
    # Fallback: top-level mapping of slug -> entry object.
    pairs = []
    for key, item in data.items():
        if str(key) in META_KEYS:
            continue
        if isinstance(item, dict):
            pairs.append((str(key), item))
    return pairs


def entry_key(entry: Dict[str, Any], key_hint: Optional[str]) -> Optional[str]:
    for candidate in (key_hint,):
        if isinstance(candidate, str) and candidate.strip():
            return candidate.strip()
    for field in ("slug", "id", "language_id", "lang", "language", "name", "display_name"):
        value = entry.get(field)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def build_lookup(entries: List[Dict[str, Any]]) -> Dict[str, str]:
    lookup: Dict[str, str] = {}
    ids = {str(e["id"]) for e in entries}
    for entry in entries:
        keys = [entry.get("id"), entry.get("slug"), entry.get("name")]
        aliases = entry.get("aliases") or []
        if isinstance(aliases, list):
            keys.extend(aliases)
        for key in keys:
            if isinstance(key, str) and key.strip():
                lookup[key.strip().lower()] = str(entry["id"])
    for alias, target in EXTRA_ALIASES.items():
        if target in ids and alias not in lookup:
            lookup[alias] = target
    return lookup


def resolve_id(key: Optional[str], lookup: Dict[str, str]) -> Optional[str]:
    if not key:
        return None
    low = key.strip().lower()
    if low in lookup:
        return lookup[low]
    compact = re.sub(r"\s+", " ", low)
    if compact in lookup:
        return lookup[compact]
    return None


def normalize_word_status(raw: Any) -> Optional[str]:
    if raw is None:
        return None
    if isinstance(raw, bool):
        return "passed" if raw else "failed"
    if not isinstance(raw, str):
        return None
    low = raw.strip().lower()
    if not low:
        return None
    if low in PASS_WORDS:
        return "passed"
    if low in FAIL_WORDS:
        return "failed"
    if low in UNAVAILABLE_WORDS:
        return "unavailable"
    if low in PARTIAL_WORDS:
        return "partial"
    return low


def parse_correctness(entry: Dict[str, Any]) -> Dict[str, Any]:
    raw_status = get_field(entry, ("status", "correctness_status", "test_status", "state", "result"))
    status = normalize_word_status(raw_status)
    runnable = as_bool(get_field(entry, ("runnable", "can_run", "available")))
    tests_passed = as_int(get_field(entry, ("tests_passed", "passed", "passed_count", "passed_tests", "num_passed")))
    tests_total = as_int(get_field(entry, ("tests_total", "total", "total_tests", "num_total", "test_count")))
    if status is None and tests_total is not None and tests_passed is not None:
        if tests_total > 0 and tests_passed >= tests_total:
            status = "passed"
        elif tests_passed < tests_total:
            status = "failed"
    if status is None and runnable is True and tests_passed is not None and tests_total is not None:
        status = "passed" if tests_passed >= tests_total else "failed"
    note = get_field(entry, ("notes", "note", "reason", "message", "error", "detail"))
    if isinstance(note, list):
        note = "; ".join(str(n) for n in note)
    elif note is not None and not isinstance(note, str):
        note = str(note)
    return {
        "present": True,
        "status": status,
        "runnable": runnable,
        "tests_passed": tests_passed,
        "tests_total": tests_total,
        "notes": note.strip() if isinstance(note, str) and note.strip() else None,
        "raw_status": raw_status,
    }


def entry_has_metrics(entry: Dict[str, Any]) -> bool:
    def non_empty(value: Any) -> bool:
        if isinstance(value, dict):
            return len(value) > 0
        if isinstance(value, list):
            return len(value) > 0
        return False

    for key in ("metrics", "measurements", "stats", "statistics", "workloads", "samples", "runs"):
        if non_empty(entry.get(key)):
            return True
        for nested_key in NESTED_KEYS:
            sub = entry.get(nested_key)
            if isinstance(sub, dict) and non_empty(sub.get(key)):
                return True
    for key in NUMERIC_METRIC_KEYS:
        value = get_field(entry, (key,))
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return True
    for key, value in entry.items():
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            if key not in (
                "exit_code", "returncode", "return_code", "iterations",
                "warmup", "warmup_iterations", "repeats", "threads",
                "processes", "concurrency", "schema_version",
            ):
                return True
    return False


def parse_benchmark(entry: Dict[str, Any]) -> Dict[str, Any]:
    raw_status = get_field(entry, ("status", "benchmark_status", "state", "result"))
    status = normalize_word_status(raw_status)
    has_metrics = entry_has_metrics(entry)
    if status is None and has_metrics:
        status = "partial"
    note = get_field(entry, ("notes", "note", "reason", "message", "error", "detail"))
    if isinstance(note, list):
        note = "; ".join(str(n) for n in note)
    elif note is not None and not isinstance(note, str):
        note = str(note)
    benchmarked = bool(status in ("passed", "partial") or (has_metrics and status not in ("failed", "unavailable")))
    return {
        "present": True,
        "status": status,
        "has_metrics": has_metrics,
        "benchmarked": benchmarked,
        "notes": note.strip() if isinstance(note, str) and note.strip() else None,
        "raw_status": raw_status,
    }


def load_implementations() -> Tuple[List[Dict[str, Any]], List[str]]:
    discovered: List[Dict[str, Any]] = []
    warnings: List[str] = []
    if not IMPLEMENTATIONS_DIR.is_dir():
        return discovered, warnings
    for meta_path in sorted(IMPLEMENTATIONS_DIR.glob("*/meta.json")):
        try:
            with meta_path.open("r", encoding="utf-8") as fh:
                meta = json.load(fh)
        except (OSError, ValueError) as exc:
            warnings.append(f"{meta_path.relative_to(ROOT)}: {exc}")
            continue
        if not isinstance(meta, dict):
            warnings.append(f"{meta_path.relative_to(ROOT)}: expected JSON object")
            continue
        slug = str(meta.get("slug") or meta_path.parent.name).strip().lower()
        toolchain = meta.get("toolchain")
        runtime = None
        if isinstance(toolchain, list) and toolchain:
            runtime = str(toolchain[0])
        if not runtime:
            runs = meta.get("run")
            if isinstance(runs, list) and runs and isinstance(runs[0], list) and runs[0]:
                runtime = str(runs[0][0])
        discovered.append({
            "slug": slug,
            "name": str(meta.get("language") or slug),
            "runtime": runtime,
            "implementation_status": str(meta.get("status")) if meta.get("status") is not None else None,
            "meta_path": str(meta_path.relative_to(ROOT)).replace("\\", "/"),
            "implementation_path": f"implementations/{meta_path.parent.name}",
        })
    return discovered, warnings


def index_report(
    path: Path,
    lookup: Dict[str, str],
    parser,
) -> Tuple[Dict[str, Dict[str, Any]], Dict[str, Any]]:
    info: Dict[str, Any] = {"path": str(path.relative_to(ROOT)).replace("\\", "/"), "present": path.is_file(), "error": None}
    result: Dict[str, Dict[str, Any]] = {}
    data, error = read_json(path)
    if error:
        info["error"] = error
        return result, info
    if data is None:
        return result, info
    for key_hint, entry in extract_entries(data):
        lang_id = resolve_id(entry_key(entry, key_hint), lookup)
        if lang_id is None:
            continue
        parsed = parser(entry)
        if lang_id in result:
            # Prefer the entry with more information (e.g. explicit status/metrics).
            previous = result[lang_id]
            if previous.get("status") is None and parsed.get("status") is not None:
                result[lang_id] = parsed
        else:
            result[lang_id] = parsed
    return result, info


def unavailable_due_to_toolchain(corr: Optional[Dict[str, Any]]) -> bool:
    if not corr or corr.get("status") != "unavailable":
        return False
    if corr.get("runnable") is False:
        return True
    notes = (corr.get("notes") or "").lower()
    if any(hint in notes for hint in TOOLCHAIN_HINTS):
        return True
    # An "unavailable" correctness status without a runnable flag is still
    # treated as a runtime/toolchain gap unless a report explicitly says otherwise.
    if corr.get("runnable") is None and not notes:
        return True
    return False


def merge_notes(*parts: Optional[str]) -> str:
    seen: List[str] = []
    for part in parts:
        if isinstance(part, str):
            text = part.strip()
            if text and text not in seen:
                seen.append(text)
    return " | ".join(seen)


def milestones(row):
    """Local development evidence grants no scientific or replication claims."""
    implemented = row["registry_status"] == "implemented"
    return {
        "discovered": True,
        "planned": row["registry_status"] == "planned",
        "awaiting_runtime": row["registry_status"] == "awaiting_runtime",
        "implemented": implemented,
        "build_passed": row.get("build_passed"),
        "metric_validated": row.get("metric_validated", []),
        "executable": row["executable"],
        "correctness_verified": implemented and row["test_status"] == "passed",
        "development_benchmarked": implemented and row["benchmark_status"] == "passed",
        "scientifically_validated": False,
        "independently_reproduced": False,
    }


def verified_target(entries):
    return len({e["id"] for e in entries if e["test_status"] == "passed"
                and e["classification"] in ("language", "esolang")
                and e["registry_status"] == "implemented"})


def current_evidence(slug, evidence):
    """Use V3.5 passes only while manifest and implementation hashes match."""
    if not re.fullmatch(r"[a-z0-9][a-z0-9._-]*", slug):
        return False
    folder = IMPLEMENTATIONS_DIR / slug
    meta = folder / "meta.json"
    try:
        manifest = json.loads(meta.read_text(encoding="utf-8-sig"))
        expected = set(manifest.get("source_files") or [manifest["source"]])
        return (
            evidence["language"] == slug and evidence["passed"] is True
            and evidence["failures"] == [] and evidence["static"] >= 136
            and evidence["randomized"] >= 1000 and evidence["tests"] >= 1159
            and hashlib.sha256(meta.read_bytes()).hexdigest() == evidence["meta_sha256"]
            and set(evidence["sources"]) == expected and manifest["source"] in expected
            and all((folder / name).resolve().is_relative_to(folder.resolve())
                    and hashlib.sha256((folder / name).read_bytes()).hexdigest() == digest
                    for name, digest in evidence["sources"].items())
        )
    except (OSError, KeyError, ValueError, TypeError):
        return False


def compute_progress() -> Tuple[Dict[str, Any], List[str]]:
    warnings: List[str] = []
    registry_data, registry_error = read_json(REGISTRY_PATH)
    if registry_error:
        raise RuntimeError(registry_error)
    if not isinstance(registry_data, dict) or not isinstance(registry_data.get("languages"), list):
        raise RuntimeError("registry/languages.json is missing or has no 'languages' list")

    entries: List[Dict[str, Any]] = []
    by_id: Dict[str, Dict[str, Any]] = {}
    for raw in registry_data["languages"]:
        if not isinstance(raw, dict):
            continue
        slug = str(raw.get("slug") or raw.get("id") or "").strip().lower()
        if not slug:
            continue
        entry = {
            "id": str(raw.get("id") or slug),
            "slug": slug,
            "name": str(raw.get("name") or slug),
            "classification": str(raw.get("classification") or "unclassified"),
            "status": str(raw.get("status") or "planned"),
            "implementation_path": raw.get("implementation_path"),
            "runtime": raw.get("runtime"),
            "aliases": raw.get("aliases") if isinstance(raw.get("aliases"), list) else [],
            "tags": raw.get("tags") if isinstance(raw.get("tags"), list) else [],
            "notes": raw.get("notes") if isinstance(raw.get("notes"), str) else "",
            "registry_origin": "registry",
            "implementation_status": None,
        }
        if entry["status"] == "implemented" and not entry["implementation_path"]:
            entry["implementation_path"] = f"implementations/{entry['slug']}"
        entries.append(entry)
        by_id[entry["id"]] = entry
        by_id.setdefault(entry["slug"], entry)

    # Merge implementations discovered on disk.
    discovered_impls, impl_warnings = load_implementations()
    warnings.extend(impl_warnings)
    for meta in discovered_impls:
        slug = meta["slug"]
        existing = by_id.get(slug)
        if existing is None:
            entry = {
                "id": slug,
                "slug": slug,
                "name": meta["name"],
                "classification": "unclassified",
                "status": "implemented",
                "implementation_path": meta["implementation_path"],
                "runtime": meta["runtime"],
                "aliases": [],
                "tags": ["discovered"],
                "notes": (
                    f"Discovered from {meta['meta_path']} (not listed in registry/languages.json); "
                    "merged as implemented."
                ),
                "registry_origin": "discovered",
                "implementation_status": meta["implementation_status"],
            }
            entries.append(entry)
            by_id[slug] = entry
        else:
            existing["status"] = "implemented"
            existing["implementation_status"] = meta["implementation_status"]
            if not existing.get("implementation_path"):
                existing["implementation_path"] = meta["implementation_path"]
            if not existing.get("runtime") and meta.get("runtime"):
                existing["runtime"] = meta["runtime"]
            if not existing.get("name"):
                existing["name"] = meta["name"]

    lookup = build_lookup(entries)
    correctness, corr_info = index_report(CORRECTNESS_PATH, lookup, parse_correctness)
    benchmarks, bench_info = index_report(BENCHMARK_PATH, lookup, parse_benchmark)

    additional = ROOT / "registry" / "correctness-v35.json"
    if additional.exists():
        for slug, evidence in json.loads(additional.read_text(encoding="utf8")).items():
            if current_evidence(slug, evidence):
                correctness[slug] = dict(status="passed", runnable=True, build_passed=evidence.get("build_passed"), tests_passed=evidence["tests"],
                                         tests_total=evidence["tests"], notes="registry/correctness-v35.json")
            else:
                warnings.append(f"{slug}: stale or invalid V3.5 evidence")
                correctness.pop(slug, None)
    counts = {
        "discovered": 0,
        "implemented": 0,
        "executable": 0,
        "test_verified": 0,
        "benchmarked": 0,
        "failed": 0,
        "awaiting_runtime": 0,
        "not_implemented": 0,
        "planned": 0,
        "target_languages": TARGET_LANGUAGES,
        "coverage_percent": 0.0,
        "coverage_percent_of_discovered": 0.0,
    }

    per_language: List[Dict[str, Any]] = []
    stable_path = ROOT / "registry" / "metrics-v35.json"
    stable = json.loads(stable_path.read_text(encoding="utf8")) if stable_path.exists() else {}
    for entry in entries:
        lang_id = entry["id"]
        metrics = []
        if lang_id in stable:
            evidence = stable[lang_id]
            folder = IMPLEMENTATIONS_DIR / entry["slug"]
            files = evidence["sources"]
            if files and all((folder / f).resolve().is_relative_to(folder.resolve()) and (folder / f).is_file() and hashlib.sha256((folder / f).read_bytes()).hexdigest() == digest
                             for f, digest in files.items()):
                metrics = sorted(k for k, refs in evidence["stable"].items()
                                 if len(set(refs)) == 3 and all(re.fullmatch("[a-f0-9]{64}", ref) for ref in refs))
            else:
                warnings.append(f"{lang_id}: stale V3.5 metric evidence")
        corr = correctness.get(lang_id)
        bench = benchmarks.get(lang_id)
        reg_status = entry["status"]
        test_status = corr["status"] if corr else None
        tests_passed = corr["tests_passed"] if corr else None
        tests_total = corr["tests_total"] if corr else None
        benchmark_status = bench["status"] if bench else None

        executable: Optional[bool]
        c_runnable = corr["runnable"] if corr else None
        if c_runnable is True:
            executable = True
        elif bench and benchmark_status not in (None, "unavailable"):
            executable = True
        elif c_runnable is False:
            executable = False
        elif corr and test_status == "unavailable":
            executable = False
        elif bench and benchmark_status == "unavailable":
            executable = False
        else:
            executable = None

        notes = merge_notes(
            entry.get("notes") or None,
            corr.get("notes") if corr else None,
            bench.get("notes") if bench else None,
        )

        if reg_status == "implemented":
            counts["implemented"] += 1
        elif reg_status == "planned":
            counts["planned"] += 1
        if reg_status != "implemented":
            counts["not_implemented"] += 1
        if executable is True:
            counts["executable"] += 1
        if test_status == "passed":
            counts["test_verified"] += 1
        if bench and bench.get("benchmarked"):
            counts["benchmarked"] += 1
        if test_status == "failed" or benchmark_status == "failed":
            counts["failed"] += 1
        if reg_status == "awaiting_runtime" or unavailable_due_to_toolchain(corr):
            counts["awaiting_runtime"] += 1

        per_language.append({
            "id": lang_id,
            "name": entry["name"],
            "classification": entry["classification"],
            "registry_status": reg_status,
            "implementation_status": entry.get("implementation_status"),
            "executable": executable,
            "metric_validated": metrics,
            "build_passed": corr.get("build_passed") if corr else None,
            "test_status": test_status,
            "tests_passed": tests_passed,
            "tests_total": tests_total,
            "benchmark_status": benchmark_status,
            "notes": notes,
        })

    counts["discovered"] = len(entries)
    counts["distinct_verified"] = verified_target(per_language)
    counts["coverage_percent"] = round(counts["distinct_verified"] / TARGET_LANGUAGES * 100.0, 4)
    counts["coverage_percent_of_discovered"] = (
        round(counts["test_verified"] / counts["discovered"] * 100.0, 4) if counts["discovered"] else 0.0
    )

    payload = {
        "schema_version": SCHEMA_VERSION,
        "generated_at": utc_now(),
        "git_commit": get_git_commit(),
        "sources": {
            "registry": "registry/languages.json",
            "implementations": "implementations/*/meta.json",
            "correctness_report": corr_info,
            "benchmark_report": bench_info,
        },
        "counts": counts,
        "languages": per_language,
    }
    return payload, warnings


def strip_generated_at(payload: Dict[str, Any]) -> Dict[str, Any]:
    return {k: v for k, v in payload.items() if k != "generated_at"}


def print_summary(payload: Dict[str, Any], stream=sys.stdout) -> None:
    counts = payload["counts"]
    sources = payload.get("sources", {})
    corr = sources.get("correctness_report", {})
    bench = sources.get("benchmark_report", {})
    corr_state = "missing" if not corr.get("present") else ("error" if corr.get("error") else "loaded")
    bench_state = "missing" if not bench.get("present") else ("error" if bench.get("error") else "loaded")
    lines = [
        f"Polycalc progress (schema {payload['schema_version']})",
        f"  discovered: {counts['discovered']} | implemented: {counts['implemented']} | "
        f"planned: {counts['planned']} | awaiting_runtime: {counts['awaiting_runtime']} | "
        f"not_implemented: {counts['not_implemented']}",
        f"  executable: {counts['executable']} | test_verified: {counts['test_verified']} | "
        f"benchmarked: {counts['benchmarked']} | failed: {counts['failed']}",
        f"  target_languages: {counts['target_languages']} | "
        f"coverage: {counts['coverage_percent']}% of target, "
        f"{counts['coverage_percent_of_discovered']}% of discovered",
        f"  correctness report: {corr_state} | benchmark report: {bench_state}",
    ]
    print("\n".join(lines), file=stream)


def write_progress(payload: Dict[str, Any], path=None) -> None:
    path = path or OUTPUT_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as fh:
        tmp_path = Path(fh.name)
        fh.write(text.encode("utf-8"))
    try:
        os.replace(tmp_path, path)
    finally:
        tmp_path.unlink(missing_ok=True)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Update or check registry/progress.json")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--milestones", action="store_true", help="write registry/milestones.json independently")
    mode.add_argument("--write", action="store_true", help="compute and write registry/progress.json (default)")
    mode.add_argument("--check", action="store_true", help="exit 1 if progress.json is missing, stale, or differs from computed")
    args = parser.parse_args(argv)

    try:
        payload, warnings = compute_progress()
    except RuntimeError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    for warning in warnings:
        print(f"warning: {warning}", file=sys.stderr)

    if args.milestones:
        states = {row["id"]: milestones(row) for row in payload["languages"]}
        write_progress(states, ROOT / "registry" / "milestones.json")
        print(f"Wrote milestones for {len(states)} registry entries.")
        return 0

    if args.check:
        if not OUTPUT_PATH.is_file():
            print("stale: registry/progress.json is missing; run `py scripts/update_progress.py`", file=sys.stderr)
            return 1
        existing, error = read_json(OUTPUT_PATH)
        if error or not isinstance(existing, dict):
            print(f"stale: registry/progress.json is unreadable ({error or 'not a JSON object'})", file=sys.stderr)
            return 1
        if strip_generated_at(existing) != strip_generated_at(payload):
            print("stale: registry/progress.json differs from computed progress; run `py scripts/update_progress.py`", file=sys.stderr)
            return 1
        print_summary(payload)
        print("OK: registry/progress.json is up to date.")
        return 0

    write_progress(payload)
    print_summary(payload)
    print(f"Wrote {OUTPUT_PATH.relative_to(ROOT).as_posix()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
