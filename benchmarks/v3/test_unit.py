"""All fixtures have synthetic provenance and live in a temporary directory."""

import copy
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from benchmarks.v2 import archive as ar
from benchmarks.v2 import engine
from benchmarks.v2 import test_unit as legacy

from . import PROTOCOL, analysis, project, runs, science, store


class Fixture(unittest.TestCase):
    def setUp(self):
        guard = patch(
            "subprocess.Popen", side_effect=AssertionError("no real processes")
        )
        guard.start()
        self.addCleanup(guard.stop)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / "fixture.sqlite"
        self.db = self.enterContext(store.connect(self.path, True))
        self.old = legacy.Synthetic()
        self.old.setUp()
        self.addCleanup(self.old.doCleanups)
        p = self.plan = self.old.plan
        row = self.row = self.old.row
        p.update(started="2020-01-01T00:00:00Z")
        p["host"].update(
            system="Linux",
            architecture="x86_64",
            cpu_model="synthetic",
            user="PRIVATE_SECRET",
            host_fingerprint="PRIVATE_SECRET",
        )
        row["versions"] = {"python": "Python 3.12.0 PRIVATE_SECRET"}
        row["command"] = ["python", r"C:\Users\PRIVATE_SECRET\app.py"]
        row["build_arguments"] = ["-O2", "-DKEY=PRIVATE_SECRET"]

    def modern(self):
        p = self.plan
        p.update(
            schema=PROTOCOL,
            engine="3.3.0",
            dependencies={},
            sandbox="mock",
            recipe={},
            numeric_hash=science.numeric_hash(),
        )
        p["inputs"]["synthetic"].update(
            meta={"slug": "synthetic", "run": [self.row["command"]]},
            variant=dict(
                language="synthetic", id="synthetic", kind="reference", runtime="python"
            ),
        )
        self.plan["recipe"] = {
            "config": p["config"],
            "matrix": [p["inputs"]["synthetic"]["variant"]],
        }
        self.row.update(variant_id="synthetic", sandbox="mock")
        self.row["numeric"] = {
            "hash": p["numeric_hash"],
            "lines": [
                "0",
                "3",
                "-3",
                "Error: overflow",
                "0",
                "0",
                "0.3",
                "1.4142135623730951",
                "Infinity",
                "NaN",
            ],
        }
        self.row.update(
            calibration=dict(
                monotone=True, min_tick_ns=10, resolution_ns=5, overhead_ns=50
            ),
            throttled=None,
        )

    def stage(self):
        ar.save(self.root / "plan.json", self.plan)
        ar.save(
            self.root / "records/synthetic.json",
            dict(
                plan=ar.digest(self.plan),
                record=self.row,
                finished="2020-01-01T00:00:01Z",
            ),
        )

    def ingest(self):
        self.stage()
        return project.ingest(self.db, self.root)

    def test_legacy_and_duplicates(self):
        path = self.root / "legacy.json"
        path.write_text('{"schema_version":"1.0.0","languages":{"synthetic":{}}}')
        self.assertFalse(runs.inspect_v1(path)["comparable"])
        self.assertEqual(self.ingest()["inserted"], 1)
        self.assertEqual(self.ingest()["duplicates_skipped"], 1)
        self.row["versions"] = {}
        with self.assertRaises(ValueError):
            self.ingest()
        self.assertEqual(
            self.db.execute("select count(*) from benchmark_runs").fetchone()[0], 1
        )

    def test_projection(self):
        self.modern()
        self.ingest()
        self.assertEqual(
            self.db.execute("select count(*) from numerical_accuracy").fetchone()[0], 10
        )
        self.assertEqual(
            self.db.execute("select verification from benchmark_runs").fetchone()[0],
            "Development",
        )
        self.assertFalse(self.db.execute("pragma foreign_key_check").fetchall())
        self.assertNotIn("PRIVATE_SECRET", str(list(self.db.iterdump())))

    def test_bad_evidence(self):
        self.modern()
        self.plan["workloads"][0]["sha256"] = "bad"
        with self.assertRaises(ValueError):
            self.ingest()
        self.assertEqual(
            self.db.execute("select count(*) from benchmark_runs").fetchone()[0], 0
        )

    def test_rollback(self):
        with patch.object(
            project, "metric_rows", side_effect=ValueError("interruption")
        ):
            with self.assertRaises(ValueError):
                self.ingest()
        self.assertFalse(self.db.execute("select * from benchmark_runs").fetchall())

    def test_science(self):
        self.assertEqual(science.numeric("decimal", "0.30000000000000004")["ulp"], "1")
        self.assertIsNone(science.numeric("nan", "NaN")["passed"])
        self.assertEqual(science.numeric("overflow", "inf")["passed"], 0)
        self.assertEqual(science.numeric("round_neg", "-3")["passed"], 1)
        self.assertEqual(science.throttle({"cpu": 0}, {"cpu": 2}), 1)
        cal = science.calibration(
            iter(range(257)).__next__, SimpleNamespace(monotonic=True, resolution=1e-9)
        )
        self.assertTrue(science.clock_ok(cal, [1]))
        self.assertFalse(science.clock_ok(cal, [1e-7]))

    def test_statistics(self):
        self.assertAlmostEqual(analysis.power(30, 0), 0.05)
        self.assertEqual(analysis.holm([0.01, 0.04, 0.03]), [0.03, 0.06, 0.06])
        self.assertEqual(analysis.contrast(range(10), range(20, 30))["effect"], 1)
        self.assertTrue(analysis.describe([1] * 10)["convergence"])
        self.assertEqual(analysis.describe([1] * 10 + [8] * 10)["change_point"], 10)
        self.assertEqual(analysis.describe([3] * 5)["mean_ci"], [3, 3])
        self.assertIsNone(analysis.describe([3])["mean_ci"])
        with self.assertRaises(ValueError):
            analysis.describe([float("inf")])

    def test_release_formats(self):
        import csv

        import pyarrow as pa
        import pyarrow.parquet as pq

        from .release import publish, quality, verify

        self.modern()
        self.ingest()
        folder = self.root / "releases"
        with self.assertRaises(ValueError):
            publish(self.path, folder, "v0.0.1")
        out = publish(self.path, folder, "v0.0.1", size=20, fixture=True)
        from .release import checksum

        self.assertGreater(verify(out, checksum(out / "checksums.json")), 90)
        with self.assertRaisesRegex(ValueError, "untrusted manifest"):
            verify(out, "0" * 64)
        with store.connect(out / "dataset.sqlite") as db:
            self.assertEqual(quality(db), quality(self.db))
        for name in ("raw_samples", "benchmark_runs", "failures", "numerical_accuracy"):
            base = out / name
            expected = json.loads((base / "data.json").read_text(encoding="utf8"))
            self.assertEqual(
                expected,
                [
                    json.loads(x)
                    for x in (base / "data.jsonl")
                    .read_text(encoding="utf8")
                    .splitlines()
                ],
            )
            self.assertEqual(
                expected,
                pq.read_table(
                    str(base / "data.parquet"), use_threads=False
                ).to_pylist(),
            )
            with pa.ipc.open_file(str(base / "data.arrow")) as f:
                self.assertEqual(expected, f.read_all().to_pylist())
            with (base / "data.csv").open(newline="", encoding="utf8") as f:
                self.assertEqual(len(list(csv.DictReader(f))), len(expected))
        self.assertFalse(
            any(
                b"PRIVATE_SECRET" in p.read_bytes()
                for p in out.rglob("*")
                if p.is_file()
            )
        )
        with self.assertRaises(ValueError):
            publish(self.path, folder, "v0.0.1", fixture=True)
        (out / "quality.json").write_text("tampered")
        with self.assertRaises(ValueError):
            verify(out)

    def test_large_lazy_cursor(self):
        class Lazy:
            remaining = 100_000_003

            def fetchmany(self, n):
                if n > 64:
                    raise AssertionError("large fetch")
                self.remaining -= n
                return ({"ordinal": i} for i in range(n))

        cursor = Lazy()
        parts = store.stream(cursor, 64)
        self.assertEqual(len(next(parts)), 64)
        self.assertEqual(len(next(parts)), 64)
        self.assertEqual(cursor.remaining, 100_000_003 - 128)

    def test_api_and_history(self):
        import sqlite3

        from .api import encode, query

        self.modern()
        self.ingest()
        self.plan["id"] = "second"
        self.plan["host"]["commit"] = "a" * 40
        self.ingest()
        with store.connect(self.path) as db:
            with self.assertRaises(sqlite3.OperationalError):
                db.execute("DELETE FROM languages")
            self.assertEqual(len(query(db, "cohorts", {})), 1)
            self.assertEqual(len(query(db, "history", dict(metric="warm_e2e_ms"))), 2)
            cohort = query(db, "cohorts", {})[0]["cohort"]
            rows = query(
                db,
                "compare",
                dict(
                    metric="throughput",
                    cohort=cohort,
                    limit="1",
                    offset="1",
                    sort="mean",
                    direction="desc",
                ),
            )
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["mean"], 40000)
            self.assertIn("cohort", encode(rows, "csv")[1])
            for name in (
                "languages",
                "implementations",
                "runtimes",
                "benchmarks",
                "metrics",
                "datasets",
                "reproducibility",
                "catalog",
            ):
                self.assertTrue(query(db, name, {}))
            for args in (
                {"sort": "x; DROP TABLE languages"},
                {"limit": 1001},
                {"run_id OR 1": "x"},
            ):
                with self.assertRaises(ValueError):
                    query(db, "history", args)
            with self.assertRaises(ValueError):
                query(db, "compare", {})
            with self.assertRaises(ValueError):
                query(db, "sqlite_master", {})

    def test_cohort_and_regression(self):
        from .evidence import comparisons

        self.modern()
        p = self.plan
        p["config"].update(samples=10, maximum=10)
        r = self.row
        r["runs"]["warm"] = [legacy.raw("14") for _ in range(10)]
        for i, x in enumerate(r["runs"]["warm"]):
            engine.verify(x, engine.SINGLE)
            x["ms"] = 10 + i * 0.1
        count = 1 + p["config"]["warmup"] + 10
        r["series"].update(
            times=[1] * count,
            call=engine.verify(
                legacy.raw("14\n" * count),
                engine.Suite("series", engine.SINGLE.pool, count),
            ),
        )
        self.ingest()
        p["id"] = "second"
        for x in r["runs"]["warm"]:
            x["ms"] *= 3
        self.ingest()
        p["id"] = "third"
        p["host"]["architecture"] = "aarch64"
        self.ingest()
        ids = [
            r[0]
            for r in self.db.execute("SELECT run_id FROM benchmark_runs ORDER BY rowid")
        ]
        with self.assertRaisesRegex(ValueError, "not eligible"):
            comparisons(self.db, ids[0], [ids[1]], "warm_e2e_ms")
        self.enterContext(patch("benchmarks.v3.evidence.eligible", return_value=True))
        self.assertEqual(
            comparisons(self.db, ids[0], [ids[1]], "warm_e2e_ms")[0]["finding"],
            "regression",
        )
        with self.assertRaises(ValueError):
            comparisons(self.db, ids[0], [ids[2]], "warm_e2e_ms")
        from .api import query

        with self.assertRaises(ValueError):
            query(self.db, "history", {})

    def test_no_synthetic_review(self):
        from .evidence import review

        self.modern()
        self.ingest()
        receipt = self.root / "synthetic.json"
        receipt.write_text("{}")
        uid = self.db.execute("select run_id from benchmark_runs").fetchone()[0]
        with self.assertRaises(ValueError):
            review(self.db, uid, receipt)

    def test_schema(self):
        self.assertEqual(
            json.loads(
                Path(__file__).with_name("schema.json").read_text(encoding="utf8")
            ),
            store.SCHEMA,
        )
        with self.assertRaises(ValueError):
            self.db.execute("pragma user_version=999")
            store.migrate(self.db)

    def test_reproduction_and_controls(self):
        self.modern()
        p = copy.deepcopy(self.plan)
        p["host"]["system"] = "FreeBSD"
        self.assertEqual(runs.differences(self.plan, p), ["host.system"])
        self.assertEqual(runs.tool_version("gcc 12.3.1"), "12.3.1")
        self.plan["config"]["mode"] = "official"
        self.ingest()
        self.assertEqual(
            self.db.execute("select verification from benchmark_runs").fetchone()[0],
            "Development",
        )

    def test_collector_mock(self):
        self.modern()
        reply = self.row["numeric"]

        command = self.row["command"]

        self.plan.update(
            engine=runs.VERSION,
            measurement=runs.measurement.settings(self.plan["host"], {}),
        )

        class MockCLI(legacy.Fake):
            process = runs.measurement.Timing

            def observed(self, raw):
                if not self.process.observe:
                    raw["trace"] = []
                else:
                    raw.update(observer_cpu_ms=1, observer_rss=42)
                    for t in raw["trace"]:
                        root = {
                            k: t[k] for k in ("rss", "private", "user_ms", "system_ms")
                        }
                        empty = dict.fromkeys(root, 0)
                        t.update(
                            parts=dict(root=root, children=empty, console=empty),
                            scan_ms=0.1,
                        )
                return raw

            def persistent(self, n):
                times, idle, call = super().persistent(n)
                return (
                    times,
                    idle if self.process.observe else None,
                    self.observed(call),
                )

            def prepare(self, row):
                super().prepare(row)
                row["command"] = command

            def call(self, args=(), data=b"", count=1):
                if count == len(science.CASES) and data.startswith(
                    b"1.0000000000000002"
                ):
                    return legacy.raw("\n".join(reply["lines"]) + "\n")
                return self.observed(super().call(args, data, count))

        sandbox = SimpleNamespace(name="mock", factory=lambda v: MockCLI)
        job = self.plan["inputs"]["synthetic"]
        job["meta"].update(source="main.py", source_files=["main.py", "fennel.lua"])
        path = self.root / "implementations" / "synthetic"
        path.mkdir(parents=True)
        for name in job["meta"]["source_files"]:
            (path / name).write_bytes((self.old.folder / name).read_bytes())
        measure = engine.measure
        with (
            patch.object(runs, "ROOT", self.root),
            patch.object(
                runs.adapters, "snapshot", return_value=dict(mhz=1000, load=0)
            ),
            patch.object(runs, "thermal_counter", return_value=None),
            patch.object(runs, "calibration", return_value=self.row["calibration"]),
            patch.object(
                engine,
                "measure",
                side_effect=lambda *a, **kw: measure(
                    *a, **kw, observe=lambda: dict(mhz=1000, load=0)
                ),
            ),
        ):
            row = runs.collect(job, self.plan, sandbox)
        self.assertEqual(row["numeric"], reply)
        runs.validate_record(self.plan, "synthetic", row)
        bad = copy.deepcopy(row)
        bad["runs"]["L7"][0]["trace"] = bad["resource"]["runs"]["L7"][0]["trace"]
        with self.assertRaises(ValueError):
            runs.validate_record(self.plan, "synthetic", bad)
        trial = copy.deepcopy(self.plan)
        trial["config"]["counters"] = True
        row["profile_pass"] = {"call": row["runs"]["L7"][0]}
        runs.validate_record(trial, "synthetic", row)
        with self.assertRaises(ValueError):
            runs.validate_record(self.plan, "synthetic", row)
        del row["profile_pass"]
        self.row = row
        self.ingest()
        self.assertEqual(
            self.db.execute(
                "SELECT count(distinct measurement_id) FROM measurement_passes"
            ).fetchone()[0],
            2,
        )
        from .release import quality

        self.assertEqual(quality(self.db)["incomplete_runs"], 0)
        self.db.execute("DELETE FROM measurement_passes WHERE engine='resource'")
        self.assertEqual(quality(self.db)["incomplete_runs"], 1)
        replay = row["resource"]["runs"]["L7"][0]
        replay["trace"][0]["parts"]["root"]["rss"] += 1
        with self.assertRaises(ValueError):
            runs.validate_record(self.plan, "synthetic", row)
        replay["trace"][0]["parts"]["root"]["rss"] -= 1
        replay["output_sha256"] = "a" * 64
        with self.assertRaises(ValueError):
            runs.validate_record(self.plan, "synthetic", row)

    def test_image_manifest(self):
        import hashlib

        path = self.root / "mock.oci"
        path.write_text(
            json.dumps(
                dict(
                    schemaVersion=2,
                    config=dict(digest="sha256:" + "0" * 64, size=20),
                    layers=[],
                )
            )
        )
        recipe = dict(
            oci_digest="sha256:" + hashlib.sha256(path.read_bytes()).hexdigest(),
            oci_manifest=str(path),
        )
        self.assertEqual(runs.image_manifest(recipe)["schemaVersion"], 2)
        path.write_text("{}")
        with self.assertRaises(ValueError):
            runs.image_manifest(recipe)

    def test_unsupported_platform(self):
        self.plan["host"]["architecture"] = "other"
        self.ingest()
        self.assertEqual(
            self.db.execute(
                "select status from validation where layer='environment'"
            ).fetchone()[0],
            "fail",
        )
