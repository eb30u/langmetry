#!/usr/bin/env python3
"""Polycalc centralized correctness test engine.

Discovers language implementations under ``implementations/*/meta.json``,
builds them when needed, runs the shared static test vectors in
``tests/vectors/*.json`` plus deterministic randomized tests against the
high-precision reference, prints a human-readable summary, optionally writes
structured JSON report and regenerates ``website/languages.json`` /
``website/languages.js`` for the playground gallery.

Stdlib only, Python 3.
"""
from __future__ import annotations

import argparse
import importlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TESTS_DIR = ROOT / "tests" / "vectors"
IMPL_DIR = ROOT / "implementations"
WEB_DIR = ROOT / "website"
DEFAULT_REPORT = ROOT / "benchmarks" / "results" / "correctness.json"

ENGINE_VERSION = "1.0.0"
SCHEMA_VERSION = "1.0.0"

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
RANDOM_CATEGORY = "randomized"

DEFAULT_TOLERANCE = 1e-9
CASE_TIMEOUT_SECONDS = 20
BUILD_TIMEOUT_SECONDS = 120
MAX_FAILURES_REPORTED = 20
MAX_FAILURES_PRINTED = 10

ERROR_KINDS = ("syntax", "division by zero", "domain", "overflow")

# Environment variables that must never be exposed to subprocesses.
_SENSITIVE_NAME_RE = re.compile(
    r"(TOKEN|SECRET|PASSWORD|PASSWD|CREDENTIAL|API_?KEY|ACCESS_?KEY|"
    r"PRIVATE_?KEY|AUTH_?KEY|SESSION_?KEY|COOKIE|_PAT$)",
    re.IGNORECASE,
)
_SENSITIVE_PREFIXES = (
    "GITHUB_",
    "GH_",
    "OPENAI_",
    "ANTHROPIC_",
    "AWS_",
    "AZURE_",
    "GOOGLE_",
    "GCP_",
    "CLOUDFLARE_",
    "DIGITALOCEAN_",
    "HUGGINGFACE_",
    "HF_",
    "STRIPE_",
    "SLACK_",
    "DISCORD_",
    "NPM_",
    "PYPI_",
)


# ---------------------------------------------------------------------------
# Environment / process helpers
# ---------------------------------------------------------------------------

def sanitized_env() -> dict[str, str]:
    """Return a copy of the environment with secrets removed."""
    env: dict[str, str] = {}
    for key, value in os.environ.items():
        upper = key.upper()
        if _SENSITIVE_NAME_RE.search(upper):
            continue
        if any(upper.startswith(prefix) for prefix in _SENSITIVE_PREFIXES):
            continue
        env[key] = value
    return env


def is_available(argv: list[str], cwd: Path) -> bool:
    if not argv:
        return False
    first = argv[0]
    if "/" in first or "\\" in first or first.lower().endswith((".exe", ".bat", ".cmd")):
        candidate = Path(first)
        if not candidate.is_absolute():
            candidate = cwd / candidate
        return candidate.exists()
    return shutil.which(first) is not None


def resolve_command(argv: list[str], cwd: Path) -> list[str]:
    """Resolve a relative executable path against cwd so Windows does not
    accidentally pick an unrelated binary from the parent working directory."""
    if not argv:
        return []
    first = argv[0]
    if "/" in first or "\\" in first or first.lower().endswith((".exe", ".bat", ".cmd")):
        candidate = Path(first)
        if not candidate.is_absolute():
            candidate = cwd / candidate
        if candidate.exists():
            return [str(candidate)] + list(argv[1:])
    return list(argv)


def pick_command(alternatives, cwd: Path) -> list[str] | None:
    if not alternatives:
        return None
    if isinstance(alternatives[0], str):
        alternatives = [alternatives]
    for alt in alternatives:
        if is_available(alt, cwd):
            return resolve_command(list(alt), cwd)
    return None


