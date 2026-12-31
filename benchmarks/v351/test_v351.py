"""Unit tests for the V3.5.1 reporting, screening, campaign and dataset layer."""
import math
import unittest

from benchmarks.v351 import stats35


class TestStats35(unittest.TestCase):
    def test_quantile_type7_reference_values(self):
        x = [1, 2, 3, 4, 5]
        self.assertEqual(stats35.quantile_type7(x, 0.0), 1.0)
        self.assertEqual(stats35.quantile_type7(x, 0.5), 3.0)
        self.assertAlmostEqual(stats35.quantile_type7(x, 0.95), 4.8)
        self.assertAlmostEqual(stats35.quantile_type7(x, 0.99), 4.96)
        self.assertEqual(stats35.quantile_type7(x, 1.0), 5.0)

    def test_quantile_unsorted_and_even(self):
        x = [5.0, 1.0, 4.0, 2.0]
        self.assertEqual(stats35.quantile_type7(x, 0.5), 3.0)
        self.assertIsNone(stats35.quantile_type7([], 0.5))

    def test_describe_n0(self):
        d = stats35.describe_samples([], unit="ms")
        self.assertEqual(d["n"], 0)
        for k in ("mean", "minimum", "maximum", "median", "p50", "p95", "p99",
                  "iqr", "mad", "mad_scaled", "cv", "ci_low", "ci_high"):
            self.assertIsNone(d[k], k)
        self.assertEqual(d["ci_status"], "unavailable")
        self.assertEqual(d["unit"], "ms")

    def test_describe_n1(self):
        d = stats35.describe_samples([2.5], unit="bytes")
        self.assertEqual(d["n"], 1)
        self.assertEqual(d["median"], 2.5)
        self.assertEqual(d["p50"], 2.5)
        self.assertEqual(d["minimum"], 2.5)
        self.assertEqual(d["maximum"], 2.5)
        self.assertEqual(d["mean"], 2.5)
        for k in ("cv", "mad", "iqr"):
            self.assertIsNone(d[k], k)

    def test_describe_all_zero_and_nonfinite_guard(self):
        d = stats35.describe_samples([0.0, 0.0, 0.0], unit="ms")
        self.assertIsNone(d["cv"])
        self.assertEqual(d["mad"], 0.0)
        with self.assertRaises(ValueError):
            stats35.describe_samples([1.0, float("nan")])

    def test_outliers_not_removed_and_mad_definition(self):
        x = [10.0, 11.0, 12.0, 1000.0]
        d = stats35.describe_samples(x)
        self.assertEqual(d["n"], 4)
        self.assertEqual(d["maximum"], 1000.0)
        self.assertEqual(d["median"], 11.5)
        self.assertEqual(d["p50"], 11.5)
        # abs deviations from median: [1.5, 0.5, 0.5, 988.5] -> median = 1.0
        self.assertEqual(d["mad"], 1.0)
        self.assertAlmostEqual(d["mad_scaled"], 1.4826)

    def test_cv_computation(self):
        x = [2.0, 4.0, 4.0, 4.0, 5.0, 5.0, 7.0, 9.0]
        d = stats35.describe_samples(x)
        self.assertAlmostEqual(d["mean"], 5.0)
        import statistics
        self.assertAlmostEqual(d["cv"], statistics.stdev(x) / statistics.mean(x))

    def test_user_metric_catalog(self):
        ids = {m["metric"] for m in stats35.USER_METRICS}
        for needed in ("cold_e2e_ms", "warm_e2e_ms", "persistent_ms", "throughput",
                       "numeric", "accuracy", "peak_rss", "cpu_ms", "clean_ms",
                       "core_bytes", "executable_bytes"):
            self.assertIn(needed, ids)


class TestScreen(unittest.TestCase):
    def _run_with_script(self, source_text, run_cmd, build_cmd=None):
        import tempfile
        from pathlib import Path
        from benchmarks.v351 import screen
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            (d / "calc.py").write_text(source_text, encoding="utf-8")
            meta = {"slug": "synthetic", "source": "calc.py", "source_files": ["calc.py"],
                    "run": [run_cmd], "build": ([build_cmd] if build_cmd else None)}
            (d / "meta.json").write_text(__import__("json").dumps(meta), encoding="utf-8")
            return screen.screen_in_dir(d, meta)

    def test_screen_good_python_calc(self):
        import sys
        code = (
            "import sys\n"
            "a = sys.argv[1:] if sys.argv[1:] else None\n"
            "if a:\n"
            "    e = a[-1]\n"
            "    if e == '': print('Error: syntax', file=sys.stderr); sys.exit(1)\n"
            "    if e == '1/0': print('Error: division by zero', file=sys.stderr); sys.exit(1)\n"
            "    print(14)\n"
            "else:\n"
            "    for line in sys.stdin:\n"
            "        line = line.strip()\n"
            "        if not line: break\n"
            "        print(14 if line == '2+3*4' else 9, flush=True)\n"
        )
        r = self._run_with_script(code, [sys.executable, "calc.py"])
        self.assertTrue(r["eligible"], r["reason"])
        self.assertTrue(r["persistent_supported"])
        self.assertIsNone(r["build_ok"])
        self.assertNotIn(":\\", r["reason"])

    def test_screen_missing_command(self):
        r = self._run_with_script("print(1)\n", ["definitely-not-a-real-command-xyz-123"])
        self.assertFalse(r["eligible"])
        self.assertIn("run", r["reason"].lower())


