"""Synthetic records only. No real CLI, host probes or archive."""

import copy
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.update_progress import verified_target

from . import ENGINE, SCHEMA, adapters, engine, report
from . import archive as ar
from .__main__ import checkpoint
from .stats import compare, summary
from .workloads import Suite, check, config, fuzz, properties, suites


def raw(text, empty=False):
    return dict(
        code=int(empty),
        reason=None,
        stdout=text,
        stderr="Error: syntax\n" if empty else "",
        output_sha256=hashlib.sha256(text.encode()).hexdigest(),
        ms=2.5,
        trace=[
            dict(ms=i, rss=100 + i, private=80, user_ms=1, system_ms=0) for i in (1, 2)
        ],
    )


def answer(job):
    return "".join(
        (f"Error: {y}" if isinstance(y, str) else str(y)) + "\n" for _, y in job.cases()
    )


class Fake:
    def __init__(self, folder, meta, policy, c):
        self.outputs = {s.payload(): answer(s) for s in suites(c)}

    def prepare(self, row):
        row.update(command=["mock"], versions={"mock": "v1"})

    def call(self, args=(), data=b"", count=1):
        if args == [""]:
            return raw("", True)
        return raw(self.outputs[data] if data else "14\n")

    def persistent(self, n):
        return [1.0] * n, {"rss": 80}, raw("14\n" * n)