_WINDOWS_ABS_TOKEN_RE = re.compile(r"[A-Za-z]:[\\/][^\s\"'<>]*")
_WINDOWS_TO_REPO_RE = re.compile(r"[A-Za-z]:[\\/](?:[^\s\"'<>]*[/\\])?(implementations[/\\][^\s\"'<>]*)")
_WINDOWS_USER_PROFILE_RE = re.compile(r"[A-Za-z]:[\\/]Users[\\/][^\s\"'<>]+(?: [^\s\"'<>:;]+)?", re.IGNORECASE)
_WINDOWS_UNC_RE = re.compile(r"\\\\[^\s\"'<>]+")
_POSIX_HOME_TOKEN_RE = re.compile(r"/(?:Users|home)/[^\s\"'<>]+(?: [^\s\"'<>:;]+)?", re.IGNORECASE)
_POSIX_ABS_TOKEN_RE = re.compile(r"(?<![\w./])/(?:mnt|tmp|var|opt|private|Volumes|root|srv)/[^\s\"'<>]+")
_QUOTED_ABS_PATH_RE = re.compile(
    r"""(['"])(?:[A-Za-z]:[\\/]|\\\\|/(?:Users|home|mnt|tmp|var|opt|private|Volumes|root|srv)/)[^'"]*\1"""
)
_PLACEHOLDER_SPLIT_RE = re.compile(r"(<redacted-(?:path|home)>)")
_PLACEHOLDER_TAIL_PATH_RE = re.compile(
    r"<redacted-(?:path|home)>\s+\S*[/\\]|[^\s]*[/\\]\S*\s+<redacted-(?:path|home)>"
)


def redact_local_paths(text: str | None, root: Path | None = None) -> str | None:
    """Strip checkout-root, UNC share, and user-profile prefixes from display strings.

    Pure string transform; never changes execution argv lists or source code text.
    When an absolute path containing spaces leaves ambiguous residual path fragments,
    omits the unsafe diagnostic content instead of returning partial path tails.
    """
    if text is None or not isinstance(text, str):
        return text
    roots: set[str] = set()
    for candidate in (root, ROOT):
        if candidate is not None:
            resolved = Path(candidate)
            for form in (str(resolved), str(resolved.resolve())):
                roots.add(form)
                roots.add(form.replace("\\", "/"))
    out = text
    root_stripped = False
    for prefix in sorted((p for p in roots if p), key=len, reverse=True):
        for full in (prefix.rstrip("\\/") + "\\", prefix.rstrip("\\/") + "/"):
            if full in out:
                root_stripped = True
            out = out.replace(full, "")
    # Quoted absolute paths may contain spaces; consume the full quoted token first.
    out = _QUOTED_ABS_PATH_RE.sub("<redacted-path>", out)
    # UNC paths must be redacted before converting backslashes to forward slashes.
    out = _WINDOWS_UNC_RE.sub("<redacted-path>", out)
    out = _WINDOWS_TO_REPO_RE.sub(lambda m: m.group(1).replace("\\", "/"), out)
    out = _WINDOWS_USER_PROFILE_RE.sub("<redacted-path>", out)
    out = _WINDOWS_ABS_TOKEN_RE.sub("<redacted-path>", out)
    out = _POSIX_HOME_TOKEN_RE.sub("<redacted-home>", out)
    out = _POSIX_ABS_TOKEN_RE.sub("<redacted-path>", out)

    if "<redacted-" in out:
        if _PLACEHOLDER_TAIL_PATH_RE.search(out):
            return "<redacted-diagnostic>"
        for segment in _PLACEHOLDER_SPLIT_RE.split(out):
            if segment.startswith("<redacted-") and segment.endswith(">"):
                continue
            if "\\" in segment:
                return "<redacted-diagnostic>"
        return out
    if root_stripped and "\\" in out:
        return out.replace("\\", "/")
    return out


def _basename_any(token: str) -> str:
    parts = [seg for seg in re.split(r"[\\/]+", token.rstrip("/\\")) if seg]
    return parts[-1] if parts else ""


def _safe_relpath(target: str, start: Path) -> str | None:
    try:
        rel = os.path.relpath(target, str(start))
    except ValueError:
        return None  # Different drive or UNC share on Windows.
    rel_norm = rel.replace(os.sep, "/")
    if rel_norm == ".." or rel_norm.startswith("../") or Path(rel).is_absolute():
        return None
    return rel_norm


def portable_command_display(cmd: list[str] | None, lang_dir: Path,
                             root: Path | None = None) -> str | None:
    """Return a portable human-readable command string without host paths.

    Execution still uses the original resolved argv list; this formats a copy only.
    Cross-drive and UNC tokens reduce to basename and never raise ValueError.
    """
    if not cmd:
        return None
    root_path = Path(root) if root is not None else ROOT
    lang_abs = Path(lang_dir)
    pieces: list[str] = []
    for token in cmd:
        if not isinstance(token, str):
            token = str(token)
        p = Path(token)
        is_unc = token.startswith(("\\\\", "//"))
        is_drive_abs = bool(re.match(r"^[A-Za-z]:[\\/]", token))
        is_abs_like = p.is_absolute() or is_drive_abs or token.startswith(("/", "\\"))
        if is_abs_like:
            rel_lang = None if (is_unc or is_drive_abs and os.name != "nt") else _safe_relpath(str(p), lang_abs)
            rel_root = None if (is_unc or is_drive_abs and os.name != "nt") else _safe_relpath(str(p), root_path)
            if rel_lang is not None:
                pieces.append(rel_lang)
            elif rel_root is not None:
                pieces.append(rel_root)
            else:
                pieces.append(_basename_any(token) or "<redacted-path>")
        else:
            pieces.append(redact_local_paths(token, root=root_path) or token)
    return " ".join(pieces)


