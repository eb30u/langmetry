"""V3.6 campaign adapter to frozen V3 infrastructure (C06B — post-E02A repairs).

Outer adapter only: never monkeypatches frozen modules, never spawns processes, reads timers or
runs calculators/probes itself. Default mode is live-collection OFF. Every slot dispatch checks
REBOL exclusion, Gate-3 ticket (hash + frozen policy digest + active window at caller now_utc),
pre-flight untimed screen gate and environment gate BEFORE a persistent, exclusive on-disk slot
preclaim; preclaim is saved to disk before any collection so crashes/interruptions never allow
silent re-dispatch or raw recollection.

Custody writes real runs.frames-compatible layout (plan.json envelope + records/<key>.json envelope)
alongside mg raw_record.json + attempt_receipt.json, so grade_language derives sessions exclusively
from real frozen runs.frames / validation35.extract on custodied rows and verifies them against the
ledger raw_sha256 and preclaimed slot/plan hashes — never from caller-supplied session dicts.
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from benchmarks.v2 import adapters as v2_adapters, archive as v2_archive, engine as v2_engine
from benchmarks.v3 import measurement as v3_measurement, runs as v3_runs, science as v3_science, validation35
from tools.v36 import measurement_guard as mg

ADAPTER_VERSION = "2.0.0"
REPO_ROOT = Path(__file__).resolve().parents[2]
HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
STATE_SCHEMA = "polycalc.campaign_adapter.runner_state/2"

RING_UMKA_SPECS = {
    "ring": {
        "kind": "runtime", "install": "system-only", "aliases": ["ring", "ring.exe"],
        "probe": [["{exe}", "--version"]],
        "version_pattern": r"(?m)^Ring version\s+(\d+(?:\.\d+){1,3})\s*$",
    },
    "umka": {
        "kind": "runtime", "install": "system-only", "aliases": ["umka", "umka.exe"],
        "probe": [["{exe}"]], "allow_nonzero_probe": True,
        "version_pattern": r"(?m)^Umka\s+(\d+(?:\.\d+){1,3})(?:\s*\()",
    },
}


class AdapterRefusalError(RuntimeError):
    """Base adapter refusal."""


class RebolExcludedError(AdapterRefusalError):
    """Raised on any REBOL target before any probe/hash/resolve/collect callable runs."""


class LiveCollectionDisabledError(AdapterRefusalError):
    """Raised when live collection is disabled by default and no collect_fn injected."""


class CohortMismatchError(AdapterRefusalError):
    """Raised on mixed cohorts or custody/ledger/slot attribution mismatches before grade."""


class PreflightError(AdapterRefusalError):
    """Raised on pin/provenance/plan/calibration_ref preflight failure (fail closed)."""


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _canon_sha(obj: Any) -> str:
    data = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def _is_hex64(v: Any) -> bool:
    return isinstance(v, str) and HEX64_RE.fullmatch(v.lower()) is not None


def _field(obj: Any, name: str):
    return obj.get(name) if isinstance(obj, dict) else getattr(obj, name, None)


def _atomic_json_write(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, sort_keys=True, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def _exclusive_json_write(path: Path, data: dict) -> None:
    data_b = (json.dumps(data, indent=2, sort_keys=True, ensure_ascii=False, allow_nan=False) + "\n").encode("utf-8")
    with open(path, "xb") as fh:  # exclusive create: never overwrites existing file
        fh.write(data_b)


def _is_bare_cmd_token(tok: Any) -> bool:
    return isinstance(tok, str) and bool(tok) and "/" not in tok and "\\" not in tok and not tok.lower().endswith((".exe", ".bat", ".cmd"))


def _assert_safe_dir(path: Path) -> None:
    rp = Path(path).resolve()
    forbidden = [
        (REPO_ROOT / "implementations").resolve(),
        (REPO_ROOT / "work" / "v351").resolve(),
        (REPO_ROOT / "datasets").resolve(),
        (REPO_ROOT / "benchmarks" / "archive-v3").resolve(),
    ]
    for f in forbidden:
        if rp == f or rp.is_relative_to(f):
            raise ValueError(f"unsafe directory for campaign adapter state/custody: {rp}")


def _parse_iso_utc(value: Any) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("timestamp must be non-empty ISO string")
    dt = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


# ---------------------------------------------------------------------------
# REBOL exclusion (whole-batch and dict keys)
# ---------------------------------------------------------------------------
def is_rebol_target(target: Any) -> bool:
    if target is None:
        return False
    if isinstance(target, str):
        s = target.strip().lower().replace("\\", "/")
        if not s:
            return False
        parts = [p for p in s.split("/") if p]
        base = parts[-1] if parts else s
        stem = base[:-4] if base.endswith(".exe") else base
        return "rebol" in parts or base == "calc.r3" or stem.startswith("rebol") or stem == "r3"
    if isinstance(target, dict):
        for k in target:
            if isinstance(k, str) and is_rebol_target(k):
                return True
        for k in ("slug", "language", "id", "runtime", "compiler", "run", "build", "variant", "toolchain", "pins"):
            if k in target and is_rebol_target(target[k]):
                return True
        return False
    if isinstance(target, (list, tuple)):
        return any(is_rebol_target(x) for x in target)
    return False


def assert_not_rebol(target: Any, context: str = "") -> None:
    if is_rebol_target(target):
        raise RebolExcludedError(f"REBOL is excluded under incident quarantine (context={context!r}): {target!r}")


# ---------------------------------------------------------------------------
# Meta selection & fixed-point pins / preflight provenance
# ---------------------------------------------------------------------------
def select_run_argv_from_meta(meta: dict) -> list[str]:
    """Amendment 02 Windows run alternative choice (pure manifest read logic, never executes)."""
    alts = meta.get("run") or []
    if not alts:
        raise PreflightError("meta.json has no run alternatives")
    first = list(alts[0])
    tok = str(first[0])
    if tok.startswith("./") and not tok.lower().endswith((".exe", ".com", ".bat", ".cmd")):
        for alt in alts:
            if alt and str(alt[0]).lower().endswith((".exe", ".com", ".bat", ".cmd")):
                return [str(x) for x in alt]
    return [str(x) for x in first]


def select_build_argv_from_meta(meta: dict) -> list[str] | None:
    b = meta.get("build")
    if not b:
        return None
    return [str(x) for x in b[0]]


def fixed_point_pin(canonical_version: str, tool_id: str = "tool") -> str:
    assert_not_rebol(tool_id)
    pin = v3_runs.tool_version(canonical_version)
    if not isinstance(pin, str) or not pin:
        raise PreflightError(f"{tool_id}: runs.tool_version({canonical_version!r}) returned {pin!r} (no exact pin)")
    if v3_runs.tool_version(pin) != pin:
        raise PreflightError(f"{tool_id}: pin {pin!r} is not a runs.tool_version fixed point")
    if not mg.check_verified_versions_present({tool_id: pin}, [tool_id])[0]:
        raise PreflightError(f"{tool_id}: pin {pin!r} fails strict PURE_VERSION_RE guard check")
    return pin


def build_reviewed_probe_catalog():
    from tools.v36.toolchain.catalog import Catalog

    cat_path = Path(__file__).resolve().with_name("toolchain") / "catalog.json"
    data = json.loads(cat_path.read_text(encoding="utf-8"))
    data["tools"] = {**data.get("tools", {}), **copy.deepcopy(RING_UMKA_SPECS)}
    return Catalog(data)


def make_a05_probe_fn(catalog, runner: Callable | None = None) -> Callable:
    from tools.v36.toolchain import version as a05_version
    from tools.v36.toolchain.model import ToolResolution

    def probe(tool_id: str, exe_path: str):
        assert_not_rebol(tool_id)
        assert_not_rebol(exe_path)
        return a05_version.probe_version(
            ToolResolution(tool_id, None, Path(exe_path), "path"), None, {}, catalog, runner=runner,
        )

    return probe


def preflight_tools(tool_requests: dict, resolve_fn: Callable, hash_fn: Callable, probe_fn: Callable) -> dict:
    """Whole-batch REBOL check FIRST (0 callables invoked if any entry is REBOL); then pin/hash preflight."""
    for tool_id, req in (tool_requests or {}).items():
        assert_not_rebol(tool_id)
        assert_not_rebol(req.get("token"))
        assert_not_rebol(req.get("tool_id"))

    results = {}
    for tool_id, req in (tool_requests or {}).items():
        expected_sha = req.get("expected_sha256")
        if not _is_hex64(expected_sha):
            raise PreflightError(f"{tool_id}: expected_sha256 must be 64 hex characters")
        exe = resolve_fn(tool_id)
        if exe is None or not str(exe).strip():
            raise PreflightError(f"{tool_id}: resolve_fn returned no executable path")
        exe_str = str(exe)
        assert_not_rebol(exe_str)

        h_before = str(hash_fn(Path(exe_str))).lower()
        if h_before != expected_sha.lower():
            raise PreflightError(f"{tool_id}: binary SHA-256 mismatch before probe (0 probes run)")

        obs = probe_fn(tool_id, exe_str)
        if _field(obs, "status") != "passed":
            raise PreflightError(f"{tool_id}: probe status {_field(obs, 'status')!r} != 'passed'")
        pin = fixed_point_pin(_field(obs, "version"), tool_id)
        if req.get("expected_version") is not None:
            exp_pin = fixed_point_pin(req["expected_version"], tool_id)
            if pin != exp_pin:
                raise PreflightError(f"{tool_id}: probed pin {pin!r} != expected pin {exp_pin!r}")

        h_after = str(hash_fn(Path(exe_str))).lower()
        if h_after != h_before:
            raise PreflightError(f"{tool_id}: binary SHA-256 changed during probe")

        cmd = _field(obs, "command")
        results[tool_id] = {
            "ok": True, "tool_id": tool_id, "pin": pin, "row_version": pin,
            "observed_version": _field(obs, "version"), "sha256": h_after,
            "executable": exe_str, "command": list(cmd) if cmd is not None else None,
        }
    return results


def build_guarded_variant(base_variant: dict, pins: dict, expect_persistent: bool,
                          environment_digest: str, *, compiler: str | None = None,
                          runtime: str | None = None) -> dict:
    """Build multi-role-compatible pinned variant within frozen runs.validate_record rules.

    Frozen rules respected: pins keys must be in bound (runtime, compiler) roles; runtime label must
    equal command[0] token (bare token only — path/.exe commands omit runtime role so built absolute
    command paths pass 'matches' cleanly); compiler role requires explicit build argv and label == build[0].
    Unsupported multi-pin combinations fail closed with PreflightError (never silently dropped).
    """
    assert_not_rebol(base_variant)
    assert_not_rebol(list(pins or {}))
    run_argv = (base_variant or {}).get("run")
    if not isinstance(run_argv, list) or not run_argv or not all(isinstance(x, str) for x in run_argv):
        raise PreflightError("base_variant.run must be a flat non-empty argv list of strings")
    build_argv = base_variant.get("build")
    if build_argv is not None and (not isinstance(build_argv, list) or not build_argv):
        raise PreflightError("base_variant.build must be None or a non-empty flat argv list")

    if not isinstance(pins, dict) or not pins:
        raise PreflightError("pins must be a non-empty dict (unpinned variants fail closed)")

    c_arg = compiler if compiler is not None else base_variant.get("compiler")
    compiler_label = None
    if c_arg is not None:
        if not build_argv or c_arg != build_argv[0]:
            raise PreflightError(f"compiler label {c_arg!r} requires explicit build argv with build[0] == {c_arg!r}")
        compiler_label = c_arg
    elif build_argv and build_argv[0] in pins:
        compiler_label = build_argv[0]

    r_arg = runtime if runtime is not None else base_variant.get("runtime")
    if r_arg is not None:
        if r_arg != run_argv[0] or not _is_bare_cmd_token(run_argv[0]):
            raise PreflightError(f"runtime label {r_arg!r} must equal bare run[0] token {run_argv[0]!r}")
        runtime_label = r_arg
    else:
        runtime_label = run_argv[0] if _is_bare_cmd_token(run_argv[0]) else None

    if compiler_label is not None and not base_variant.get("build"):
        raise PreflightError("compiler role requires explicit variant build argv to narrow manifest build alternatives")

    allowed_keys = {k for k in (compiler_label, runtime_label) if k is not None}
    extra_pin_keys = set(pins.keys()) - allowed_keys
    if extra_pin_keys:
        raise PreflightError(
            f"unsupported pin keys {sorted(extra_pin_keys)}: frozen runs.validate_record binds pins only to "
            f"variant roles (runtime={runtime_label!r}, compiler={compiler_label!r}); inner wrapper tool versions/binary "
            "hashes belong in environment_digest preflight hashes, not unenforceable pins"
        )

    for k, v in pins.items():
        fp = fixed_point_pin(v, k)
        if fp != v:
            raise PreflightError(f"pin value {v!r} for {k!r} is not already canonical fixed point {fp!r}")

    v = copy.deepcopy(base_variant)
    v.pop("runtime", None)
    v.pop("compiler", None)
    if runtime_label is not None:
        v["runtime"] = runtime_label
    if compiler_label is not None:
        v["compiler"] = compiler_label
        v["build"] = list(build_argv)
    elif build_argv is not None:
        v["build"] = list(build_argv)
    v["run"] = list(run_argv)
    v["pins"] = {k: pins[k] for k in sorted(pins)}
    v["expect_persistent"] = bool(expect_persistent)
    return mg.bind_cohort_to_variant(v, environment_digest)


# ---------------------------------------------------------------------------
# Probe-free GuardedSandbox with mandatory pre-build and pre-run verification
# ---------------------------------------------------------------------------
class GuardedSandbox:
    """Sandbox for runs.collect whose Runtime sets self.argv and verifies binaries before build/run."""

    name = "temporary-directory"

    def __init__(self, row_versions: dict, expected_binary_sha256: dict,
                 verify_binary_fn: Callable, pick_command_fn: Callable | None = None):
        if not callable(verify_binary_fn):
            raise ValueError("GuardedSandbox requires callable verify_binary_fn (mandatory binary verification)")
        if not isinstance(expected_binary_sha256, dict) or not expected_binary_sha256 \
                or not all(_is_hex64(v) for v in expected_binary_sha256.values()):
            raise ValueError("expected_binary_sha256 must be a non-empty mapping of 64-hex digests")
        if not isinstance(row_versions, dict) or not row_versions:
            raise ValueError("row_versions must be non-empty preflight-verified map")
        self.row_versions = dict(row_versions)
        self.expected_binary_sha256 = {k: v.lower() for k, v in expected_binary_sha256.items()}
        self.verify_binary_fn = verify_binary_fn
        self.pick_command_fn = pick_command_fn

    def _verify_phase(self, phase: str, runtime_obj, record: dict) -> dict:
        res = self.verify_binary_fn(phase, runtime_obj, record)
        if not isinstance(res, dict) or not res or not all(isinstance(k, str) and _is_hex64(v) for k, v in res.items()):
            raise ValueError(f"{phase} verify_binary_fn must return non-empty dict of 64-hex verified hashes")
        return {k: v.lower() for k, v in res.items()}

    def factory(self, variant: dict):
        outer = self
        variant_pins = dict((variant or {}).get("pins") or {})
        assert_not_rebol(variant)

        class Runtime(v2_adapters.CLI):
            process = v3_measurement.Timing

            def prepare(inner_self, record):
                assert_not_rebol(variant)
                assert_not_rebol(getattr(inner_self, "meta", None))

                # 1. Mandatory PRE-BUILD verification BEFORE any build process context is entered:
                # full expected_binary_sha256 coverage AND exact equality enforced by adapter code.
                pre_hashes = outer._verify_phase("pre_build", inner_self, record)
                if any(pre_hashes.get(k) != v for k, v in outer.expected_binary_sha256.items()):
                    raise ValueError("pre_build binary hashes do not fully cover/match expected_binary_sha256 before build spawn")

                if inner_self.build:
                    record["build_command"] = inner_self.build
                    record["build_arguments"] = inner_self.build[1:]
                    for phase in ("clean", "incremental"):
                        with inner_self.process(
                            inner_self.build, inner_self.folder, inner_self.builder,
                            inner_self.build_timeout, inner_self.limit,
                        ) as proc:
                            result = proc.finish()
                        result.pop("stdout")
                        record["builds"][phase] = result
                        if result["reason"] or result["code"]:
                            raise OSError(f"{phase} build failed")

                if outer.pick_command_fn is not None:
                    argv = outer.pick_command_fn(inner_self.meta, inner_self.folder)
                else:
                    argv = v2_adapters.legacy().pick_command(inner_self.meta["run"], inner_self.folder)
                if not argv:
                    raise OSError("runtime unavailable")

                # B1 fix: set self.argv (used by CLI.call, CLI.persistent, CLI.counters) AND record command.
                inner_self.argv = list(argv)
                record["command"] = list(argv)
                assert_not_rebol(inner_self.argv)

                # 2. Mandatory PRE-RUN verification AFTER argv resolved and BEFORE any run spawn.
                run_hashes = outer._verify_phase("pre_run", inner_self, record)
                conflicts = {k for k in set(pre_hashes) & set(run_hashes) if pre_hashes[k] != run_hashes[k]}
                if conflicts:
                    raise ValueError(f"conflicting binary hashes between pre_build and pre_run phases: {sorted(conflicts)}")
                merged = dict(pre_hashes)
                merged.update(run_hashes)  # shared keys verified identical above; never overwrite/conflict
                if any(merged.get(k) != v for k, v in outer.expected_binary_sha256.items()):
                    raise ValueError("prepare binary verification hashes do not cover/match preflight expected_binary_sha256")

                record["versions"] = copy.deepcopy(outer.row_versions)
                for t, pin_v in variant_pins.items():
                    if v3_runs.tool_version(record["versions"].get(t)) != pin_v:
                        raise ValueError(f"guarded sandbox version/pin mismatch for {t}")

                record["binary_hashes_verified"] = merged
                p0 = Path(record["command"][0])
                if inner_self.build and p0.is_absolute() and p0.is_relative_to(inner_self.folder) and p0.is_file():
                    record["executable_bytes"] = p0.stat().st_size

        return Runtime


# ---------------------------------------------------------------------------
# Session outcome & shared pin/binary check
# ---------------------------------------------------------------------------
def _pins_and_binary_ok(row: dict, pins: dict, expected_binary_sha256: dict) -> bool:
    versions = row.get("versions") or {}
    pins_ok = bool(pins) and all(
        v3_runs.tool_version(versions.get(t)) == p and v3_runs.tool_version(p) == p
        for t, p in (pins or {}).items()
    )
    bhv = row.get("binary_hashes_verified")
    bhv_ok = (
        isinstance(bhv, dict) and bool(expected_binary_sha256)
        and all(v for v in bhv.values() if isinstance(v, str))
        and all(isinstance(v, str) and _is_hex64(v) for v in bhv.values())
        and all(bhv.get(k) == str(v).lower() for k, v in (expected_binary_sha256 or {}).items())
    )
    return bool(pins_ok and bhv_ok)


def _row_valid_and_clock(row: dict) -> tuple[bool, bool]:
    try:
        groups = v3_measurement.groups(row)
        all_calls_ok = all(v2_engine.valid_call(v) for g in groups.values() for v in g)
        nums = v3_science.evaluate_pass(row.get("numeric"))
        samples_numeric = [n["passed"] for n in nums if n["passed"] is not None]
        valid = bool((not row.get("error")) and all_calls_ok and bool(samples_numeric) and all(samples_numeric))
        warm = [c["ms"] for c in (row.get("runs", {}).get("warm") or []) if isinstance(c, dict) and isinstance(c.get("ms"), (int, float))]
        clock = bool(v3_science.clock_ok(row.get("calibration"), warm))
        return valid, clock
    except Exception:
        return False, False


def build_session_outcome(row: dict, receipt: dict, pins: dict, environment_digest: str,
                          expected_binary_sha256: dict, expect_persistent: bool | None = None) -> dict:
    valid, clock = _row_valid_and_clock(row)
    validate_ok = bool(receipt.get("validate_ok"))
    throttled = row.get("throttled")
    obs = row.get("observations") or []
    res_obs = (row.get("resource") or {}).get("observations") or []
    warnings = sorted(set(validation35.warnings(obs, throttled) + validation35.warnings(res_obs, throttled)))
    outcome = {
        "raw_saved": bool(receipt.get("raw_saved")),
        "raw_sha256": receipt.get("raw_sha256"),
        "validate_ok": validate_ok,
        "row_error": row.get("error"),
        "pair_error": None if validate_ok else receipt.get("validation_error"),
        "valid": valid, "clock": clock, "calibration_failed": (not clock),
        "provenance_ok": _pins_and_binary_ok(row, pins, expected_binary_sha256),
        "environment_digest": environment_digest,
        "throttled": throttled, "warnings": warnings,
    }
    if expect_persistent is not None:
        outcome["persistent_classification"] = mg.evaluate_persistent_capability(row, None, expect_persistent=expect_persistent)["classification"]
    return outcome


# ---------------------------------------------------------------------------
# CampaignAdapter
# ---------------------------------------------------------------------------
class CampaignAdapter:
    def __init__(self, *, host: dict, environment_context: dict, sandbox=None,
                 collect_fn: Callable | None = None, validate_fn: Callable | None = None,
                 allow_live_collector: bool = False):
        assert_not_rebol(environment_context)
        assert_not_rebol(environment_context.get("verified_versions", {}))
        assert_not_rebol(environment_context.get("binary_sha256", {}))
        self.host = copy.deepcopy(host)
        self.env_context = copy.deepcopy(environment_context)
        self.environment_digest = mg.compute_environment_digest(self.host, **self.env_context)
        self.sandbox_name = self.env_context["sandbox_name"]
        self.sandbox = sandbox
        if self.sandbox is not None and getattr(self.sandbox, "name", None) != self.sandbox_name:
            raise ValueError("sandbox.name differs from environment_context sandbox_name")

        self.allow_live_collector = bool(allow_live_collector)
        if self.allow_live_collector:
            if not isinstance(sandbox, GuardedSandbox) or not callable(sandbox.verify_binary_fn):
                raise ValueError("allow_live_collector=True requires GuardedSandbox with mandatory verify_binary_fn")
            self.collect_fn = collect_fn or (lambda job, plan, sb: v3_runs.collect(job, plan, sb))
        else:
            self.collect_fn = collect_fn
        self.validate_fn = validate_fn or v3_runs.validate_record

    def build_plan(self, variant: dict, plan_id: str, *, calibration_ref: str | None = None) -> dict:
        assert_not_rebol(variant)
        if not _is_hex64(calibration_ref):
            raise PreflightError("build_plan requires a fresh 64-hex calibration_ref SHA-256 (never None)")
        if not isinstance(variant.get("pins"), dict) or not variant["pins"]:
            raise PreflightError("variant must carry non-empty pins before plan build")
        if not isinstance(plan_id, str) or not plan_id.strip():
            raise PreflightError("plan_id must be a non-empty unique string")

        bound = mg.bind_cohort_to_variant(variant, self.environment_digest)
        ma = self.env_context["measurement_adapter"]
        recipe_env = "native" if ma.endswith("-native") else ("vm" if ma.endswith("-vm") else "unknown")
        recipe = {
            "validation35": validation35.POLICY,
            "environment": recipe_env,
            "resource_interval_ms": 20,
            "calibration_ref": calibration_ref.lower(),
            "matrix": [bound],
            "config": {"mode": "standard", "seed": 1500},
        }
        plan = v3_runs.prepare(recipe, self.host)
        plan["sandbox"] = self.sandbox_name
        plan["id"] = str(plan_id)
        if (plan.get("measurement") or {}).get("adapter") != ma:
            raise PreflightError(f"environment_context measurement_adapter {ma!r} differs from plan adapter")
        v3_runs.validate_plan(plan)
        return plan

    def _custody_sessions_for_slot(self, slug: str, stage: str, entry: dict, runner: "CampaignStageRunner") -> dict:
        adir = Path(entry["attempt_dir"]).resolve()
        if adir != runner._canonical_attempt_dir(slug, entry["offset"]):
            raise CohortMismatchError("ledger entry attempt_dir is not canonical slot directory")
        try:
            claim = json.loads((adir / "slot_claim.json").read_text(encoding="utf-8"))
        except Exception as exc:
            raise CohortMismatchError(f"missing/unreadable slot_claim.json: {exc}") from exc
        if (
            claim.get("slug") != slug or claim.get("offset") != entry["offset"] or claim.get("stage") != stage
            or claim.get("plan_sha256") != entry.get("plan_sha256") or claim.get("plan_id") != entry.get("plan_id")
        ):
            raise CohortMismatchError("slot_claim.json slot/plan identity does not match ledger entry")

        raw_path = adir / "raw_record.json"
        raw_bytes = raw_path.read_bytes()
        if hashlib.sha256(raw_bytes).hexdigest() != entry.get("raw_sha256"):
            raise CohortMismatchError("custodied raw_record.json sha256 differs from ledger raw_sha256")
        disk_row = json.loads(raw_bytes.decode("utf-8"))

        try:
            frames_list = list(v3_runs.frames(adir))  # REAL frozen frames (re-validates plan & row)
        except Exception as exc:
            raise CohortMismatchError(f"frozen runs.frames failed on custodied slot: {exc}") from exc
        if len(frames_list) != 1:
            raise CohortMismatchError("expected exactly 1 frame per single-job custodied slot")
        fp, fk, frame_row, fend, ftok = frames_list[0]
        if fk != entry["key"] or _canon_sha(fp) != entry.get("plan_sha256") or fp.get("id") != entry.get("plan_id") or frame_row != disk_row:
            raise CohortMismatchError("frames plan/row does not match custodied raw and ledger plan")
        if (fp.get("inputs", {}).get(fk, {}).get("variant", {}).get("environment_digest")) != self.environment_digest:
            raise CohortMismatchError("frame plan variant environment_digest differs from adapter environment_digest")

        pins = dict(plan_pins_from_frame(fp, fk))
        if not _pins_and_binary_ok(disk_row, pins, self.env_context["binary_sha256"]):
            raise CohortMismatchError("custodied row pins or verified binary hashes do not match expected")
        if disk_row.get("slug") != slug:
            raise CohortMismatchError("custodied row slug differs from graded slug")

        try:
            ext = list(validation35.extract(adir))  # REAL frozen extract via real runs.frames
        except Exception as exc:
            raise CohortMismatchError(f"frozen validation35.extract failed on custodied slot: {exc}") from exc
        if len(ext) != 1 or ext[0][0] != fk:
            raise CohortMismatchError("validation35.extract did not yield exactly one matching key")
        sess = ext[0][1]
        tool_versions = {t: disk_row["versions"].get(t) for t in pins}
        return {
            "slug": slug, "stage": stage, "offset": entry["offset"], "status": "complete",
            "valid": sess["valid"], "clock": sess["clock"], "environment_digest": entry["environment_digest"],
            "tool_versions": tool_versions, "plan_id": fp["id"], "raw_sha256": entry["raw_sha256"], "session": sess,
        }

    def grade_language(self, slug: str, assigned_stage: str, metric: str, runner: "CampaignStageRunner") -> dict:
        assert_not_rebol(slug)
        if not isinstance(runner, CampaignStageRunner) or runner.adapter.environment_digest != self.environment_digest:
            raise AdapterRefusalError("grade_language runner belongs to a different adapter or environment_digest")

        ok_led, why_led = runner.guard.ledger.verify_integrity()
        if not ok_led:
            raise mg.CustodyError(f"ledger integrity failed before grading: {why_led}")

        entries = [e for e in runner.guard.ledger.records if e.get("slug") == slug and e.get("stage") == assigned_stage]
        offsets = [e.get("offset") for e in entries]
        if len(set(offsets)) != len(offsets):
            raise CohortMismatchError("duplicate ledger entries for the same slot offset")

        # Verify binding integrity for EVERY matching ledger entry (passed or failed) before selection —
        # forged or tampered entries are never laundered into skipped 'failed' slots.
        for e in entries:
            try:
                adir = Path(e["attempt_dir"]).resolve()
                claim = json.loads((adir / "slot_claim.json").read_text(encoding="utf-8"))
                raw_sha = hashlib.sha256((adir / "raw_record.json").read_bytes()).hexdigest()
            except Exception as exc:
                raise CohortMismatchError(f"unreadable custodied binding for ledger slot: {exc}") from exc
            if (
                adir != runner._canonical_attempt_dir(slug, e["offset"])
                or e.get("environment_digest") != self.environment_digest
                or raw_sha != e.get("raw_sha256")
                or claim.get("slug") != slug or claim.get("offset") != e.get("offset")
                or claim.get("stage") != assigned_stage or claim.get("plan_id") != e.get("plan_id")
                or claim.get("plan_sha256") != e.get("plan_sha256")
            ):
                raise CohortMismatchError("ledger entry binding does not match custodied slot claim or raw hash")

        index_view = []
        for e in entries:
            passed = mg.evaluate_session_gate(e, expected_environment_digest=self.environment_digest)["passed"] and bool(e.get("session_passed"))
            if not passed:
                index_view.append({
                    "slug": slug, "stage": assigned_stage, "offset": e["offset"], "status": "failed",
                    "valid": bool(e.get("valid")), "clock": bool(e.get("clock")),
                    "environment_digest": e.get("environment_digest"), "session": None,
                })
            else:
                index_view.append(self._custody_sessions_for_slot(slug, assigned_stage, e, runner))

        selected_sessions = mg.select_assigned_stage_sessions(index_view, slug, assigned_stage)
        if not selected_sessions:
            return validation35.grade(metric, [])
        selected_records = [r for r in index_view if r.get("session") is not None and any(r["session"] is s for s in selected_sessions)]
        if len(selected_records) != len(selected_sessions):
            raise CohortMismatchError("could not uniquely match selected sessions to custodied ledger records")

        if len({r["plan_id"] for r in selected_records}) != len(selected_records):
            raise CohortMismatchError("duplicate plan_id among selected custodied sessions")
        if len({s["id"] for s in selected_sessions}) != len(selected_sessions):
            raise CohortMismatchError("duplicate session['id'] among selected sessions (refused before grade)")

        if any(r["environment_digest"] != self.environment_digest for r in selected_records):
            raise CohortMismatchError("selected session environment_digest differs from adapter")
        metas = [{"environment_digest": r["environment_digest"], "cohort": r["session"]["cohort"], "tool_versions": r["tool_versions"]} for r in selected_records]
        ok, why = mg.validate_cohort_consistency(metas)
        if not ok:
            raise CohortMismatchError(f"cohort consistency failed before grade: {why}")
        return validation35.grade(metric, selected_sessions)


def plan_pins_from_frame(plan: dict, key: str) -> dict:
    return plan["inputs"][key]["variant"].get("pins") or {}


# ---------------------------------------------------------------------------
# CampaignStageRunner: preclaim-before-collect, crash-safe no-repeat, custody, halts
# ---------------------------------------------------------------------------
class CampaignStageRunner:
    def __init__(self, adapter: CampaignAdapter, stage: str, assigned_slugs,
                 state_dir, prior_failed_slugs=(), prior_rows=(), prior_halt_flag=None,
                 max_clock_failure_slugs: int = mg.DEFAULT_MAX_CLOCK_FAILURE_SLUGS):
        assert_not_rebol(stage)
        for s in assigned_slugs or ():
            assert_not_rebol(s)
        self.adapter = adapter
        self.stage = str(stage)
        self.assigned_slugs = set(assigned_slugs or ())
        self.state_dir = Path(state_dir).resolve()
        _assert_safe_dir(self.state_dir)
        self.guard = mg.StageGuard(
            self.stage, cohort_environment_digest=adapter.environment_digest,
            assigned_slugs=self.assigned_slugs, prior_rows=prior_rows,
            prior_failed_slugs=prior_failed_slugs, prior_halt_flag=prior_halt_flag,
            max_clock_failure_slugs=max_clock_failure_slugs,
        )
        self.halt_flag = copy.deepcopy(prior_halt_flag) if prior_halt_flag else None
        self.settled_slots: set[tuple] = set()
        self.runner_releases: list[dict] = []
        self.preclaimed_slots: set[tuple] = set()
        self.slot_dirs: dict[tuple, str] = {}
        self.dir_to_slot: dict[str, tuple] = {}
        self.used_plan_ids: dict[str, list] = {}
        self.bound_ticket_sha256: str | None = None

    def _canonical_attempt_dir(self, slug: str, offset: int) -> Path:
        safe_slug = re.sub(r"[^a-zA-Z0-9_-]", "_", str(slug))
        return (self.state_dir / "attempts" / f"{safe_slug}-{offset}").resolve()

    def _state_path(self) -> Path:
        return self.state_dir / "runner_state.json"

    def save_state(self) -> Path:
        _assert_safe_dir(self.state_dir)
        d = {
            "schema": STATE_SCHEMA, "state_dir": str(self.state_dir),
            "guard": self.guard.to_dict(),
            "env_halt_flag": copy.deepcopy(self.halt_flag),
            "settled_slots": sorted(list(x) for x in self.settled_slots),
            "runner_releases": copy.deepcopy(self.runner_releases),
            "preclaimed_slots": sorted(list(x) for x in self.preclaimed_slots),
            "slot_dirs": [[s, o, d] for (s, o), d in sorted(self.slot_dirs.items())],
            "used_plan_ids": {k: list(v) for k, v in self.used_plan_ids.items()},
            "bound_ticket_sha256": self.bound_ticket_sha256,
        }
        d["state_sha256"] = _canon_sha(d)
        _atomic_json_write(self._state_path(), d)
        return self._state_path()

    @classmethod
    def load_state(cls, state_path, adapter: CampaignAdapter) -> "CampaignStageRunner":
        p = Path(state_path).resolve()
        _assert_safe_dir(p.parent)
        data = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or data.get("schema") != STATE_SCHEMA:
            raise mg.CustodyError("invalid or legacy-incompatible campaign adapter runner_state schema")
        body = {k: v for k, v in data.items() if k != "state_sha256"}
        if data.get("state_sha256") != _canon_sha(body):
            raise mg.CustodyError("runner_state.json sha256 mismatch (tampered)")
        if Path(data["state_dir"]).resolve() != p.parent:
            raise mg.CustodyError("runner_state state_dir mismatch")

        obj = cls.__new__(cls)
        obj.adapter = adapter
        obj.state_dir = p.parent
        obj.guard = mg.StageGuard.from_dict(data["guard"])
        if obj.guard.cohort_environment_digest != adapter.environment_digest:
            raise CohortMismatchError("persisted guard cohort digest differs from adapter")
        obj.stage = obj.guard.stage
        obj.assigned_slugs = set(obj.guard.assigned_slugs)
        obj.halt_flag = copy.deepcopy(data.get("env_halt_flag"))
        obj.settled_slots = {tuple(x) for x in data.get("settled_slots", [])}
        obj.runner_releases = copy.deepcopy(data.get("runner_releases", []))
        obj.preclaimed_slots = {tuple(x) for x in data.get("preclaimed_slots", [])}
        obj.slot_dirs = {(x[0], x[1]): x[2] for x in data.get("slot_dirs", [])}
        obj.used_plan_ids = {k: tuple(v) if isinstance(v, list) else v for k, v in data.get("used_plan_ids", {}).items()}
        obj.used_plan_ids = {k: [v[0], v[1]] for k, v in obj.used_plan_ids.items()}
        obj.dir_to_slot = {d: k for k, d in obj.slot_dirs.items()}
        obj.bound_ticket_sha256 = data.get("bound_ticket_sha256")

        # Merge on-disk slot claims too (covers crash after slot_claim.json write before save_state)
        att_root = obj.state_dir / "attempts"
        if att_root.is_dir():
            for cp in att_root.glob("*/slot_claim.json"):
                claim = json.loads(cp.read_text(encoding="utf-8"))
                if claim.get("stage") != obj.stage:
                    continue
                s, o = claim["slug"], claim["offset"]
                adir_s = str(Path(claim["attempt_dir"]).resolve())
                obj.preclaimed_slots.add((s, o))
                obj.slot_dirs[(s, o)] = adir_s
                obj.dir_to_slot[adir_s] = (s, o)
                obj.used_plan_ids.setdefault(claim["plan_id"], [s, o])
        return obj

    def _is_halted(self) -> bool:
        return bool(self.halt_flag is not None or self.guard.halt_flag is not None or self.guard.halted)

    def release(self, operator_release) -> bool:
        """Per-halt or batch release: single dict or list of release dicts (all-or-nothing per call).

        Releasing one of multiple active halts leaves remaining halts active (stage stays halted).
        """
        if isinstance(operator_release, dict) and "releases" in operator_release:
            rels = operator_release["releases"]
        elif isinstance(operator_release, list):
            rels = operator_release
        elif isinstance(operator_release, dict) and "halt_id" in operator_release:
            rels = [operator_release]
        else:
            return False
        if not rels or not all(isinstance(r, dict) and isinstance(r.get("halt_id"), str) for r in rels):
            return False

        ids = [r["halt_id"] for r in rels]
        if len(set(ids)) != len(ids):
            return False  # duplicate halt_id in same batch

        active_guard_id = self.guard.halt_flag.get("halt_id") if self.guard.halt_flag else None
        active_env_id = self.halt_flag.get("halt_id") if self.halt_flag else None
        active_ids = {x for x in (active_guard_id, active_env_id) if x is not None}
        if not set(ids).issubset(active_ids):
            return False  # unknown halt_id -> all-or-nothing refusal
        # Verify hash of each release against its own halt_id
        if not all(mg.verify_operator_release(r, r["halt_id"]) for r in rels):
            return False

        released_guard = False
        for r in rels:
            if active_guard_id is not None and r["halt_id"] == active_guard_id:
                if not self.guard.release_halt(r):
                    return False
                released_guard = True
        if self.halt_flag is not None and any(r["halt_id"] == self.halt_flag.get("halt_id") for r in rels):
            self.halt_flag = None
        self.runner_releases.extend(copy.deepcopy(rels))
        self.save_state()
        return True

    def can_dispatch(self, slug: str, offset: int) -> tuple[bool, str]:
        if self._is_halted():
            return False, "unresolved stage or environment halt (operator release required)"
        if (slug, offset) in self.preclaimed_slots:
            return False, "slot already preclaimed/attempted (crash-safe no-repeat policy)"
        # Partial-claim consistency: an on-disk slot_claim.json blocks can_dispatch immediately too,
        # matching run_slot refusal (not just after load_state disk-merge).
        if (self._canonical_attempt_dir(slug, offset) / "slot_claim.json").is_file():
            return False, "on-disk slot_claim.json present (partial or completed claim hold; no auto-retry)"
        return self.guard.should_run(slug, offset)

    def _verify_ticket(self, ticket, expected_sha: str, plan: dict, now_utc) -> None:
        mg.require_gate3_authorization(ticket, expected_sha)
        if self.bound_ticket_sha256 is not None and self.bound_ticket_sha256 != expected_sha:
            raise mg.Gate3AuthorizationError("runner already bound to a different Gate-3 ticket_sha256")
        if ticket.get("policy_sha256") != validation35.POLICY or (plan.get("recipe") or {}).get("validation35") != ticket.get("policy_sha256"):
            raise mg.Gate3AuthorizationError("ticket policy_sha256 differs from frozen validation35.POLICY or plan recipe policy")
        try:
            w_start = _parse_iso_utc(ticket.get("window_start_utc"))
            w_end = _parse_iso_utc(ticket.get("window_end_utc"))
            now_dt = _parse_iso_utc(now_utc)
        except Exception as exc:
            raise mg.Gate3AuthorizationError(f"invalid ticket window or missing now_utc timestamp: {exc}") from exc
        if not (w_end > w_start) or not (w_start <= now_dt <= w_end):
            raise mg.Gate3AuthorizationError("ticket window is inverted, expired or not yet open at now_utc")

    def _preclaim(self, slug: str, offset: int, key: str, plan: dict, adir: Path, ticket_sha: str) -> None:
        adir.mkdir(parents=True, exist_ok=True)
        plan_sha = _canon_sha(plan)
        token = v2_archive.digest(plan)
        claim = {
            "schema": "polycalc.campaign_adapter.claim/1", "stage": self.stage,
            "slug": slug, "offset": offset, "key": key, "plan_id": plan["id"],
            "plan_sha256": plan_sha, "plan_token": token, "attempt_dir": str(adir), "ticket_sha256": ticket_sha,
        }
        # Exclusive on-disk preclaim files FIRST (never overwritten later)
        _exclusive_json_write(adir / "slot_claim.json", claim)
        _exclusive_json_write(adir / "attempt_meta.json", {
            "plan": plan, "key": key, "slug": slug, "offset": offset, "stage": self.stage, "plan_sha256": plan_sha,
        })
        if (adir / "plan.json").exists():
            raise mg.CustodyError("plan.json already exists in fresh slot dir")
        v2_archive.save(adir / "plan.json", plan)  # real V3 envelope for runs.frames

        self.preclaimed_slots.add((slug, offset))
        self.slot_dirs[(slug, offset)] = str(adir)
        self.dir_to_slot[str(adir)] = (slug, offset)
        self.used_plan_ids[plan["id"]] = [slug, offset]
        self.bound_ticket_sha256 = ticket_sha
        # Persist state BEFORE any collector call so crashes/interruptions remain non-dispatchable.
        self.save_state()

    def run_slot(self, slug: str, offset: int, *, plan: dict, key: str,
                 gate3_ticket: dict | None, expected_gate3_ticket_sha256: str | None,
                 env_snapshot: dict | None, screen_obs: dict | None,
                 attempt_dir=None, now_utc=None, operator_release=None) -> dict:
        assert_not_rebol(slug)
        assert_not_rebol(key)
        if key not in (plan.get("inputs") or {}):
            raise AdapterRefusalError(f"plan lacks input key {key!r}")
        for inp in plan["inputs"].values():
            assert_not_rebol(inp["variant"])
            assert_not_rebol(inp.get("meta", {}).get("run"))
        if plan.get("order") != [key]:
            raise PreflightError("adapter requires one-job-per-plan with order == [key]")
        if plan["inputs"][key]["meta"].get("slug") != slug:
            raise AdapterRefusalError("slot slug differs from plan input meta slug")

        self._verify_ticket(gate3_ticket, expected_gate3_ticket_sha256, plan, now_utc)
        cal_ref = (plan.get("recipe") or {}).get("calibration_ref")
        if not _is_hex64(cal_ref) or (plan.get("measurement") or {}).get("calibration_ref") != cal_ref.lower():
            raise PreflightError("plan lacks consistent fresh calibration_ref (must be built via build_plan)")

        # E02B-O-PLAN-REVALIDATE & E02B-RB6-FOREIGN-ENV-DIGEST: revalidate plan and bind variant digest
        # to this adapter/runner BEFORE preclaim and BEFORE any collector invocation.
        try:
            v3_runs.validate_plan(plan)
        except Exception as exc:
            raise PreflightError(f"incoming plan fails frozen runs.validate_plan before preclaim: {exc}") from exc
        var_env = plan["inputs"][key]["variant"].get("environment_digest")
        if var_env != self.adapter.environment_digest:
            raise CohortMismatchError(f"plan variant environment_digest ({var_env!r}) does not match runner/adapter ({self.adapter.environment_digest})")
        if not (plan["inputs"][key]["variant"].get("pins") or {}):
            raise PreflightError("plan variant has empty pins (unpinned slots fail closed)")

        if operator_release is not None and self._is_halted():
            self.release(operator_release)
        # Halt check BEFORE environment gate: never create a second halt while already halted (B7).
        if self._is_halted():
            return {"dispatched": False, "env_action": "skipped_halted", "halted": True, "reason": "unresolved halt before env gate"}

        if self.adapter.collect_fn is None:
            raise LiveCollectionDisabledError("live collection disabled by default (inject collect_fn or opt-in at Gate 3)")

        screen_dec = mg.evaluate_untimed_determinism(screen_obs or {})
        if not screen_dec["eligible_for_paired_replay"]:
            return {"dispatched": False, "screen_eligible": False, "reason": "untimed screen gate failed (slot not burned)"}
        expect_persistent = bool(screen_dec["persistent_supported"])

        env = env_snapshot or {}
        already_settled = (slug, offset) in self.settled_slots
        env_res = mg.evaluate_env_snapshot(
            processes=env.get("processes"), allowed_pids=env.get("allowed_pids", ()),
            cpu_window_samples=env.get("cpu_window_samples"), ram_available_bytes=env.get("ram_available_bytes"),
            settle_used=(already_settled or bool(env.get("settle_used", False))),
        )
        if env_res["action"] == "settle_then_recheck":
            self.settled_slots.add((slug, offset))
            self.save_state()
            return {"dispatched": False, "screen_eligible": True, "env_action": "settle_then_recheck", "halted": False, "reason": env_res["reason"]}
        if env_res["action"] == "halt":
            self.halt_flag = {
                "halt_id": _canon_sha({"stage": self.stage, "reason": env_res["reason"], "n": len(self.settled_slots)})[:32],
                "stage": self.stage, "reason": env_res["reason"], "operator_decision_required": True,
            }
            self.save_state()
            return {"dispatched": False, "screen_eligible": True, "env_action": "halt", "halted": True, "reason": env_res["reason"]}

        # Already-preclaimed slot refusal (structured, never recollects)
        if (slug, offset) in self.preclaimed_slots:
            return {"dispatched": False, "screen_eligible": True, "env_action": "skipped_preclaimed", "halted": False,
                    "reason": "slot already preclaimed (crash-safe no-repeat policy; no recollection)"}

        canon_adir = self._canonical_attempt_dir(slug, offset)
        if attempt_dir is not None and Path(attempt_dir).resolve() != canon_adir:
            raise AdapterRefusalError(f"attempt_dir must be canonical slot-derived directory ({canon_adir}); aliasing refused")
        adir = canon_adir
        _assert_safe_dir(adir)
        if adir == self.state_dir or not adir.is_relative_to(self.state_dir):
            raise AdapterRefusalError("canonical attempt_dir outside state_dir")
        if str(adir) in self.dir_to_slot:
            raise AdapterRefusalError("attempt_dir already bound to another slot")
        if (adir / "raw_record.json").exists() or (adir / "slot_claim.json").exists():
            raise AdapterRefusalError("pre-existing claim or raw_record.json in canonical dir (partial claim or collision; fail closed)")

        ok_g, why_g = self.guard.should_run(slug, offset)
        if not ok_g:
            return {"dispatched": False, "screen_eligible": True, "env_action": "skipped", "halted": self._is_halted(), "reason": why_g}

        plan_id = plan["id"]
        if plan_id in self.used_plan_ids:
            raise AdapterRefusalError(f"plan['id'] {plan_id!r} already used by slot {self.used_plan_ids[plan_id]} (unique plan per slot required)")

        # PRECLAIM BEFORE ANY COLLECTION (crash-safe no-repeat and plan/raw binding)
        self._preclaim(slug, offset, key, plan, adir, expected_gate3_ticket_sha256)

        def _collect():
            return mg.collect_under_gate3(
                self.adapter.collect_fn, gate3_ticket, expected_gate3_ticket_sha256,
                plan["inputs"][key], plan, self.adapter.sandbox,
            )

        def _validate(row):
            self.adapter.validate_fn(plan, key, row)
            cap = mg.evaluate_persistent_capability(row, None, expect_persistent=expect_persistent)
            if cap["session_failure"]:
                raise ValueError(f"persistent capability gate failed: {cap['classification']} ({cap['reason']})")
            return True

        receipt = mg.run_custodied_attempt(adir, _collect, _validate)
        disk_row = json.loads(Path(receipt["raw_path"]).read_text(encoding="utf-8"))

        # Write real runs.frames-compatible record envelope after validation (never overwrite).
        rec_dir = adir / "records"
        rec_dir.mkdir(parents=True, exist_ok=True)
        rec_file = rec_dir / (v2_archive.slug(key) + ".json")
        if rec_file.exists():
            raise mg.CustodyError("records/<key>.json already exists in fresh custody slot")
        v2_archive.save(rec_file, {
            "plan": v2_archive.digest(plan), "record": disk_row,
            "finished": f"custodied-{v2_archive.digest(plan)[:16]}",
        })

        outcome = build_session_outcome(
            disk_row, receipt, dict(plan["inputs"][key]["variant"].get("pins") or {}),
            self.adapter.environment_digest, self.adapter.env_context["binary_sha256"],
            expect_persistent=expect_persistent,
        )
        outcome["plan_id"] = plan_id
        outcome["plan_sha256"] = _canon_sha(plan)
        outcome["attempt_dir"] = str(adir)
        outcome["key"] = key
        outcome["session_passed"] = mg.evaluate_session_gate(outcome, expected_environment_digest=self.adapter.environment_digest)["passed"]

        decision = self.guard.record_attempt(slug, offset, outcome)
        self.save_state()

        return {
            "dispatched": True, "screen_eligible": True, "slug": slug, "offset": offset,
            "archive_folder": str(adir), "attempt_dir": str(adir), "raw_path": receipt["raw_path"],
            "raw_sha256": receipt["raw_sha256"], "resumed_from_raw": receipt["resumed_from_raw"],
            "outcome": outcome, "session_passed": outcome["session_passed"],
            "stage_decision": decision, "halted": self._is_halted(),
        }