class Synthetic(unittest.TestCase):
    def setUp(self):
        guard = patch(
            "subprocess.Popen", side_effect=AssertionError("no subprocess allowed")
        )
        guard.start()
        self.addCleanup(guard.stop)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        (self.folder / "main.py").write_text("# comment\nx = 1\n")
        (self.folder / "fennel.lua").write_text("dummy")
        meta = dict(
            slug="synthetic", source="main.py", source_files=["main.py", "fennel.lua"]
        )
        c = config("custom", size=100, samples=3, repeats=2, levels=list(range(1, 9)))
        jobs = list(suites(c))
        self.row = engine.measure(
            self.folder,
            meta,
            "language",
            {},
            {},
            c,
            jobs,
            Fake,
            lambda: dict(mhz=1000, load=0),
        )
        self.plan = dict(
            schema=SCHEMA,
            engine=ENGINE,
            origin="synthetic",
            config=c,
            started="synthetic",
            id="synthetic",
            host={"commit": "mock"},
            policy={},
            plugins=[],
            workloads=[job.manifest() for job in jobs],
            order=["synthetic"],
            inputs={
                "synthetic": dict(
                    files=self.row["files"],
                    build=False,
                    profile={},
                    classification="language",
                )
            },
        )

    def test_resume(self):
        identity = {
            k: v for k, v in self.plan.items() if k not in ("host", "id", "started")
        }
        host = self.plan["host"]
        checkpoint(self.folder, identity, host, False, lambda key: self.row)
        checkpoint(
            self.folder, identity, host, True, lambda key: self.fail("duplicated")
        )
        with self.assertRaises(ValueError):
            checkpoint(
                self.folder,
                identity,
                {"commit": "other"},
                True,
                lambda key: self.fail("wrong commit"),
            )
        self.assertEqual(ar.load(self.folder)["plan"]["origin"], "synthetic")

    def test_lock(self):
        with ar.lock(self.folder):
            with self.assertRaises(OSError):
                with ar.lock(self.folder):
                    self.fail("second writer")
        with ar.lock(self.folder):
            pass

    def test_history_and_boards(self):
        m = engine.metrics(self.row, self.plan["config"])
        m["warm_e2e_ms"]["raw"] = [10, 11, 12]
        current = dict(
            plan=self.plan,
            results={
                "synthetic": dict(status="indicative", record=self.row, metrics=m)
            },
        )
        old = copy.deepcopy(current)
        old["plan"].update(started="earlier", id="older")
        old["results"]["synthetic"]["metrics"]["warm_e2e_ms"]["raw"] = [1, 2, 3]
        # Mock admission for the comparison math only. Never persist an eligible fixture.
        with patch.object(
            report, "eligible", side_effect=lambda p, r, k: k == "warm_e2e_ms"
        ):

            def verdict():
                return report.history(current, [old], ["synthetic"])[-1]["changes"][
                    "warm_e2e_ms"
                ]["verdict"]

            self.assertEqual(verdict(), "regressed")
            old["plan"]["host"]["cpu_model"] = "other"
            self.assertEqual(verdict(), "incomparable")
            charts = report.boards(self.plan, current["results"])
            self.assertEqual(charts["warm_e2e_ms"][0]["name"], "synthetic")

    def test_mock_process(self):
        from io import BytesIO
        from unittest.mock import Mock

        fake = Mock(stdin=BytesIO(), stdout=BytesIO(b"14\n"), stderr=BytesIO())
        fake.wait.return_value = 0
        fake.poll.return_value = 0
        with (
            patch.object(adapters, "legacy", return_value=Mock(psutil=None)),
            patch("subprocess.Popen", return_value=fake),
        ):
            with adapters.Process(["mock"], self.folder, {}, 10, 100, True) as proc:
                self.assertEqual(proc.request(b"synthetic\n", 1)[0], b"14\n")
                self.assertEqual(proc.finish()["stdout"], "14\n")

    def test_artifacts(self):
        p = self.plan
        ar.save(self.folder / "plan.json", p)
        ar.save(
            self.folder / "records/synthetic.json",
            dict(plan=ar.digest(p), record=self.row),
        )
        result = ar.load(self.folder)
        data = result["results"]["synthetic"]
        self.assertEqual(data["status"], "indicative")
        self.assertFalse(report.eligible(p, data, "accuracy"))
        m = data["metrics"]
        self.assertEqual(m["average_rss"]["raw"], [101.5] * 2)
        self.assertEqual(m["growth_per_expression"]["raw"], [0.01] * 2)
        self.assertEqual(m["persistent_ms"]["stats"]["n"], 3)
        self.assertEqual(m["throughput"]["raw"], [40000] * 2)
        self.assertEqual(m["spec_compliance"]["raw"], [1])
        self.assertEqual(m["parse_ms"]["status"], "unavailable")
        self.assertEqual(m["core_nonblank"]["raw"], [2])
        self.assertEqual(m["comment_ratio"]["raw"], [0.5])
        self.assertEqual(self.row["files"]["fennel.lua"]["role"], "compiler")
        out = report.publish(self.folder, result, [], None, {})
        document = json.loads((out / "report.json").read_text(encoding="utf8"))
        try:
            from jsonschema import Draft202012Validator
        except ImportError:
            pass
        else:
            schema = json.loads(
                Path(__file__)
                .with_name("report.schema.json")
                .read_text(encoding="utf8")
            )
            Draft202012Validator.check_schema(schema)
            Draft202012Validator(schema).validate(document)
        for file in (
            "README.md",
            "languages/synthetic.md",
            "report.csv",
            "report.json",
            "index.html",
        ):
            self.assertIn("synthetic", (out / file).read_text(encoding="utf8"))
        self.assertFalse(
            any(
                json.loads((out / "report.json").read_text(encoding="utf8"))["boards"][
                    "all"
                ].values()
            )
        )

    def test_fail_closed(self):
        for key in ("warm", "random", "empty"):
            row = copy.deepcopy(self.row)
            row["runs"][key].pop()
            with self.assertRaises(ValueError):
                ar.validate(self.plan, "synthetic", row)
        self.row["runs"]["warm"][0]["ms"] = -1
        with self.assertRaises(ValueError):
            ar.validate(self.plan, "synthetic", self.row)
        self.plan["workloads"][0]["count"] = 0
        with self.assertRaises(ValueError):
            ar.validate_plan(self.plan)

    def test_invalid_batch(self):
        call = self.row["runs"]["L7"][-1]
        call["check"]["passed"] -= 1
        call["check"]["failures"] = [[0, "synthetic", 1, "wrong"]]
        ar.validate(self.plan, "synthetic", self.row)
        m = engine.metrics(self.row, self.plan["config"])
        self.assertEqual(m["throughput"]["status"], "unavailable")
        self.assertEqual(ar.status(self.plan, self.row, m)[0], "incorrect")
        call["check"]["errors"] = 1
        with self.assertRaises(ValueError):
            ar.validate(self.plan, "synthetic", self.row)

    def test_environment_and_mismatch(self):
        m = engine.metrics(self.row, self.plan["config"])
        self.row["observations"][0].update(mhz=800, load=40)
        self.plan["config"]["mode"] = "official"
        state, reasons = ar.status(self.plan, self.row, m)
        self.assertEqual(state, "uncontrolled")
        self.assertGreaterEqual(len(reasons), 3)
        self.row["runs"]["warm"][1]["check"]["passed"] = 0
        self.assertEqual(ar.status(self.plan, self.row, m)[0], "incorrect")

    def test_atomic(self):
        path = self.folder / "synthetic.json"
        ar.save(path, {"x": 1})
        with patch.object(ar.os, "replace", side_effect=OSError):
            with self.assertRaises(OSError):
                ar.save(path, {"x": 2})
        self.assertEqual(ar.read(path), {"x": 1})
        path.write_text(path.read_text().replace('"x":1', '"x":0'))
        with self.assertRaises(ValueError):
            ar.read(path)

    def test_deployment(self):
        engine.deployment(
            self.folder,
            self.row,
            {"deployment": {"application": ["main.py"], "runtime": ["fennel.lua"]}},
        )
        self.assertEqual(self.row["static"]["runtime_bytes"], 5)
        with self.assertRaises(ValueError):
            adapters.safe_file(self.folder, "../unknown")