def sanitize_gallery_item(item: dict) -> dict:
    """Return a shallow-copied gallery item with host paths redacted in display fields.

    Applied to both newly built entries and legacy entries merged by filtered runs.
    Also cleans legacy failures[].message to match fresh-entry handling. Never alters
    sourceText or any non-display field.
    """
    clean = dict(item)
    if clean.get("command") is not None:
        val = redact_local_paths(clean["command"], root=ROOT)
        clean["command"] = val.replace("\\", "/") if isinstance(val, str) else val
    if clean.get("reason") is not None:
        clean["reason"] = redact_local_paths(clean["reason"], root=ROOT)
    if isinstance(clean.get("failures"), list):
        new_failures = []
        for f in clean["failures"]:
            if isinstance(f, dict) and isinstance(f.get("message"), str):
                fc = dict(f)
                fc["message"] = redact_local_paths(f["message"], root=ROOT)
                new_failures.append(fc)
            else:
                new_failures.append(f)
        clean["failures"] = new_failures
    return clean


# Global concurrency controls (set in main()).
_PROCESS_SEMAPHORE: threading.BoundedSemaphore | None = None
_CASE_WORKERS: int = 1


def run_process(argv: list[str], cwd: Path, env: dict[str, str],
                timeout: int = CASE_TIMEOUT_SECONDS):
    sem = _PROCESS_SEMAPHORE
    if sem is not None:
        sem.acquire()
    try:
        return subprocess.run(
            argv,
            cwd=str(cwd),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
    except (subprocess.TimeoutExpired, OSError):
        return None
    finally:
        if sem is not None:
            sem.release()


def git_commit() -> str | None:
    try:
        proc = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=str(ROOT),
            env=sanitized_env(),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
        )
    except Exception:
        return None
    if proc.returncode != 0:
        return None
    commit = proc.stdout.strip()
    return commit or None


# ---------------------------------------------------------------------------
# Test data loading
# ---------------------------------------------------------------------------

def discover_categories() -> list[str]:
    """All static categories present in tests/vectors/*.json, canonical first."""
    if not TESTS_DIR.exists():
        raise SystemExit(f"Missing test vectors directory: {TESTS_DIR}")
    found = {p.stem for p in TESTS_DIR.glob("*.json") if p.is_file()}
    ordered = [c for c in CATEGORIES if c in found]
    extra = sorted(c for c in found if c not in CATEGORIES)
    if not ordered and not extra:
        raise SystemExit(f"No test vector files found in: {TESTS_DIR}")
    return ordered + extra


def load_tests(categories: list[str]) -> dict[str, list[dict]]:
    tests: dict[str, list[dict]] = {}
    for cat in categories:
        path = TESTS_DIR / f"{cat}.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, list):
            raise SystemExit(f"Test vector file is not a JSON array: {path}")
        tests[cat] = data
    return tests


# ---------------------------------------------------------------------------
# Randomized test support
# ---------------------------------------------------------------------------

def _normalize_error_kind(kind) -> str:
    text = str(kind).strip().lower()
    if text in ERROR_KINDS:
        return text
    if "div" in text and "zero" in text:
        return "division by zero"
    for candidate in ERROR_KINDS:
        if candidate in text:
            return candidate
    return text or "syntax"


def load_random_support():
    """Import tests.random_cases and benchmarks.runner.reference if present.

    Returns (generate_cases, evaluate, ref_error_cls, error_message).
    """
    root_str = str(ROOT)
    if root_str not in sys.path:
        sys.path.insert(0, root_str)

    generate_cases = None
    evaluate = None
    ref_error_cls = None
    errors: list[str] = []

    try:
        random_mod = importlib.import_module("tests.random_cases")
        generate_cases = getattr(random_mod, "generate_cases")
    except Exception as exc:  # noqa: BLE001 - missing/broken module is skipped
        errors.append(f"tests.random_cases unavailable: {exc}")

    try:
        ref_mod = importlib.import_module("benchmarks.runner.reference")
        evaluate = getattr(ref_mod, "evaluate")
        ref_error_cls = getattr(ref_mod, "RefError", None)
    except Exception as exc:  # noqa: BLE001
        errors.append(f"benchmarks.runner.reference unavailable: {exc}")

    if generate_cases is None:
        return None, evaluate, ref_error_cls, "; ".join(errors)
    return generate_cases, evaluate, ref_error_cls, ""


