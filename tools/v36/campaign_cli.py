"""Default-off outer V3.6 CLI over the reviewed C06C campaign adapter library (C07A).

Provides two strictly separate surfaces:
1. validate_readiness / `main validate`: offline validation only — never dispatches slots, never
   calls collector, never probes tools or grades sessions. Always reports live_execution_ready=False
   and live_execution_authorized=False (readiness is never a mock-success or Gate-3 decision).
2. execute_review_gated_slots: programmatic review-gated execution boundary over an explicitly
   injected collector callable (CLI `main execute` NEVER binds a collector and always refuses).
   Calls ONLY CampaignStageRunner.run_slot for dispatch — never raw custody, runs.execute or
   collector measure functions directly. Guarded by frozen policy/prereg committed-byte binding,
   separate out-of-band ticket pin, review clearance bound to actual library file hashes, real
   file-hash callbacks with exact tool labels, host/env freshness, single-writer lock, fresh state
   dir with no historical adoption, and no retries (stops on first failure/halt).

This module never spawns processes, never reads timers, never touches network and never authorizes
execution on its own. Gate 3 and prereg freeze remain external Astra/owner decisions.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from benchmarks.v3 import runs as v3_runs, validation35
from tools.v36 import campaign_adapter as ca, measurement_guard as mg

CLI_VERSION = "1.0.0"
REPO_ROOT = Path(__file__).resolve().parents[2]
HEX64_RE = mg.HEX64_RE

DESKTOP_EXCLUDED_NAMES = frozenset({
    "rebol", "rebol3", "autohotkey", "autohotkey64", "autohotkey32", "ahk",
    "autoit", "autoit3", "autoit3_x64", "bash", "wsl",
})
PREREG_DRAFT_MARKER = b"DRAFT ONLY"
LEGACY_V351_STAGES = frozenset({"A", "B", "C", "F"})

SPEC_REQUIRED = frozenset({
    "stage", "assigned_slugs", "slots", "host", "environment_context", "ticket",
    "review_clearance", "prereg_path", "binary_files", "state_dir", "batch_id",
    "now_utc", "calibration_ref",
})
SPEC_OPTIONAL = frozenset({"policy_path", "prior_failed_slugs", "collector_origin", "prior_rows"})
SLOT_REQUIRED = frozenset({"slug", "offset", "key", "variant", "env_snapshot", "screen_obs"})

CLEARANCE_FIELDS = (
    "review_id", "review_scope", "independent_review_pass",
    "reviewed_adapter_sha256", "reviewed_guard_sha256", "reviewed_prereg_sha256",
)


class CLIRefusalError(RuntimeError):
    """Base refusal for C07A outer CLI boundaries."""


class DesktopExclusionError(CLIRefusalError):
    """Raised for REBOL/AHK/AutoIt/unsafe Bash/WSL targets on desktop."""


class PreregBindingError(CLIRefusalError):
    """Raised when prereg committed bytes are missing/modified/draft or ticket mismatch."""


class PolicyPoolingError(CLIRefusalError):
    """Raised on raw/runtime/ticket/plan/environment/session policy hash mismatch or EOL pooling."""


class ReviewGateError(CLIRefusalError):
    """Raised on missing/mismatched review clearance or library code hash mismatch."""


class SingleWriterLockError(CLIRefusalError):
    """Raised when custody state dir is already locked by another writer."""


class HistoricalAdoptionError(CLIRefusalError):
    """Raised on V3.5.1 state/session adoption, non-fresh state dir or unbound runner."""


class ObservationFreshnessError(CLIRefusalError):
    """Raised on missing, stale or future host/environment observation timestamps."""


class LiveExecutionNotBoundError(CLIRefusalError):
    """Raised when no programmatic collector is explicitly supplied to the boundary."""


# ---------------------------------------------------------------------------
# Hash / timestamp helpers (pure stdlib, no timers/processes)
# ---------------------------------------------------------------------------
def _canon_sha(obj: Any) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")).hexdigest()


def _is_hex64(v: Any) -> bool:
    return isinstance(v, str) and bool(HEX64_RE.fullmatch(v.lower()))


def _parse_iso_utc(value: Any) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("expected non-empty ISO-8601 UTC string")
    dt = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def hash_file_sha256(path) -> str:
    """Real SHA-256 over file bytes on disk (pure file read — no process execution)."""
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


# ---------------------------------------------------------------------------
# Desktop exclusions: REBOL, AHK, AutoIt, unsafe Bash, WSL
# ---------------------------------------------------------------------------
def is_desktop_excluded(target: Any) -> bool:
    if ca.is_rebol_target(target):
        return True
    if isinstance(target, str):
        s = target.strip().lower().replace("\\", "/")
        if not s:
            return False
        parts = [p for p in s.split("/") if p]
        base = parts[-1] if parts else s
        stem = base
        for ext in (".exe", ".bat", ".cmd"):
            if stem.endswith(ext):
                stem = stem[:-len(ext)]
                break
        return (
            stem in DESKTOP_EXCLUDED_NAMES
            or stem.startswith(("autohotkey", "autoit3"))
            or "wsl" in parts
        )
    if isinstance(target, dict):
        for k in target:
            if isinstance(k, str) and is_desktop_excluded(k):
                return True
        for k in ("slug", "language", "id", "runtime", "compiler", "run", "build", "toolchain", "pins"):
            if k in target and is_desktop_excluded(target[k]):
                return True
        em = str(target.get("execution_method") or "").lower()
        ma = str(target.get("measurement_adapter") or "").lower()
        if "wsl" in em or ma in ("wsl2", "wsl-unknown") or ma.startswith("wsl"):
            return True
        if str(target.get("environment") or "").lower() in ("wsl", "wsl2"):
            return True
        return False
    if isinstance(target, (list, tuple)):
        return any(is_desktop_excluded(x) for x in target)
    return False


def assert_not_desktop_excluded(target: Any, context: str = "") -> None:
    if is_desktop_excluded(target):
        raise DesktopExclusionError(f"desktop-excluded target (REBOL/AHK/AutoIt/Bash/WSL) in context={context!r}: {target!r}")


def preflight_checked_tools(tool_requests: dict, resolve_fn: Callable, hash_fn: Callable, probe_fn: Callable) -> dict:
    for tid, req in (tool_requests or {}).items():
        assert_not_desktop_excluded(tid, "preflight batch label")
        assert_not_desktop_excluded(req.get("token"), "preflight batch token")
        assert_not_desktop_excluded(req.get("tool_id"), "preflight batch tool_id")
    return ca.preflight_tools(tool_requests, resolve_fn, hash_fn, probe_fn)


# ---------------------------------------------------------------------------
# Policy chain & non-pooling, prereg committed bytes binding
# ---------------------------------------------------------------------------
def check_policy_chain(raw_policy_sha: str, ticket_policy_sha: str, plan_policy_shas, env_policy_sha: str,
                       runtime_policy: str | None = None) -> bool:
    expected = (runtime_policy or validation35.POLICY).lower()
    if not _is_hex64(expected):
        raise PolicyPoolingError("runtime policy digest invalid")
    scalars = (raw_policy_sha, ticket_policy_sha, env_policy_sha)
    if any(not isinstance(s, str) or s.lower() != expected for s in scalars) or \
            any(not isinstance(p, str) or p.lower() != expected for p in (plan_policy_shas or ())):
        raise PolicyPoolingError(
            f"policy chain mismatch (no pooling of EOL variants such as {P35_LABEL} vs {PLF_LABEL}): "
            f"expected {expected}, got raw={raw_policy_sha}, ticket={ticket_policy_sha}, plans={list(plan_policy_shas or ())}, env={env_policy_sha}"
        )
    return True


P35_LABEL = "35f370..."
PLF_LABEL = "6f7b78af..."


def assert_sessions_policy_consistent(sessions: list[dict], expected_policy_sha: str | None = None) -> bool:
    expected = (expected_policy_sha or validation35.POLICY).lower()
    if expected != validation35.POLICY.lower() or not _is_hex64(expected):
        raise PolicyPoolingError("expected policy digest is not runtime validation35.POLICY (refusing cross-EOL grading)")
    if not isinstance(sessions, list) or not sessions:
        raise PolicyPoolingError("empty session list passed to policy consistency check")
    for s in sessions:
        sp = (s or {}).get("policy") if isinstance(s, dict) else None
        if not isinstance(sp, str) or sp.lower() != expected:
            raise PolicyPoolingError(f"session policy {sp!r} != runtime POLICY {expected!r} (grade downgrade loophole closed)")
    return True


def check_prereg_commit_binding(prereg_path, ticket: dict, committed_prereg_bytes_fn: Callable | None) -> str:
    if not callable(committed_prereg_bytes_fn):
        raise PreregBindingError("PREREG untracked or no committed-blob reader supplied (prereg must be committed)")
    try:
        committed = committed_prereg_bytes_fn(str(prereg_path))
    except Exception as exc:
        raise PreregBindingError(f"PREREG committed blob reader failed: {exc}") from exc
    if not isinstance(committed, bytes) or not committed:
        raise PreregBindingError("PREREG untracked or committed blob unavailable (empty/None)")
    try:
        work_bytes = Path(prereg_path).read_bytes()
    except OSError as exc:
        raise PreregBindingError(f"PREREG file unreadable: {exc}") from exc
    if work_bytes != committed:
        raise PreregBindingError("PREREG working-tree bytes differ from committed bytes (uncommitted edits)")
    if PREREG_DRAFT_MARKER in committed:
        raise PreregBindingError("PREREG still declares DRAFT ONLY — NOT IN FORCE (refuse unfrozen prereg)")
    committed_sha = hashlib.sha256(committed).hexdigest()
    t_sha = (ticket or {}).get("prereg_sha256")
    if not _is_hex64(t_sha) or str(t_sha).lower() != committed_sha:
        raise PreregBindingError(f"PREREG ticket prereg_sha256 {t_sha!r} != committed blob sha256 {committed_sha}")
    return committed_sha


# ---------------------------------------------------------------------------
# Review-gated clearance bound to actual library file hashes and prereg
# ---------------------------------------------------------------------------
def compute_clearance_sha256(clearance: dict) -> str:
    return _canon_sha({k: clearance.get(k) for k in CLEARANCE_FIELDS})


def make_review_clearance(review_id: str, adapter_sha256: str, guard_sha256: str, prereg_sha256: str) -> dict:
    c = {
        "review_id": review_id,
        "review_scope": "V3.6-outer-execution-boundary",
        "independent_review_pass": True,
        "reviewed_adapter_sha256": adapter_sha256.lower(),
        "reviewed_guard_sha256": guard_sha256.lower(),
        "reviewed_prereg_sha256": prereg_sha256.lower(),
    }
    c["clearance_sha256"] = compute_clearance_sha256(c)
    return c


def verify_review_clearance(clearance, expected_clearance_sha256, prereg_sha256: str, repo_root=None) -> bool:
    if not isinstance(clearance, dict) or not _is_hex64(expected_clearance_sha256):
        raise ReviewGateError("missing review clearance or separate expected clearance hash pin")
    if str(clearance.get("clearance_sha256") or "").lower() != expected_clearance_sha256.lower():
        raise ReviewGateError("review clearance hash differs from out-of-band expected pin")
    if compute_clearance_sha256(clearance).lower() != expected_clearance_sha256.lower():
        raise ReviewGateError("review clearance fields do not recompute to clearance_sha256")
    if clearance.get("independent_review_pass") is not True or clearance.get("review_scope") != "V3.6-outer-execution-boundary":
        raise ReviewGateError("review clearance verdict/scope not a PASS for outer execution boundary")
    if not isinstance(clearance.get("review_id"), str) or not clearance["review_id"].strip():
        raise ReviewGateError("review clearance missing review_id")

    root = Path(repo_root) if repo_root is not None else REPO_ROOT
    adapter_file_sha = hash_file_sha256(root / "tools/v36/campaign_adapter.py")
    guard_file_sha = hash_file_sha256(root / "tools/v36/measurement_guard.py")
    if str(clearance.get("reviewed_adapter_sha256") or "").lower() != adapter_file_sha:
        raise ReviewGateError("review clearance reviewed_adapter_sha256 != current campaign_adapter.py file hash")
    if str(clearance.get("reviewed_guard_sha256") or "").lower() != guard_file_sha:
        raise ReviewGateError("review clearance reviewed_guard_sha256 != current measurement_guard.py file hash")
    if str(clearance.get("reviewed_prereg_sha256") or "").lower() != prereg_sha256.lower():
        raise ReviewGateError("review clearance prereg hash != committed prereg hash")
    return True


# ---------------------------------------------------------------------------
# Real file hash verifier with exact tool label match
# ---------------------------------------------------------------------------
def build_real_file_verifier(binary_files: dict, expected_binary_sha256: dict) -> Callable:
    if not isinstance(binary_files, dict) or not binary_files or not isinstance(expected_binary_sha256, dict) or not expected_binary_sha256:
        raise CLIRefusalError("binary_files and expected_binary_sha256 must be non-empty dicts")
    labels = set(binary_files.keys())
    expected_labels = set(expected_binary_sha256.keys())
    if labels != expected_labels:
        raise CLIRefusalError(
            f"tool label mismatch (missing={sorted(expected_labels - labels)}, extra={sorted(labels - expected_labels)})"
        )
    assert_not_desktop_excluded(sorted(labels), "binary file labels")
    exp_lower = {k: v.lower() for k, v in expected_binary_sha256.items()}
    if not all(_is_hex64(v) for v in exp_lower.values()):
        raise CLIRefusalError("expected_binary_sha256 values must be 64-hex")

    def verify_files(phase: str, runtime_obj, record) -> dict:
        actual = {k: hash_file_sha256(binary_files[k]) for k in sorted(binary_files)}
        bad = [k for k in sorted(exp_lower) if actual[k] != exp_lower[k]]
        if bad:
            raise ValueError(f"{phase} real file hash mismatch for labels {bad}")
        return actual

    return verify_files


# ---------------------------------------------------------------------------
# Observation freshness (pure timestamp comparison against explicit now_utc)
# ---------------------------------------------------------------------------
def _check_obs_age(obs_value: Any, now_utc: str, max_age_seconds: float, label: str) -> bool:
    try:
        obs_dt = _parse_iso_utc(obs_value)
        now_dt = _parse_iso_utc(now_utc)
    except Exception as exc:
        raise ObservationFreshnessError(f"{label} missing or invalid observed_utc: {exc}") from exc
    delta = (now_dt - obs_dt).total_seconds()
    if delta < -5.0:
        raise ObservationFreshnessError(f"{label} observed_utc in future by {-delta:.1f}s (>5s tolerance)")
    if delta > max_age_seconds:
        raise ObservationFreshnessError(f"{label} observed_utc stale (age {delta:.1f}s > {max_age_seconds}s)")
    return True


def validate_host_freshness(host: dict, now_utc: str, max_age_seconds: float = 300) -> bool:
    return _check_obs_age((host or {}).get("observed_utc"), now_utc, max_age_seconds, "host observation")


def validate_env_freshness(env_snapshot: dict, now_utc: str, max_age_seconds: float = 60) -> bool:
    return _check_obs_age((env_snapshot or {}).get("observed_utc"), now_utc, max_age_seconds, "environment snapshot")


# ---------------------------------------------------------------------------
# Single-writer custody lock
# ---------------------------------------------------------------------------
class SingleWriterLock:
    lock_name = ".c07a_writer.lock"

    def __init__(self, state_dir):
        self.state_dir = Path(state_dir)
        self.lock_path = self.state_dir / self.lock_name
        self.token = ""

    def __enter__(self):
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.token = os.urandom(16).hex()
        try:
            with open(self.lock_path, "x", encoding="utf-8") as fh:
                fh.write(json.dumps({"writer_id": self.token, "kind": "C07A-single-writer"}))
        except FileExistsError as exc:
            raise SingleWriterLockError(f"state_dir already locked by another writer: {self.lock_path}") from exc
        return self

    def __exit__(self, *exc):
        try:
            data = json.loads(self.lock_path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and data.get("writer_id") == self.token:
                self.lock_path.unlink()
        except (OSError, ValueError):
            pass  # never delete a foreign/missing lock on exit
        return False


# ---------------------------------------------------------------------------
# Spec validation & ticket checks
# ---------------------------------------------------------------------------
def _validate_spec_schema(spec: dict) -> None:
    if not isinstance(spec, dict):
        raise CLIRefusalError("spec must be a JSON object")
    keys = set(spec.keys())
    missing = sorted(SPEC_REQUIRED - keys)
    extra = sorted(keys - SPEC_REQUIRED - SPEC_OPTIONAL)
    if missing or extra:
        raise CLIRefusalError(f"spec schema invalid (missing={missing}, extra/unknown={extra}) — unknown keys fail closed")
    slots = spec["slots"]
    if not isinstance(slots, list) or not slots:
        raise CLIRefusalError("spec.slots must be a non-empty list")
    for s in slots:
        if not isinstance(s, dict) or set(s.keys()) != SLOT_REQUIRED:
            raise CLIRefusalError(f"slot entry keys must be exactly {sorted(SLOT_REQUIRED)}")


def _check_ticket_window(ticket: dict, now_utc: str, expected_policy_sha: str) -> None:
    if (ticket or {}).get("policy_sha256") != expected_policy_sha:
        raise PolicyPoolingError("ticket policy_sha256 differs from expected policy chain digest")
    try:
        ws, we, nd = (_parse_iso_utc(ticket.get("window_start_utc")), _parse_iso_utc(ticket.get("window_end_utc")), _parse_iso_utc(now_utc))
    except Exception as exc:
        raise mg.Gate3AuthorizationError(f"invalid window or now_utc: {exc}") from exc
    if not (we > ws and ws <= nd <= we):
        raise mg.Gate3AuthorizationError("ticket window not active at now_utc (expired/future/inverted)")


def _read_policy_bytes(spec: dict, repo_root: Path | None) -> bytes:
    root = Path(repo_root) if repo_root is not None else REPO_ROOT
    p = Path(spec["policy_path"]) if spec.get("policy_path") else (root / "docs/v3/METRIC_VALIDATION.md")
    return Path(p).read_bytes()


# ---------------------------------------------------------------------------
# Offline validation / readiness (NEVER dispatches or grades)
# ---------------------------------------------------------------------------
EXTERNAL_GATE3_BLOCKERS = [
    "GATE3_FREEZE_COMMIT_AND_PREREG_EOL_RECONCILIATION_REQUIRED_EXTERNAL",
    "OWNER_CONFIRMATION_OF_INTERRUPTED_SLOT_BURN_POLICY_REQUIRED",
    "REAL_NON_TIMING_PREFLIGHT_AND_UNTIMED_SCREEN_ON_CANDIDATES_REQUIRED",
    "EXCLUSIVE_HOST_WINDOW_AND_OPERATOR_OUT_OF_BAND_PIN_ISSUANCE_REQUIRED",
]


def validate_readiness(spec: dict, *, committed_prereg_bytes_fn: Callable | None = None,
                       expected_ticket_sha256: str | None = None,
                       expected_review_clearance_sha256: str | None = None, repo_root=None) -> dict:
    checks: dict[str, dict] = {}

    def run_check(name: str, fn):
        try:
            detail = fn()
            checks[name] = {"ok": True, "detail": detail if isinstance(detail, str) else "ok"}
        except Exception as exc:
            checks[name] = {"ok": False, "detail": f"{type(exc).__name__}: {exc}"}

    def _schema():
        _validate_spec_schema(spec)
        return "spec keys and slot keys exact"

    def _desktop():
        assert_not_desktop_excluded(spec["environment_context"], "env_context")
        assert_not_desktop_excluded(spec["assigned_slugs"], "assigned_slugs")
        for s in spec["slots"]:
            assert_not_desktop_excluded(s["slug"], "slot slug")
            assert_not_desktop_excluded(s["variant"], "slot variant")
        assert_not_desktop_excluded(sorted((spec.get("binary_files") or {}).keys()), "binary labels")
        return "no REBOL/AHK/AutoIt/Bash/WSL targets"

    def _policy_raw():
        raw = hashlib.sha256(_read_policy_bytes(spec, repo_root)).hexdigest()
        if raw.lower() != validation35.POLICY.lower():
            raise PolicyPoolingError(f"raw policy file sha256 {raw} != runtime validation35.POLICY {validation35.POLICY} (EOL/mixed file)")
        return raw

    def _env_policy():
        raw = _policy_raw()
        if str(spec["environment_context"].get("policy_sha256") or "").lower() != raw:
            raise PolicyPoolingError("environment_context policy_sha256 differs from raw policy file hash")
        return "environment policy_sha256 matches raw policy file"

    def _ticket():
        t = spec.get("ticket") or {}
        mg.require_gate3_authorization(t, expected_ticket_sha256)
        raw = _policy_raw()
        _check_ticket_window(t, spec["now_utc"], raw)
        return "ticket hash pin, policy and active window verified"

    def _prereg():
        t = spec.get("ticket") or {}
        sha = check_prereg_commit_binding(spec["prereg_path"], t, committed_prereg_bytes_fn)
        return sha

    def _clearance():
        t = spec.get("ticket") or {}
        p_sha = check_prereg_commit_binding(spec["prereg_path"], t, committed_prereg_bytes_fn)
        verify_review_clearance(spec.get("review_clearance"), expected_review_clearance_sha256, p_sha, repo_root=repo_root)
        return "review clearance bound to library files and committed prereg"

    def _binaries():
        vf = build_real_file_verifier(spec.get("binary_files") or {}, spec["environment_context"].get("binary_sha256") or {})
        vf("offline_readiness_file_hash", None, {})
        return "exact binary labels and real file SHA-256 hashes verified"

    def _plans():
        _validate_spec_schema(spec)
        adapter = ca.CampaignAdapter(
            host=spec["host"], environment_context=spec["environment_context"],
            sandbox=None, collect_fn=None, allow_live_collector=False,
        )
        raw = _policy_raw()
        pins0 = spec["slots"][0]["variant"].get("pins") or {}
        for s in spec["slots"]:
            if (s["variant"].get("pins") or {}) != pins0:
                raise CLIRefusalError("slots in one runner stage must share one candidate pin map")
        for s in spec["slots"]:
            p = adapter.build_plan(s["variant"], f"readiness-{spec['batch_id']}-{s['slug']}-{s['offset']}", calibration_ref=spec["calibration_ref"])
            if p["recipe"]["validation35"] != raw:
                raise PolicyPoolingError("plan recipe policy differs from raw policy hash")
            if p["inputs"][s["key"]]["variant"].get("environment_digest") != adapter.environment_digest:
                raise PolicyPoolingError("plan variant environment_digest differs from adapter")
            if p.get("origin") != "measured" or p.get("config", {}).get("mode") != "standard":
                raise CLIRefusalError("plan origin/mode not measured Standard")
        return f"{len(spec['slots'])} plans validated via runs.prepare/validate_plan offline"

    def _no_hist():
        st = Path(spec["state_dir"])
        if st.exists() and any(st.iterdir()):
            raise HistoricalAdoptionError("state_dir non-empty (no pre-existing adoption in readiness)")
        return "state_dir fresh/empty"

    run_check("spec_schema", _schema)
    run_check("desktop_exclusions", _desktop)
    run_check("policy_raw_equals_runtime", _policy_raw)
    run_check("environment_policy_binding", _env_policy)
    run_check("ticket_pin_policy_window", _ticket)
    run_check("prereg_committed_and_in_force", _prereg)
    run_check("review_clearance_binding", _clearance)
    run_check("binary_labels_and_real_hashes", _binaries)
    run_check("variants_plans_pins_calibration_digest", _plans)
    run_check("no_historical_adoption_fresh_state", _no_hist)

    blockers = [f"{k.upper()}: {v['detail']}" for k, v in checks.items() if not v["ok"]] + list(EXTERNAL_GATE3_BLOCKERS)
    all_ok = all(v["ok"] for v in checks.values())
    return {
        "readiness_kind": "OFFLINE_VALIDATION_ONLY",
        "cli_version": CLI_VERSION,
        "offline_validation_all_passed": all_ok,
        "live_execution_ready": False,
        "live_execution_authorized": False,
        "slots_dispatched": 0,
        "genuine_live_measurements_taken": 0,
        "genuine_candidates_declared_timing_ready": 0,
        "checks": checks,
        "blockers": blockers,
        "note": "Offline validation pass is NOT mock success and NOT Gate-3 or live execution readiness. Never adopts historical V3.5.1 rows; 35f370 (historical raw) and 6f7b78af (LF raw) policy digests are never pooled.",
    }


# ---------------------------------------------------------------------------
# Pre-grade policy & custody-ticket binding gate, then reviewed adapter grade
# ---------------------------------------------------------------------------
def grade_checked(adapter: ca.CampaignAdapter, runner, slug: str, assigned_stage: str, metric: str) -> dict:
    assert_not_desktop_excluded(slug, "grade slug")
    if not isinstance(runner, ca.CampaignStageRunner) or getattr(runner, "_c07a_cli_bound", False) is not True:
        raise HistoricalAdoptionError("runner not created by C07A review-gated boundary (refusing historical/unbound runner adoption)")
    if runner.adapter.environment_digest != adapter.environment_digest:
        raise PolicyPoolingError("grade runner environment_digest differs from adapter")
    if str(adapter.env_context.get("policy_sha256") or "").lower() != validation35.POLICY.lower():
        raise PolicyPoolingError("adapter environment policy_sha256 differs from runtime POLICY")

    ok_led, why_led = runner.guard.ledger.verify_integrity()
    if not ok_led:
        raise mg.CustodyError(f"ledger integrity failed: {why_led}")

    passing_sessions = []
    for e in runner.guard.ledger.records:
        if e.get("slug") != slug or e.get("stage") != assigned_stage:
            continue
        passed = mg.evaluate_session_gate(e, expected_environment_digest=adapter.environment_digest)["passed"] and bool(e.get("session_passed"))
        if not passed:
            continue
        adir = Path(e["attempt_dir"]).resolve()
        attempts_root = (Path(runner.state_dir).resolve() / "attempts").resolve()
        if not adir.is_relative_to(attempts_root):
            raise HistoricalAdoptionError("ledger attempt_dir outside CLI runner attempts root (refusing historical adoption)")
        claim = json.loads((adir / "slot_claim.json").read_text(encoding="utf-8"))
        if runner.bound_ticket_sha256 is None or claim.get("ticket_sha256") != runner.bound_ticket_sha256:
            raise HistoricalAdoptionError("custody claim ticket_sha256 not bound to this runner's Gate-3 ticket")
        ext = list(validation35.extract(adir))
        if len(ext) != 1:
            raise PolicyPoolingError("custody slot did not extract exactly one session for policy pre-check")
        passing_sessions.append(ext[0][1])

    # Explicit pre-grade session policy gate (closes frozen grade's Experimental downgrade for policy != POLICY).
    if passing_sessions:
        assert_sessions_policy_consistent(passing_sessions, expected_policy_sha=validation35.POLICY)

    return adapter.grade_language(slug, assigned_stage, metric, runner)


# ---------------------------------------------------------------------------
# Review-gated execution boundary (programmatic only — never binds live collector)
# ---------------------------------------------------------------------------
def execute_review_gated_slots(spec: dict, *, collect_fn: Callable | None,
                               committed_prereg_bytes_fn: Callable | None,
                               expected_ticket_sha256: str | None,
                               expected_review_clearance_sha256: str | None = None,
                               repo_root=None) -> dict:
    _validate_spec_schema(spec)

    # 1. Desktop exclusions before any reader/file-hash callable runs
    assert_not_desktop_excluded(spec["environment_context"], "environment_context")
    assert_not_desktop_excluded(spec["assigned_slugs"], "assigned_slugs")
    for s in spec["slots"]:
        assert_not_desktop_excluded(s["slug"], "slot slug")
        assert_not_desktop_excluded(s["variant"], "slot variant")
    assert_not_desktop_excluded(sorted((spec["binary_files"] or {}).keys()), "binary labels")

    # 2. Programmatic collector explicitly required; never auto-bound to live runs.collect here
    if not callable(collect_fn):
        raise LiveExecutionNotBoundError("boundary requires explicit injected collector callable; CLI never binds live collector")

    # 3. Gate-3 ticket pin (separate param) + policy/window at now_utc
    ticket = spec["ticket"]
    now_utc = spec["now_utc"]
    mg.require_gate3_authorization(ticket, expected_ticket_sha256)
    raw_policy_sha = hashlib.sha256(_read_policy_bytes(spec, repo_root)).hexdigest()
    _check_ticket_window(ticket, now_utc, raw_policy_sha)

    # 4. Prereg committed bytes binding vs worktree bytes and ticket prereg_sha256
    prereg_sha = check_prereg_commit_binding(spec["prereg_path"], ticket, committed_prereg_bytes_fn)

    # 5. Policy chain: raw policy file sha == runtime POLICY == ticket == environment digest
    check_policy_chain(raw_policy_sha, ticket["policy_sha256"], [], spec["environment_context"].get("policy_sha256"))

    # 6. Review clearance bound to current library file bytes and committed prereg
    verify_review_clearance(spec.get("review_clearance"), expected_review_clearance_sha256, prereg_sha, repo_root=repo_root)

    # 7. Real file hash callbacks with exact tool labels (verified once upfront before any run_slot)
    env_shas = spec["environment_context"]["binary_sha256"]
    verify_files = build_real_file_verifier(spec["binary_files"], env_shas)
    try:
        verify_files("boundary_pre_dispatch", None, {})
    except ValueError as exc:
        raise CLIRefusalError(f"real binary file hash pre-verification failed: {exc}") from exc

    # 8. Fresh host and fresh environmental observations for ALL slots before first dispatch
    validate_host_freshness(spec["host"], now_utc)
    for s in spec["slots"]:
        validate_env_freshness(s["env_snapshot"], now_utc)

    # 9. No historical adoption / V3.5.1 stages / caller prior_rows
    if spec["stage"] in LEGACY_V351_STAGES:
        raise HistoricalAdoptionError(f"legacy V3.5.1 stage label {spec['stage']!r} not allowed for V3.6 CLI runner")
    if spec.get("prior_rows"):
        raise HistoricalAdoptionError("caller-supplied prior_rows/historical rows never adopted by CLI")
    if not _is_hex64(spec["calibration_ref"]):
        raise ca.PreflightError("calibration_ref must be a fresh 64-hex SHA-256")

    # 10. Single-writer custody lock, fresh empty state dir, then guarded run_slot ONLY
    state_dir = Path(spec["state_dir"])
    with SingleWriterLock(state_dir):
        non_lock = [p for p in state_dir.iterdir() if p.name != SingleWriterLock.lock_name]
        if non_lock:
            raise HistoricalAdoptionError(f"state_dir not fresh/empty at start (contains {len(non_lock)} entries) — no historical adoption or retry")

        pins0 = dict(spec["slots"][0]["variant"].get("pins") or {})
        if not pins0:
            raise ca.PreflightError("variant pins must be non-empty")
        for s in spec["slots"]:
            if (s["variant"].get("pins") or {}) != pins0:
                raise ca.PreflightError("all slots in one runner invocation must share one candidate pin map")

        row_versions = dict(pins0)
        sb = ca.GuardedSandbox(
            row_versions=row_versions, expected_binary_sha256=dict(env_shas),
            verify_binary_fn=verify_files, pick_command_fn=None,
        )
        adapter = ca.CampaignAdapter(
            host=copy.deepcopy(spec["host"]), environment_context=copy.deepcopy(spec["environment_context"]),
            sandbox=sb, collect_fn=collect_fn, allow_live_collector=False,
        )
        runner = ca.CampaignStageRunner(
            adapter, spec["stage"], spec["assigned_slugs"], state_dir,
            prior_failed_slugs=tuple(spec.get("prior_failed_slugs") or ()),
        )
        runner._c07a_cli_bound = True

        # Pre-build and validate all plans BEFORE first slot dispatch (batch consistency upfront)
        batch_plans = []
        for s in spec["slots"]:
            plan_id = f"{spec['batch_id']}-{s['slug']}-{s['offset']}"
            p = adapter.build_plan(s["variant"], plan_id, calibration_ref=spec["calibration_ref"])
            if p["recipe"].get("validation35") != raw_policy_sha:
                raise PolicyPoolingError("built plan recipe policy differs from raw policy file hash")
            if p["inputs"][s["key"]]["variant"].get("environment_digest") != adapter.environment_digest:
                raise PolicyPoolingError("built plan variant environment_digest differs from adapter")
            v3_runs.validate_plan(p)
            batch_plans.append(p)

        results = []
        stopped_early = False
        error_text = None
        for s, p in zip(spec["slots"], batch_plans):
            try:
                r = runner.run_slot(
                    s["slug"], s["offset"], plan=p, key=s["key"],
                    gate3_ticket=ticket, expected_gate3_ticket_sha256=expected_ticket_sha256,
                    env_snapshot=s["env_snapshot"], screen_obs=s["screen_obs"],
                    attempt_dir=None, now_utc=now_utc,
                )
            except Exception as exc:
                stopped_early = True
                error_text = f"{type(exc).__name__}: {exc}"
                results.append({"slug": s["slug"], "offset": s["offset"], "dispatched": False,
                                "session_passed": False, "error": error_text})
                break  # never retry and never continue to subsequent slots after an error

            results.append({
                "slug": s["slug"], "offset": s["offset"], "dispatched": r.get("dispatched", False),
                "session_passed": bool(r.get("session_passed")), "halted": bool(r.get("halted")),
                "raw_sha256": r.get("raw_sha256"),
            })
            if not r.get("dispatched") or not r.get("session_passed") or r.get("halted"):
                stopped_early = True
                error_text = r.get("error") or r.get("reason") or "slot failed or halted (no retry, remaining slots stopped)"
                break

        return {
            "boundary": "C07A-review-gated-execution-boundary",
            "results": results,
            "stopped_early": stopped_early,
            "error": error_text,
            "collector_origin": spec.get("collector_origin", "caller_injected_unclassified"),
            "live_execution_authorized_by_cli": False,
            "genuine_live_measurements_taken": 0,
            "genuine_candidates_declared_timing_ready": 0,
            "runner": runner,  # in-memory handles for programmatic grade_checked (never emitted by main)
            "adapter": adapter,
        }


# ---------------------------------------------------------------------------
# CLI entrypoint: `validate` (offline report) and `execute` (always refuses in main)
# ---------------------------------------------------------------------------
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="campaign_cli", description="Default-off V3.6 offline readiness & review-gated boundary")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_val = sub.add_parser("validate", help="Offline validation/readiness JSON only (never runs slots)")
    p_val.add_argument("--spec-json", required=True)
    p_val.add_argument("--ticket-json", default=None)
    p_val.add_argument("--ticket-pin-sha256", default=None)
    p_val.add_argument("--clearance-json", default=None)
    p_val.add_argument("--expected-review-clearance-sha256", default=None)
    p_val.add_argument("--now-utc", default=None)
    p_val.add_argument("--out", default=None)

    p_exec = sub.add_parser("execute", help="Command-line execute is never collector-bound and always refuses")
    p_exec.add_argument("--spec-json", default=None)
    p_exec.add_argument("--ticket-pin-sha256", default=None)
    p_exec.add_argument("--out", default=None)

    args = parser.parse_args(argv)
    if args.cmd == "execute":
        payload = {
            "error": "LiveExecutionNotBoundError: CLI main never binds a collector from command line; review-gated execution requires programmatic external reviewed runner and explicit Gate-3 authorization",
            "live_execution_ready": False,
            "live_execution_authorized": False,
            "run_slot_calls": 0,
            "genuine_live_measurements_taken": 0,
        }
        text = json.dumps(payload, indent=2)
        if getattr(args, "out", None):
            Path(args.out).write_text(text + "\n", encoding="utf-8")
        print(text)
        return 3

    # validate
    try:
        spec = json.loads(Path(args.spec_json).read_text(encoding="utf-8-sig"))
        if args.ticket_json:
            spec["ticket"] = json.loads(Path(args.ticket_json).read_text(encoding="utf-8-sig"))
        if args.clearance_json:
            spec["review_clearance"] = json.loads(Path(args.clearance_json).read_text(encoding="utf-8-sig"))
        if args.now_utc:
            spec["now_utc"] = args.now_utc
        # main intentionally has NO committed-git-blob reader (no subprocess) -> prereg check fails closed unless caller
        # programmatically supplies committed bytes. That is intentional: offline readiness reports the blocker honestly.
        report = validate_readiness(
            spec, committed_prereg_bytes_fn=None,
            expected_ticket_sha256=args.ticket_pin_sha256,
            expected_review_clearance_sha256=args.expected_review_clearance_sha256,
        )
        text = json.dumps(report, indent=2, ensure_ascii=False, sort_keys=True)
        if args.out:
            Path(args.out).write_text(text + "\n", encoding="utf-8")
        print(text)
        return 0
    except Exception as exc:
        err = json.dumps({"error": f"{type(exc).__name__}: {exc}", "live_execution_ready": False}, indent=2)
        print(err, file=sys.stderr)
        return 2
