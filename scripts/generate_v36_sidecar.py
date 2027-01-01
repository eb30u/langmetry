#!/usr/bin/env python3
"""Generate the Langmetry V3.6 website compatibility sidecar (offline, stdlib-only).

Purely local read + projection. Never executes subprocesses, calculators, builds,
probes, network requests, or timing. Never edits source evidence, registry files,
website/languages.js, or website/langmetry/data.js.

Output path is required via ``--output`` and should stay on a LOCAL non-public path
(e.g. under ``work/``). Do not place local-only sidecar output under ``website/`` or wire
it into the 3D UI without explicit owner/E04/D06 release and licensing approval.

Exact mapping rules for current ``status``/``outcome`` buckets (no invented status):
- C04 post_audit records (applied_working_tree_fixture):
  ``ok is True and transcript_exact_match is True`` -> ``passed``;
  ``ok is False`` -> ``failed``; otherwise -> ``unknown``. recorded_status = null
  because source record has boolean ``ok`` rather than a status string.
- C04A final_per_slug records (applied_sources_isolated_screen_and_verify):
  ``final_status`` in {PASS, PASS_SAFE_PER_PROCESS_PATH} and
  ``transcript_exact_match is True`` -> ``passed``;
  ``verbatim_1159_passed is True and transcript_exact_match is False`` ->
  ``passed_with_transcript_difference``;
  ``final_status`` in {FAIL, FAILED} -> ``failed``; otherwise -> ``unknown``.
  recorded_status carries the verbatim source ``final_status`` string.
- C04E ``per_slug`` records (applied_sources_isolated_screen_and_verify):
  outer ``ok is True`` and ``verify.transcript_exact_match`` not false -> ``passed``;
  ``ok is False`` -> ``failed``; else ``unknown``. ``matches_live_sources`` compares
  recorded fixture meta/run hashes against current live disk bytes.
- C04F ``verify1159``/``screens`` records (applied_sources_isolated_screen_and_verify):
  ``verify1159.passed is True and transcript_exact_match is True`` -> ``passed``;
  ``passed is False`` -> ``failed``; else ``unknown``. ``matches_live_sources``
  compares recorded ``live_hashes`` map against current disk source bytes.
- C04G summary (live post-promotion rebuild and verify1159):
  ``ok is True and passed_flag is True and transcript_exact_match is True`` -> ``passed``
  when ``main_rs_sha256`` and ``meta_sha256`` match live disk; any primary record whose
  recorded source hashes provably differ from live disk yields current status ``unknown``
  with reason ``verified_sources_differ_from_current_disk``. Staged-only C04C records are
  not part of default current sources. Optional local evidence files that are absent are
  skipped and yield explicit ``unknown`` rather than crashing.
- Slugs absent from all supplied current acceptance sources get ``status:
  unknown`` with reason_code ``pending_post_integration_acceptance`` when listed
  in STATUS.json ``appliedPendingAcceptance``, else
  ``no_completed_v36_acceptance_record_supplied``. Never inferred from baseline.

Schema validation (jsonschema Draft202012Validator) is done by callers/tests; this
script remains stdlib-only so it runs in bare Python environments.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

SCHEMA_VERSION = "1.0.0"
GENERATOR_VERSION = "1.0.0"
DEFAULT_SCHEMA_REL = "spec/v36-website-sidecar.schema.json"

# Explicit non-private allowlist of source inputs (all repo-relative files).
DEFAULT_SOURCE_DESCRIPTORS: dict[str, dict[str, Any]] = {
    "baseline_correctness": {
        "path": "registry/correctness-v35.json",
        "role": "Frozen V3.5 correctness records (sources hashes and pass/tests)",
        "evidence_generation": "baseline_v35",
    },
    "baseline_status_recount": {
        "path": "registry/project-status.json",
        "role": "Recorded V3.5.1 metric status labels, reasons, admission flags (medians excluded)",
        "evidence_generation": "baseline_v351",
    },
    "baseline_progress": {
        "path": "registry/progress.json",
        "role": "Recorded executable / test status snapshot (executable flag)",
        "evidence_generation": "baseline_v35",
    },
    "current_v36_policy": {
        "path": "work/v36/STATUS.json",
        "role": "Recorded V3.6 coordination policy flags (timingAuthorized, appliedPendingAcceptance)",
        "evidence_generation": "current_v36",
    },
    "current_v36_c04_post_integration": {
        "path": "work/v36/C04/post_audit.json",
        "role": "C04 post-integration acceptance audit of applied wrappers",
        "evidence_generation": "current_v36",
        "kind": "c04_post_audit",
        "evidence_scope": "applied_working_tree_fixture",
        "label": "V3.6 C04 isolated post-integration fixture (applied working-tree files)",
    },
    "current_v36_c04a_screen_and_acceptance": {
        "path": "work/v36/C04A/C04A_FINAL_SUMMARY.json",
        "role": "C04A final per-slug screen and 1159 verification records",
        "evidence_generation": "current_v36",
        "kind": "c04a_final",
        "evidence_scope": "applied_sources_isolated_screen_and_verify",
        "label": "V3.6 C04A isolated screen and verification fixture (applied sources)",
    },
    "current_v36_c04e_post_integration": {
        "path": "work/v36/C04E/live_01/summary.json",
        "role": "C04E post-integration isolated screen and 1159 verification of applied I06 wrappers",
        "evidence_generation": "current_v36",
        "kind": "c04e_summary",
        "evidence_scope": "applied_sources_isolated_screen_and_verify",
        "label": "V3.6 C04E isolated screen and verification fixtures (applied I06 wrapper sources)",
    },
    "current_v36_c04f_post_promotion": {
        "path": "work/v36/C04F/C04F_FINAL_SUMMARY.json",
        "role": "C04F post-promotion rebuild, screen and 1159 verification for promoted Red and PureScript",
        "evidence_generation": "current_v36",
        "kind": "c04f_final",
        "evidence_scope": "applied_sources_isolated_screen_and_verify",
        "label": "V3.6 C04F post-promotion screen and verification (promoted Red and PureScript sources)",
    },
    "current_v36_c04g_live_acceptance": {
        "path": "work/v36/C04G/runs/exec_03/summary.json",
        "role": "C04G post-promotion live rebuild, screen, targeted and 1159 verification for promoted Rhai",
        "evidence_generation": "current_v36",
        "kind": "c04g_summary",
        "evidence_scope": "applied_sources_isolated_screen_and_verify",
        "label": "V3.6 C04G post-promotion rebuild and verification (promoted Rhai sources)",
    },
}

# Precedence order is applied/promoted working-tree evidence first, staged-only overlays last.
# Newest promoted/post-integration live evidence first. Staged-only C04C overlays are
# intentionally excluded from primary current outcome (C04C Rhai failure is superseded
# history and is preserved on disk unchanged, never promoted as current status).
CURRENT_ACCEPTANCE_PRECEDENCE = [
    "current_v36_c04g_live_acceptance",
    "current_v36_c04f_post_promotion",
    "current_v36_c04e_post_integration",
    "current_v36_c04a_screen_and_acceptance",
    "current_v36_c04_post_integration",
]

FORBIDDEN_SOURCE_PREFIXES = (
    "benchmarks/results/",
    "datasets/",
    "work/v32/private",
    "work/v33/private",
    "work/v34/private",
    "work/v35/private",
    "work/v351/private",
    "work/v351/smoke_private",
)
WINDOWS_DRIVE_RE = re.compile(r"[A-Za-z]:[\\/][^\s\"'<>]*")
WINDOWS_USER_PROFILE_RE = re.compile(r"[A-Za-z]:[\\/]Users[\\/][^\s\"'<>]+(?: [^\s\"'<>:;]+)?", re.IGNORECASE)
WINDOWS_UNC_RE = re.compile(r"\\\\[^\s\"'<>]+")
POSIX_HOME_RE = re.compile(r"/(?:Users|home)/[^\s\"'<>]+(?: [^\s\"'<>:;]+)?", re.IGNORECASE)
POSIX_ABS_RE = re.compile(r"(?<![\w./])/(?:mnt|tmp|var|opt|private|Volumes|root|srv)/[^\s\"'<>]+")


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha256_file(p: Path) -> str:
    return sha256_bytes(p.read_bytes())


def rel_posix(repo_root: Path, p: Path) -> str:
    return p.resolve().relative_to(Path(repo_root).resolve()).as_posix()


def _token_variants(repo_root: Path) -> set[str]:
    toks: set[str] = set()
    for v in (os.environ.get("USERNAME"), Path.home().name,
              os.environ.get("COMPUTERNAME"), os.environ.get("HOSTNAME")):
        if v and len(str(v)) >= 4:
            toks.add(str(v).lower())
    return toks


def _token_rx(tok: str) -> re.Pattern:
    return re.compile(r"(?<![A-Za-z0-9_])" + re.escape(tok) + r"(?![A-Za-z0-9_])", re.IGNORECASE)


class Sanitizer:
    def __init__(self, repo_root: Path, extra_forbidden_tokens: Iterable[str] = ()):
        self.tokens = sorted(_token_variants(repo_root) | {str(t).lower() for t in extra_forbidden_tokens if len(str(t)) >= 4})
        self._tok_rx = [(t, _token_rx(t)) for t in self.tokens]
        self.sanitized_fields = 0

    def text(self, s: Any) -> str | None:
        if s is None or not isinstance(s, str):
            return None
        out = WINDOWS_UNC_RE.sub("<redacted-path>", s)
        out = WINDOWS_USER_PROFILE_RE.sub("<redacted-path>", out)
        out = WINDOWS_DRIVE_RE.sub("<redacted-path>", out)
        out = POSIX_HOME_RE.sub("<redacted-home>", out)
        out = POSIX_ABS_RE.sub("<redacted-path>", out)
        for _t, rx in self._tok_rx:
            out = rx.sub("<redacted-token>", out)
        if out != s:
            self.sanitized_fields += 1
        return out

    def assert_clean_json(self, payload: Any) -> None:
        problems = []
        def walk(o):
            if isinstance(o, dict):
                for v in o.values():
                    walk(v)
            elif isinstance(o, list):
                for v in o:
                    walk(v)
            elif isinstance(o, str):
                for name, rx in (("windows_drive", WINDOWS_DRIVE_RE), ("unc", WINDOWS_UNC_RE),
                                 ("posix_home", POSIX_HOME_RE), ("posix_abs", POSIX_ABS_RE)):
                    if rx.search(o):
                        problems.append(f"{name}: pattern matched")
                for _t, rx in self._tok_rx:
                    if rx.search(o):
                        problems.append("forbidden local token present")
        walk(payload)
        if problems:
            raise ValueError(f"sidecar privacy gate failed (fail-closed): {sorted(set(problems))}")


def _b(v: Any) -> bool | None:
    return v if isinstance(v, bool) else None


def _i(v: Any) -> int | None:
    return v if isinstance(v, int) and not isinstance(v, bool) and v >= 0 else None


def _s(san: Sanitizer, v: Any) -> str | None:
    return san.text(v) if isinstance(v, str) and v else None


def _metric_counts(metrics: dict) -> tuple[dict[str, int], int, int]:
    counts: dict[str, int] = {}
    publish_true = 0
    for mv in metrics.values():
        if isinstance(mv, dict):
            st = mv.get("status")
            if isinstance(st, str) and st:
                counts[st] = counts.get(st, 0) + 1
            if mv.get("publish") is True:
                publish_true += 1
    return dict(sorted(counts.items())), publish_true, len(metrics)


def _reasons_from_metrics(metrics: dict, san: Sanitizer) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for mv in metrics.values():
        if isinstance(mv, dict):
            r = mv.get("reasons")
            if isinstance(r, str) and r.strip():
                cleaned = san.text(r.strip()) or ""
                if cleaned and cleaned not in seen:
                    seen.add(cleaned)
                    out.append(cleaned)
    return sorted(out)


def _hash_sources_map_against_disk(impl_dir: Path, sources_map: Any) -> bool | None:
    """Compare recorded {rel_name: sha256} against current on-disk bytes."""
    if not isinstance(sources_map, dict) or not sources_map:
        return None
    for name, expected_sha in sources_map.items():
        if not isinstance(name, str) or not isinstance(expected_sha, str):
            return None
        rel = Path(name)
        if rel.is_absolute() or ".." in rel.parts:
            return False
        f = impl_dir / rel
        try:
            if not f.is_file():
                return False
            if sha256_file(f).lower() != expected_sha.lower():
                return False
        except OSError:
            return False
    return True


def _extract_current_from_source(source_id: str, desc: dict, data: dict, impl_root: Path, san: Sanitizer) -> dict[str, dict]:
    kind = desc["kind"]
    scope = desc["evidence_scope"]
    out: dict[str, dict] = {}

    if kind == "c04_post_audit":
        records = data.get("post_integration_audit")
        if not isinstance(records, dict):
            return out
        for slug, rec in records.items():
            if not isinstance(rec, dict):
                continue
            ok = _b(rec.get("ok"))
            tx = _b(rec.get("transcript_exact_match"))
            if ok is True and tx is True:
                st, rcode = "passed", "verified_pass_in_source"
            elif ok is False:
                st, rcode = "failed", "verification_failed_in_source"
            else:
                st, rcode = "unknown", "verification_failed_in_source"
            meta_chg = _b(rec.get("meta_changed_vs_historical"))
            out[slug] = {
                "source_id": source_id, "evidence_scope": scope,
                "outcome": st, "reason_code": rcode, "recorded_status": None,
                "tests": _i(rec.get("tests")), "tx_match": tx,
                "matches_live_sources": _hash_sources_map_against_disk(impl_root / slug, rec.get("actual_post_integration_source_sha256")),
                "fail_stage": None,
                "screen_eligible": None, "persistent": None, "screen_reason": None,
                "build_ok": None, "meta_unchanged": (not meta_chg) if meta_chg is not None else None,
                "platform_recorded": None,
            }
    elif kind == "c04a_final":
        records = data.get("final_per_slug")
        if not isinstance(records, dict):
            return out
        for slug, rec in records.items():
            if not isinstance(rec, dict):
                continue
            fstatus = rec.get("final_status") if isinstance(rec.get("final_status"), str) else None
            tx = _b(rec.get("transcript_exact_match"))
            if fstatus in ("PASS", "PASS_SAFE_PER_PROCESS_PATH") and tx is True:
                st, rcode = "passed", "verified_pass_in_source"
            elif rec.get("verbatim_1159_passed") is True and tx is False:
                st, rcode = "passed_with_transcript_difference", "passed_with_transcript_difference_in_source"
            elif fstatus in ("FAIL", "FAILED"):
                st, rcode = "failed", "verification_failed_in_source"
            else:
                st, rcode = "unknown", "no_completed_v36_acceptance_record_supplied"
            scr = _b(rec.get("screen_eligible"))
            if scr is None:
                scr = _b(rec.get("git_only_final_screen_eligible"))
            pers = _b(rec.get("persistent_supported"))
            if pers is None:
                pers = _b(rec.get("git_only_final_persistent_supported"))
            tests = _i(rec.get("tests"))
            if tests is None:
                tests = _i(rec.get("verbatim_tests"))
            out[slug] = {
                "source_id": source_id, "evidence_scope": scope,
                "outcome": st, "reason_code": rcode, "recorded_status": _s(san, fstatus),
                "tests": tests, "tx_match": tx,
                "matches_live_sources": None,  # per-file verified hash map not in summary
                "fail_stage": None,
                "screen_eligible": scr, "persistent": pers, "screen_reason": None,
                "build_ok": _b(rec.get("clean_build_verified")), "meta_unchanged": _b(rec.get("meta_unchanged")),
                "platform_recorded": None,
            }
    elif kind == "c04e_summary":
        records = data.get("per_slug")
        screens = data.get("screens") if isinstance(data.get("screens"), dict) else {}
        if not isinstance(records, dict):
            return out
        for slug, rec in records.items():
            if not isinstance(rec, dict):
                continue
            v = rec.get("verify") if isinstance(rec.get("verify"), dict) else {}
            scr = screens.get(slug) if isinstance(screens.get(slug), dict) else {}
            ok_outer = _b(rec.get("ok"))
            tx = _b(v.get("transcript_exact_match"))
            if ok_outer is True and tx is not False:
                st, rcode = "passed", "verified_pass_in_source"
            elif ok_outer is False:
                st, rcode = "failed", "verification_failed_in_source"
            else:
                st, rcode = "unknown", "no_completed_v36_acceptance_record_supplied"
            live_cmp = None
            fm_sha, fr_sha = v.get("fixture_meta_sha256"), v.get("fixture_run_py_sha256")
            if isinstance(fm_sha, str) and isinstance(fr_sha, str):
                ok_m = False
                ok_r = False
                try:
                    ok_m = sha256_file(impl_root / slug / "meta.json") == fm_sha.lower()
                except OSError:
                    pass
                try:
                    ok_r = sha256_file(impl_root / slug / "run.py") == fr_sha.lower()
                except OSError:
                    pass
                live_cmp = bool(ok_m and ok_r and v.get("all_recorded_sources_match_live") is not False)
            else:
                live_cmp = _b(v.get("all_recorded_sources_match_live"))
            out[slug] = {
                "source_id": source_id, "evidence_scope": scope,
                "outcome": st, "reason_code": rcode, "recorded_status": None,
                "tests": _i(v.get("tests")), "tx_match": tx,
                "matches_live_sources": live_cmp,
                "fail_stage": None,
                "screen_eligible": _b(scr.get("eligible")), "persistent": _b(scr.get("persistent_supported")),
                "screen_reason": _s(san, scr.get("reason_text")),
                "build_ok": None, "meta_unchanged": None,
                "platform_recorded": None,
            }
    elif kind == "c04f_final":
        screens = data.get("screens") if isinstance(data.get("screens"), dict) else {}
        v11_all = data.get("verify1159") if isinstance(data.get("verify1159"), dict) else {}
        live_hashes = data.get("live_hashes") if isinstance(data.get("live_hashes"), dict) else {}
        slugs = sorted(set(screens.keys()) | set(v11_all.keys()))
        for slug in slugs:
            scr = screens.get(slug) if isinstance(screens.get(slug), dict) else {}
            v11 = v11_all.get(slug) if isinstance(v11_all.get(slug), dict) else {}
            p_ok = _b(v11.get("passed"))
            tx = _b(v11.get("transcript_exact_match"))
            if p_ok is True and tx is True:
                st, rcode = "passed", "verified_pass_in_source"
            elif p_ok is False:
                st, rcode = "failed", "verification_failed_in_source"
            else:
                st, rcode = "unknown", "no_completed_v36_acceptance_record_supplied"
            prefix = f"implementations/{slug}/"
            rel_hashes = {k[len(prefix):]: val for k, val in live_hashes.items() if isinstance(k, str) and k.startswith(prefix) and isinstance(val, str)}
            live_cmp = _hash_sources_map_against_disk(impl_root / slug, rel_hashes) if rel_hashes else None
            plat = scr.get("native_platform")
            out[slug] = {
                "source_id": source_id, "evidence_scope": scope,
                "outcome": st, "reason_code": rcode, "recorded_status": None,
                "tests": _i(v11.get("tests")), "tx_match": tx,
                "matches_live_sources": live_cmp,
                "fail_stage": None,
                "screen_eligible": _b(scr.get("eligible")), "persistent": _b(scr.get("persistent_supported")),
                "screen_reason": _s(san, scr.get("reason")),
                "build_ok": _b(scr.get("build_ok")), "meta_unchanged": None,
                "platform_recorded": _s(san, plat) if plat else None,
            }
    elif kind == "c04c_summary":
        records = data.get("results")
        if not isinstance(records, dict):
            return out
        for slug, rec in records.items():
            if not isinstance(rec, dict):
                continue
            ok = _b(rec.get("ok"))
            if ok is True:
                st, rcode = "passed", "verified_pass_in_source"
            elif ok is False:
                st, rcode = "failed", "verification_failed_in_source"
            else:
                st, rcode = "unknown", "no_completed_v36_acceptance_record_supplied"
            v11 = rec.get("verify1159") if isinstance(rec.get("verify1159"), dict) else {}
            scr_sum = rec.get("screen_summary") if isinstance(rec.get("screen_summary"), dict) else {}
            if not scr_sum and isinstance(rec.get("screen"), dict):
                # Fail-stop summary stores screen under 'screen' in some entries.
                scr_sum = rec["screen"] if isinstance(rec.get("screen"), dict) else {}
            build_sum = rec.get("build_summary") if isinstance(rec.get("build_summary"), dict) else {}
            screen_for_plat = rec.get("screen") if isinstance(rec.get("screen"), dict) else {}
            plat = screen_for_plat.get("native_platform") or scr_sum.get("native_platform")
            tests = _i(v11.get("tests"))
            tx = _b(v11.get("transcript_exact_match"))
            scr = _b(scr_sum.get("eligible"))
            pers = _b(scr_sum.get("persistent_supported"))
            out[slug] = {
                "source_id": source_id, "evidence_scope": scope,
                "outcome": st, "reason_code": rcode, "recorded_status": None,
                "tests": tests, "tx_match": tx,
                "matches_live_sources": _hash_sources_map_against_disk(impl_root / slug, v11.get("sources_map")),
                "fail_stage": _s(san, rec.get("fail_stage")),
                "screen_eligible": scr, "persistent": pers, "screen_reason": _s(san, scr_sum.get("reason")),
                "build_ok": _b(build_sum.get("build_ok")), "meta_unchanged": _b(v11.get("meta_unchanged")),
                "platform_recorded": _s(san, plat) if plat else None,
            }
    elif kind == "c04g_summary":
        slug = data.get("slug") if isinstance(data.get("slug"), str) else None
        if slug and isinstance(data.get("verify1159"), dict):
            v11 = data["verify1159"]
            scr_top = data.get("screen") if isinstance(data.get("screen"), dict) else {}
            scr = scr_top.get("record") if isinstance(scr_top.get("record"), dict) else scr_top
            p_ok = _b(v11.get("passed_flag")) or _b(v11.get("passed"))
            tx = _b(v11.get("transcript_exact_match"))
            ok_outer = _b(data.get("ok"))
            if ok_outer is True and p_ok is True and tx is True:
                st, rcode = "passed", "verified_pass_in_source"
            elif ok_outer is False or p_ok is False:
                st, rcode = "failed", "verification_failed_in_source"
            else:
                st, rcode = "unknown", "no_completed_v36_acceptance_record_supplied"
            live_cmp = None
            mrs, msha = data.get("main_rs_sha256"), data.get("meta_sha256")
            if isinstance(mrs, str) and isinstance(msha, str):
                try:
                    live_cmp = bool(
                        sha256_file(impl_root / slug / "src/main.rs") == mrs.lower()
                        and sha256_file(impl_root / slug / "meta.json") == msha.lower()
                    )
                except OSError:
                    live_cmp = False
            steps_d = data.get("steps") if isinstance(data.get("steps"), dict) else {}
            build_d = steps_d.get("live_cargo_build") if isinstance(steps_d.get("live_cargo_build"), dict) else {}
            out[slug] = {
                "source_id": source_id, "evidence_scope": scope,
                "outcome": st, "reason_code": rcode, "recorded_status": None,
                "tests": _i(v11.get("tests")), "tx_match": tx,
                "matches_live_sources": live_cmp,
                "fail_stage": None,
                "screen_eligible": _b(scr.get("eligible")), "persistent": _b(scr.get("persistent_supported")),
                "screen_reason": _s(san, scr.get("reason")),
                "build_ok": _b(build_d.get("ok")),
                "meta_unchanged": _b(v11.get("meta_unchanged")),
                "platform_recorded": _s(san, scr.get("native_platform")) if scr.get("native_platform") else None,
            }
    return out


def _check_source_path_allowed(rel_path: str) -> None:
    if ("\\" in rel_path or re.match(r"^[A-Za-z]:", rel_path) or rel_path.startswith("/")
            or ".." in rel_path.split("/")):
        raise ValueError(f"source path must be repo-relative posix: {rel_path!r}")
    low = rel_path.lower()
    for pref in FORBIDDEN_SOURCE_PREFIXES:
        if low.startswith(pref.lower()):
            raise ValueError(f"refusing private/raw/dataset source path: {rel_path}")


def generate_sidecar(repo_root: str | Path, source_descriptors: dict[str, dict] | None = None,
                     generated_at: str | None = None,
                     extra_forbidden_tokens: Iterable[str] = ()) -> dict:
    repo = Path(repo_root).resolve()
    descs = source_descriptors if source_descriptors is not None else DEFAULT_SOURCE_DESCRIPTORS
    gen_ts = generated_at or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    san = Sanitizer(repo, extra_forbidden_tokens)

    provenance_sources: dict[str, dict] = {}
    loaded: dict[str, Any] = {}

    def register_file_source(key: str, rel_path: str, role: str, evidence_generation: str) -> None:
        _check_source_path_allowed(rel_path)
        p = repo / rel_path
        if not p.is_file():
            return  # Optional local evidence not present: skip, entries degrade to explicit unknown.
        rp = p.resolve()
        if not rp.is_relative_to(repo):
            raise ValueError(f"source path escapes repository root: {rel_path!r}")
        raw = rp.read_bytes()
        provenance_sources[key] = {
            "path": rel_path,
            "sha256": sha256_bytes(raw),
            "bytes": len(raw),
            "role": role,
            "evidence_generation": evidence_generation,
        }
        loaded[key] = (json.loads(raw.decode("utf-8")), rel_path)

    for key, d in descs.items():
        if "path" in d and d["path"]:
            register_file_source(key, d["path"], d["role"], d["evidence_generation"])

    # Load baseline datasets (dicts) with safe defaults.
    base_corr = loaded.get("baseline_correctness", ({}, None))[0] or {}
    base_ps = loaded.get("baseline_status_recount", ({}, None))[0] or {}
    base_prog = loaded.get("baseline_progress", ({}, None))[0] or {}
    policy = loaded.get("current_v36_policy", ({}, None))[0] or {}

    ps_languages = base_ps.get("languages") if isinstance(base_ps.get("languages"), dict) else {}
    prog_languages = {}
    for row in (base_prog.get("languages") or []):
        if isinstance(row, dict) and isinstance(row.get("id"), str):
            prog_languages[row["id"]] = row

    timing_authorized = _b(policy.get("timingAuthorized")) if policy else None
    pending_list = policy.get("appliedPendingAcceptance") if isinstance(policy.get("appliedPendingAcceptance"), list) else []
    pending_set = {x for x in pending_list if isinstance(x, str)}

    # Load and extract current V3.6 records by source.
    current_by_source: dict[str, dict[str, dict]] = {}
    for key in CURRENT_ACCEPTANCE_PRECEDENCE:
        desc = descs.get(key)
        if not desc or key not in loaded:
            continue
        current_by_source[key] = _extract_current_from_source(key, desc, loaded[key][0], repo / "implementations", san)

    # Environment definitions (one per baseline, one per current evidence source, one for unrecorded current).
    env_defs: dict[str, dict] = {
        "env_baseline_historical": {
            "label": "Historical baseline environment (explicit environment_id not present in baseline input files)",
            "environment_id_recorded": None,
            "status": "unknown",
            "source_ref": "baseline_status_recount" if "baseline_status_recount" in provenance_sources else None,
        },
        "env_current_unrecorded": {
            "label": "No V3.6 execution environment recorded for this entry in supplied sources",
            "environment_id_recorded": None,
            "status": "unknown",
            "source_ref": "current_v36_policy" if "current_v36_policy" in provenance_sources else None,
        },
    }
    env_ref_for_source: dict[str, str] = {}
    for key in current_by_source:
        raw_env_id = loaded[key][0].get("environment_id") if isinstance(loaded[key], tuple) else None
        if not isinstance(raw_env_id, str):
            raw_env_id = loaded[key][0].get("environment") if isinstance(loaded[key][0].get("environment"), str) else None
        env_id_clean = _s(san, raw_env_id)
        env_key = f"env_current_{key}"
        env_defs[env_key] = {
            "label": _s(san, descs[key].get("label")) or key,
            "environment_id_recorded": env_id_clean,
            "status": "recorded" if env_id_clean else "unknown",
            "source_ref": key if key in provenance_sources else None,
        }
        env_ref_for_source[key] = env_key

    entries: dict[str, dict] = {}
    impl_root = repo / "implementations"
    meta_files = sorted(impl_root.glob("*/meta.json")) if impl_root.is_dir() else []
    for mp in meta_files:
        slug_dir = mp.parent.name
        meta_rel = f"implementations/{slug_dir}/meta.json"
        register_file_source(f"wt_meta_{slug_dir}", meta_rel, f"Current on-disk manifest for {slug_dir}", "working_tree_now")
        meta = loaded[f"wt_meta_{slug_dir}"][0]
        slug = meta.get("slug") if isinstance(meta.get("slug"), str) else slug_dir
        mkey = f"wt_meta_{slug_dir}"
        has_base_corr = slug in base_corr and isinstance(base_corr[slug], dict)
        bc = base_corr.get(slug, {}) if has_base_corr else {}
        has_ps = slug in ps_languages and isinstance(ps_languages[slug], dict)
        ps = ps_languages.get(slug, {}) if has_ps else {}
        has_prog = slug in prog_languages
        pr = prog_languages.get(slug, {}) if has_prog else {}

        # --- Baseline block (pure baseline fields, separate from current) ---
        b_pass = _b(bc.get("passed")) if has_base_corr else None
        b_corr_status = "passed" if b_pass is True else ("failed" if b_pass is False else "unknown")
        b_executable = _b(pr.get("executable")) if has_prog else None
        b_exec_status = "executable" if b_executable is True else ("not_executable" if b_executable is False else "unknown")
        comp = meta.get("compiler") if isinstance(meta.get("compiler"), dict) else {}
        cname = _s(san, comp.get("name")) if comp.get("name") else None
        cver = _s(san, comp.get("version")) if isinstance(comp.get("version"), str) and comp.get("version") else None
        ttools = [_s(san, t) or "" for t in (meta.get("toolchain") or []) if isinstance(t, str)]
        ne = _b(ps.get("native_eligible")) if has_ps else None
        ne_status = "eligible" if ne is True else ("not_eligible" if ne is False else "unknown")
        mrecs = ps.get("metrics") if isinstance(ps.get("metrics"), dict) else {}
        mcounts, mpub, mtot = _metric_counts(mrecs) if has_ps and mrecs else ({}, None, None)
        notes_clean = _s(san, ps.get("notes")) if ps.get("notes") else None
        metric_reasons = _reasons_from_metrics(mrecs, san) if mrecs else []
        failed_reasons: list[str] = []
        if isinstance(ps.get("failed_sessions"), list):
            for fs in ps["failed_sessions"]:
                if isinstance(fs, dict) and isinstance(fs.get("reason"), str) and fs["reason"]:
                    fr = san.text(fs["reason"])
                    if fr and fr not in failed_reasons:
                        failed_reasons.append(fr)
        m_exp_status = "reasons_recorded" if (metric_reasons or failed_reasons or notes_clean) else ("none_recorded" if has_ps else "unknown")
        failed_sess_count = len(ps["failed_sessions"]) if isinstance(ps.get("failed_sessions"), list) else None

        base_refs = [r for r in [
            "baseline_correctness" if has_base_corr else None,
            "baseline_progress" if has_prog else None,
            mkey, "baseline_status_recount" if has_ps else None,
        ] if r and r in provenance_sources]

        baseline_block = {
            "correctness_coverage": {
                "status": b_corr_status, "passed_flag": b_pass, "tests": _i(bc.get("tests")) if has_base_corr else None,
                "source_ref": "baseline_correctness" if has_base_corr else None,
            },
            "runtime_availability": {
                "status": b_exec_status, "executable_recorded": b_executable,
                "source_ref": "baseline_progress" if has_prog else None,
            },
            "toolchain_compatibility": {
                "compiler_name_declared": cname, "compiler_version_declared": cver,
                "version_status": "declared" if cver is not None else "unspecified",
                "manifest_toolchain_tokens": ttools, "source_ref": mkey,
            },
            "benchmark_eligibility": {
                "status": ne_status, "native_eligible_recorded": ne,
                "source_ref": "baseline_status_recount" if has_ps else None,
            },
            "metric_availability": {
                "status": "recorded" if (has_ps and mrecs) else "unknown",
                "metric_status_counts": mcounts, "available_metrics_recorded": _i(ps.get("available_metrics")) if has_ps else None,
                "metrics_marked_publish_count": mpub, "total_metrics_recorded": mtot,
                "source_ref": "baseline_status_recount" if has_ps else None,
            },
            "validation_status": {
                "correctness_passed_recorded": _b(ps.get("correctness_passed")) if has_ps else b_pass,
                "checks_recorded": _i(ps.get("checks")) if has_ps else (_i(bc.get("tests")) if has_base_corr else None),
                "failed_session_count_recorded": failed_sess_count,
                "source_ref": "baseline_status_recount" if has_ps else ("baseline_correctness" if has_base_corr else None),
            },
            "missing_measurement_explanations": {
                "status": m_exp_status, "notes_recorded": notes_clean,
                "metric_reasons": metric_reasons, "failed_session_reasons": failed_reasons,
                "source_ref": "baseline_status_recount" if has_ps else None,
            },
            "environment_identifiers": {
                "environment_ref": "env_baseline_historical", "environment_id_recorded": None,
                "status": "unknown", "platform_recorded": None,
            },
            "provenance": {"source_refs": sorted(set(base_refs)), "evidence_generation": "baseline"},
        }

        # --- Current block ---
        base_sources = bc.get("sources") if isinstance(bc.get("sources"), dict) else {}
        cur_src_list = meta.get("source_files") if isinstance(meta.get("source_files"), list) else []
        cur_src_names = [s for s in cur_src_list if isinstance(s, str)]
        base_names = [k for k in base_sources.keys() if isinstance(k, str)]
        added_files = sorted(s for s in cur_src_names if s not in base_sources)
        removed_files = sorted(s for s in base_names if s not in cur_src_names)
        changed_files: list[str] = []
        missing_files: list[str] = []
        for name in cur_src_names:
            f = impl_root / slug_dir / Path(name)
            try:
                if not f.is_file():
                    missing_files.append(name)
                    continue
            except OSError:
                missing_files.append(name)
                continue
            actual_sha = sha256_file(f)
            if name in base_sources and isinstance(base_sources[name], str):
                if actual_sha.lower() != base_sources[name].lower():
                    changed_files.append(name)
        try:
            meta_sha_now = sha256_file(mp)
        except OSError:
            meta_sha_now = None
        meta_changed = (meta_sha_now != bc.get("meta_sha256")) if (meta_sha_now is not None and isinstance(bc.get("meta_sha256"), str)) else None
        if not has_base_corr or missing_files:
            cur_src_status = "unknown"
        elif changed_files or added_files or removed_files or meta_changed is True:
            cur_src_status = "modified_since_baseline"
        else:
            cur_src_status = "matches_baseline"

        # Collect covering current sources; prefer verified-live-hash matches, then unknown currency.
        covering = [k for k in CURRENT_ACCEPTANCE_PRECEDENCE if slug in current_by_source.get(k, {})]
        pref_match = [k for k in covering if current_by_source[k][slug]["matches_live_sources"] is True]
        pref_unk = [k for k in covering if current_by_source[k][slug]["matches_live_sources"] is None]
        primary_key = ((pref_match or pref_unk or covering) or [None])[0]
        others = [current_by_source[k][slug]["source_id"] for k in covering if k != primary_key]
        crec = current_by_source[primary_key][slug] if primary_key else None
        currency_mismatch = bool(crec is not None and crec["matches_live_sources"] is False)

        # Prefer screen info from any covering source that actually recorded it.
        screen_rec = next((current_by_source[k][slug] for k in covering if current_by_source[k][slug]["screen_eligible"] is not None), None)
        scr_el = screen_rec["screen_eligible"] if screen_rec else None
        scr_status_rt = "screen_eligible" if scr_el is True else ("screen_ineligible" if scr_el is False else "unknown")
        scr_status_be = "eligible" if scr_el is True else ("not_eligible" if scr_el is False else "unknown")

        is_pending = slug in pending_set
        if crec is not None and currency_mismatch:
            c_outcome = "unknown"
            c_corr_rc = "verified_sources_differ_from_current_disk"
            v_reason_code = "verified_sources_differ_from_current_disk"
            c_scope = crec["evidence_scope"]
            c_src_ref = crec["source_id"]
            c_env_ref = env_ref_for_source.get(primary_key, "env_current_unrecorded")
            c_env_id = env_defs[c_env_ref]["environment_id_recorded"]
            c_env_status = env_defs[c_env_ref]["status"]
            c_plat = crec["platform_recorded"]
        elif crec is not None:
            c_outcome = crec["outcome"]
            c_corr_rc = crec["reason_code"]
            v_reason_code = {"passed": "pass_in_supplied_source", "passed_with_transcript_difference": "transcript_difference_in_source", "failed": "fail_in_supplied_source", "unknown": "no_completed_v36_acceptance_record_supplied"}[c_outcome]
            c_scope = crec["evidence_scope"]
            c_src_ref = crec["source_id"]
            c_env_ref = env_ref_for_source.get(primary_key, "env_current_unrecorded")
            c_env_id = env_defs[c_env_ref]["environment_id_recorded"]
            c_env_status = env_defs[c_env_ref]["status"]
            c_plat = crec["platform_recorded"]
        else:
            c_outcome = "unknown"
            if is_pending:
                c_corr_rc = "pending_post_integration_acceptance"
                v_reason_code = "pending_post_integration_acceptance"
            else:
                c_corr_rc = "no_completed_v36_acceptance_record_supplied"
                v_reason_code = "no_completed_v36_acceptance_record_supplied"
            c_scope = "none_recorded"
            c_src_ref = None
            c_env_ref = "env_current_unrecorded"
            c_env_id = None
            c_env_status = "unknown"
            c_plat = None

        build_ok = (crec["build_ok"] if (crec and crec["build_ok"] is not None) else (screen_rec["build_ok"] if screen_rec else None))
        meta_unch = (crec or screen_rec or {}).get("meta_unchanged") if (crec or screen_rec) else None
        meta_unch_val = crec["meta_unchanged"] if (crec and crec["meta_unchanged"] is not None) else (screen_rec["meta_unchanged"] if screen_rec else None)
        tc_status = "recorded" if (build_ok is not None or meta_unch_val is not None) else "unknown"
        tc_src_ref = (crec["source_id"] if (crec and (crec["build_ok"] is not None or crec["meta_unchanged"] is not None)) else (screen_rec["source_id"] if (screen_rec and (screen_rec["build_ok"] is not None or screen_rec["meta_unchanged"] is not None)) else None))
        rt_src_ref = screen_rec["source_id"] if screen_rec else None

        current_reasons = [{
            "code": "v36_timing_not_authorized" if timing_authorized is False else "timing_policy_source_missing",
            "detail": ("V3.6 timing measurements are not authorized (timingAuthorized=false in STATUS.json); baseline metric grades are not reused as current."
                       if timing_authorized is False else
                       "V3.6 timing policy flag not available in supplied STATUS.json; no V3.6 metric grades are asserted."),
            "source_ref": "current_v36_policy" if "current_v36_policy" in provenance_sources else None,
        }]
        if c_outcome == "unknown" and not currency_mismatch:
            current_reasons.append({
                "code": c_corr_rc,
                "detail": ("Slug is listed in recorded STATUS.appliedPendingAcceptance and has no completed result in supplied V3.6 acceptance sources."
                           if is_pending else
                           "Slug has no completed result in supplied V3.6 acceptance sources; status kept explicit unknown rather than inferred from baseline."),
                "source_ref": "current_v36_policy" if (is_pending and "current_v36_policy" in provenance_sources) else None,
            })
        if crec is not None and crec["fail_stage"]:
            current_reasons.append({
                "code": "v36_verification_fail_stage_recorded",
                "detail": f"Supplied V3.6 evidence recorded fail_stage={crec['fail_stage']}",
                "source_ref": crec["source_id"],
            })
        if crec is not None and crec["matches_live_sources"] is False:
            current_reasons.append({
                "code": "verified_sources_differ_from_current_disk",
                "detail": "Recorded verified source hashes differ from current working-tree source bytes; verification applied to those recorded bytes, not current disk.",
                "source_ref": crec["source_id"],
            })
        if scr_el is None:
            current_reasons.append({
                "code": "no_v36_screen_record_supplied",
                "detail": "No V3.6 screen eligibility result is present in supplied V3.6 evidence sources for this slug; eligibility kept unknown.",
                "source_ref": None,
            })

        cur_refs = [r for r in [c_src_ref, tc_src_ref, rt_src_ref, "current_v36_policy" if "current_v36_policy" in provenance_sources else None, mkey] if r and r in provenance_sources]

        current_block = {
            "source_currency": {
                "status": cur_src_status,
                "changed_source_files": sorted(changed_files),
                "added_source_files": added_files,
                "removed_source_files": removed_files,
                "missing_on_disk_files": sorted(missing_files),
                "meta_changed_vs_baseline": meta_changed,
                "compared_to_source_ref": "baseline_correctness",
                "source_ref": mkey,
            },
            "correctness_coverage": {
                "status": c_outcome, "recorded_status": crec["recorded_status"] if crec else None,
                "tests_recorded": crec["tests"] if crec else None,
                "transcript_exact_match": crec["tx_match"] if crec else None,
                "matches_current_working_tree_sources": crec["matches_live_sources"] if crec else None,
                "evidence_scope": c_scope, "reason_code": c_corr_rc, "source_ref": c_src_ref,
            },
            "runtime_availability": {
                "status": scr_status_rt, "screen_eligible_recorded": scr_el,
                "persistent_supported_recorded": (screen_rec["persistent"] if screen_rec else None),
                "reason_recorded": (screen_rec["screen_reason"] if screen_rec else None),
                "reason_code": "recorded_in_v36_screen_evidence" if screen_rec else "no_v36_screen_record_supplied",
                "source_ref": rt_src_ref,
            },
            "toolchain_compatibility": {
                "status": tc_status,
                "compiler_name_declared_now": cname,
                "build_recorded_ok": build_ok,
                "meta_unchanged_vs_historical": meta_unch_val,
                "source_ref": tc_src_ref,
            },
            "benchmark_eligibility": {
                "status": scr_status_be, "screen_eligible_recorded": scr_el,
                "evidence_scope": (screen_rec["evidence_scope"] if screen_rec else "none_recorded"),
                "reason_code": "recorded_screen_eligibility" if screen_rec else "no_v36_screen_record_supplied",
                "source_ref": rt_src_ref,
            },
            "metric_availability": {
                "status": "no_v36_metric_observations_recorded" if timing_authorized is False else "unknown",
                "timing_authorized_recorded": timing_authorized,
                "new_metric_status_counts": None,
                "reason": "v36_timing_not_authorized" if timing_authorized is False else "timing_policy_source_missing",
                "source_ref": "current_v36_policy" if "current_v36_policy" in provenance_sources else None,
            },
            "validation_status": {
                "outcome": c_outcome, "pending_post_integration_acceptance": is_pending,
                "fail_stage_recorded": (crec["fail_stage"] if crec else None),
                "other_current_sources_covering_slug": others,
                "reason_code": v_reason_code, "source_ref": c_src_ref,
            },
            "missing_measurement_explanations": {
                "status": "explicit_reasons_recorded", "reasons": current_reasons,
            },
            "environment_identifiers": {
                "environment_ref": c_env_ref, "environment_id_recorded": c_env_id,
                "status": c_env_status, "platform_recorded": c_plat,
            },
            "provenance": {"source_refs": sorted(set(cur_refs)), "evidence_generation": "current"},
        }

        ps_class = ps.get("classification") if isinstance(ps.get("classification"), str) and ps.get("classification") else "unknown"
        entries[slug] = {
            "slug": slug,
            "name": _s(san, meta.get("language")) or slug,
            "classification": _s(san, ps_class) or "unknown",
            "baseline": baseline_block,
            "current": current_block,
        }

    outcome_counts = {"passed": 0, "passed_with_transcript_difference": 0, "failed": 0, "unknown": 0}
    screen_counts = {"eligible": 0, "not_eligible": 0, "unknown": 0}
    modified_count = 0
    no_record_count = 0
    for e in entries.values():
        cur = e["current"]
        outcome_counts[cur["correctness_coverage"]["status"]] += 1
        screen_counts[cur["benchmark_eligibility"]["status"]] += 1
        if cur["source_currency"]["status"] == "modified_since_baseline":
            modified_count += 1
        if cur["correctness_coverage"]["evidence_scope"] == "none_recorded":
            no_record_count += 1

    script_path = Path(__file__).resolve()
    sidecar = {
        "schema_version": SCHEMA_VERSION,
        "artifact_type": "langmetry-v36-website-sidecar",
        "release_status": "LOCAL_ONLY_OWNER_REVIEW_REQUIRED",
        "generated_at": gen_ts,
        "generator": {
            "name": "generate_v36_sidecar.py",
            "version": GENERATOR_VERSION,
            "script_sha256": sha256_file(script_path),
        },
        "scope": {
            "entry_keys": "implementation slugs from implementations/*/meta.json",
            "implementation_count": len(entries),
            "baseline_generation": "historical_baseline_v35_and_v351_not_current",
            "current_generation": "supplied_v36_evidence_only_unknown_when_absent",
        },
        "privacy": {
            "classification": "whitelist_projection_no_private_records",
            "excluded_record_classes": [
                "raw_timing_and_resource_samples",
                "raw_stdout_stderr_and_session_logs",
                "per_metric_medians_and_observation_counts",
                "user_profile_and_absolute_checkout_paths",
                "machine_identifiers_and_hostnames",
                "restricted_dataset_tables_and_bundles",
                "provisional_pldb_candidate_metadata",
                "environment_variable_values_and_env_paths",
            ],
            "sanitized_text_fields": san.sanitized_fields,
            "forbidden_hits_after_gate": 0,
        },
        "provenance": {"sources": provenance_sources, "referential_integrity_checked": False},
        "environment_identifiers": env_defs,
        "summary": {
            "implementation_count": len(entries),
            "current_correctness_status_counts": outcome_counts,
            "current_screen_eligibility_counts": screen_counts,
            "sources_modified_since_baseline_count": modified_count,
            "entries_with_no_v36_acceptance_record": no_record_count,
        },
        "entries": dict(sorted(entries.items())),
    }

    _assert_referential_integrity(sidecar)
    sidecar["provenance"]["referential_integrity_checked"] = True
    san.assert_clean_json(sidecar)
    return sidecar


def _assert_referential_integrity(sidecar: dict) -> None:
    srcs = set(sidecar["provenance"]["sources"].keys())
    envs = set(sidecar["environment_identifiers"].keys())
    for env_k, env_def in sidecar["environment_identifiers"].items():
        sr = env_def.get("source_ref")
        if sr is not None and sr not in srcs:
            raise AssertionError(f"environment {env_k} source_ref {sr} missing from provenance.sources")

    def walk(obj: Any) -> None:
        if isinstance(obj, dict):
            for k, v in obj.items():
                if k == "source_ref" and v is not None and v not in srcs:
                    raise AssertionError(f"unresolved source_ref: {v}")
                if k == "environment_ref" and v not in envs:
                    raise AssertionError(f"unresolved environment_ref: {v}")
                walk(v)
        elif isinstance(obj, list):
            for item in obj:
                walk(item)

    for slug, entry in sidecar["entries"].items():
        for part in ("baseline", "current"):
            srefs = entry[part]["provenance"]["source_refs"]
            if not srefs:
                raise AssertionError(f"{slug} {part} provenance.source_refs must be non-empty")
            for sr in srefs:
                if sr not in srcs:
                    raise AssertionError(f"{slug} {part} provenance ref {sr} missing")
        walk(entry)


def write_sidecar_atomic(sidecar: dict, output_path: str | Path) -> None:
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    data = (json.dumps(sidecar, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    tmp = out.with_name(out.name + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, out)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Generate offline V3.6 website compatibility sidecar JSON.")
    p.add_argument("--repo-root", default=None, help="Repository root (default: parent of scripts/ when promoted)")
    p.add_argument("--output", required=True, help="Output JSON path (new sidecar file; never edits existing files)")
    p.add_argument("--generated-at", default=None, help="Fixed ISO UTC timestamp YYYY-MM-DDTHH:MM:SSZ for reproducible output")
    args = p.parse_args(argv)

    script_path = Path(__file__).resolve()
    default_repo = script_path.parent.parent if script_path.parent.name == "scripts" and (script_path.parent.parent / "registry").is_dir() else None
    repo = Path(args.repo_root).resolve() if args.repo_root else default_repo
    if repo is None:
        raise SystemExit("--repo-root is required when running from staging directory")

    sidecar = generate_sidecar(repo, generated_at=args.generated_at)
    write_sidecar_atomic(sidecar, args.output)
    print(f"Wrote V3.6 sidecar to {args.output} ({sidecar['summary']['implementation_count']} implementations)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