class TestCampaignLogic(unittest.TestCase):
    def test_rotate_balances_and_cycles(self):
        from benchmarks.v351 import campaign
        r = ["a", "b", "c", "d", "e"]
        self.assertEqual(campaign.rotate(r, 0), r)
        self.assertEqual(campaign.rotate(r, 2), ["c", "d", "e", "a", "b"])
        self.assertEqual(campaign.rotate(r, 4), ["e", "a", "b", "c", "d"])

    def test_variant_for_deterministic_and_valid_shape(self):
        from benchmarks.v351 import campaign
        meta = {"slug": "python", "run": [["py", "-3", "calc.py"]], "build": None, "toolchain": ["py"]}
        v = campaign.variant_for("python", meta)
        self.assertEqual(v["id"], "python")
        self.assertEqual(v["language"], "python")
        self.assertEqual(v["run"], ["py", "-3", "calc.py"])
        self.assertNotIn("build", v)
        meta_b = dict(meta, build=[["gcc", "-O2", "c.c", "-o", "calc"]])
        v2 = campaign.variant_for("c", meta_b)
        self.assertEqual(v2["build"], ["gcc", "-O2", "c.c", "-o", "calc"])
        # Amendment 02: './calc' replaced by '.exe' alternative if present
        meta_c = {"slug": "c", "run": [["./calc"], ["calc.exe"]], "build": [["gcc", "c.c", "-o", "calc"]]}
        vc = campaign.variant_for("c", meta_c)
        self.assertEqual(vc["run"], ["calc.exe"])
        # './calc.exe' stays unchanged (no cohort drift for previously measured)
        meta_exe = {"slug": "rust", "run": [["./calc.exe"], ["./calc"]], "build": None}
        self.assertEqual(campaign.variant_for("rust", meta_exe)["run"], ["./calc.exe"])

    def test_select_sessions_one_per_rotation_and_grade(self):
        from benchmarks.v351 import campaign
        from benchmarks.v3 import validation35
        pol = validation35.POLICY

        def s(sid, ev, rot, policy=pol, valid=True, n=30):
            return {
                "id": sid, "evidence": ev, "cohort": "c1", "policy": policy,
                "valid": valid, "clock": True, "unsupported": [],
                "samples": {"warm_e2e_ms": [1.0 + 0.01 * j for j in range(n)] if n else [],
                            "accuracy": [1] if n else [],
                            "numeric": [1, 1] if n else [],
                            "core_bytes": [100]},
                "polls": 3, "resource": [], "timing": [],
            }

        idx = [
            {"status": "complete", "slug": "x", "stage": "A", "offset": 0, "session": s("1", "e1", 0)},
            {"status": "complete", "slug": "x", "stage": "A", "offset": 2, "session": s("2", "e2", 2)},
            {"status": "complete", "slug": "x", "stage": "A", "offset": 4, "session": s("3", "e3", 4)},
            {"status": "complete", "slug": "x", "stage": "A", "offset": 4, "session": s("3", "e3", 4)},  # dup ignored
        ]
        sel = campaign.select_stage_sessions(idx, "x", "A")
        self.assertEqual(len(sel), 3)
        g = validation35.grade("warm_e2e_ms", sel)
        self.assertEqual(g["status"], "Stable")
        # latest_per_offset: offsets 0,4 in F (newer), offset 2 falls back to A
        idx2 = [
            {"status": "complete", "slug": "x", "stage": "A", "offset": 0, "session": s("a0", "ea0", 0)},
            {"status": "complete", "slug": "x", "stage": "A", "offset": 2, "session": s("a2", "ea2", 2)},
            {"status": "complete", "slug": "x", "stage": "A", "offset": 4, "session": s("a4", "ea4", 4)},
            {"status": "complete", "slug": "x", "stage": "F", "offset": 0, "session": s("f0", "ef0", 0)},
            {"status": "complete", "slug": "x", "stage": "F", "offset": 4, "session": s("f4", "ef4", 4)},
        ]
        lat = campaign.select_latest_per_offset(idx2, "x")
        self.assertEqual([x["id"] for x in lat], ["f0", "a2", "f4"])