def prepare_random_cases(count: int, seed: int):
    """Return (cases, error_message). cases is [] when disabled/unavailable."""
    if count <= 0:
        return [], ""
    generate_cases, evaluate, ref_error_cls, error = load_random_support()
    if generate_cases is None:
        return [], error

    try:
        raw_cases = generate_cases(count, seed)
    except Exception as exc:  # noqa: BLE001
        return [], f"generate_cases failed: {exc}"

    cases: list[dict] = []
    for idx, raw in enumerate(raw_cases or []):
        if not isinstance(raw, dict) or "expr" not in raw:
            continue
        case = dict(raw)
        case.setdefault("id", f"rand-{seed}-{idx + 1}")
        mode = str(case.get("mode", "rad")).lower()
        if "error" not in case and "expected" not in case:
            if evaluate is None:
                return [], "benchmarks.runner.reference unavailable (needed to compute expected values)"
            ans = float(case.get("ans", 0.0))
            try:
                value = evaluate(case["expr"], mode=mode, ans=ans)
            except Exception as exc:  # noqa: BLE001
                if ref_error_cls is not None and isinstance(exc, ref_error_cls):
                    case["error"] = _normalize_error_kind(getattr(exc, "kind", "domain"))
                else:
                    kind = getattr(exc, "kind", None)
                    if kind is not None:
                        case["error"] = _normalize_error_kind(kind)
                    else:
                        continue
            else:
                if not isinstance(value, (int, float)) or not math.isfinite(float(value)):
                    case["error"] = "overflow"
                else:
                    case["expected"] = float(value)
                    case.setdefault("tolerance", 1e-9)
        elif "error" in case:
            case["error"] = _normalize_error_kind(case["error"])
        cases.append(case)
    return cases, ""


def randomized_eligible(meta: dict) -> bool:
    supported = set(meta.get("supported", []) or [])
    return (
        meta.get("status", "todo") == "done"
        and "arithmetic" in supported
        and "functions" in supported
    )


# ---------------------------------------------------------------------------
# Case execution
# ---------------------------------------------------------------------------

def run_case(cmd: list[str], case: dict, cwd: Path, env: dict[str, str],
             timeout: int = CASE_TIMEOUT_SECONDS) -> dict:
    argv = list(cmd)
    if str(case.get("mode", "rad")).lower() == "deg":
        argv.append("--deg")
    if "ans" in case and case["ans"] is not None:
        try:
            ans_val = float(case["ans"])
        except (TypeError, ValueError):
            ans_val = 0.0
        if ans_val != 0.0:
            argv.extend(["--ans", str(case["ans"])])
    argv.append(str(case.get("expr", "")))

    proc = run_process(argv, cwd, env, timeout=timeout)
    if proc is None:
        return {
            "ok": False,
            "timeout": True,
            "message": "timeout",
            "expected": None,
            "actual": None,
        }

    if "error" in case:
        expected = f"Error: {case['error']}"
        got = proc.stderr.strip()
        if proc.returncode != 1:
            return {
                "ok": False,
                "timeout": False,
                "message": f"expected exit 1, got {proc.returncode}; stderr={got!r}",
                "expected": expected,
                "actual": got,
            }
        if got != expected:
            return {
                "ok": False,
                "timeout": False,
                "message": f"expected {expected!r}, got {got!r}",
                "expected": expected,
                "actual": got,
            }
        return {
            "ok": True,
            "timeout": False,
            "message": "",
            "expected": expected,
            "actual": got,
        }

    if proc.returncode != 0:
        stderr = proc.stderr.strip()
        return {
            "ok": False,
            "timeout": False,
            "message": f"exit {proc.returncode}; stderr={stderr!r}",
            "expected": case.get("expected"),
            "actual": stderr,
        }

    out_lines = proc.stdout.strip().splitlines()
    if not out_lines:
        return {
            "ok": False,
            "timeout": False,
            "message": "empty stdout",
            "expected": case.get("expected"),
            "actual": "",
        }
    raw_actual = out_lines[0].strip()
    try:
        actual = float(raw_actual)
    except ValueError:
        return {
            "ok": False,
            "timeout": False,
            "message": f"not a number: {raw_actual!r}",
            "expected": case.get("expected"),
            "actual": raw_actual,
        }

    expected = float(case["expected"])
    tol = float(case.get("tolerance", DEFAULT_TOLERANCE))
    if math.isnan(actual) or math.isinf(actual):
        return {
            "ok": False,
            "timeout": False,
            "message": f"non-finite result {actual}",
            "expected": expected,
            "actual": raw_actual,
        }
    if abs(actual - expected) > tol * max(1.0, abs(expected)):
        return {
            "ok": False,
            "timeout": False,
            "message": f"expected {expected}, got {actual}",
            "expected": expected,
            "actual": raw_actual,
        }
    return {
        "ok": True,
        "timeout": False,
        "message": "",
        "expected": expected,
        "actual": raw_actual,
    }


