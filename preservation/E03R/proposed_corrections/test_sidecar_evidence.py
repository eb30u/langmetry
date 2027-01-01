"""Portable mock-only offline tests for V3.6 sidecar evidence projection.

Place at tests/v36/test_sidecar_evidence.py. Stdlib unittest only (jsonschema used
opportunistically when installed). Independent of repository work/ outputs: every
fixture is synthetic and created inside an isolated temporary directory. Never
launches subprocesses, calculators, runtimes, probes, network or timers.
"""
from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

TEST_PATH = Path(__file__).resolve()
IS_IN_REPO_TESTS_V36 = TEST_PATH.parent.name == "v36" and TEST_PATH.parent.parent.name == "tests"


def _find_schema(test_path: Path) -> Path | None:
    if IS_IN_REPO_TESTS_V36:
        cand = test_path.parents[2] / "spec" / "v36-website-sidecar.schema.json"
        return cand if cand.is_file() else None
    for parent in test_path.parents:
        cand = parent / "spec" / "v36-website-sidecar.schema.json"
        if cand.is_file():
            return cand
    return None


if os.environ.get("SIDECAR_GENERATOR_PATH"):
    GEN_PATH = Path(os.environ["SIDECAR_GENERATOR_PATH"]).resolve()
elif IS_IN_REPO_TESTS_V36:
    GEN_PATH = TEST_PATH.parents[2] / "scripts" / "generate_v36_sidecar.py"
else:
    GEN_PATH = TEST_PATH.with_name("generate_v36_sidecar.py")

SCHEMA_PATH = _find_schema(TEST_PATH)
try:
    from jsonschema import Draft202012Validator
except ImportError:
    Draft202012Validator = None


def _load_gen(path: Path):
    name = "sidecar_gen_test_" + hashlib.sha256(str(path).encode()).hexdigest()[:10]
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def write_j(p: Path, obj) -> bytes:
    p.parent.mkdir(parents=True, exist_ok=True)
    b = (json.dumps(obj, indent=2, sort_keys=True) + "\n").encode("utf-8")
    p.write_bytes(b)
    return b


