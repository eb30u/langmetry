"""V3.6 outer measurement safeguards (pure stdlib, side-effect-free on import).

Scope and boundaries (C05+D03 scoped implementation from C01/C03 evidence):
- Wraps an EXISTING runner from outside via dependency-injected callables. It is NOT a new
  benchmark engine, never imports collector/grader modules, and never executes processes,
  sleeps, samples clocks or runs probes by itself.
- Frozen collector 3.4.0 and admission policy 3.5.0 (`validation35.py`) are preserved unchanged.
  These rules supplement measurement admissibility and orchestration custody at Gate 3.
- NO real measurement path is enabled by this module. Any caller-supplied collector callable
  passed through `collect_under_gate3` requires a Gate-3 ticket pre-pinned by external hash.

Draft methodology: `docs/v36/PREREGISTRATION.md` (DRAFT ONLY until Gate 3 freeze).
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
import re
import statistics
import traceback
from pathlib import Path
from typing import Any, Callable

GUARD_VERSION = "1.0.0"
LEDGER_SCHEMA = "polycalc.measurement_guard.ledger/1"
STAGE_SCHEMA = "polycalc.measurement_guard.stage_guard/1"
DEFAULT_OFFSETS = (0, 2, 4)
DEFAULT_MAX_LOAD_PERCENT = 10.0
DEFAULT_MIN_RAM_BYTES = 512 * 1024**2
DEFAULT_MAX_CLOCK_FAILURE_SLUGS = 1  # halt when distinct clock-failing slugs > 1

HEX64_RE = re.compile(r"^[0-9a-f]{64}$")

COMPETING_CMD_RE = re.compile(
    r"(bench\.py|benchmarks\.v3|benchmarks\.v2|benchmarks\.v351|run_stage\.py|"
    r"screen\.py|verify_v35\.py|hyperfine|criterion|geekbench|pilot\.py|runs\.execute)",
    flags=re.I,
)

REQUIRED_ENV_HOST_FIELDS = (
    "host_fingerprint", "system", "release", "cpu_model", "cpu_count",
    "cpu_count_physical", "total_ram_bytes", "power_plan", "python_version", "psutil_version",
)

# Exact normalized numeric version token (matches A05 normalize_version group output and runs.tool_version).
PURE_VERSION_RE = re.compile(r"^\d+(?:\.\d+){1,3}(?:_\d+)?$")

EXEC_METHOD_ADAPTERS = {
    "windows-native": {"windows-native"},
    "wsl2": {"wsl2", "wsl-unknown"},
    "linux-native": {"linux-native"},
    "container-linux": {"linux-native", "linux-unknown"},
    "vm-windows": {"windows-vm"},
    "vm-linux": {"linux-vm"},
}

HOST_CONTINUITY_FIELDS = (
    "boot_time_epoch", "cpu_model", "cpu_count", "cpu_count_physical",
    "total_ram_bytes", "power_plan", "python_version",
)

GATE3_TICKET_FIELDS = (
    "gate", "timing_authorized", "exclusive_host_window", "prereg_sha256",
    "policy_sha256", "owner_approval", "window_start_utc", "window_end_utc",
)


class GuardError(RuntimeError):
    """Base error for outer measurement guard refusals."""


class Gate3AuthorizationError(GuardError):
    """Raised when a live/Gate-3-gated operation lacks a valid pre-pinned Gate-3 ticket."""


class CustodyError(GuardError):
    """Raised on duplicate/overwritten evidence, slot re-attempt or ledger/raw tampering."""


# ---------------------------------------------------------------------------
# Canonical hashing helpers
# ---------------------------------------------------------------------------
def _canonical_bytes(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")


def _sha256_obj(obj: Any) -> str:
    return hashlib.sha256(_canonical_bytes(obj)).hexdigest()


def _is_hex64(value: Any) -> bool:
    return isinstance(value, str) and HEX64_RE.fullmatch(value) is not None


# ---------------------------------------------------------------------------
# Gate 3 ticket gate (no live collector wired into this module)
# ---------------------------------------------------------------------------
def compute_gate3_ticket_sha256(ticket: dict) -> str:
    return _sha256_obj({k: ticket.get(k) for k in GATE3_TICKET_FIELDS})


def make_gate3_ticket(prereg_sha256: str, policy_sha256: str, owner_approval: str,
                      window_start_utc: str, window_end_utc: str) -> dict:
    """Build a well-formed Gate-3 ticket record (pure data helper; authority comes from pinning its hash)."""
    ticket = {
        "gate": "G3",
        "timing_authorized": True,
        "exclusive_host_window": True,
        "prereg_sha256": prereg_sha256,
        "policy_sha256": policy_sha256,
        "owner_approval": owner_approval,
        "window_start_utc": window_start_utc,
        "window_end_utc": window_end_utc,
    }
    ticket["ticket_sha256"] = compute_gate3_ticket_sha256(ticket)
    return ticket


def verify_gate3_ticket(ticket: dict | None, expected_ticket_sha256: str | None) -> bool:
    if not isinstance(ticket, dict) or not _is_hex64(expected_ticket_sha256):
        return False
    if ticket.get("ticket_sha256") != expected_ticket_sha256:
        return False
    if compute_gate3_ticket_sha256(ticket) != expected_ticket_sha256:
        return False
    if ticket.get("gate") != "G3" or ticket.get("timing_authorized") is not True or ticket.get("exclusive_host_window") is not True:
        return False
    if not _is_hex64(ticket.get("prereg_sha256")) or not _is_hex64(ticket.get("policy_sha256")):
        return False
    if not isinstance(ticket.get("owner_approval"), str) or not ticket["owner_approval"].strip():
        return False
    return bool(ticket.get("window_start_utc") and ticket.get("window_end_utc"))


def require_gate3_authorization(ticket: dict | None, expected_ticket_sha256: str | None) -> None:
    if not verify_gate3_ticket(ticket, expected_ticket_sha256):
        raise Gate3AuthorizationError("Gate 3 timing authorization ticket missing, invalid or not pre-pinned")


def collect_under_gate3(collect_fn: Callable, ticket: dict | None, expected_ticket_sha256: str | None,
                        *args, **kwargs):
    """Invoke an explicitly supplied collector ONLY after Gate-3 verification. Never binds a live collector itself."""
    require_gate3_authorization(ticket, expected_ticket_sha256)
    return collect_fn(*args, **kwargs)


# ---------------------------------------------------------------------------
# Environment and host continuity gates (pure evaluation of supplied samples)
# ---------------------------------------------------------------------------
def evaluate_env_snapshot(processes=(), allowed_pids=(), cpu_window_samples=None,
                          ram_available_bytes=None, settle_used=False,
                          max_load_percent: float = DEFAULT_MAX_LOAD_PERCENT,
                          min_ram_bytes: int = DEFAULT_MIN_RAM_BYTES) -> dict:
    allowed = set(allowed_pids or ())
    samples = list(cpu_window_samples) if cpu_window_samples is not None else []
    if not samples:
        return {"action": "halt", "reason": "CPU load samples missing (fail closed)", "competing": [], "load_median": None}
    if ram_available_bytes is None:
        return {"action": "halt", "reason": "RAM available reading missing (fail closed)", "competing": [],
                "load_median": float(statistics.median(samples))}
    med = float(statistics.median(samples))
    if ram_available_bytes < min_ram_bytes:
        return {"action": "halt", "reason": "available RAM below minimum threshold", "competing": [], "load_median": med}

    competing = []
    for p in processes or ():
        if p.get("pid") in allowed:
            continue
        cmd = " ".join(str(x) for x in (p.get("cmdline") or []))
        name = str(p.get("name") or "")
        if COMPETING_CMD_RE.search(cmd + " " + name):
            competing.append({"pid": p.get("pid"), "name": name, "cmdline": cmd})
    if competing:
        return {"action": "halt", "reason": "competing measurement or campaign workload detected",
                "competing": competing, "load_median": med}
    if med > max_load_percent:
        return {
            "action": "halt" if settle_used else "settle_then_recheck",
            "reason": f"windowed median load {med:.2f}% exceeds {max_load_percent:.2f}%",
            "competing": [], "load_median": med,
        }
    return {"action": "pass", "reason": "ok", "competing": [], "load_median": med}


def check_host_continuity(recorded: dict, current: dict) -> tuple[bool, list[str]]:
    reasons = []
    for field in HOST_CONTINUITY_FIELDS:
        rv = (recorded or {}).get(field)
        cv = (current or {}).get(field)
        if rv is None or cv is None:
            reasons.append(f"missing field {field} (fail closed)")
        elif rv != cv:
            reasons.append(f"{field} changed: {rv!r} != {cv!r}")
    return (not reasons, reasons)


# ---------------------------------------------------------------------------
# Per-session gates and explicit nonpersistent treatment
# ---------------------------------------------------------------------------
def evaluate_session_gate(outcome: dict, expected_environment_digest: str | None = None) -> dict:
    """Fail-closed per-session outer admission/stop predicate (policy 3.5.0 'Stop for ... failed clock').

    Note: frozen grader applies clock only to TIMED metric grades; the V3.6 outer session gate
    treats clock is not True (including None/missing) as session failure per D03 §7 and policy line 9.
    """
    o = outcome or {}
    reasons = []
    if o.get("raw_saved") is not True:
        reasons.append("raw evidence not confirmed saved")
    if not _is_hex64(o.get("raw_sha256")):
        reasons.append("raw sha256 missing or invalid")
    if o.get("validate_ok") is not True:
        reasons.append("frozen validate_record/pair validation not confirmed ok")
    if o.get("row_error"):
        reasons.append("row error present")
    if o.get("pair_error"):
        reasons.append("pair/replay error present")
    if o.get("valid") is not True:
        reasons.append("session valid flag is not True (None/missing fail closed)")
    if o.get("clock") is not True:
        reasons.append("clock admissibility is not True (None/missing fail closed)")
    if o.get("calibration_failed"):
        reasons.append("calibration_failed marker set (session fails and counts toward multi-slug clock halt)")
    if o.get("provenance_ok") is not True:
        reasons.append("tool provenance/pin verification not confirmed True")

    t = o.get("throttled")
    if t is not None and (type(t) is not int or t not in (0, 1)):
        reasons.append("invalid throttled field value")
    warnings_list = o.get("warnings") or o.get("timing_warnings") or []
    throttle_event = (t == 1) or ("throttling" in warnings_list)
    if throttle_event:
        reasons.append("throttling event observed")

    if expected_environment_digest is not None and o.get("environment_digest") != expected_environment_digest:
        reasons.append("environment_digest mismatch with declared cohort digest")

    return {"passed": not reasons, "reasons": reasons, "throttle_event": throttle_event}


def evaluate_persistent_capability(row: dict, replay_row: dict | None = None, expect_persistent: bool = True) -> dict:
    """Classify persistent presence across timing and replay without silently hiding asymmetry."""
    rep = replay_row if replay_row is not None else (row.get("resource") or {})
    has_t = "series" in row
    has_r = "series" in rep
    reason_t = "persistent_reason" in row and row["persistent_reason"] is not None
    reason_r = "persistent_reason" in rep and rep["persistent_reason"] is not None

    if (has_t and reason_t) or (has_r and reason_r):
        return {
            "classification": "malformed_persistent_state_conflict", "expected": expect_persistent,
            "persistent_ms_unsupported_expected": False, "session_failure": True,
            "reason": "both series and persistent_reason present in the same record (inconsistent half-state)",
        }

    def result(cls_name, expected, unsupported, failure, why):
        return {
            "classification": cls_name, "expected": expected,
            "persistent_ms_unsupported_expected": unsupported,
            "session_failure": failure, "reason": why,
        }

    if has_t and has_r:
        if expect_persistent:
            return result("paired_persistent_present", True, False, False, "persistent series present in both passes")
        return result("unexpected_persistent_present", False, False, True,
                      "persistent series present in both passes but predeclared nonpersistent (capability mismatch)")
    if has_t != has_r:
        which = "timing-only" if has_t else "replay-only"
        return result("asymmetric_nonpersistent_failure", expect_persistent, False, True,
                      f"persistent series present in {which} pass only (asymmetric nonpersistent)")
    if reason_t and reason_r:
        if not expect_persistent:
            return result("expected_nonpersistent", False, True, False,
                          "both passes nonpersistent with recorded reason (persistent_ms Unsupported, other metrics unaffected)")
        return result("persistent_expected_but_missing", True, False, True,
                      "persistent declared supported/expected but both passes recorded persistent_reason")
    return result("missing_persistent_evidence_unclassified", expect_persistent, False, True,
                  "no series and missing persistent_reason in one or both passes (fail closed)")


def evaluate_untimed_determinism(screen_obs: dict) -> dict:
    """Pure adjudicator for pre-collected untimed repeat CLI outputs (never runs probes itself)."""
    s = screen_obs or {}
    outs = s.get("cli_outputs")
    codes = s.get("cli_codes")
    errs = s.get("cli_stderrs")
    psupp = bool(s.get("persistent_supported"))
    reasons = []
    if not isinstance(outs, list) or len(outs) < 2 or not isinstance(codes, list) or len(codes) != len(outs) \
            or not isinstance(errs, list) or len(errs) != len(outs):
        return {
            "stdout_byte_stable": False, "protocol_clean": False,
            "eligible_for_paired_replay": False, "persistent_supported": psupp,
            "reasons": ["malformed or fewer than 2 repeat CLI observations (fail closed)"],
        }
    all_str = all(isinstance(x, str) for x in outs)
    byte_stable = bool(all_str and len(set(outs)) == 1)
    protocol_clean = all(type(c) is int and c == 0 for c in codes) and all(isinstance(e, str) and e == "" for e in errs)
    if not all_str:
        reasons.append("cli_outputs contains non-string elements (fail closed without TypeError)")
    elif not byte_stable:
        reasons.append("non-deterministic stdout bytes across identical fresh CLI calls (replay byte check failed)")
    if not protocol_clean:
        reasons.append("CLI repeat returncode/stderr not clean")
    if not psupp:
        reasons.append("persistent line protocol unsupported (eligible for non-persistent metrics; persistent_ms Unsupported)")
    return {
        "stdout_byte_stable": byte_stable, "protocol_clean": protocol_clean,
        "eligible_for_paired_replay": byte_stable and protocol_clean,
        "persistent_supported": psupp, "reasons": reasons,
    }


# ---------------------------------------------------------------------------
# Provenance and cohort environment digest
# ---------------------------------------------------------------------------
def _good_version_str(v: Any) -> bool:
    """Strict pure normalized numeric version (e.g. '1.28.0', '2.0', '1.8.0_392'); rejects 'build-1'/banners."""
    return isinstance(v, str) and len(v) <= 64 and PURE_VERSION_RE.fullmatch(v) is not None


def check_verified_versions_present(versions_map: dict, required_tools) -> tuple[bool, str]:
    for t in required_tools or ():
        v = (versions_map or {}).get(t)
        if not _good_version_str(v):
            return False, f"missing or degenerate verified version for {t}: {v!r}"
    return True, "ok"


def canonical_row_version_map(provenance_results: list[dict]) -> dict:
    out = {}
    for p in provenance_results or ():
        if not isinstance(p, dict) or p.get("ok") is not True or not isinstance(p.get("tool_id"), str) \
                or not p["tool_id"] or not _good_version_str(p.get("row_version_string")):
            raise GuardError(f"invalid or unverified provenance entry cannot populate row versions: {p!r}")
        if p["tool_id"] in out:
            raise GuardError(f"duplicate provenance tool_id refused: {p['tool_id']}")
        out[p["tool_id"]] = p["row_version_string"]
    if not out:
        raise GuardError("empty provenance results cannot populate verified row versions")
    return out


def compute_environment_digest(host: dict, measurement_adapter: str, execution_method: str,
                               sandbox_name: str, verified_versions: dict, binary_sha256: dict,
                               policy_sha256: str, collector_version: str, engine_version: str) -> str:
    missing = [k for k in REQUIRED_ENV_HOST_FIELDS if (host or {}).get(k) is None or (host or {}).get(k) == ""]
    if missing:
        raise ValueError(f"incomplete environment provenance fields: {missing}")
    for count_field in ("cpu_count", "cpu_count_physical"):
        cv = host.get(count_field)
        if type(cv) is not int or cv <= 0:
            raise ValueError(f"{count_field} must be a positive integer (got {cv!r})")
    if execution_method not in EXEC_METHOD_ADAPTERS:
        raise ValueError(f"unknown execution_method {execution_method!r}")
    if measurement_adapter not in EXEC_METHOD_ADAPTERS[execution_method]:
        raise ValueError(f"execution_method {execution_method} inconsistent with adapter {measurement_adapter}")
    if execution_method.startswith(("vm-", "container-")):
        if not sandbox_name or sandbox_name in ("temporary-directory", "local-copy"):
            raise ValueError("VM/container execution_method requires non-temporary-directory sandbox isolation")
        if execution_method.startswith("container-") and "container" not in sandbox_name.lower():
            raise ValueError("container execution_method requires container-labelled sandbox")
        if execution_method.startswith("vm-") and "vm" not in sandbox_name.lower():
            raise ValueError("vm execution_method requires vm-labelled sandbox")
    if not verified_versions:
        raise ValueError("verified_versions must be a non-empty mapping")
    ok, why = check_verified_versions_present(verified_versions, list(verified_versions.keys()))
    if not ok:
        raise ValueError(why)
    if not isinstance(binary_sha256, dict) or not binary_sha256 or not all(_is_hex64(v) for v in binary_sha256.values()):
        raise ValueError("binary_sha256 must be a non-empty mapping of 64-hex digests")
    if not _is_hex64(policy_sha256):
        raise ValueError("policy_sha256 must be 64 hex characters")

    payload = {
        "host": {k: host.get(k) for k in (*REQUIRED_ENV_HOST_FIELDS, "architecture", "os_version", "virtualization")},
        "measurement_adapter": measurement_adapter,
        "execution_method": execution_method,
        "sandbox_name": sandbox_name,
        "verified_versions": dict(sorted(verified_versions.items())),
        "binary_sha256": dict(sorted(binary_sha256.items())),
        "policy_sha256": policy_sha256,
        "collector_version": collector_version,
        "engine_version": engine_version,
    }
    return _sha256_obj(payload)


def bind_cohort_to_variant(variant: dict, environment_digest: str) -> dict:
    """Embed digest into variant so frozen validation35 cohort (hashing inputs[k]) binds to it."""
    if not _is_hex64(environment_digest):
        raise ValueError("environment_digest must be 64 lowercase hex characters")
    v = copy.deepcopy(variant)
    v["environment_digest"] = environment_digest
    return v


def validate_cohort_consistency(session_metas: list[dict]) -> tuple[bool, str]:
    """Pre-grade outer cohort check: both environment_digest AND frozen sess['cohort'] must be uniform."""
    if not isinstance(session_metas, list) or not session_metas:
        return False, "empty session list"
    for m in session_metas:
        if not isinstance(m, dict) or not _is_hex64(m.get("environment_digest")) or not _is_hex64(m.get("cohort")):
            return False, "session missing 64-hex environment_digest or frozen cohort"
        tv = m.get("tool_versions")
        if not isinstance(tv, dict) or not tv or not check_verified_versions_present(tv, tv.keys())[0]:
            return False, "session tool_versions missing or degenerate"
    if len({m["environment_digest"] for m in session_metas}) > 1:
        return False, "mixed environment_digest across sessions"
    if len({m["cohort"] for m in session_metas}) > 1:
        return False, "mixed frozen validation35 cohort across sessions"
    return True, "ok"


# ---------------------------------------------------------------------------
# Pre-existing rows and selection rules
# ---------------------------------------------------------------------------
def classify_preexisting_rows(rows: list[dict]) -> dict:
    """Non-destructive classification of existing index/ledger rows for safe outer restart.

    Never deletes or schedules recollection of any pre-existing row. Failed/invalid, raw-present
    unindexed, orphan plan-only and stale-running slots are all blocked from automatic rerun.
    """
    counts = {
        "complete_valid": 0, "failed_or_invalid": 0, "raw_present_unindexed": 0,
        "orphan_plan_only": 0, "stale_running_no_raw": 0, "unrecognized": 0,
    }
    items = []
    failed_slugs = set()
    blocked_keys = set()
    completed_keys = set()

    for r in rows or ():
        slug, stg, off = r.get("slug"), r.get("stage"), r.get("offset")
        status = r.get("status")
        key = f"{slug}|{stg}|{off}"
        if status == "failed" or r.get("valid") is False or r.get("clock") is False:
            cls_name, action, reason = "failed_or_invalid", "block_no_retry", "recorded failed or invalid/clock-failed attempt (preserved, never retried)"
            counts["failed_or_invalid"] += 1
            failed_slugs.add(slug)
            blocked_keys.add(key)
        elif status == "complete" and r.get("valid") is True and r.get("clock") is True:
            cls_name, action, reason = "complete_valid", "skip_completed_no_remeasure", "complete valid clock-ok session (never re-measure)"
            counts["complete_valid"] += 1
            completed_keys.add(key)
        elif r.get("raw_present") is True or r.get("has_raw_record") is True:
            cls_name, action, reason = "raw_present_unindexed", "hold_never_recollect_preserve_raw", "raw record exists on disk without complete-valid index entry (never recollect)"
            counts["raw_present_unindexed"] += 1
            blocked_keys.add(key)
        elif status == "running":
            cls_name, action, reason = "stale_running_no_raw", "hold_requires_operator_decision_no_rerun", "stale running status without raw record (interrupted attempt; fail closed)"
            counts["stale_running_no_raw"] += 1
            blocked_keys.add(key)
        elif r.get("orphan_folder") is True or r.get("has_plan_json") is True:
            cls_name, action, reason = "orphan_plan_only", "preserve_orphan_block_auto_rerun", "orphan plan folder with no saved raw row (preserve on disk; block auto-rerun)"
            counts["orphan_plan_only"] += 1
            blocked_keys.add(key)
        else:
            cls_name, action, reason = "unrecognized", "hold_unrecognized_no_rerun", "unrecognized pre-existing row shape (fail closed: no auto-rerun)"
            counts["unrecognized"] += 1
            blocked_keys.add(key)

        items.append({"slug": slug, "stage": stg, "offset": off, "classification": cls_name, "action": action, "reason": reason})

    return {
        "counts": counts, "items": items,
        "failed_slugs": sorted(failed_slugs),
        "blocked_slot_keys": sorted(blocked_keys),
        "completed_slot_keys": sorted(completed_keys),
    }


def select_assigned_stage_sessions(index_records: list[dict], slug: str, assigned_stage: str,
                                   offsets=DEFAULT_OFFSETS) -> list[dict]:
    """Select only assigned stage offsets with no failed/invalid/clock-failed record on that slot."""
    out = []
    for off in offsets:
        recs = [
            (i, r) for i, r in enumerate(index_records or ())
            if r.get("slug") == slug and r.get("stage") == assigned_stage and r.get("offset") == off
        ]
        recs.sort(key=lambda t: (t[1].get("seq") if isinstance(t[1].get("seq"), int) else 0, t[0]))
        bad = any(
            r.get("status") != "complete" or r.get("valid") is not True or r.get("clock") is not True
            for _, r in recs
        )
        if bad or not recs:
            continue
        chosen = next((r for _, r in recs if "session" in r), None)
        if chosen is not None:
            out.append(chosen["session"])
    return out


# ---------------------------------------------------------------------------
# Append-only, tamper-evident attempt ledger
# ---------------------------------------------------------------------------
class AttemptLedger:
    """Append-only ledger with UNKEYED SHA-256 integrity hashes (not keyed/authenticated).

    Hashes detect accidental corruption, partial writes and edits that do not recompute hashes.
    An actor with local filesystem write authority who rewrites all fields and recomputes all hashes
    produces self-consistent state; unkeyed digests are NOT tamper-proof against such actors and are
    NOT cryptographic signatures. Anchor externally (operator-held log digest / signed commit) if needed.
    """

    def __init__(self):
        self.records: list[dict] = []

    @staticmethod
    def _record_hash(entry: dict) -> str:
        return _sha256_obj({k: v for k, v in entry.items() if k != "record_sha256"})

    def append(self, record: dict) -> dict:
        if not isinstance(record, dict):
            raise CustodyError("attempt ledger record must be a dict")
        entry = copy.deepcopy(dict(record))
        aid = entry.get("attempt_id")
        if aid is None:
            aid = _sha256_obj(entry)
            entry["attempt_id"] = aid
        if not isinstance(aid, str) or not aid:
            raise CustodyError("attempt_id must be a non-empty string")
        if any(r.get("attempt_id") == aid for r in self.records):
            raise CustodyError(f"duplicate attempt_id refused (append-only ledger): {aid}")
        entry["record_sha256"] = self._record_hash(entry)
        self.records.append(entry)
        return copy.deepcopy(entry)

    def verify_integrity(self) -> tuple[bool, str]:
        seen = set()
        for r in self.records:
            aid = r.get("attempt_id")
            if aid in seen:
                return False, f"duplicate attempt_id {aid}"
            seen.add(aid)
            if r.get("record_sha256") != self._record_hash(r):
                return False, f"record hash mismatch for attempt_id {aid}"
        return True, "ok"

    def to_dict(self) -> dict:
        recs = copy.deepcopy(self.records)
        return {"schema": LEDGER_SCHEMA, "records": recs, "ledger_sha256": _sha256_obj(recs)}

    @classmethod
    def from_dict(cls, data: dict) -> "AttemptLedger":
        if not isinstance(data, dict) or data.get("schema") != LEDGER_SCHEMA or not isinstance(data.get("records"), list):
            raise CustodyError("invalid ledger schema")
        recs = data["records"]
        if data.get("ledger_sha256") != _sha256_obj(recs):
            raise CustodyError("ledger_sha256 mismatch (tampered ledger)")
        obj = cls()
        obj.records = copy.deepcopy(recs)
        ok, why = obj.verify_integrity()
        if not ok:
            raise CustodyError(why)
        return obj


# ---------------------------------------------------------------------------
# Operator release records (real content-hash verification)
# ---------------------------------------------------------------------------
def _release_payload(release: dict) -> dict:
    return {k: release.get(k) for k in ("halt_id", "decision", "operator", "timestamp_utc")}


def make_operator_release(halt_id: str, decision: str, operator: str, timestamp_utc: str) -> dict:
    rel = {"halt_id": halt_id, "decision": decision, "operator": operator, "timestamp_utc": timestamp_utc}
    rel["decision_sha256"] = _sha256_obj(_release_payload(rel))
    return rel


def verify_operator_release(release: Any, expected_halt_id: str) -> bool:
    if not isinstance(release, dict) or release.get("halt_id") != expected_halt_id:
        return False
    if not isinstance(release.get("decision"), str) or not release["decision"].strip():
        return False
    if not isinstance(release.get("operator"), str) or not release["operator"].strip():
        return False
    if not isinstance(release.get("timestamp_utc"), str) or not release["timestamp_utc"].strip():
        return False
    return _is_hex64(release.get("decision_sha256")) and release["decision_sha256"] == _sha256_obj(_release_payload(release))


# ---------------------------------------------------------------------------
# StageGuard: fail-closed halts/restarts, per-slug stops, cross-stage no-repeat
# ---------------------------------------------------------------------------
class StageGuard:
    def __init__(self, stage: str, cohort_environment_digest: str | None = None, assigned_slugs=(),
                 offsets=DEFAULT_OFFSETS, prior_rows=(), prior_failed_slugs=(), prior_halt_flag=None,
                 max_clock_failure_slugs: int = DEFAULT_MAX_CLOCK_FAILURE_SLUGS):
        self.stage = stage
        self.cohort_environment_digest = cohort_environment_digest
        self.assigned_slugs = set(assigned_slugs or ())
        self.offsets = tuple(offsets)
        self.max_clock_failure_slugs = max_clock_failure_slugs
        self.ledger = AttemptLedger()
        self.failed_slugs = set(prior_failed_slugs or ())
        self.clock_failed_slugs: set[str] = set()
        self.releases: list[dict] = []
        self.halted = False
        self.halt_flag = copy.deepcopy(prior_halt_flag) if prior_halt_flag else None
        self._attempted_slots: set[tuple] = set()     # (slug, offset) already attempted/blocked in this stage
        self._completed_slots: set[tuple] = set()     # (slug, offset) complete-valid anywhere (no repetition)

        pre = classify_preexisting_rows(list(prior_rows or ()))
        self.failed_slugs.update(pre["failed_slugs"])
        for it in pre["items"]:
            if it["classification"] == "complete_valid":
                self._completed_slots.add((it["slug"], it["offset"]))
            else:
                # Non-complete pre-existing slots for THIS stage are blocked; failed_slugs global via failed_slugs set
                if it["stage"] == self.stage or it["stage"] is None:
                    self._attempted_slots.add((it["slug"], it["offset"]))

    def _is_halted(self) -> bool:
        return self.halted or self.halt_flag is not None

    def _trigger_halt(self, reason: str) -> None:
        if self._is_halted():
            return
        self.halted = True
        hid = _sha256_obj({"stage": self.stage, "reason": reason, "n_attempts": len(self.ledger.records), "n_releases": len(self.releases)})[:32]
        self.halt_flag = {
            "halt_id": hid, "stage": self.stage, "reason": reason,
            "attempts_recorded": len(self.ledger.records), "operator_decision_required": True,
        }

    def should_run(self, slug: str, offset: int) -> tuple[bool, str]:
        if self._is_halted():
            return False, "stage halted or unresolved prior halt_flag (operator release required)"
        if slug not in self.assigned_slugs:
            return False, "slug not in predeclared assigned_slugs"
        if offset not in self.offsets:
            return False, "offset not in predeclared offsets"
        if slug in self.failed_slugs:
            return False, "slug failed in cohort (never retried in this or later stages)"
        if (slug, offset) in self._completed_slots:
            return False, "slot already has complete-valid session (no repetition)"
        if (slug, offset) in self._attempted_slots:
            return False, "slot already attempted or blocked from pre-existing row"
        return True, "ok"

    def record_attempt(self, slug: str, offset: int, outcome: dict, attempt_id: str | None = None) -> dict:
        if (slug, offset) in self._attempted_slots or (slug, offset) in self._completed_slots:
            raise CustodyError(f"slot already attempted/blocked; refusing duplicate record for ({slug}, {offset})")
        rec = copy.deepcopy(dict(outcome or {}))
        rec.update(slug=slug, offset=offset, stage=self.stage)
        if attempt_id is not None:
            rec["attempt_id"] = attempt_id
        self.ledger.append(rec)  # deep-copies and enforces unique attempt_id; raises before mutating sets on failure
        self._attempted_slots.add((slug, offset))

        gate = evaluate_session_gate(outcome, expected_environment_digest=self.cohort_environment_digest)
        if not gate["passed"]:
            self.failed_slugs.add(slug)
        if outcome.get("clock") is False or outcome.get("calibration_failed"):
            self.clock_failed_slugs.add(slug)

        if gate["throttle_event"]:
            self._trigger_halt("observed thermal/throttle event")
        if outcome.get("env_gate_action") == "halt":
            self._trigger_halt("environment gate returned halt")
        if outcome.get("custody_failed") is True:
            self._trigger_halt("evidence custody failure")
        if len(self.clock_failed_slugs) > self.max_clock_failure_slugs:
            self._trigger_halt("clock/calibration failure in more than one independent language session in stage")

        return {
            "slot_failed": not gate["passed"],
            "gate_reasons": gate["reasons"],
            "slug_failed": slug in self.failed_slugs,
            "shared_halt": self._is_halted(),
            "halt_reason": self.halt_flag["reason"] if self.halt_flag else None,
        }

    def can_start_or_resume(self, operator_release=None) -> tuple[bool, str]:
        if not self._is_halted():
            return True, "ok"
        if verify_operator_release(operator_release, self.halt_flag.get("halt_id")):
            return True, "valid operator release matches unresolved halt_id"
        return False, "unresolved halt requires valid operator release with matching halt_id and verified decision_sha256"

    def release_halt(self, release) -> bool:
        ok, _ = self.can_start_or_resume(release)
        if not ok or self.halt_flag is None:
            return False
        self.releases.append(copy.deepcopy(release))
        self.halted = False
        self.halt_flag = None
        return True

    def to_dict(self) -> dict:
        d = {
            "schema": STAGE_SCHEMA,
            "stage": self.stage,
            "cohort_environment_digest": self.cohort_environment_digest,
            "assigned_slugs": sorted(self.assigned_slugs),
            "offsets": list(self.offsets),
            "max_clock_failure_slugs": self.max_clock_failure_slugs,
            "ledger": self.ledger.to_dict(),
            "releases": copy.deepcopy(self.releases),
            "failed_slugs": sorted(self.failed_slugs),
            "clock_failed_slugs": sorted(self.clock_failed_slugs),
            "halted": self.halted,
            "halt_flag": copy.deepcopy(self.halt_flag),
            "attempted_slots": sorted(list(x) for x in self._attempted_slots),
            "completed_slots": sorted(list(x) for x in self._completed_slots),
        }
        d["state_sha256"] = _sha256_obj(d)
        return d

    @classmethod
    def from_dict(cls, data: dict) -> "StageGuard":
        if not isinstance(data, dict) or data.get("schema") != STAGE_SCHEMA:
            raise CustodyError("invalid StageGuard state schema")
        body = {k: v for k, v in data.items() if k != "state_sha256"}
        if data.get("state_sha256") != _sha256_obj(body):
            raise CustodyError("StageGuard state_sha256 mismatch (tampered persisted halt/guard state)")
        obj = cls(
            stage=data["stage"],
            cohort_environment_digest=data.get("cohort_environment_digest"),
            assigned_slugs=data.get("assigned_slugs") or (),
            offsets=tuple(data.get("offsets") or DEFAULT_OFFSETS),
            max_clock_failure_slugs=data.get("max_clock_failure_slugs", DEFAULT_MAX_CLOCK_FAILURE_SLUGS),
        )
        obj.ledger = AttemptLedger.from_dict(data["ledger"])
        obj.releases = copy.deepcopy(data["releases"])
        obj.failed_slugs = set(data["failed_slugs"])
        obj.clock_failed_slugs = set(data["clock_failed_slugs"])
        obj.halted = bool(data["halted"])
        obj.halt_flag = copy.deepcopy(data["halt_flag"])
        obj._attempted_slots = {tuple(x) for x in data["attempted_slots"]}
        obj._completed_slots = {tuple(x) for x in data["completed_slots"]}
        return obj

    def save_to_file(self, path) -> None:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + ".tmp")
        tmp.write_text(json.dumps(self.to_dict(), indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
        os.replace(tmp, p)

    @classmethod
    def load_from_file(cls, path) -> "StageGuard":
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))


# ---------------------------------------------------------------------------
# Raw evidence custody wrapper (persist BEFORE validation; never recollect)
# ---------------------------------------------------------------------------
def run_custodied_attempt(attempt_dir, collect_fn: Callable, validate_fn: Callable) -> dict:
    """Run collect_fn -> exclusive raw_record.json persist -> validate_fn with full error custody.

    Neither collect_fn nor validate_fn is defaulted to a live collector/validator by this module.
    """
    attempt_dir = Path(attempt_dir)
    raw_path = attempt_dir / "raw_record.json"
    receipt_path = attempt_dir / "attempt_receipt.json"
    resumed = False

    if raw_path.is_file():
        raw_bytes = raw_path.read_bytes()
        raw_sha = hashlib.sha256(raw_bytes).hexdigest()
        if receipt_path.is_file():
            prior_receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
            if prior_receipt.get("raw_sha256") != raw_sha:
                raise CustodyError("raw_record.json sha256 mismatch with recorded attempt receipt (tampering or corruption)")
        row = json.loads(raw_bytes.decode("utf-8"))
        resumed = True
    else:
        row = collect_fn()
        data = json.dumps(row, indent=2, sort_keys=True, ensure_ascii=False, allow_nan=False).encode("utf-8")
        attempt_dir.mkdir(parents=True, exist_ok=True)
        with open(raw_path, "xb") as fh:  # exclusive creation: never overwrite an existing raw row
            fh.write(data)
        raw_bytes = raw_path.read_bytes()
        raw_sha = hashlib.sha256(raw_bytes).hexdigest()

    val_ok = False
    val_err = None
    tb_text = ""
    try:
        ret = validate_fn(row)
        val_ok = ret is not False
        if not val_ok:
            val_err = "validate_fn returned False (validation failed)"
    except Exception as exc:  # frozen validate_record raises ValueError on pair/replay/pin failures
        val_ok = False
        val_err = f"{type(exc).__name__}: {exc}"  # full error text, NEVER truncated to 400 chars
        tb_text = traceback.format_exc()

    receipt = {
        "guard_version": GUARD_VERSION,
        "raw_saved": True,
        "raw_path": str(raw_path),
        "raw_sha256": raw_sha,
        "resumed_from_raw": resumed,
        "validate_ok": val_ok,
        "validation_error": val_err,
        "traceback": tb_text,
    }
    tmp_receipt = receipt_path.with_name(receipt_path.name + ".tmp")
    tmp_receipt.write_text(json.dumps(receipt, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp_receipt, receipt_path)
    return receipt