# ---------------------------------------------------------------------------
# Language testing
# ---------------------------------------------------------------------------

def empty_category(total: int, supported: bool) -> dict:
    return {
        "supported": supported,
        "total": total,
        "passed": 0,
        "failed": 0,
        "skipped": total if not supported else 0,
    }


def mark_categories_skipped(entry: dict, categories: dict[str, list[dict]],
                            random_total: int, random_supported: bool) -> None:
    """When a language is not runnable, every category is skipped."""
    for cat in entry["categories"]:
        info = entry["categories"][cat]
        info["passed"] = 0
        info["failed"] = 0
        if cat == RANDOM_CATEGORY:
            info["total"] = random_total
            info["skipped"] = random_total
        else:
            info["skipped"] = info["total"]
    entry["skipped"] = sum(info["skipped"] for info in entry["categories"].values())


def test_language(meta: dict, lang_dir: Path, tests: dict[str, list[dict]],
                  categories: list[str], random_cases: list[dict],
                  env: dict[str, str]) -> dict:
    slug = meta.get("slug", lang_dir.name)
    supported = [c for c in (meta.get("supported") or []) if isinstance(c, str)]
    supported_set = set(supported)
    manifest_status = meta.get("status", "todo")
    random_total = len(random_cases)

    entry = {
        "language": meta.get("language", slug),
        "slug": slug,
        "manifest_status": manifest_status,
        "result_status": "not_implemented",
        "source": meta.get("source", ""),
        "sourceText": "",
        "notes": meta.get("notes", ""),
        "web": meta.get("web", {}) or {},
        "supported": supported,
        "runnable": False,
        "command": None,
        "reason": "",
        "passed": 0,
        "failed": 0,
        "skipped": 0,
        "timeouts": 0,
        "tests_total": 0,
        "ok": False,
        "categories": {},
        "failures": [],
        "implementation_version": (
            meta.get("implementation_version")
            or meta.get("version")
            or None
        ),
        "feature_coverage": 0.0,
    }

    source_name = meta.get("source", "")
    if source_name:
        source_path = lang_dir / source_name
        if source_path.exists():
            try:
                entry["sourceText"] = source_path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                pass

    static_supported_count = sum(1 for c in categories if c in supported_set)
    entry["feature_coverage"] = (
        round(static_supported_count / len(categories), 4) if categories else 0.0
    )

    for cat in categories:
        total = len(tests[cat])
        entry["categories"][cat] = empty_category(total, cat in supported_set)

    rand_supported = randomized_eligible(meta) and random_total > 0
    entry["categories"][RANDOM_CATEGORY] = empty_category(random_total, rand_supported)

    def finalize_skipped(status: str, reason: str) -> dict:
        entry["result_status"] = status
        entry["reason"] = redact_local_paths(reason, root=ROOT)
        entry["runnable"] = False
        entry["ok"] = False
        mark_categories_skipped(entry, tests, random_total, rand_supported)
        entry["tests_total"] = entry["passed"] + entry["failed"] + entry["skipped"]
        return entry

    if manifest_status == "todo":
        return finalize_skipped("not_implemented", "todo")

    # Build step (optional).
    build_alts = meta.get("build")
    if build_alts:
        build_cmd = pick_command(build_alts, lang_dir)
        if build_cmd is None:
            return finalize_skipped("unavailable", "build toolchain not found")
        proc = run_process(build_cmd, lang_dir, env, timeout=BUILD_TIMEOUT_SECONDS)
        if proc is None or proc.returncode != 0:
            reason = "build failed"
            detail = "" if proc is None else (proc.stderr or proc.stdout).strip()[:300]
            if detail:
                reason += f": {detail}"
            return finalize_skipped("unavailable", reason)

    cmd = pick_command(meta.get("run"), lang_dir)
    if cmd is None:
        missing = ", ".join(meta.get("toolchain", []) or []) or "toolchain"
        return finalize_skipped("unavailable", f"toolchain not found: {missing}")

    entry["runnable"] = True
    entry["command"] = portable_command_display(cmd, lang_dir, root=ROOT)

    fail_lines: list[str] = []

    def run_category(cat: str, cases: list[dict]) -> None:
        info = entry["categories"][cat]
        if not info["supported"]:
            info["skipped"] = info["total"]
            entry["skipped"] += info["total"]
            return
        workers = max(1, min(_CASE_WORKERS, len(cases)))
        results: list[tuple[dict, dict]] = []
        if workers == 1:
            for case in cases:
                results.append((case, run_case(cmd, case, lang_dir, env)))
        else:
            with ThreadPoolExecutor(max_workers=workers) as pool:
                futures = {
                    pool.submit(run_case, cmd, case, lang_dir, env): case
                    for case in cases
                }
                by_case = {}
                for fut in as_completed(futures):
                    case = futures[fut]
                    try:
                        by_case[id(case)] = fut.result()
                    except Exception as exc:  # pragma: no cover - defensive
                        by_case[id(case)] = {
                            "ok": False, "timeout": False,
                            "message": f"engine exception: {exc}",
                            "expected": case.get("expected"), "actual": None,
                        }
                results = [(case, by_case[id(case)]) for case in cases]
        for case, result in results:
            if result["ok"]:
                entry["passed"] += 1
                info["passed"] += 1
                continue
            entry["failed"] += 1
            info["failed"] += 1
            if result["timeout"]:
                entry["timeouts"] += 1
            if len(entry["failures"]) < MAX_FAILURES_REPORTED:
                entry["failures"].append({
                    "id": case.get("id", "?"),
                    "expr": case.get("expr", ""),
                    "expected": result["expected"],
                    "actual": result["actual"],
                    "message": redact_local_paths(result["message"], root=ROOT),
                })
            if len(fail_lines) < MAX_FAILURES_PRINTED:
                fail_lines.append(
                    f"    FAIL {slug}/{case.get('id', '?')} [{cat}]: "
                    f"{case.get('expr', '')!r} — {result['message']}"
                )

    for cat in categories:
        if cat not in supported_set:
            entry["categories"][cat]["skipped"] = entry["categories"][cat]["total"]
            entry["skipped"] += entry["categories"][cat]["total"]
            continue
        run_category(cat, tests[cat])

    if rand_supported:
        run_category(RANDOM_CATEGORY, random_cases)
    else:
        info = entry["categories"][RANDOM_CATEGORY]
        info["skipped"] = info["total"]
        entry["skipped"] += info["total"]

    entry["tests_total"] = entry["passed"] + entry["failed"] + entry["skipped"]
    if entry["failed"] == 0:
        entry["result_status"] = "passed"
        entry["ok"] = True
    elif entry["timeouts"] > 0 and entry["timeouts"] == entry["failed"]:
        entry["result_status"] = "timeout"
        entry["ok"] = False
    else:
        entry["result_status"] = "failed"
        entry["ok"] = False

    entry["_fail_lines"] = fail_lines
    return entry