def read_j(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def build_fixture(root: Path, slugs=None, include_work=True, include_c04l=True) -> dict:
    """Build a complete synthetic repo in `root` with dynamic hashes only."""
    all_slugs = ["alpha", "beta", "sibilant", "smalltalk", "angelscript", "nushell", "squirrel", "autohotkey", "rebol"]
    slugs = list(slugs) if slugs is not None else all_slugs
    root.mkdir(parents=True, exist_ok=True)

    live_meta, live_files, base_meta, base_files = {}, {}, {}, {}
    for s in slugs:
        if s == "sibilant":
            bm = {"language": "Sibilant", "slug": s, "source": "calc.sibilant", "source_files": ["calc.sibilant"],
                  "run": [["node", "calc.js"]], "build": [["sibilant"]], "compiler": {"name": "sibilant", "version": "0.5.6"}, "toolchain": ["sibilant"]}
            lm = dict(bm, source_files=["calc.sibilant", "build.js"], build=[["node", "build.js"]])
            bf = {"calc.sibilant": b"synthetic sibilant core\n"}
            lf = {**bf, "build.js": b"// synthetic build wrapper\n"}
        elif s == "smalltalk":
            bm = {"language": "Smalltalk", "slug": s, "source": "calc.st", "source_files": ["calc.st", "run_st.py"],
                  "run": [["py", "run_st.py"]], "compiler": {"name": "Pharo", "version": "14"}, "toolchain": ["PharoConsole"]}
            lm = dict(bm)
            bf = {"calc.st": b"'st source'\n", "run_st.py": b"# old wrapper\n"}
            lf = {"calc.st": b"'st source'\n", "run_st.py": b"# promoted wrapper\n"}
        elif s == "angelscript":
            bm = {"language": "AngelScript", "slug": s, "source": "calc.as", "source_files": ["calc.as"],
                  "run": [["node", "run.js"]], "compiler": {"name": "AngelScript", "version": "2.39"}, "toolchain": ["g++"]}
            lm = dict(bm, source_files=["calc.as", "build.py"])
            bf = {"calc.as": b"// as core\n"}
            lf = {**bf, "build.py": b"# build helper\n"}
        else:
            ext = {"alpha": "al", "beta": "bt", "nushell": "nu", "squirrel": "nut", "autohotkey": "ahk", "rebol": "r3"}[s]
            fn = f"calc.{ext}"
            extra = "run.py" if s == "rebol" else None
            sfl = [fn] + ([extra] if extra else [])
            bm = {"language": s.title(), "slug": s, "source": fn, "source_files": sfl,
                  "run": [["py", "run.py"]], "compiler": {"name": s, "version": "1.0"}, "toolchain": [s]}
            lm = dict(bm)
            bf = {fn: f"synthetic {s} source\n".encode()}
            if extra:
                bf[extra] = b"# old rebol wrapper\n"
            lf = dict(bf)
            if extra:
                lf[extra] = b"# modified wrapper\n"
        live_meta[s], live_files[s], base_meta[s], base_files[s] = lm, lf, bm, bf
        d = root / "implementations" / s
        for fn, content in lf.items():
            (d / fn).parent.mkdir(parents=True, exist_ok=True)
            (d / fn).write_bytes(content)
        write_j(d / "meta.json", lm)

    corr = {}
    calls_bytes = {}
    for s in slugs:
        bm_bytes = (json.dumps(base_meta[s], indent=2) + "\n").encode("utf-8")
        # Note: meta.json written via write_j (sorted keys); baseline meta hash is informational for baseline source_currency only.
        live_meta_bytes = (root / "implementations" / s / "meta.json").read_bytes()
        bmeta_for_reg = live_meta_bytes if base_meta[s] == live_meta[s] and live_files[s] == base_files[s] else bm_bytes
        cb = json.dumps([["synthetic-call", s, 0, "14\n", ""]]).encode("utf-8")
        calls_bytes[s] = cb
        corr[s] = {
            "language": s, "passed": True, "tests": 1159, "failures": [], "static": 136, "randomized": 1000, "seed": 1500,
            "sources": {fn: sha(content) for fn, content in base_files[s].items()},
            "meta_sha256": sha(bmeta_for_reg), "transcript_sha256": sha(cb),
        }
    write_j(root / "registry/correctness-v35.json", corr)
    write_j(root / "registry/project-status.json", {
        "languages": {
            s: {"classification": "language", "native_eligible": (s == "alpha"), "available_metrics": 0,
                "correctness_passed": True, "checks": 1159, "failed_sessions": [],
                "metrics": {"accuracy": {"status": "Unavailable", "publish": False}}, "notes": "synthetic note"}
            for s in slugs
        }
    })
    write_j(root / "registry/progress.json", {"languages": [{"id": s, "executable": True} for s in slugs]})
    if not include_work:
        return {"corr": corr, "calls_bytes": calls_bytes}

    write_j(root / "work/v36/STATUS.json", {
        "timingAuthorized": False,
        "desktopExclusions": ["AutoHotkey", "REBOL"],
        "blockedExecutions": ["REBOL Windows including version probes and live acceptance", "bare bash on Windows"],
    })
    meta_live_sha = {s: sha((root / "implementations" / s / "meta.json").read_bytes()) for s in slugs}

    # Staged C04I (sibilant) and C04J (smalltalk) hash chains
    for mission, s, promo_rel, promo_doc_fn in (
        ("C04I", "sibilant", "work/v36/E04I/evidence/promotion_result.json", "map"),
        ("C04J", "smalltalk", "work/v36/E04J/evidence/promotion_result.json", "single"),
    ):
        if s not in slugs:
            continue
        run_dir = root / "work/v36" / mission / "runs/exec_01"
        fx_impl = run_dir / "verify_fixture/implementations" / s
        fx_impl.mkdir(parents=True, exist_ok=True)
        for fn, content in live_files[s].items():
            (fx_impl / fn).write_bytes(content)
        (fx_impl / "meta.json").write_bytes((root / "implementations" / s / "meta.json").read_bytes())
        ev_d = run_dir / "verify_fixture/work/v35/evidence" / s / "111"
        ev_d.mkdir(parents=True, exist_ok=True)
        cb = calls_bytes[s]
        (ev_d / "calls.json").write_bytes(cb)
        src_map = {fn: sha(content) for fn, content in live_files[s].items()}
        write_j(ev_d / "results.json", {"language": s, "passed": True, "tests": 1159, "failures": [], "sources": src_map})
        write_j(run_dir / "summary.json", {
            "ok": True, "complete": True, "timing_values_recorded": False,
            "verify1159": {"tests": 1159, "passed_flag": True, "failures_count": 0,
                           "transcript_exact_match": True, "calls_sha256": sha(cb)},
        })
        write_j(run_dir / "screen.json", {
            "slug": s, "eligible": True, "reason": "synthetic non-timing screen passed",
            "build_ok": True, "persistent_supported": False, "native_platform": "TestOS",
        })
        stg = root / "work/v36" / mission / "staging" / s
        stg.mkdir(parents=True, exist_ok=True)
        for fn in ("meta.json", "build.js" if s == "sibilant" else "run_st.py"):
            (stg / fn).write_bytes((fx_impl / fn).read_bytes())
        if promo_doc_fn == "map":
            promo_doc = {"promoted_files_sha256": {
                "implementations/sibilant/meta.json": meta_live_sha["sibilant"],
                "implementations/sibilant/build.js": sha(live_files["sibilant"]["build.js"]),
            }}
        else:
            promo_doc = {"promoted_file": "implementations/smalltalk/run_st.py",
                         "after_sha256": sha(live_files["smalltalk"]["run_st.py"]), "byte_identical_to_staged": True}
        write_j(root / promo_rel, promo_doc)

    # C04 post-integration + companion screen
    if "angelscript" in slugs:
        write_j(root / "work/v36/C04/post_audit.json", {
            "post_integration_audit": {
                "angelscript": {"ok": True, "transcript_exact_match": True, "tests": 1159, "meta_changed_vs_historical": True,
                                "actual_post_integration_source_sha256": {k: sha(v) for k, v in live_files["angelscript"].items()}}
            }
        })
        write_j(root / "work/v36/C04/b04_rerun_clean_env_ps1/summary.json", {
            "screens": {"angelscript": {"eligible": True, "persistent_supported": True, "build_ok": True, "reason": "synthetic C04 screen"}}
        })
    if "nushell" in slugs:
        write_j(root / "work/v36/C04A/C04A_FINAL_SUMMARY.json", {
            "original_repo_files_and_meta_unchanged": True,
            "final_per_slug": {"nushell": {"final_status": "PASS", "transcript_exact_match": True, "tests": 1159,
                                            "screen_eligible": True, "persistent_supported": False, "meta_unchanged": True}},
        })

    if include_c04l:
        pol_bytes = write_j(root / "runtimes/policy.json", {"schema_version": "1.0.0", "timeouts": {"benchmark_seconds": 20}})
        vpy_bytes = b"# synthetic verbatim verify script bytes\n"
        vpy_sha = sha(vpy_bytes)
        (root / "tests").mkdir(parents=True, exist_ok=True)
        (root / "tests/verify_v35.py").write_bytes(vpy_bytes)
        summary_per, recon_per = {}, {}
        for s in ("sibilant", "smalltalk"):
            if s not in slugs:
                continue
            run_dir = root / "work/v36/C04L/runs/exec_01"
            fx_base = run_dir / f"{s}_verify_fixture"
            fx_impl = fx_base / "implementations" / s
            fx_impl.mkdir(parents=True, exist_ok=True)
            for fn, content in live_files[s].items():
                (fx_impl / fn).write_bytes(content)
            (fx_impl / "meta.json").write_bytes((root / "implementations" / s / "meta.json").read_bytes())
            (fx_base / "tests").mkdir(parents=True, exist_ok=True)
            (fx_base / "tests/verify_v35.py").write_bytes(vpy_bytes)
            ev_d = fx_base / "work/v35/evidence" / s / "333"
            ev_d.mkdir(parents=True, exist_ok=True)
            cb = calls_bytes[s]
            (ev_d / "calls.json").write_bytes(cb)
            src_map = {fn: sha(content) for fn, content in live_files[s].items()}
            write_j(ev_d / "results.json", {"language": s, "passed": True, "tests": 1159, "failures": [], "sources": src_map})
            scr_rec = {"slug": s, "eligible": True, "reason": "synthetic C04L non-timing screen passed",
                       "build_ok": True, "persistent_supported": False, "native_platform": "TestOS"}
            write_j(run_dir / s / "screen.json", scr_rec)
            summary_per[s] = {
                "ok": True, "screen": {"record": scr_rec, "ok": True},
                "verify1159": {
                    "ok": True, "tests": 1159, "expected_tests": 1159, "passed_flag": True, "failures_count": 0,
                    "transcript_exact_match": True, "verbatim_verify_script_byte_identical": True,
                    "fixture_meta_equal_live_meta": True, "results_sources_equal_live_sources": True,
                    "fixture_sources_equal_live_sources_now": True, "calls_sha256": sha(cb),
                    "historical_transcript_sha256": sha(cb),
                    "evidence_dir": "D:/author_decoy_abs/ignored", "calls_json_path": "D:/author_decoy_abs/calls.json",
                },
            }
            recon_per[s] = {
                "post_integration_live_rerun_ok": True, "current_live_meta_sha256": meta_live_sha[s],
                "current_live_sources_sha256": src_map, "rerun_calls_json_sha256_recomputed": sha(cb),
                "transcript_exact_match": True, "tests_rerun": 1159, "tests_registry": 1159,
                "passed": True, "failures_count": 0, "clean_screen_eligible": True, "screen_persistent_supported": False,
                "evidence_paths": {"calls_json": "D:\\author_decoy_abs\\calls.json"},
            }
        write_j(root / "work/v36/C04L/runs/exec_01/summary.json", {
            "mode": "synthetic_post_integration_live_rerun", "complete": True, "timing_values_recorded": False,
            "engine_measure_called": False, "validate_record_called": False, "policy_monkeypatch_used": False,
            "production_policy_sha256": sha(pol_bytes), "verify_v35_sha256": vpy_sha, "per_slug": summary_per,
        })
        write_j(root / "work/v36/C04L/evidence/reconciliation_for_e03.json", {"per_slug": recon_per})
    return {"corr": corr, "calls_bytes": calls_bytes}


class SidecarEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.gen = _load_gen(GEN_PATH)
        cls.schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8")) if (SCHEMA_PATH and SCHEMA_PATH.is_file()) else None
        cls.validator = Draft202012Validator(cls.schema) if (cls.schema and Draft202012Validator) else None
        if cls.validator is not None:
            Draft202012Validator.check_schema(cls.schema)

    def setUp(self):
        for target in ("subprocess.Popen", "subprocess.run", "subprocess.call", "subprocess.check_call",
                       "subprocess.check_output", "os.system", "os.popen", "socket.socket.connect",
                       "socket.create_connection", "urllib.request.urlopen"):
            p = mock.patch(target, side_effect=AssertionError(f"mock-only test forbids {target}"))
            p.start()
            self.addCleanup(p.stop)
        self._tmp = tempfile.TemporaryDirectory(prefix="sidecar_ev_")
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)

    def make(self, name="repo", **kw) -> Path:
        r = self.tmp / name
        build_fixture(r, **kw)
        return r

    def gen_sc(self, repo: Path, gen: dict | None = None) -> dict:
        return (gen or self.gen).generate_sidecar(repo, generated_at="2027-01-01T00:00:00Z")

    def assert_valid(self, sc: dict):
        self.assertEqual(sc["release_status"], "LOCAL_ONLY_OWNER_REVIEW_REQUIRED")
        if self.validator is not None:
            errs = list(self.validator.iter_errors(sc))
            self.assertEqual(errs, [], [e.message for e in errs[:5]])
        self.gen._assert_referential_integrity(sc)
        self.gen.Sanitizer(Path.cwd()).assert_clean_json(sc)
        blob = json.dumps(sc)
        self.assertIsNone(re.search(r"[A-Za-z]:[\\/]", blob))
        self.assertIsNone(re.search(r"/(?:Users|home)/", blob, re.I))

    @staticmethod
    def cur(sc, slug):
        return sc["entries"][slug]["current"]

    @staticmethod
    def edit_c04l_sum(r: Path, fn):
        p = r / "work/v36/C04L/runs/exec_01/summary.json"
        d = read_j(p)
        fn(d)
        write_j(p, d)

    @staticmethod
    def edit_c04l_recon(r: Path, fn):
        p = r / "work/v36/C04L/evidence/reconciliation_for_e03.json"
        d = read_j(p)
        fn(d)
        write_j(p, d)

    def test_01_c04l_verified_chain_passes_once_with_staged_secondary_refs(self):
        r = self.make()
        sc = self.gen_sc(r)
        for s in ("sibilant", "smalltalk"):
            c = self.cur(sc, s)["correctness_coverage"]
            self.assertEqual(c["status"], "passed")
            self.assertEqual(c["evidence_scope"], "applied_sources_isolated_screen_and_verify")
            self.assertEqual(c["source_ref"], "current_v36_c04l_live_rerun")
            self.assertTrue(c["matches_current_working_tree_sources"])
            self.assertTrue(c["transcript_exact_match"])
            v = self.cur(sc, s)["validation_status"]
            self.assertNotIn("current_v36_c04l_live_rerun", v["other_current_sources_covering_slug"])
            self.assertEqual(len(v["other_current_sources_covering_slug"]), len(set(v["other_current_sources_covering_slug"])))
            self.assertEqual(self.cur(sc, s)["metric_availability"]["status"], "no_v36_metric_observations_recorded")
        counts = sc["summary"]["current_correctness_status_counts"]
        self.assertEqual(sum(counts.values()), len(sc["entries"]))
        self.assertEqual(counts["passed"], sum(e["current"]["correctness_coverage"]["status"] == "passed" for e in sc["entries"].values()))
        self.assert_valid(sc)

    def test_02_staged_fallback_allowed_only_when_c04l_summary_absent(self):
        r = self.make(include_c04l=False)
        sc = self.gen_sc(r)
        for s in ("sibilant", "smalltalk"):
            c = self.cur(sc, s)["correctness_coverage"]
            self.assertEqual(c["status"], "passed")
            self.assertEqual(c["evidence_scope"], "staged_isolated_fixture")
        # Clean repo with zero work/ directory at all -> all current unknown and no work/ created
        rc = self.make("clean_clone", include_work=False)
        sc2 = self.gen_sc(rc)
        self.assertFalse((rc / "work").exists())
        for s in ("sibilant", "smalltalk", "angelscript", "nushell"):
            self.assertEqual(self.cur(sc2, s)["correctness_coverage"]["status"], "unknown")
        self.assert_valid(sc2)

    def test_03_no_pass_via_fallback_from_invalid_c04l_variants(self):
        cases = {
            "corrupt_calls": lambda r: (r / "work/v36/C04L/runs/exec_01/sibilant_verify_fixture/work/v35/evidence/sibilant/333/calls.json").write_bytes(b"bad"),
            "tx_false": lambda r: self.edit_c04l_sum(r, lambda d: d["per_slug"]["sibilant"]["verify1159"].__setitem__("transcript_exact_match", False)),
            "passed_flag_false": lambda r: self.edit_c04l_sum(r, lambda d: d["per_slug"]["sibilant"]["verify1159"].__setitem__("passed_flag", False)),
            "timing_true": lambda r: self.edit_c04l_sum(r, lambda d: d.__setitem__("timing_values_recorded", True)),
            "timing_missing": lambda r: self.edit_c04l_sum(r, lambda d: d.pop("timing_values_recorded")),
            "engine_measure_true": lambda r: self.edit_c04l_sum(r, lambda d: d.__setitem__("engine_measure_called", True)),
            "complete_false": lambda r: self.edit_c04l_sum(r, lambda d: d.__setitem__("complete", False)),
            "rec_ok_false": lambda r: self.edit_c04l_sum(r, lambda d: d["per_slug"]["sibilant"].__setitem__("ok", False)),
            "missing_results": lambda r: (r / "work/v36/C04L/runs/exec_01/sibilant_verify_fixture/work/v35/evidence/sibilant/333/results.json").unlink(),
            "missing_calls": lambda r: (r / "work/v36/C04L/runs/exec_01/sibilant_verify_fixture/work/v35/evidence/sibilant/333/calls.json").unlink(),
            "missing_screen_file": lambda r: (r / "work/v36/C04L/runs/exec_01/sibilant/screen.json").unlink(),
            "missing_recon": lambda r: (r / "work/v36/C04L/evidence/reconciliation_for_e03.json").unlink(),
            "recon_missing_slug": lambda r: self.edit_c04l_recon(r, lambda d: d["per_slug"].pop("sibilant")),
            "recon_meta_conflict": lambda r: self.edit_c04l_recon(r, lambda d: d["per_slug"]["sibilant"].__setitem__("current_live_meta_sha256", "b" * 64)),
            "recon_pers_conflict": lambda r: self.edit_c04l_recon(r, lambda d: d["per_slug"]["sibilant"].__setitem__("screen_persistent_supported", True)),
            "screen_file_conflict": lambda r: (lambda p: (lambda d: (d.__setitem__("eligible", False), write_j(p, d)))(read_j(p)))(r / "work/v36/C04L/runs/exec_01/sibilant/screen.json"),
            "missing_policy_sha": lambda r: self.edit_c04l_sum(r, lambda d: d.pop("production_policy_sha256")),
            "wrong_policy_sha": lambda r: self.edit_c04l_sum(r, lambda d: d.__setitem__("production_policy_sha256", "0" * 64)),
            "missing_verify_sha": lambda r: self.edit_c04l_sum(r, lambda d: d.pop("verify_v35_sha256")),
            "missing_hist_tx_sha": lambda r: self.edit_c04l_sum(r, lambda d: d["per_slug"]["sibilant"]["verify1159"].pop("historical_transcript_sha256")),
            "empty_per_slug_with_recon": lambda r: self.edit_c04l_sum(r, lambda d: d.__setitem__("per_slug", {})),
            "missing_per_slug_map": lambda r: self.edit_c04l_sum(r, lambda d: d.pop("per_slug")),
        }
        for label, fn in cases.items():
            with self.subTest(case=label):
                r = self.make("c_" + label)
                fn(r)
                sc = self.gen_sc(r)
                c = self.cur(sc, "sibilant")["correctness_coverage"]
                self.assertEqual(c["status"], "unknown", f"{label} produced pass via fallback or invalid C04L")
                self.assertNotEqual(self.cur(sc, "sibilant")["validation_status"]["outcome"], "passed")
                # Smalltalk untouched by sibilant-only corruption still passes its own C04L chain
                self.assertEqual(self.cur(sc, "smalltalk")["correctness_coverage"]["status"], "passed")
                self.assert_valid(sc)

    def test_04_malformed_and_non_dict_json_fail_safe_without_crash(self):
        cases = {
            "c04l_invalid_json": ("work/v36/C04L/runs/exec_01/summary.json", b"{broken json"),
            "c04l_array_json": ("work/v36/C04L/runs/exec_01/summary.json", b"[1, 2]"),
            "c04l_recon_invalid_json": ("work/v36/C04L/evidence/reconciliation_for_e03.json", b"{bad"),
            "c04l_results_array": ("work/v36/C04L/runs/exec_01/sibilant_verify_fixture/work/v35/evidence/sibilant/333/results.json", b"[1]"),
            "c04l_results_bad_json": ("work/v36/C04L/runs/exec_01/sibilant_verify_fixture/work/v35/evidence/sibilant/333/results.json", b"{bad"),
            "c04l_screen_array": ("work/v36/C04L/runs/exec_01/sibilant/screen.json", b"[1]"),
        }
        for label, (rel, blob) in cases.items():
            with self.subTest(case=label):
                r = self.make("m_" + label)
                (r / rel).write_bytes(blob)
                sc = self.gen_sc(r)
                self.assertNotEqual(self.cur(sc, "sibilant")["correctness_coverage"]["status"], "passed")
                self.assert_valid(sc)
        # Staged malformed results with C04L absent -> unknown, no crash
        r = self.make("m_staged_res", include_c04l=False)
        (r / "work/v36/C04I/runs/exec_01/verify_fixture/work/v35/evidence/sibilant/111/results.json").write_bytes(b"[1]")
        self.assertNotEqual(self.cur(self.gen_sc(r), "sibilant")["correctness_coverage"]["status"], "passed")
        # Malformed optional baseline descriptor -> rest of projection still works
        r2 = self.make("m_base_ps", include_c04l=False)
        (r2 / "registry/project-status.json").write_bytes(b"[1, 2]")
        sc2 = self.gen_sc(r2)
        self.assert_valid(sc2)
        self.assertEqual(self.cur(sc2, "sibilant")["correctness_coverage"]["status"], "passed")

    def test_05_stale_live_drift_and_staged_chain_tamper_blocked(self):
        r1 = self.make("stale_c04l")
        (r1 / "implementations/sibilant/calc.sibilant").write_bytes(b"post-acceptance live edit")
        c1 = self.cur(self.gen_sc(r1), "sibilant")["correctness_coverage"]
        self.assertEqual(c1["status"], "unknown")

        r2 = self.make("stale_c04a")
        (r2 / "implementations/nushell/calc.nu").write_bytes(b"post-acceptance nushell edit")
        c2 = self.cur(self.gen_sc(r2), "nushell")["correctness_coverage"]
        self.assertEqual(c2["status"], "unknown")
        self.assertEqual(c2["reason_code"], "verified_sources_differ_from_current_disk")

        for label, fn in (
            ("promo_bad", lambda r: self._tamper_promo(r)),
            ("staged_differs", lambda r: (r / "work/v36/C04I/staging/sibilant/build.js").write_bytes(b"// other")),
            ("extra_staged_file", lambda r: (r / "work/v36/C04I/staging/sibilant/unrelated.py").write_text("x")),
            ("timing_staged_true", lambda r: (lambda p: (lambda d: (d.__setitem__("timing_values_recorded", True), write_j(p, d)))(read_j(p)))(r / "work/v36/C04I/runs/exec_01/summary.json")),
        ):
            with self.subTest(staged=label):
                r = self.make("st_" + label, include_c04l=False)
                fn(r)
                self.assertEqual(self.cur(self.gen_sc(r), "sibilant")["correctness_coverage"]["status"], "unknown")

    def _tamper_promo(self, r: Path):
        p = r / "work/v36/E04I/evidence/promotion_result.json"
        d = read_j(p)
        k = next(iter(d["promoted_files_sha256"]))
        d["promoted_files_sha256"][k] = "d" * 64
        write_j(p, d)

    def test_06_screen_proxy_separate_from_correctness_and_timing(self):
        # Consistent non-eligible C04L screen with verified 1159 pass: correctness passed, screen proxy not_eligible.
        r = self.make("scr_false")

        def make_false_screen():
            sp = r / "work/v36/C04L/runs/exec_01/sibilant/screen.json"
            s = read_j(sp); s["eligible"] = False; write_j(sp, s)
            self.edit_c04l_sum(r, lambda d: d["per_slug"]["sibilant"]["screen"]["record"].__setitem__("eligible", False))
            self.edit_c04l_recon(r, lambda d: d["per_slug"]["sibilant"].__setitem__("clean_screen_eligible", False))
        make_false_screen()
        sc = self.gen_sc(r)
        cur = self.cur(sc, "sibilant")
        self.assertEqual(cur["correctness_coverage"]["status"], "passed")
        self.assertEqual(cur["benchmark_eligibility"]["status"], "not_eligible")
        self.assertEqual(cur["runtime_availability"]["status"], "screen_ineligible")
        self.assertIs(cur["benchmark_eligibility"]["screen_eligible_recorded"], False)
        self.assertEqual(cur["metric_availability"]["status"], "no_v36_metric_observations_recorded")
        self.assertIsNone(cur["metric_availability"]["new_metric_status_counts"])
        self.assertEqual(sc["summary"]["current_screen_eligibility_counts"]["not_eligible"],
                         sum(1 for e in sc["entries"].values() if e["current"]["benchmark_eligibility"]["status"] == "not_eligible"))
        self.assert_valid(sc)

        # Invalid C04L screen conflict: screen proxy must NOT borrow superseded staged `eligible=True`.
        r2 = self.make("scr_conflict")
        sp = r2 / "work/v36/C04L/runs/exec_01/sibilant/screen.json"
        s = read_j(sp); s["eligible"] = False; write_j(sp, s)
        cur2 = self.cur(self.gen_sc(r2), "sibilant")
        self.assertEqual(cur2["correctness_coverage"]["status"], "unknown")
        self.assertIsNone(cur2["benchmark_eligibility"]["screen_eligible_recorded"])
        self.assertNotEqual(cur2["benchmark_eligibility"]["status"], "eligible")

    def test_07_partial_c04l_targets_only_ran_slugs(self):
        # Valid C04L summary + recon containing ONLY sibilant -> smalltalk was not targeted and may use verified staged fallback.
        r = self.make("partial_c04l")
        self.edit_c04l_sum(r, lambda d: d["per_slug"].pop("smalltalk"))
        self.edit_c04l_recon(r, lambda d: d["per_slug"].pop("smalltalk"))
        sc = self.gen_sc(r)
        self.assertEqual(self.cur(sc, "sibilant")["correctness_coverage"]["evidence_scope"], "applied_sources_isolated_screen_and_verify")
        st_sm = self.cur(sc, "smalltalk")["correctness_coverage"]
        self.assertEqual(st_sm["status"], "passed")
        self.assertEqual(st_sm["evidence_scope"], "staged_isolated_fixture")

    def test_08_dynamic_subset_counts_determinism_and_cwd_independence(self):
        for n_slugs, slugs in ((1, ["sibilant"]), (3, ["sibilant", "ada", "rebol"]) if False else (3, ["sibilant", "alpha", "rebol"]), (5, ["sibilant", "smalltalk", "alpha", "nushell", "squirrel"])):
            r = self.make(f"sub_{n_slugs}", slugs=slugs)
            s1 = self.gen_sc(r)
            s2 = self.gen_sc(r)
            self.assertEqual(json.dumps(s1, sort_keys=True), json.dumps(s2, sort_keys=True))
            self.assertEqual(len(s1["entries"]), n_slugs)
            self.assertEqual(sum(s1["summary"]["current_correctness_status_counts"].values()), n_slugs)
            self.assert_valid(s1)
        # Run from an unrelated cwd with absolute repo path -> identical output
        r = self.make("cwd_test")
        s_before = self.gen_sc(r)
        old = os.getcwd()
        try:
            os.chdir(self.tmp)
            s_after = self.gen_sc(r)
        finally:
            os.chdir(old)
        self.assertEqual(s_before, s_after)

    def test_09_script_hash_matches_file_and_generator_copy_move_invariance(self):
        self.assertEqual(GEN_PATH.read_bytes(), Path(self.gen.__file__).resolve().read_bytes())
        r = self.make("hash_test")
        base_sc = self.gen_sc(r)
        moved_dir = self.tmp / "moved_scripts"
        moved_dir.mkdir()
        moved_script = moved_dir / "generate_v36_sidecar.py"
        moved_script.write_bytes(GEN_PATH.read_bytes())
        moved_mod = _load_gen(moved_script)
        moved_sc = moved_mod.generate_sidecar(r, generated_at="2027-01-01T00:00:00Z")
        self.assertEqual(base_sc, moved_sc)
        self.assertEqual(base_sc["generator"]["script_sha256"], sha(GEN_PATH.read_bytes()))

    def test_10_privacy_decoys_and_forbidden_source_paths(self):
        r = self.make("priv")
        self.edit_c04l_sum(r, lambda d: d.__setitem__("mode", r"mode D:\AuthorSecret\logs \\uncshare\priv"))
        sp = r / "work/v36/C04L/runs/exec_01/sibilant/screen.json"
        s = read_j(sp)
        s["reason"] = r"screen at C:\Users\Alice Smith\private and /mnt/c/Users/Alice/y"
        write_j(sp, s)
        self.edit_c04l_sum(r, lambda d: d["per_slug"]["sibilant"]["screen"]["record"].__setitem__("reason", s["reason"]))
        sc = self.gen_sc(r)
        blob = json.dumps(sc).lower()
        for tok in ("authorsecret", "uncshare", "alice", "smith", "author_decoy_abs"):
            self.assertNotIn(tok, blob)
        self.assert_valid(sc)
        for bad in ("datasets/v0.2-beta/x.json", "../outside.json", "..\\outside.json", "C:/abs.json", "benchmarks/results/raw/x.json"):
            with self.assertRaises(ValueError):
                self.gen._check_source_path_allowed(bad)


if __name__ == "__main__":
    unittest.main(verbosity=2)