class Pure(unittest.TestCase):
    def test_profiles(self):
        for mode in ("smoke", "dev", "standard", "official", "stress", "custom"):
            c = config(mode)
            self.assertEqual(config(**c), c)
        for size in (100, 1000, 10000, 100000, 1000000):
            jobs = suites(config("custom", levels=[7], size=size))
            self.assertEqual(next(jobs).count, size)

    def test_optional_lexer(self):
        row = {
            "files": {"app.lang": {"role": "core", "bytes": 42, "nonblank": 4}},
            "static": {},
        }
        engine.analyze(None, row, {}, lambda folder, files: (3, 1, "mock"))
        self.assertEqual(row["static"]["comment_ratio"], 0.25)
        self.assertEqual(row["static"]["sloc"], 3)

    def test_counters(self):
        text = "123;;cycles;1;100.00\n234;;instructions;1;100.00"
        self.assertEqual(adapters.parse_perf(text), dict(cycles=123, instructions=234))
        self.assertEqual(adapters.parse_perf(text.replace("100.00", "95.00")), {})

    def test_oracles(self):
        job = Suite("synthetic", (("x", 1), ("y", "syntax"), ("z", 0)), 3)
        v = check(job, "NaN\nError: syntax\n1\nextra\n")
        self.assertEqual(
            (v["passed"], v["extra"], v["max_rel"], v["rmse"]), (1, 1, None, 1)
        )
        self.assertEqual(check(job, "1\n")["passed"], 1)
        self.assertEqual(check(job, "1.\nError: syntax\n-0\n")["passed"], 3)

    def test_stats(self):
        self.assertAlmostEqual(summary([1, 2, 3])["ci95"][1], 4.4841377)
        self.assertIsNone(summary([1])["variance"])
        s = summary([100, 1, 1, 1, 1])
        self.assertEqual(s["outliers"], [0])
        self.assertEqual(s["mean"], 20.8)
        self.assertAlmostEqual(s["p999"], 99.604)
        self.assertEqual(compare([1, 2, 3], [10, 11, 12])["verdict"], "regressed")
        self.assertEqual(compare([1, 2, 3], [1, 2, 3])["verdict"], "inconclusive")
        self.assertEqual(compare([1, 1], [2, 2])["verdict"], "inconclusive")
        with self.assertRaises(ValueError):
            summary([float("inf")])

    def test_config(self):
        c = config("custom", samples=5, maximum=50, precision=0.02)
        self.assertTrue(engine.enough([4] * 5, c))
        self.assertFalse(engine.enough([1, 2, 3, 4, 5], c))
        self.assertEqual(list(fuzz(15)), list(fuzz(15)))
        self.assertNotEqual(list(properties(15)), list(properties(16)))
        with self.assertRaises(ValueError):
            config("dev", levels=[1, 1])

    def test_target(self):
        rows = [
            dict(
                id=str(i),
                classification=k,
                test_status="passed",
                registry_status="implemented",
            )
            for i, k in enumerate(
                (
                    "language",
                    "dialect",
                    "runtime_variant",
                    "transpiled_wrapper",
                    "esolang",
                )
            )
        ]
        self.assertEqual(verified_target(rows + rows), 2)

    def test_preferences(self):
        chart = {"core_bytes": [dict(name="a", mean=1), dict(name="b", mean=2)]}
        self.assertEqual(report.composite(chart, {"core_bytes": 1}), {"a": 1, "b": 0})
        with self.assertRaises(ValueError):
            report.composite(chart, {"core_bytes": -1})