def make_invalid_entry(lang_dir: Path, message: str, categories: list[str],
                       tests: dict[str, list[dict]], random_total: int) -> dict:
    slug = lang_dir.name
    entry = {
        "language": slug,
        "slug": slug,
        "manifest_status": "unknown",
        "result_status": "unavailable",
        "source": "",
        "sourceText": "",
        "notes": "",
        "web": {},
        "supported": [],
        "runnable": False,
        "command": None,
        "reason": f"invalid manifest: {message}",
        "passed": 0,
        "failed": 0,
        "skipped": 0,
        "timeouts": 0,
        "tests_total": 0,
        "ok": False,
        "categories": {},
        "failures": [],
        "implementation_version": None,
        "feature_coverage": 0.0,
    }
    for cat in categories:
        entry["categories"][cat] = empty_category(len(tests[cat]), False)
    entry["categories"][RANDOM_CATEGORY] = empty_category(random_total, False)
    mark_categories_skipped(entry, tests, random_total, False)
    entry["tests_total"] = entry["skipped"]
    return entry


# ---------------------------------------------------------------------------
# Outputs: report + gallery
# ---------------------------------------------------------------------------

def report_language(entry: dict) -> dict:
    return {
        "language": entry["language"],
        "status": entry["result_status"],
        "runnable": entry["runnable"],
        "reason": redact_local_paths(entry["reason"], root=ROOT),
        "tests_total": entry["tests_total"],
        "passed": entry["passed"],
        "failed": entry["failed"],
        "skipped": entry["skipped"],
        "timeouts": entry["timeouts"],
        "categories": entry["categories"],
        "failures": entry["failures"],
        "command": redact_local_paths(entry["command"], root=ROOT),
        "source": entry["source"],
        "implementation_version": entry["implementation_version"],
        "feature_coverage": entry["feature_coverage"],
    }


