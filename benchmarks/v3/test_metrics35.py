import unittest
from .validation35 import KEYS, POLICY, grade, warnings


class Admission(unittest.TestCase):
    def setUp(self):
        self.rows = [
            dict(
                id=str(j),
                evidence=str(j),
                valid=True,
                cohort="one",
                policy=POLICY,
                samples=dict(
                    throughput=[100] * 5,
                    warm_e2e_ms=[2] * 29 + [300],
                    peak_rss=[20] * 5,
                    accuracy=[1],
                    clean_ms=[2],
                ),
                timing=[],
                resource=[],
                polls=3,
                unsupported=["persistent_ms"],
                clock=True,
            )
            for j in range(3)
        ]

    def test_isolation(self):
        self.assertTrue(grade("throughput", self.rows)["collect_next"])
        self.assertFalse(grade("warm_e2e_ms", self.rows)["collect_next"])
        self.assertFalse(grade("peak_rss", self.rows)["collect_next"])
        self.assertEqual(
            grade("clean_ms", self.rows)["status"], "Insufficient Evidence"
        )
        self.assertEqual(grade("persistent_ms", self.rows)["status"], "Unsupported")
        self.assertEqual(grade("complexity", self.rows)["status"], "Unavailable")
        self.assertTrue(all(not grade(k, self.rows)["publish"] for k in KEYS))

    def test_common(self):
        self.rows[0]["timing"] = warnings(
            [dict(load=21, mhz=1000), dict(load=20, mhz=1200)], None
        )
        for k in ("throughput", "warm_e2e_ms"):
            r = grade(k, self.rows)
            self.assertFalse(r["collect_next"])
            self.assertIn("frequency", r["warnings"])
        self.assertTrue(grade("accuracy", self.rows)["collect_next"])
        self.rows[0]["valid"] = False
        self.assertTrue(all(grade(k, self.rows)["status"] == "Invalid" for k in KEYS))

    def test_adversarial(self):
        self.assertFalse(grade("throughput", self.rows, replay=True)["collect_next"])
        for k, v in [
            ("id", "1"),
            ("evidence", "1"),
            ("cohort", "other"),
            ("clock", False),
            ("samples", {"throughput": [float("nan")]}),
        ]:
            self.assertEqual(
                grade("throughput", [dict(self.rows[0], **{k: v}), *self.rows[1:]])[
                    "status"
                ],
                "Invalid",
            )
        self.rows[1]["samples"]["throughput"] = [200] * 5
        self.assertIn("between CV", grade("throughput", self.rows)["reasons"])

    def test_supplement_size_and_admission(self):
        from .static35 import cohort, admitted
        from pathlib import Path

        for series in ("diagnostic352", "inventory352"):
            b, c = [cohort(Path(series), stage) for stage in "BC"]
            self.assertEqual((len(set(b)), len(set(c)), len(c)), (15, 30, 30))
            self.assertEqual(b, c[:15])
        self.assertEqual(
            admitted(
                [
                    dict(metric="accuracy", collect_next=True),
                    dict(metric="accuracy", collect_next=False),
                    dict(metric="core_bytes", collect_next=True),
                ]
            ),
            ["core_bytes"],
        )

    def test_supplement_rejects_forged_inventory(self):
        from .static35 import replay, sha
        from pathlib import Path

        folder = Path("implementations/python")
        record = {
            "files": [sha(folder / "calc.py"), sha(folder / "meta.json")],
            "calls": [],
            "samples": {"core_bytes": [0]},
        }
        with self.assertRaisesRegex(ValueError, "transcript mismatch"):
            replay("python", ["core_bytes"], record)

    def test_gate_boundaries_and_missing_data(self):
        from .validation35 import cv

        self.assertIsNone(cv([1]))
        self.assertEqual(cv([0, 0]), 0)
        self.assertEqual(
            warnings([dict(load=20, mhz=1000), dict(load=20, mhz=1150)], False), []
        )
        self.assertEqual(warnings([], True), ["missing endpoints", "throttling"])
        with self.assertRaises(ValueError):
            grade("rank", self.rows)
        self.rows[0]["samples"]["throughput"] = [0] * 5
        self.assertEqual(grade("throughput", self.rows)["status"], "Invalid")
        self.rows[0]["samples"]["accuracy"] = [0]
        self.assertIn("required case failed", grade("accuracy", self.rows)["reasons"])
        self.rows[0]["polls"] = 1
        self.assertIn("undersampled", grade("peak_rss", self.rows)["reasons"])
        for i, row in enumerate(self.rows):
            row["samples"].update(core_bytes=[100 + i], persistent_ms=[1] * 30)
        self.assertIn("changed value", grade("core_bytes", self.rows)["reasons"])
        self.assertFalse(grade("persistent_ms", self.rows)["publish"])

    def test_supplement_recomputes_failed_stream(self):
        from pathlib import Path
        from .static35 import score, replay, sha

        folder = Path("implementations/python")
        calls = []

        def broken(args, data=""):
            calls.append([args, data, 0, "extra\n", ""])
            return 0, ["extra"], []

        keys = ["accuracy", "numeric", "core_bytes"]
        src = folder / "calc.py"
        samples = score(broken, keys, src.stat().st_size)
        self.assertEqual(samples["accuracy"], [0] * 136)
        self.assertEqual(samples["numeric"], [0])
        record = dict(
            files=[sha(src), sha(folder / "meta.json")], calls=calls, samples=samples
        )
        self.assertEqual(replay("python", keys, record), samples)
        calls[0][1] += "corruption"
        with self.assertRaisesRegex(ValueError, "workload mismatch"):
            replay("python", keys, record)
        record["files"][0] = "0" * 64
        with self.assertRaisesRegex(ValueError, "drift"):
            replay("python", keys, record)

    def test_supplement_replays_inventory_only(self):
        from . import static35 as static
        import json, tempfile
        from pathlib import Path
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as tmp, patch.object(
            static, "B", ["python"]
        ):
            root = Path(tmp) / "expanded"
            src = Path("implementations/python/calc.py")
            for i in [0, 2, 4]:
                folder = root / "B" / str(i)
                folder.mkdir(parents=True)
                p = folder / "python.json"
                row = dict(
                    language="python",
                    stage="B",
                    offset=i,
                    policy=POLICY,
                    addendum=static.addendum(root),
                    calls=[],
                    samples={"core_bytes": [src.stat().st_size]},
                    files=[static.sha(src), static.sha(src.with_name("meta.json"))],
                )
                p.write_text(json.dumps(row))
            rows = static.summarize(root, "B", ["core_bytes"])
            self.assertEqual(rows[0]["status"], "Stable")
            row["offset"] = 2
            p.write_text(json.dumps(row))
            with self.assertRaisesRegex(ValueError, "record"):
                static.summarize(root, "B", ["core_bytes"])

    def test_beta_export_rejects_bad_inputs(self):
        from . import beta35
        from pathlib import Path
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with self.assertRaises(FileExistsError):
                beta35.build(root, root, root)
            with self.assertRaises(ValueError):
                beta35.aggregate(root)
            for value in ["=SUM(A1)", "C:/Users/example", "raw\ntext", "@hidden"]:
                with self.subTest(value=value), self.assertRaises(ValueError):
                    beta35.table(root, "test", [{"v": value}])
            with self.assertRaises(ValueError):
                beta35.table(root, "test", [{"a": 1}, {"b": 1}])
            for folder in ["csv", "jsonl", "parquet", "schemas"]:
                (root / folder).mkdir()
            beta35.table(root, "test", [{"v": "-0.5"}, {"v": None}])
            self.assertTrue((root / "parquet/test.parquet").is_file())
