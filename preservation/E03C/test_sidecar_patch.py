"""E03C portable offline synthetic regression tests for sidecar generator patch.

Run via run_tdd.py (sets E03C_GEN_PATH). Zero OS subprocesses or executables;
all process creation APIs hard-blocked in setUp. Synthetic repos are built in
temp dirs under work/v36/E03C/tmp with dynamically computed synthetic hashes.
No dependency on production aggregate counts (e.g. 102/17/15).
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

TEST_FILE = Path(__file__).resolve()
E03C = TEST_FILE.parent
REAL_REPO = TEST_FILE.parents[3]
TMP_ROOT = E03C / "tmp"
TMP_ROOT.mkdir(parents=True, exist_ok=True)
SCHEMA = json.loads((REAL_REPO / "spec/v36-website-sidecar.schema.json").read_text(encoding="utf-8"))


def load_gen(path_str: str):
    spec = importlib.util.spec_from_file_location("e03c_gen_target_" + hashlib.sha256(path_str.encode()).hexdigest()[:8], path_str)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


GEN_PATH = os.environ.get("E03C_GEN_PATH") or str(E03C / "generate_v36_sidecar.py")


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def write_j(p: Path, obj) -> bytes:
    p.parent.mkdir(parents=True, exist_ok=True)
    b = (json.dumps(obj, indent=2, sort_keys=True) + "\n").encode("utf-8")
    p.write_bytes(b)
    return b


def build_synthetic_repo(base: Path, subset: list[str] | None = None, with_work_evidence: bool = True, include_c04l: bool = True) -> dict:
    all_slugs = ["ada", "sibilant", "smalltalk", "angelscript", "nushell", "squirrel", "autohotkey", "rebol"]
    slugs = subset if subset is not None else all_slugs
    base.mkdir(parents=True, exist_ok=True)

    # Baseline vs live source plans per slug
    baseline_meta: dict[str, dict] = {}
    live_meta: dict[str, dict] = {}
    live_files: dict[str, dict[str, bytes]] = {}
    baseline_files: dict[str, dict[str, bytes]] = {}

    for s in slugs:
        if s == "sibilant":
            core = {"calc.sibilant": f"synth sibilant core {s}\n".encode()}
            b_meta = {"language": "Sibilant", "slug": s, "source": "calc.sibilant", "source_files": ["calc.sibilant"], "run": [["node", "calc.js"]], "build": [["sibilant"]], "compiler": {"name": "sibilant", "version": "0.5.6"}, "toolchain": ["sibilant"]}
            l_meta = dict(b_meta, source_files=["calc.sibilant", "build.js"], build=[["node", "build.js"]])
            lf = {**core, "build.js": b"// synthetic build wrapper\nconsole.log('ok');\n"}
            bf = dict(core)
        elif s == "smalltalk":
            l_meta = {"language": "Smalltalk", "slug": s, "source": "calc.st", "source_files": ["calc.st", "run_st.py"], "run": [["py", "-3", "run_st.py"]], "build": None, "compiler": {"name": "Pharo", "version": "14"}, "toolchain": ["PharoConsole"]}
            b_meta = dict(l_meta)
            lf = {"calc.st": b"'synth st'\n", "run_st.py": b"# synthetic promoted run_st wrapper\n"}
            bf = {"calc.st": b"'synth st'\n", "run_st.py": b"# synthetic original run_st wrapper\n"}
        elif s == "angelscript":
            b_meta = {"language": "AngelScript", "slug": s, "source": "calc.as", "source_files": ["calc.as"], "run": [["node", "run.js"]], "build": None, "compiler": {"name": "AngelScript", "version": "2.39"}, "toolchain": ["g++"]}
            l_meta = dict(b_meta, source_files=["calc.as", "build.py"])
            lf = {"calc.as": b"// calc as\n", "build.py": b"# synth build.py\n"}
            bf = {"calc.as": b"// calc as\n"}
        elif s == "rebol":
            l_meta = {"language": "Rebol", "slug": s, "source": "calc.r3", "source_files": ["calc.r3", "run.py"], "run": [["py", "-3", "run.py"]], "build": None, "compiler": {"name": "rebol", "version": "3.22"}, "toolchain": ["rebol"]}
            b_meta = dict(l_meta)
            lf = {"calc.r3": b"Rebol []\n", "run.py": b"# modified offline EREB4 run.py\n"}
            bf = {"calc.r3": b"Rebol []\n", "run.py": b"# original run.py\n"}
        else:
            ext = {"ada": "adb", "nushell": "nu", "squirrel": "nut", "autohotkey": "ahk"}[s]
            l_meta = {"language": s.title(), "slug": s, "source": f"calc.{ext}", "source_files": [f"calc.{ext}"], "run": [["py", "-3", "run.py"]], "build": None, "compiler": {"name": s, "version": "1.0"}, "toolchain": [s]}
            b_meta = dict(l_meta)
            lf = {f"calc.{ext}": f"-- synthetic core {s}\n".encode()}
            bf = dict(lf)

        live_meta[s] = l_meta
        baseline_meta[s] = b_meta
        live_files[s] = lf
        baseline_files[s] = bf

        # Write live implementation files + meta.json (compact JSON bytes with LF)
        impl = base / "implementations" / s
        for fn, content in lf.items():
            (impl / fn).parent.mkdir(parents=True, exist_ok=True)
            (impl / fn).write_bytes(content)
        (impl / "meta.json").parent.mkdir(parents=True, exist_ok=True)
        (impl / "meta.json").write_bytes((json.dumps(l_meta, indent=2) + "\n").encode("utf-8"))

    # Baseline registry hashes computed from synthetic baseline bytes (baseline meta serialized same way)
    corr = {}
    tx_bytes_by_slug = {}
    for s in slugs:
        bm_bytes = (json.dumps(baseline_meta[s], indent=2) + "\n").encode("utf-8")
        bsrc = {fn: sha(content) for fn, content in baseline_files[s].items()}
        cb = json.dumps([["synth-transcript", s, 0, "14\n", ""]]).encode("utf-8")
        tx_bytes_by_slug[s] = cb
        corr[s] = {
            "language": s, "passed": True, "tests": 1159, "failures": [], "sources": bsrc,
            "meta_sha256": sha(bm_bytes), "transcript_sha256": sha(cb),
        }

    write_j(base / "registry/correctness-v35.json", corr)
    write_j(base / "registry/project-status.json", {
        "languages": {
            s: {
                "name": live_meta[s]["language"], "classification": "language",
                "native_eligible": (s == "ada"), "available_metrics": (1 if s == "ada" else 0),
                "correctness_passed": True, "checks": 1159, "failed_sessions": [],
                "metrics": {"accuracy": {"status": ("Stable" if s == "ada" else "Unavailable"), "publish": False}},
                "notes": "synthetic baseline note",
            } for s in slugs
        }
    })
    write_j(base / "registry/progress.json", {"languages": [{"id": s, "executable": True} for s in slugs]})
    write_j(base / "work/v36/STATUS.json", {
        "timingAuthorized": False,
        "desktopExclusions": ["AutoHotkey", "REBOL"],
        "blockedExecutions": ["REBOL Windows including version probes and live acceptance", "bare bash on Windows"],
        "gates": ["approved", "pending"],
    })

    meta_live_sha = {s: sha((base / "implementations" / s / "meta.json").read_bytes()) for s in slugs}

    if not with_work_evidence:
        return {"slugs": slugs, "calls_sha": {s: corr[s]["transcript_sha256"] for s in slugs}}

    # --- C04I staged bundle (hash-linked via relative fixture paths) ---
    if "sibilant" in slugs:
        run_dir = base / "work/v36/C04I/runs/exec_01"
        fx_impl = base / "work/v36/C04I/runs/exec_01/verify_fixture/implementations/sibilant"
        fx_impl.mkdir(parents=True, exist_ok=True)
        for fn in ("meta.json", "calc.sibilant", "build.js"):
            (fx_impl / fn).write_bytes((base / "implementations/sibilant" / fn).read_bytes())
        ev_d = base / "work/v36/C04I/runs/exec_01/verify_fixture/work/v35/evidence/sibilant/111"
        ev_d.mkdir(parents=True, exist_ok=True)
        cb = tx_bytes_by_slug["sibilant"]
        (ev_d / "calls.json").write_bytes(cb)
        sources_map = {fn: sha(live_files["sibilant"][fn]) for fn in ("calc.sibilant", "build.js")}
        write_j(ev_d / "results.json", {"language": "sibilant", "passed": True, "tests": 1159, "failures": [], "sources": sources_map})
        write_j(run_dir / "summary.json", {
            "ok": True, "complete": True, "stage": "all_passed", "timing_values_recorded": False,
            # Deliberately put an absolute author-machine path to prove code ignores it and uses relative fixture path:
            "verify1159": {"tests": 1159, "passed_flag": True, "failures_count": 0, "transcript_exact_match": True,
                           "calls_sha256": sha(cb), "evidence_dir": "D:/author_machine_only_path/should/not/be/read"},
        })
        write_j(run_dir / "screen.json", {
            "slug": "sibilant", "eligible": True,
            "reason": f"native sandbox build/run passed under C:\\Users\\SecretPerson\\work\\{run_dir.name} (private path decoy)",
            "build_ok": True, "build_cmd": ["node", "build.js"], "run_cmd": ["node", "calc.js"],
            "persistent_supported": False, "native_platform": "Windows",
        })
        stg_d = base / "work/v36/C04I/staging/sibilant"
        stg_d.mkdir(parents=True, exist_ok=True)
        (stg_d / "meta.json").write_bytes((fx_impl / "meta.json").read_bytes())
        (stg_d / "build.js").write_bytes((fx_impl / "build.js").read_bytes())
        write_j(base / "work/v36/E04I/evidence/promotion_result.json", {
            "promoted_files_sha256": {
                "implementations/sibilant/meta.json": meta_live_sha["sibilant"],
                "implementations/sibilant/build.js": sha(live_files["sibilant"]["build.js"]),
            }
        })

    # --- C04J staged bundle ---
    if "smalltalk" in slugs:
        run_dir = base / "work/v36/C04J/runs/exec_01"
        fx_impl = base / "work/v36/C04J/runs/exec_01/verify_fixture/implementations/smalltalk"
        fx_impl.mkdir(parents=True, exist_ok=True)
        for fn in ("meta.json", "calc.st", "run_st.py"):
            (fx_impl / fn).write_bytes((base / "implementations/smalltalk" / fn).read_bytes())
        ev_d = base / "work/v36/C04J/runs/exec_01/verify_fixture/work/v35/evidence/smalltalk/222"
        ev_d.mkdir(parents=True, exist_ok=True)
        cb = tx_bytes_by_slug["smalltalk"]
        (ev_d / "calls.json").write_bytes(cb)
        sources_map = {fn: sha(live_files["smalltalk"][fn]) for fn in ("calc.st", "run_st.py")}
        write_j(ev_d / "results.json", {"language": "smalltalk", "passed": True, "tests": 1159, "failures": [], "sources": sources_map})
        write_j(run_dir / "summary.json", {
            "ok": True, "complete": True, "verify1159": {"tests": 1159, "passed_flag": True, "failures_count": 0,
            "transcript_exact_match": True, "calls_sha256": sha(cb)},
        })
        write_j(run_dir / "screen.json", {
            "slug": "smalltalk", "eligible": True, "reason": "native sandbox build/run passed (persistent line protocol unsupported)",
            "build_ok": None, "persistent_supported": False, "native_platform": "Windows",
        })
        stg_d = base / "work/v36/C04J/staging/smalltalk"
        stg_d.mkdir(parents=True, exist_ok=True)
        (stg_d / "run_st.py").write_bytes((fx_impl / "run_st.py").read_bytes())
        write_j(base / "work/v36/E04J/evidence/promotion_result.json", {
            "promoted_file": "implementations/smalltalk/run_st.py",
            "after_sha256": sha(live_files["smalltalk"]["run_st.py"]),
            "byte_identical_to_staged": True,
        })

    # --- C04 post_audit + companion screen summary ---
    if "angelscript" in slugs:
        write_j(base / "work/v36/C04/post_audit.json", {
            "post_integration_audit": {
                "angelscript": {
                    "ok": True, "transcript_exact_match": True, "tests": 1159,
                    "meta_changed_vs_historical": True,
                    "actual_post_integration_source_sha256": {k: sha(v) for k, v in live_files["angelscript"].items()},
                }
            }
        })
        write_j(base / "work/v36/C04/b04_rerun_clean_env_ps1/summary.json", {
            "screens": {"angelscript": {"eligible": True, "persistent_supported": True, "build_ok": None, "reason": "synthetic C04 screen ok"}}
        })

    # --- C04A unchanged-manifest summary ---
    if "nushell" in slugs:
        write_j(base / "work/v36/C04A/C04A_FINAL_SUMMARY.json", {
            "original_repo_files_and_meta_unchanged": True,
            "final_per_slug": {"nushell": {"final_status": "PASS", "transcript_exact_match": True, "tests": 1159,
                                            "screen_eligible": True, "persistent_supported": False, "meta_unchanged": True}},
        })

    # --- C04L post-integration live rerun bundle (summary + reconciliation + raw files) ---
    if include_c04l and with_work_evidence:
        pol_bytes = write_j(base / "runtimes/policy.json", {"schema_version": "1.0.0", "timeouts": {"benchmark_seconds": 20}})
        vpy_bytes = b"# synthetic verbatim verify_v35 script bytes\n"
        vpy_sha = sha(vpy_bytes)
        summary_per = {}
        recon_per = {}
        for s in ("sibilant", "smalltalk"):
            if s not in slugs:
                continue
            run_dir = base / "work/v36/C04L/runs/exec_01"
            fx_base = run_dir / f"{s}_verify_fixture"
            fx_impl = fx_base / "implementations" / s
            fx_impl.mkdir(parents=True, exist_ok=True)
            for fn, content in live_files[s].items():
                (fx_impl / fn).write_bytes(content)
            (fx_impl / "meta.json").write_bytes((base / "implementations" / s / "meta.json").read_bytes())
            (fx_base / "tests").mkdir(parents=True, exist_ok=True)
            (fx_base / "tests/verify_v35.py").write_bytes(vpy_bytes)
            ev_d = fx_base / "work/v35/evidence" / s / "333"
            ev_d.mkdir(parents=True, exist_ok=True)
            cb = tx_bytes_by_slug[s]
            (ev_d / "calls.json").write_bytes(cb)
            src_map = {fn: sha(content) for fn, content in live_files[s].items()}
            write_j(ev_d / "results.json", {"language": s, "passed": True, "tests": 1159, "failures": [], "sources": src_map})
            pers = False
            scr_rec = {"slug": s, "eligible": True, "reason": "native sandbox build/run and CLI protocol smoke passed (persistent line protocol unsupported)",
                       "build_ok": True if s == "sibilant" else None, "persistent_supported": pers, "native_platform": "Windows"}
            write_j(run_dir / s / "screen.json", scr_rec)
            summary_per[s] = {
                "ok": True,
                "screen": {"record": scr_rec, "ok": True},
                "verify1159": {
                    "ok": True, "tests": 1159, "expected_tests": 1159, "passed_flag": True, "failures_count": 0,
                    "transcript_exact_match": True, "verbatim_verify_script_byte_identical": True,
                    "fixture_meta_equal_live_meta": True, "results_sources_equal_live_sources": True,
                    "fixture_sources_equal_live_sources_now": True, "calls_sha256": sha(cb),
                    "historical_transcript_sha256": sha(cb),
                    "evidence_dir": "D:/author_machine_decoy_abs_path/ignored/123",
                    "results_json_path": "D:/author_machine_decoy_abs_path/ignored/123/results.json",
                    "calls_json_path": "D:/author_machine_decoy_abs_path/ignored/123/calls.json",
                },
            }
            recon_per[s] = {
                "post_integration_live_rerun_ok": True,
                "current_live_meta_sha256": meta_live_sha[s],
                "current_live_sources_sha256": src_map,
                "rerun_calls_json_sha256_recomputed": sha(cb),
                "transcript_exact_match": True, "tests_rerun": 1159, "tests_registry": 1159,
                "passed": True, "failures_count": 0, "clean_screen_eligible": True, "screen_persistent_supported": pers,
            }
        write_j(base / "work/v36/C04L/runs/exec_01/summary.json", {
            "mode": "post_integration_live_rerun_current_working_tree_source_files_fixtures",
            "complete": True, "timing_values_recorded": False, "engine_measure_called": False,
            "validate_record_called": False, "production_policy_sha256": sha(pol_bytes),
            "verify_v35_sha256": vpy_sha, "per_slug": summary_per,
        })
        write_j(base / "work/v36/C04L/evidence/reconciliation_for_e03.json", {"per_slug": recon_per})

    # Pure staged-only decoy summaries (C04H/C04K) present on disk to test they are NOT promoted
    write_j(base / "work/v36/C04H/runs/exec_02/summary.json", {"ok": True, "verify1159": {"tests": 1159, "passed_flag": True, "transcript_exact_match": True}})

    return {"slugs": slugs, "calls_sha": {s: corr[s]["transcript_sha256"] for s in slugs}}


class SidecarPatchOfflineTests(unittest.TestCase):
    def setUp(self):
        self._ps = []
        for t in ("subprocess.Popen", "subprocess.run", "subprocess.call", "subprocess.check_call", "subprocess.check_output", "os.system", "os.popen"):
            p = mock.patch(t, side_effect=AssertionError(f"forbidden process launch in E03C offline tests: {t}"))
            p.start()
            self._ps.append(p)
            self.addCleanup(p.stop)
        self._t = tempfile.TemporaryDirectory(dir=str(TMP_ROOT))
        self.work = Path(self._t.name)
        self.addCleanup(self._t.cleanup)
        self.gen = load_gen(GEN_PATH)

    def build(self, name: str = "r", subset=None, with_work=True, include_c04l=True) -> Path:
        r = self.work / name
        build_synthetic_repo(r, subset=subset, with_work_evidence=with_work, include_c04l=include_c04l)
        return r

    def gen_sc(self, repo: Path) -> dict:
        return self.gen.generate_sidecar(repo, generated_at="2027-01-01T06:00:00Z")

    def assert_schema_valid(self, sc: dict) -> None:
        from jsonschema import Draft202012Validator
        errs = list(Draft202012Validator(SCHEMA).iter_errors(sc))
        self.assertEqual(errs, [], f"schema errors: {[e.message for e in errs[:3]]}")
        self.gen._assert_referential_integrity(sc)
        self.gen.Sanitizer(REAL_REPO).assert_clean_json(sc)

    def reason_codes(self, sc: dict, slug: str) -> list[str]:
        return [x["code"] for x in sc["entries"][slug]["current"]["missing_measurement_explanations"]["reasons"]]

    # ---- Feature tests (RED on original, GREEN on patched) ----
    def test_01_c04l_live_rerun_upgrades_sibilant_with_applied_scope_and_hash_chain(self):
        r = self.build()
        sc = self.gen_sc(r)
        e = sc["entries"]["sibilant"]["current"]
        self.assertEqual(e["correctness_coverage"]["status"], "passed")
        self.assertEqual(e["correctness_coverage"]["evidence_scope"], "applied_sources_isolated_screen_and_verify")
        self.assertEqual(e["correctness_coverage"]["source_ref"], "current_v36_c04l_live_rerun")
        self.assertTrue(e["correctness_coverage"]["matches_current_working_tree_sources"])
        self.assertTrue(e["correctness_coverage"]["transcript_exact_match"])
        self.assertEqual(e["correctness_coverage"]["tests_recorded"], 1159)
        self.assertEqual(e["source_currency"]["status"], "modified_since_baseline")
        self.assertEqual(e["source_currency"]["added_source_files"], ["build.js"])
        self.assertEqual(e["runtime_availability"]["status"], "screen_eligible")
        self.assertFalse(e["runtime_availability"]["persistent_supported_recorded"])
        self.assertIn("post_integration_live_rerun_supersedes_staged_history", self.reason_codes(sc, "sibilant"))
        self.assertIn("current_v36_c04i_staged_summary", e["validation_status"]["other_current_sources_covering_slug"])
        self.assertEqual(e["metric_availability"]["status"], "no_v36_metric_observations_recorded")
        self.assertFalse(e["metric_availability"]["timing_authorized_recorded"])
        self.assert_schema_valid(sc)

    def test_02_live_rerun_vs_staged_fallback_scope_and_precedence(self):
        # With C04L present: Smalltalk primary = live rerun (applied scope), staged history secondary
        r1 = self.build("with_c04l")
        sc1 = self.gen_sc(r1)
        st1 = sc1["entries"]["smalltalk"]["current"]
        self.assertEqual(st1["correctness_coverage"]["status"], "passed")
        self.assertEqual(st1["correctness_coverage"]["evidence_scope"], "applied_sources_isolated_screen_and_verify")
        self.assertTrue(st1["correctness_coverage"]["matches_current_working_tree_sources"])
        self.assertEqual(st1["source_currency"]["changed_source_files"], ["run_st.py"])
        self.assertFalse(st1["source_currency"]["meta_changed_vs_baseline"])
        self.assertFalse(st1["runtime_availability"]["persistent_supported_recorded"])
        self.assertIn("current_v36_c04j_staged_summary", st1["validation_status"]["other_current_sources_covering_slug"])

        # Without C04L evidence (fallback): Smalltalk & Sibilant map staged_isolated_fixture; C04 angelscript stays applied_*
        r2 = self.build("without_c04l", include_c04l=False)
        sc2 = self.gen_sc(r2)
        for slug in ("smalltalk", "sibilant"):
            c = sc2["entries"][slug]["current"]
            self.assertEqual(c["correctness_coverage"]["status"], "passed")
            self.assertEqual(c["correctness_coverage"]["evidence_scope"], "staged_isolated_fixture")
            self.assertIn("staged_bytes_promoted_exact_pending_live_rerun", self.reason_codes(sc2, slug))
        ag = sc2["entries"]["angelscript"]["current"]
        self.assertTrue(ag["correctness_coverage"]["evidence_scope"].startswith("applied_"))

    def test_03_no_dependency_on_exact_aggregate_counts(self):
        r1 = self.build("full")
        sc1 = self.gen_sc(r1)
        # Recompute summary counts independently from entries; assert structural invariant only (no hardcoded totals)
        currs = [e["current"] for e in sc1["entries"].values()]
        self.assertEqual(sc1["summary"]["implementation_count"], len(sc1["entries"]))
        self.assertEqual(sc1["summary"]["current_correctness_status_counts"]["passed"], sum(c["correctness_coverage"]["status"] == "passed" for c in currs))
        self.assertEqual(sc1["summary"]["sources_modified_since_baseline_count"], sum(c["source_currency"]["status"] == "modified_since_baseline" for c in currs))

        subset = ["sibilant", "ada"]
        r2 = self.build("subset", subset=subset)
        sc2 = self.gen_sc(r2)
        self.assertEqual(set(sc2["entries"].keys()), set(subset))
        self.assertEqual(sc2["summary"]["implementation_count"], len(subset))
        self.assertEqual(sc2["entries"]["sibilant"]["current"]["correctness_coverage"]["status"], "passed")
        self.assertEqual(sc2["entries"]["ada"]["current"]["correctness_coverage"]["status"], "unknown")
        self.assert_schema_valid(sc2)

    def test_04_clean_clone_missing_work_evidence_safely_unknown(self):
        r = self.build("clean_clone", with_work=False)
        sc = self.gen_sc(r)  # must not raise even with zero work/v36 evidence JSONs
        for s in ("sibilant", "smalltalk", "angelscript", "nushell"):
            c = sc["entries"][s]["current"]
            self.assertEqual(c["correctness_coverage"]["status"], "unknown")
            self.assertEqual(c["correctness_coverage"]["evidence_scope"], "none_recorded")
        self.assert_schema_valid(sc)

    def test_05_missing_promotion_or_calls_or_results_fails_safe_unknown(self):
        for label, rel_del in (
            ("missing_promo", "work/v36/E04I/evidence/promotion_result.json"),
            ("missing_calls", "work/v36/C04I/runs/exec_01/verify_fixture/work/v35/evidence/sibilant/111/calls.json"),
            ("missing_results", "work/v36/C04I/runs/exec_01/verify_fixture/work/v35/evidence/sibilant/111/results.json"),
            ("missing_screen", "work/v36/C04I/runs/exec_01/screen.json"),
        ):
            r = self.build(label, include_c04l=False)
            (r / rel_del).unlink()
            sc = self.gen_sc(r)
            c = sc["entries"]["sibilant"]["current"]["correctness_coverage"]
            self.assertEqual(c["status"], "unknown", f"{label}: missing evidence must not yield passed")
            self.assert_schema_valid(sc)

    def test_05b_c04l_missing_reconciliation_falls_back_to_staged_scope_or_unknown(self):
        # Missing C04L reconciliation -> C04L record skipped -> falls back to verified staged_isolated_fixture
        r1 = self.build("miss_c04l_recon", include_c04l=True)
        (r1 / "work/v36/C04L/evidence/reconciliation_for_e03.json").unlink()
        sc1 = self.gen_sc(r1)
        e1 = sc1["entries"]["sibilant"]["current"]["correctness_coverage"]
        self.assertEqual(e1["status"], "passed")
        self.assertEqual(e1["evidence_scope"], "staged_isolated_fixture")
        self.assert_schema_valid(sc1)

        # Missing both C04L and staged fixture calls -> unknown
        r2 = self.build("miss_both_calls", include_c04l=True)
        (r2 / "work/v36/C04L/evidence/reconciliation_for_e03.json").unlink()
        (r2 / "work/v36/C04I/runs/exec_01/verify_fixture/work/v35/evidence/sibilant/111/calls.json").unlink()
        self.assertEqual(self.gen_sc(r2)["entries"]["sibilant"]["current"]["correctness_coverage"]["status"], "unknown")

    def test_06_stale_live_drift_downgrades_via_currency_gate(self):
        r1 = self.build("drift_sib")
        with open(r1 / "implementations/sibilant/build.js", "ab") as f:
            f.write(b"\n// post-acceptance edit\n")
        c1 = self.gen_sc(r1)["entries"]["sibilant"]["current"]["correctness_coverage"]
        self.assertEqual(c1["status"], "unknown")
        self.assertEqual(c1["reason_code"], "verified_sources_differ_from_current_disk")

        r2 = self.build("drift_c04a")
        with open(r2 / "implementations/nushell/calc.nu", "ab") as f:
            f.write(b"\n// drift\n")
        c2 = self.gen_sc(r2)["entries"]["nushell"]["current"]["correctness_coverage"]
        self.assertEqual(c2["status"], "unknown")
        self.assertEqual(c2["reason_code"], "verified_sources_differ_from_current_disk")

    def test_07_calls_transcript_mismatch_not_trusted_despite_summary_pass(self):
        r = self.build("bad_calls", include_c04l=False)
        cp = r / "work/v36/C04I/runs/exec_01/verify_fixture/work/v35/evidence/sibilant/111/calls.json"
        cp.write_bytes(cp.read_bytes() + b"\ncorrupted transcript")
        sc = self.gen_sc(r)
        c = sc["entries"]["sibilant"]["current"]["correctness_coverage"]
        self.assertEqual(c["status"], "unknown")
        self.assert_schema_valid(sc)

        # Corrupt ONLY C04L live-rerun calls: C04L must not be labeled applied; falls back to verified staged scope or unknown
        r2 = self.build("bad_c04l_calls", include_c04l=True)
        cp2 = r2 / "work/v36/C04L/runs/exec_01/sibilant_verify_fixture/work/v35/evidence/sibilant/333/calls.json"
        cp2.write_bytes(cp2.read_bytes() + b"\ncorrupted live rerun transcript")
        sc2 = self.gen_sc(r2)
        e2 = sc2["entries"]["sibilant"]["current"]["correctness_coverage"]
        self.assertEqual(e2["status"], "passed")
        self.assertEqual(e2["evidence_scope"], "staged_isolated_fixture", "corrupted C04L rerun must never be cited as applied live pass")
        self.assert_schema_valid(sc2)

    def test_08_results_sources_mismatch_rejected(self):
        r = self.build("bad_results_src", include_c04l=False)
        rp = r / "work/v36/C04I/runs/exec_01/verify_fixture/work/v35/evidence/sibilant/111/results.json"
        rj = json.loads(rp.read_text(encoding="utf-8"))
        rj["sources"]["build.js"] = "f" * 64
        write_j(rp, rj)
        sc = self.gen_sc(r)
        self.assertEqual(sc["entries"]["sibilant"]["current"]["correctness_coverage"]["status"], "unknown")

    def test_09_staged_only_squirrel_and_ahk_never_promoted(self):
        r = self.build()
        sc = self.gen_sc(r)
        for s in ("squirrel", "autohotkey", "rebol"):
            c = sc["entries"][s]["current"]
            self.assertEqual(c["correctness_coverage"]["status"], "unknown")
            self.assertEqual(c["correctness_coverage"]["evidence_scope"], "none_recorded")
        self.assertIn("staged_only_not_currently_integrated", self.reason_codes(sc, "squirrel"))
        self.assertTrue(any(x in self.reason_codes(sc, "autohotkey") for x in ("desktop_or_token_execution_excluded", "rebol_live_quarantine")))
        self.assertIn("rebol_live_quarantine", self.reason_codes(sc, "rebol"))

    def test_10_c04_screen_fill_and_c04a_live_match(self):
        r = self.build()
        sc = self.gen_sc(r)
        ag = sc["entries"]["angelscript"]["current"]
        self.assertEqual(ag["runtime_availability"]["status"], "screen_eligible")
        self.assertTrue(ag["runtime_availability"]["screen_eligible_recorded"])
        self.assertTrue(ag["runtime_availability"]["persistent_supported_recorded"])
        self.assertEqual(ag["benchmark_eligibility"]["status"], "eligible")
        nu = sc["entries"]["nushell"]["current"]["correctness_coverage"]
        self.assertEqual(nu["status"], "passed")
        self.assertIs(nu["matches_current_working_tree_sources"], True)

    def test_11_summary_consistency_and_clean_clone_subset_schema_valid(self):
        r = self.build("clean_sub", subset=["sibilant", "smalltalk", "rebol"], with_work=False)
        sc = self.gen_sc(r)
        self.assertEqual(sc["summary"]["implementation_count"], 3)
        self.assertEqual(sc["summary"]["current_correctness_status_counts"]["unknown"], 3)
        self.assert_schema_valid(sc)

    def test_12_privacy_and_author_machine_absolute_paths_ignored(self):
        r = self.build("privacy")
        sc = self.gen_sc(r)
        txt = json.dumps(sc)
        self.assertNotIn("author_machine_only_path", txt, "summary absolute evidence_dir must not leak into sidecar")
        self.assertNotIn("author_machine_decoy_abs_path", txt, "C04L summary absolute paths must not leak into sidecar")
        self.assertNotIn("SecretPerson", txt, "screen reason user profile path must be sanitized or redacted")
        # No drive-letter absolute path strings survive anywhere in sidecar
        import re
        self.assertIsNone(re.search(r"[A-Za-z]:[\\/]", txt), "drive absolute path leaked into sidecar JSON")
        self.assert_schema_valid(sc)

    def test_13_patch_artifact_roundtrip_vs_live_script_if_present(self):
        patch = E03C / "generate_v36_sidecar.patch"
        if not patch.is_file():
            self.skipTest("patch file not yet generated")
        import make_patch
        orig = (REAL_REPO / "scripts/generate_v36_sidecar.py").read_bytes()
        self.assertEqual(make_patch.apply_udiff_bytes(orig, patch.read_bytes()), (E03C / "generate_v36_sidecar.py").read_bytes())


if __name__ == "__main__":
    unittest.main(verbosity=2)