def build_report(entries: list[dict], categories: list[str], seed: int,
                 random_count: int, random_error: str | None) -> dict:
    langs = {entry["slug"]: report_language(entry) for entry in entries}
    summary = {
        "languages_total": len(entries),
        "runnable": sum(1 for e in entries if e["runnable"]),
        "passed_languages": sum(1 for e in entries if e["result_status"] == "passed"),
        "failed_languages": sum(
            1 for e in entries if e["result_status"] in ("failed", "timeout")
        ),
        "unavailable": sum(1 for e in entries if e["result_status"] == "unavailable"),
        "not_implemented": sum(
            1 for e in entries if e["result_status"] == "not_implemented"
        ),
        "tests_total": sum(e["tests_total"] for e in entries),
        "passed": sum(e["passed"] for e in entries),
        "failed": sum(e["failed"] for e in entries),
        "skipped": sum(e["skipped"] for e in entries),
        "timeouts": sum(e["timeouts"] for e in entries),
    }
    return {
        "schema_version": SCHEMA_VERSION,
        "engine_version": ENGINE_VERSION,
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "git_commit": git_commit(),
        "categories": list(categories) + [RANDOM_CATEGORY],
        "seed": seed,
        "random_count": random_count,
        "random_error": random_error,
        "languages": langs,
        "summary": summary,
    }


def gallery_entry(entry: dict) -> dict:
    return {
        "language": entry["language"],
        "slug": entry["slug"],
        "status": entry["manifest_status"],
        "source": entry["source"],
        "sourceText": entry["sourceText"],
        "notes": entry["notes"],
        "web": entry["web"],
        "supported": entry["supported"],
        "runnable": entry["runnable"],
        "command": entry["command"],
        "reason": entry["reason"],
        "passed": entry["passed"],
        "failed": entry["failed"],
        "skipped": entry["skipped"],
        "ok": entry["ok"],
        "categories": entry["categories"],
    }