class TestDataset02(unittest.TestCase):
    def test_privacy_scan_detects_forbidden_patterns(self):
        from benchmarks.v351 import dataset02
        for bad in ("path C:\\Users\\EXAMPLE\\file", "D:\\Polycalc\\x", "/mnt/d/Polycalc",
                    "/home/example/x", "token sk-" "ABCDEFGHIJKLMNOPQRSTUVWX", "ghp_12345678901234567890"):
            self.assertTrue(dataset02.privacy_violations(bad), bad)
        self.assertEqual(dataset02.privacy_violations("rust 1.98.0 clean relative path implementations/rust"), [])

    def test_version_string_sanitizes_path_banner(self):
        from benchmarks.v351 import dataset02
        self.assertEqual(dataset02.clean_version("python 3.12.10 (tags/v3.12.10:C:\\build)", ["python"]), "3.12.10")
        self.assertEqual(dataset02.clean_version("weird no digits", ["weird"]), "unspecified")

    def test_write_and_verify_small_bundle(self):
        import tempfile, json
        from pathlib import Path
        from benchmarks.v351 import dataset02
        with tempfile.TemporaryDirectory() as td:
            b = Path(td) / "bundle"
            tables = {
                "t1": [
                    {"name": "alpha", "n": 3, "ok": True, "val": 1.5, "opt": None},
                    {"name": "beta", "n": 4, "ok": False, "val": 2.25, "opt": "s"},
                ]
            }
            manifest_meta = {"version": "0.2-beta", "release": "LOCAL ONLY"}
            dataset02.write_bundle(b, tables, manifest_meta, {"t1": {"name": ("string",), "n": ("integer",),
                "ok": ("boolean",), "val": ("number",), "opt": ("string", "null")}}, {"note.md": "# test\n"})
            res = dataset02.verify_bundle(b)
            self.assertTrue(res["ok"], res)
            # Tamper privacy -> verifier must catch
            jf = b / "jsonl" / "t1.jsonl"
            jf.write_text(jf.read_text(encoding="utf-8").replace("beta", "C:\\Users\\secret"), encoding="utf-8")
            with self.assertRaises(AssertionError):
                dataset02.verify_bundle(b, write_check=False)


class TestFullDatasetBuildSynthetic(unittest.TestCase):
    def test_build_dataset_with_empty_and_synthetic_sessions(self):
        import tempfile, json
        from pathlib import Path
        from benchmarks.v351 import dataset02
        from benchmarks.v3 import validation35
        with tempfile.TemporaryDirectory() as td:
            wd = Path(td) / "work351"
            wd.mkdir()
            (wd / "stage_plan.json").write_text(json.dumps({
                "preregistration_sha256": "a" * 64, "source_commit": "b" * 40,
                "panels": {"A": ["python"], "B": ["python"], "C": ["python"], "F": ["python"]},
            }), encoding="utf-8")
            (wd / "screen_results.json").write_text(json.dumps({
                s: {"slug": s, "eligible": True, "reason": "ok", "persistent_supported": True}
                for s in [p.name for p in Path("implementations").iterdir() if (p / "meta.json").is_file()]
            }), encoding="utf-8")

            def sess(sid, ev):
                return {
                    "id": sid, "evidence": ev, "cohort": "c1", "policy": validation35.POLICY,
                    "valid": True, "clock": True, "unsupported": [],
                    "samples": {"warm_e2e_ms": [2.0 + 0.001 * j for j in range(30)],
                                "accuracy": [1.0], "numeric": [1, 1], "core_bytes": [500]},
                    "polls": 3, "resource": [], "timing": [],
                }

            idx = []
            for off, sid in ((0, "s0"), (2, "s2"), (4, "s4")):
                idx.append({"status": "complete", "slug": "python", "stage": "F", "offset": off,
                            "started_utc": "2026-12-31T00:00:00Z", "finished_utc": "2026-12-31T00:00:10Z",
                            "folder": "deadbeef", "session": sess(sid, "ev" + sid)})
            (wd / "session_index.json").write_text(json.dumps(idx), encoding="utf-8")
            out = Path(td) / "v0.2-beta"
            info = dataset02.build_dataset(out, work_dir=wd)
            self.assertTrue(info["ok"], info)
            self.assertEqual(info["tables"], 11)
            # Python warm_e2e_ms should be Stable; a non-timed language Unavailable
            vr = [json.loads(l) for l in (out / "jsonl" / "validation.jsonl").read_text(encoding="utf-8").splitlines()]
            py_warm = next(r for r in vr if r["language"] == "python" and r["metric"] == "warm_e2e_ms")
            self.assertEqual(py_warm["status"], "Stable")
            self.assertAlmostEqual(py_warm["p95"], py_warm["p95"])
            other = next(r for r in vr if r["language"] != "python" and r["metric"] == "warm_e2e_ms")
            self.assertEqual(other["status"], "Unavailable")
            self.assertIsNone(other["mean"])
            self.assertIsNone(other["p95"])


if __name__ == "__main__":
    unittest.main()
