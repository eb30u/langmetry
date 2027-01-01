"""Permanent offline tests for gallery path privacy and V3.6 sidecar generator.

All fixtures are portable and synthetic (no dependence on specific host drive
letters, real toolchains, or live work/v36 campaign files). Every test runs in
memory or isolated TemporaryDirectory folders, with all subprocess/process
creation hard-blocked via mocks. Never invokes tests/engine.py main(), builds,
calculators, probes, or timing.
"""
from __future__ import annotations

import ast
import copy
import hashlib
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True  # keep source directories free of __pycache__

ROOT = Path(__file__).resolve().parents[2]
ENGINE_PATH = ROOT / "tests" / "engine.py"
GEN_PATH = ROOT / "scripts" / "generate_v36_sidecar.py"
SCHEMA_PATH = ROOT / "spec" / "v36-website-sidecar.schema.json"

try:
    import jsonschema
    from jsonschema import Draft202012Validator
except ImportError:  # pragma: no cover - schema validator optional on bare hosts
    jsonschema = None
    Draft202012Validator = None


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


def _sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


class BaseBlockedSubprocessTest(unittest.TestCase):
    def setUp(self):
        self._block_patches = [
            mock.patch("subprocess.Popen", side_effect=AssertionError("subprocess.Popen forbidden in offline tests")),
            mock.patch("subprocess.run", side_effect=AssertionError("subprocess.run forbidden in offline tests")),
            mock.patch("subprocess.call", side_effect=AssertionError("subprocess.call forbidden in offline tests")),
            mock.patch("subprocess.check_call", side_effect=AssertionError("subprocess.check_call forbidden")),
            mock.patch("subprocess.check_output", side_effect=AssertionError("subprocess.check_output forbidden")),
            mock.patch("os.system", side_effect=AssertionError("os.system forbidden in offline tests")),
        ]
        for p in self._block_patches:
            p.start()

    def tearDown(self):
        for p in self._block_patches:
            p.stop()