def write_gallery(entries: list[dict], filtered: bool) -> None:
    WEB_DIR.mkdir(parents=True, exist_ok=True)
    new_entries = [gallery_entry(e) for e in entries]

    if filtered:
        # Preserve entries for languages not selected in this run.
        gallery_path = WEB_DIR / "languages.json"
        existing: list[dict] = []
        if gallery_path.exists():
            try:
                loaded = json.loads(gallery_path.read_text(encoding="utf-8"))
                if isinstance(loaded, list):
                    existing = loaded
            except (OSError, ValueError):
                existing = []
        by_slug = {e["slug"]: e for e in new_entries}
        merged: list[dict] = []
        seen: set[str] = set()
        for item in existing:
            if not isinstance(item, dict):
                continue
            slug = item.get("slug")
            if slug in by_slug:
                merged.append(by_slug[slug])
                seen.add(slug)
            else:
                merged.append(item)
        for item in new_entries:
            if item["slug"] not in seen:
                merged.append(item)
        new_entries = merged

    # Sanitize both fresh and merged legacy entries before any serialization.
    new_entries = [sanitize_gallery_item(item) for item in new_entries]

    data = json.dumps(new_entries, ensure_ascii=False, indent=2)
    (WEB_DIR / "languages.json").write_text(data + "\n", encoding="utf-8")
    js = "window.POLYCALC_LANGUAGES = " + data + ";\n"
    (WEB_DIR / "languages.js").write_text(js, encoding="utf-8")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Polycalc correctness test engine")
    parser.add_argument("--lang", action="append", help="only test this slug (repeatable)")
    parser.add_argument("--all", action="store_true", help="test all languages (default)")
    parser.add_argument("--no-gallery", action="store_true",
                        help="do not write website/languages.json and .js")
    parser.add_argument("--random", type=int, default=50,
                        help="number of randomized cases (default 50; 0 disables)")
    parser.add_argument("--seed", type=int, default=20261229,
                        help="seed for randomized cases (default 20261229)")
    parser.add_argument("--report", default=str(DEFAULT_REPORT),
                        help="path for structured correctness report JSON")
    parser.add_argument("--no-report", action="store_true",
                        help="do not write the structured report")
    parser.add_argument("--jobs", type=int,
                        default=int(os.environ.get("POLYCALC_JOBS", "8") or "8"),
                        help="maximum concurrent subprocesses / language workers "
                             "(default 8, env POLYCALC_JOBS)")
    parser.add_argument("--serial", action="store_true",
                        help="run tests sequentially (jobs=1)")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)

    categories = discover_categories()
    tests = load_tests(categories)
    env = sanitized_env()

    random_cases: list[dict] = []
    random_error: str | None = None
    if args.random > 0:
        random_cases, random_error = prepare_random_cases(args.random, args.seed)
        if random_error:
            print(f"Randomized tests skipped: {random_error}")
        elif not random_cases:
            print("Randomized tests skipped: no cases generated")
    random_count = len(random_cases)

    entries: list[dict] = []
    any_failed = False
    discovered_slugs: set[str] = set()

    global _PROCESS_SEMAPHORE, _CASE_WORKERS
    jobs = 1 if args.serial else max(1, min(int(args.jobs or 1), 64))
    _PROCESS_SEMAPHORE = threading.BoundedSemaphore(jobs)
    _CASE_WORKERS = jobs
    if jobs > 1:
        print(f"Parallel test execution: jobs={jobs} (max concurrent subprocesses)")

    lang_dirs = sorted(p for p in IMPL_DIR.glob("*") if p.is_dir()) if IMPL_DIR.exists() else []
    tasks: list[tuple[Path, dict | None, str | None]] = []
    for lang_dir in lang_dirs:
        meta_path = lang_dir / "meta.json"
        if not meta_path.exists():
            continue
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            if not isinstance(meta, dict):
                raise ValueError("meta.json is not an object")
            meta_obj, err = meta, None
        except (OSError, ValueError) as exc:
            meta_obj, err = None, str(exc)
        slug = (meta_obj or {}).get("slug", lang_dir.name)
        if args.lang and slug not in args.lang:
            if meta_obj is None:
                discovered_slugs.add(lang_dir.name)
            continue
        tasks.append((lang_dir, meta_obj, err))

    results_by_slug: dict[str, dict] = {}
    fail_lines_by_slug: dict[str, list[str]] = {}

    def work(item):
        lang_dir, meta_obj, err = item
        if meta_obj is None:
            entry = make_invalid_entry(lang_dir, err or "invalid manifest", categories, tests, random_count)
            return entry
        return test_language(meta_obj, lang_dir, tests, categories, random_cases, env)

    if jobs > 1 and len(tasks) > 1:
        with ThreadPoolExecutor(max_workers=min(jobs, len(tasks))) as pool:
            future_map = {pool.submit(work, item): item for item in tasks}
            for fut in as_completed(future_map):
                lang_dir, meta_obj, err = future_map[fut]
                slug = (meta_obj or {}).get("slug", lang_dir.name)
                try:
                    entry = fut.result()
                except Exception as exc:  # pragma: no cover - defensive
                    entry = make_invalid_entry(lang_dir, f"engine exception: {exc}",
                                               categories, tests, random_count)
                results_by_slug[slug] = entry
    else:
        for item in tasks:
            lang_dir, meta_obj, err = item
            slug = (meta_obj or {}).get("slug", lang_dir.name)
            results_by_slug[slug] = work(item)

    for lang_dir, meta_obj, err in tasks:
        slug = (meta_obj or {}).get("slug", lang_dir.name)
        discovered_slugs.add(slug)
        entry = results_by_slug[slug]
        fail_lines = entry.pop("_fail_lines", [])
        if fail_lines:
            fail_lines_by_slug[slug] = fail_lines
        entries.append(entry)

        if err is not None:
            print(f"WARNING: invalid manifest for {slug}: {err}")
            print(f"[SKIP] {entry['language']:<12} {entry['reason']}")
        elif entry["runnable"]:
            any_failed = any_failed or not entry["ok"]
            state = "OK" if entry["ok"] else "FAIL"
            print(
                f"[{state}] {entry['language']:<12} passed={entry['passed']} "
                f"failed={entry['failed']} skipped={entry['skipped']}"
            )
            for line in fail_lines_by_slug.get(slug, []):
                print(line)
        else:
            print(f"[SKIP] {entry['language']:<12} {entry['reason']}")

    if args.lang:
        for wanted in args.lang:
            if wanted not in discovered_slugs:
                print(f"WARNING: unknown language slug: {wanted}")

    # Human-readable totals.
    passed_total = sum(e["passed"] for e in entries)
    failed_total = sum(e["failed"] for e in entries)
    skipped_total = sum(e["skipped"] for e in entries)
    print(
        f"Totals: languages={len(entries)} passed_tests={passed_total} "
        f"failed_tests={failed_total} skipped_tests={skipped_total}"
    )
    if args.random > 0:
        if random_error:
            print(f"Randomized: skipped ({random_error})")
        else:
            print(f"Randomized: {random_count} cases (seed={args.seed})")

    if not args.no_report:
        report = build_report(entries, categories, args.seed, random_count, random_error)
        report_path = Path(args.report)
        if not report_path.is_absolute():
            report_path = Path.cwd() / report_path
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        print(f"Report written to {report_path}")

    if not args.no_gallery:
        write_gallery(entries, filtered=bool(args.lang))
        print(f"Gallery data written to {WEB_DIR}")

    return 1 if any_failed else 0


if __name__ == "__main__":
    sys.exit(main())