class TestEngineGalleryPrivacyOffline(BaseBlockedSubprocessTest):
    @classmethod
    def setUpClass(cls):
        cls.eng = _load_module("test_gallery_privacy_engine", ENGINE_PATH)

    @staticmethod
    def assert_no_paths(text):
        import re as _re
        if text is None:
            return
        if _re.search(r"[A-Za-z]:[\\/]", text):
            raise AssertionError(f"drive path leaked: {text!r}")
        if "\\\\" in text:
            raise AssertionError(f"UNC backslash leaked: {text!r}")
        if _re.search(r"/(?:mnt|tmp|home|Users)/", text):
            raise AssertionError(f"posix absolute path leaked: {text!r}")

    def test_01_spaces_in_windows_user_posix_home_and_unc_paths(self):
        cases = [
            r"C:\Users\Alice Smith\Projects\app\calc.exe",
            r"C:\Users\Bob Jones\tools\build.py",
            r"\\fileserver\shared space\private folder\log.txt",
            "/Users/Alice Smith/Library/tool",
            "/home/Bob Jones/bin/run",
            "/mnt/d/My Checkout/build/out.bin",
            "/tmp/build dir/output.o",
        ]
        # User-profile paths with spaces in the username are fully redacted.
        for raw in cases[:2] + cases[3:5]:
            red = self.eng.redact_local_paths(raw)
            self.assert_no_paths(red)
            self.assertIn(red, ("<redacted-path>", "<redacted-home>"), f"expected full profile redaction, got {red!r}")
            for user_tok in ("Alice", "Bob"):
                self.assertNotIn(user_tok, red)
        # Multi-word UNC / WSL / tmp paths: unsafe residual tails must be omitted, never partially leaked.
        for raw in (cases[2], cases[5], cases[6]):
            red = self.eng.redact_local_paths(raw)
            self.assert_no_paths(red)
            self.assertNotIn("\\", red, f"backslash fragment leaked: {red!r}")
            for leak_tok in ("Checkout", "private", "folder", "log.txt", "build", "output.o", "dir"):
                self.assertNotIn(leak_tok, red, f"residual tail {leak_tok!r} leaked in {red!r} from {raw!r}")

    def test_01b_multiword_absolute_and_quoted_paths_omit_unsafe_diagnostic_content(self):
        leak_words = ("Tools", "Suite", "secret", "Program", "Files", "ServerName", "sharename", "Checkout", "out.bin")
        ambiguous_inputs = [
            r"\\ServerName\sharename\folder space\secret dir\log.txt",
            r"D:\My Tools Suite\secret bin\tool.exe",
            r'"C:\Program Files\Secret App\tool.exe" --verbose',
            r'"\\ServerName\sharename with space\folder\file.dat"',
            "failed at /mnt/d/My Checkout/build dir/out.bin (exit 1)",
            "prefix /tmp/build dir/output.o suffix",
        ]
        for raw in ambiguous_inputs:
            red = self.eng.redact_local_paths(raw)
            self.assert_no_paths(red)
            self.assertNotIn("\\", red)
            for word in leak_words:
                self.assertNotIn(word, red, f"{word!r} leaked from {raw!r} -> {red!r}")

        # Non-ambiguous clean diagnostics and clean relative paths must keep useful context (not over-omitted).
        clean_prose = "native sandbox build/run and CLI protocol smoke passed"
        self.assertEqual(self.eng.redact_local_paths(clean_prose), clean_prose)
        simple_red = self.eng.redact_local_paths(r"build failed: C:\simple\tool.exe not found")
        self.assertIn("build failed:", simple_red)
        self.assertIn("not found", simple_red)
        self.assertNotIn("C:", simple_red)
        self.assertNotIn("\\", simple_red)
        # Known checkout-root relative paths stay portable forward-slash relative paths.
        rel = self.eng.redact_local_paths(r"C:\CheckoutRoot\implementations\ada\calc.exe", root=Path(r"C:\CheckoutRoot"))
        self.assertEqual(rel, "implementations/ada/calc.exe")
        # Non-path strings containing a backslash (e.g. regex escapes) are untouched.
        self.assertEqual(self.eng.redact_local_paths(r"regex escape \d+"), r"regex escape \d+")

    def test_01c_sanitize_gallery_item_omits_ambiguous_legacy_tails(self):
        item = {
            "command": r"\\HostShare\share with spaces\sub dir\run.exe --mode fast",
            "reason": "diag /mnt/d/Work Dir/deep secret/file.log ended",
            "failures": [{"message": r"at D:\Secret Root\sub dir\file.cpp line 3"}],
            "sourceText": r'const s = "\\server\path with spaces\keep";\n',
            "passed": 1, "failed": 0,
        }
        clean = self.eng.sanitize_gallery_item(item)
        for field in (clean["command"], clean["reason"], clean["failures"][0]["message"]):
            self.assert_no_paths(field)
            self.assertNotIn("\\", field)
            for w in ("HostShare", "spaces", "sub", "Work", "deep", "Secret", "file.cpp"):
                self.assertNotIn(w, field)
        self.assertEqual(clean["sourceText"], item["sourceText"])
        self.assertEqual(clean["passed"], 1)

    def test_02_cross_drive_and_unc_command_display_never_crashes(self):
        # Pure synthetic drive strings (no filesystem drives required).
        cmd = [r"C:\ExternalTools\bin\node.exe", "run.js"]
        disp = self.eng.portable_command_display(cmd, Path(r"D:\repo\implementations\ada"), root=Path(r"D:\repo"))
        self.assertEqual(disp, "node.exe run.js")
        self.assertEqual(cmd[0], r"C:\ExternalTools\bin\node.exe", "execution argv must not be mutated")

        inner = self.eng.portable_command_display([r"D:\repo\implementations\ada\calc.exe"], Path(r"D:\repo\implementations\ada"), root=Path(r"D:\repo"))
        self.assertEqual(inner, "calc.exe")

        unc = self.eng.portable_command_display([r"\\fileserver\share\deep\tool.exe", "--flag"], Path(r"D:\repo\implementations\ada"), root=Path(r"D:\repo"))
        self.assertEqual(unc, "tool.exe --flag")
        self.assertNotIn("fileserver", unc)
        self.assertNotIn("share", unc)

        posix_ext = self.eng.portable_command_display(["/usr/local/bin/node", "run.js"], Path("/opt/repo/implementations/ada"), root=Path("/opt/repo"))
        self.assertEqual(posix_ext, "node run.js")
        self.assertIsNone(self.eng.portable_command_display(None, Path("/tmp")))

    def test_03_stale_filtered_merge_cleans_legacy_command_reason_failures_and_preserves_source(self):
        with tempfile.TemporaryDirectory(prefix="gal_priv_") as td:
            web = Path(td) / "website"
            web.mkdir(parents=True)
            legacy = {
                "language": "Legacy", "slug": "legacy", "status": "done", "source": "calc.c",
                "sourceText": "/* keep literal D:\\CODE_LITERAL untouched */\n",
                "notes": "keep notes", "web": {}, "supported": ["arithmetic"], "runnable": True,
                "command": r"D:\OldCheckout\implementations\legacy\calc.exe",
                "reason": r"legacy UNC \\server\private\log.txt and /mnt/d/old/run.log",
                "passed": 5, "failed": 1, "skipped": 0, "ok": False, "categories": {},
                "failures": [{"id": "t1", "expr": "1+1", "message": r"crash in C:\Users\Legacy User\bin\x"}],
            }
            (web / "languages.json").write_text(json.dumps([legacy], indent=2), encoding="utf-8")

            fresh = {
                "language": "Ada", "slug": "ada", "manifest_status": "done", "source": "calc.adb",
                "sourceText": "-- fresh source\n", "notes": "", "web": {}, "supported": [], "runnable": True,
                "command": r"C:\OtherMount\calc.exe --opt", "reason": r"error at C:\Users\Someone Else\e.h",
                "passed": 2, "failed": 0, "skipped": 0, "tests_total": 2, "timeouts": 0, "ok": True,
                "categories": {}, "failures": [], "implementation_version": None, "feature_coverage": 1.0,
                "result_status": "passed",
            }
            old_root, old_web = self.eng.ROOT, self.eng.WEB_DIR
            try:
                self.eng.ROOT = Path(td)
                self.eng.WEB_DIR = web
                self.eng.write_gallery([fresh], filtered=True)
            finally:
                self.eng.ROOT, self.eng.WEB_DIR = old_root, old_web

            j_raw = (web / "languages.json").read_text(encoding="utf-8")
            js_raw = (web / "languages.js").read_text(encoding="utf-8")
            out_j = json.loads(j_raw)
            self.assertTrue(js_raw.startswith("window.POLYCALC_LANGUAGES = ") and js_raw.rstrip().endswith(";"))
            out_js = json.loads(js_raw[len("window.POLYCALC_LANGUAGES = "):js_raw.rfind(";")])
            self.assertEqual(out_j, out_js)
            self.assertEqual([e["slug"] for e in out_j], ["legacy", "ada"])

            for item in out_j:
                self.assert_no_paths(item["command"])
                self.assert_no_paths(item["reason"])
                for f in item.get("failures", []):
                    self.assert_no_paths(f.get("message"))
                    self.assertNotIn("Legacy User", f.get("message") or "")
            # sourceText and non-display fields preserved byte-for-byte in values.
            self.assertEqual(out_j[0]["sourceText"], legacy["sourceText"])
            self.assertEqual(out_j[0]["notes"], legacy["notes"])
            self.assertEqual(out_j[1]["sourceText"], fresh["sourceText"])

    def test_04_engine_execution_ast_invariants_unchanged(self):
        tree = ast.parse(ENGINE_PATH.read_text(encoding="utf-8"))
        funcs = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
        for helper in ("portable_command_display", "redact_local_paths", "sanitize_gallery_item"):
            self.assertIn(helper, funcs)
        # Subprocess execution functions must not call display helpers.
        for exec_fn in ("run_process", "run_case", "resolve_command", "pick_command"):
            src_seg = ast.get_source_segment(ENGINE_PATH.read_text(encoding="utf-8"), funcs[exec_fn]) or ""
            self.assertNotIn("portable_command_display", src_seg)
            self.assertNotIn("redact_local_paths", src_seg)
        # run_process still invokes subprocess.run.
        run_proc_src = ast.get_source_segment(ENGINE_PATH.read_text(encoding="utf-8"), funcs["run_process"]) or ""
        self.assertIn("subprocess.run(", run_proc_src)

        # Inside test_language, run_case and run_process receive execution vars, not display string.
        tl_src = ast.get_source_segment(ENGINE_PATH.read_text(encoding="utf-8"), funcs["test_language"]) or ""
        self.assertIn("portable_command_display(cmd, lang_dir, root=ROOT)", tl_src)
        self.assertIn("run_case(cmd,", tl_src)
        self.assertNotIn('entry["command"] = " ".join(cmd)', tl_src)


class TestSidecarGeneratorPrivacyAndMissingEvidence(BaseBlockedSubprocessTest):
    @classmethod
    def setUpClass(cls):
        cls.gen = _load_module("test_gallery_privacy_gen", GEN_PATH)
        cls.schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        if Draft202012Validator is not None:
            Draft202012Validator.check_schema(cls.schema)
            cls.validator = Draft202012Validator(cls.schema)
        else:
            cls.validator = None

    def _build_synthetic_mini_repo(self, root: Path):
        (root / "implementations" / "alpha").mkdir(parents=True)
        meta = {
            "schema_version": "1.0.0", "language": "Alpha", "slug": "alpha", "status": "done",
            "source": "calc.a", "source_files": ["calc.a"], "license": "unspecified",
            "compiler": {"name": "AlphaCC", "version": None, "kind": "interpreter"},
            "toolchain": ["alpha"], "run": [["alpha", "calc.a"]], "build": None,
        }
        (root / "implementations/alpha/meta.json").write_bytes((json.dumps(meta) + "\n").encode("utf-8"))
        (root / "implementations/alpha/calc.a").write_bytes(b"print('alpha')\n")
        bc = {
            "alpha": {
                "passed": True, "tests": 1159,
                "sources": {"calc.a": _sha256(root / "implementations/alpha/calc.a")},
                "meta_sha256": _sha256(root / "implementations/alpha/meta.json"),
                "transcript_sha256": "0" * 64,
            }
        }
        (root / "registry").mkdir(parents=True, exist_ok=True)
        (root / "registry/correctness-v35.json").write_bytes((json.dumps(bc) + "\n").encode("utf-8"))

    def _synthetic_descriptors(self, extra_current: dict | None = None):
        descs = {
            "baseline_correctness": {
                "path": "registry/correctness-v35.json",
                "role": "Synthetic baseline correctness",
                "evidence_generation": "baseline_v35",
            },
            # Intentionally absent local/untracked files (missing evidence test):
            "baseline_status_recount": {
                "path": "registry/project-status.json",  # absent in mini repo
                "role": "Absent baseline recount",
                "evidence_generation": "baseline_v351",
            },
            "baseline_progress": {
                "path": "registry/progress.json",  # absent in mini repo
                "role": "Absent baseline progress",
                "evidence_generation": "baseline_v35",
            },
            "current_v36_policy": {
                "path": "work/v36/STATUS.json",  # absent in mini repo
                "role": "Absent V3.6 policy",
                "evidence_generation": "current_v36",
            },
        }
        if extra_current:
            descs.update(extra_current)
        return descs

    def test_05_missing_evidence_degrades_to_explicit_unknown_and_stays_schema_valid(self):
        with tempfile.TemporaryDirectory(prefix="sidecar_missing_") as td:
            repo = Path(td)
            self._build_synthetic_mini_repo(repo)
            sidecar = self.gen.generate_sidecar(
                repo, source_descriptors=self._synthetic_descriptors(),
                generated_at="2027-01-01T00:00:00Z",
            )
            if self.validator is not None:
                self.assertEqual(list(self.validator.iter_errors(sidecar)), [])
            alpha = sidecar["entries"]["alpha"]
            # Baseline preserved from present tracked baseline file:
            self.assertEqual(alpha["baseline"]["correctness_coverage"]["status"], "passed")
            self.assertEqual(alpha["baseline"]["correctness_coverage"]["tests"], 1159)
            # Current fields explicit unknown, never inferred from baseline:
            cur = alpha["current"]
            self.assertEqual(cur["correctness_coverage"]["status"], "unknown")
            self.assertEqual(cur["validation_status"]["outcome"], "unknown")
            self.assertEqual(cur["benchmark_eligibility"]["status"], "unknown")
            self.assertEqual(cur["runtime_availability"]["status"], "unknown")
            self.assertEqual(cur["metric_availability"]["status"], "unknown")
            self.assertIsNone(cur["metric_availability"]["timing_authorized_recorded"])
            self.assertGreaterEqual(len(cur["missing_measurement_explanations"]["reasons"]), 1)
            self.assertEqual(cur["environment_identifiers"]["status"], "unknown")
            self.assertIsNone(cur["environment_identifiers"]["environment_id_recorded"])
            # Toolchain compiler version null -> version_status 'unspecified'
            self.assertEqual(alpha["baseline"]["toolchain_compatibility"]["version_status"], "unspecified")
            self.assertIsNone(alpha["baseline"]["toolchain_compatibility"]["compiler_version_declared"])
            # Provenance lists only files that existed on disk
            self.assertIn("baseline_correctness", sidecar["provenance"]["sources"])
            self.assertNotIn("baseline_status_recount", sidecar["provenance"]["sources"])
            self.assertNotIn("current_v36_policy", sidecar["provenance"]["sources"])

    def test_06_stale_verified_hashes_downgrade_current_status_to_unknown(self):
        with tempfile.TemporaryDirectory(prefix="sidecar_stale_") as td:
            repo = Path(td)
            self._build_synthetic_mini_repo(repo)
            # Synthetic C04E-format summary whose recorded hashes do NOT match live disk alpha files.
            fake_rel = "work/v36/synthetic_current/summary.json"
            p = repo / fake_rel
            p.parent.mkdir(parents=True, exist_ok=True)
            rec = {
                "per_slug": {
                    "alpha": {
                        "ok": True,
                        "verify": {
                            "ok": True, "tests": 1159, "transcript_exact_match": True,
                            "fixture_meta_sha256": "0" * 64, "fixture_run_py_sha256": "1" * 64,
                            "all_recorded_sources_match_live": True,
                        },
                    }
                },
                "screens": {},
            }
            p.write_text(json.dumps(rec), encoding="utf-8")
            descs = self._synthetic_descriptors({
                "current_v36_c04e_post_integration": {
                    "path": fake_rel, "role": "Synthetic current record with stale hashes",
                    "evidence_generation": "current_v36", "kind": "c04e_summary",
                    "evidence_scope": "applied_sources_isolated_screen_and_verify",
                    "label": "Synthetic current cohort",
                }
            })
            # Put synthetic key in precedence by temporarily patching module constant list copy
            orig_prec = list(self.gen.CURRENT_ACCEPTANCE_PRECEDENCE)
            try:
                if "current_v36_c04e_post_integration" not in self.gen.CURRENT_ACCEPTANCE_PRECEDENCE:
                    self.gen.CURRENT_ACCEPTANCE_PRECEDENCE = ["current_v36_c04e_post_integration"] + self.gen.CURRENT_ACCEPTANCE_PRECEDENCE
                sidecar = self.gen.generate_sidecar(repo, source_descriptors=descs, generated_at="2027-01-01T00:00:00Z")
            finally:
                self.gen.CURRENT_ACCEPTANCE_PRECEDENCE = orig_prec
            if self.validator is not None:
                self.assertEqual(list(self.validator.iter_errors(sidecar)), [])
            cur = sidecar["entries"]["alpha"]["current"]
            self.assertFalse(cur["correctness_coverage"]["matches_current_working_tree_sources"])
            self.assertEqual(cur["correctness_coverage"]["status"], "unknown")
            self.assertEqual(cur["validation_status"]["outcome"], "unknown")
            self.assertEqual(cur["correctness_coverage"]["reason_code"], "verified_sources_differ_from_current_disk")

    def test_07_privacy_sanitizer_and_fail_closed_gate_paths_spaces_hostname_tokens(self):
        with tempfile.TemporaryDirectory(prefix="sidecar_priv_") as td:
            san = self.gen.Sanitizer(Path(td), extra_forbidden_tokens=["SYNTH_HOST_77"])
            dirty_cases = [
                r"C:\Users\Alice Smith\logs\out.txt SYNTH_HOST_77",
                r"\\servername\share name\folder\file.log",
                "/mnt/d/checkout/secret.log",
                "/tmp/job-99/run.out",
                "/Users/Alice Smith/a.log",
            ]
            cleaned_list = []
            for s in dirty_cases:
                c = san.text(s)
                self.assertIsNotNone(c)
                cleaned_list.append(c)
                for bad in ("Alice", "servername", "SYNTH_HOST_77", "/mnt/", "/tmp/"):
                    self.assertNotIn(bad, c)
            # Gate accepts redacted data and strings with single backslashes (no JSON \\ false trigger)
            san.assert_clean_json({"cleaned": cleaned_list, "regex_like": r"path\name.txt"})
            # Gate refuses raw sensitive strings even if somehow injected downstream
            for bad in (r"C:\Users\Real\path", "SYNTH_HOST_77", "/mnt/c/Users/x"):
                with self.assertRaises(ValueError):
                    san.assert_clean_json({"leak": bad})

    def test_08_schema_strictness_forbids_injected_fields_and_invented_status(self):
        if self.validator is None:
            self.skipTest("jsonschema package not installed on host")
        with tempfile.TemporaryDirectory(prefix="sidecar_schema_") as td:
            repo = Path(td)
            self._build_synthetic_mini_repo(repo)
            sidecar = self.gen.generate_sidecar(repo, source_descriptors=self._synthetic_descriptors(), generated_at="2027-01-01T00:00:00Z")
            self.assertEqual(list(self.validator.iter_errors(sidecar)), [])
            bad = copy.deepcopy(sidecar)
            bad["entries"]["alpha"]["current"]["unexpected_private_key"] = 1
            self.assertTrue(list(self.validator.iter_errors(bad)))
            bad2 = copy.deepcopy(sidecar)
            bad2["entries"]["alpha"]["current"]["validation_status"]["outcome"] = "MADE_UP_GRADE"
            self.assertTrue(list(self.validator.iter_errors(bad2)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
