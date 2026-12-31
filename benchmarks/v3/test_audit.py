"""Offline regressions. No collection or external process, even for large fixtures."""

import csv
import io
import json
import math
import sqlite3
import unittest
from contextlib import redirect_stdout
from decimal import Decimal
from unittest.mock import patch

import numpy as np
from scipy import stats as ref
from benchmarks.runner import bench, report, reference
from benchmarks.v2 import archive, stats, workloads
from . import analysis, api, evidence, release, runs, science, store, test_unit


class Audit(unittest.TestCase):
    setUp = test_unit.Fixture.setUp
    modern = test_unit.Fixture.modern
    ingest = test_unit.Fixture.ingest
    stage = test_unit.Fixture.stage

    def test_reference_statistics(self):
        for n in [2, 4, 10, 31, 32, 101, 1000]:
            x = np.arange(1, n + 1, dtype=float) ** 1.2
            v1 = bench.compute_stats(x.tolist())
            v2 = stats.summary(x.tolist())
            crit = ref.t.ppf(0.975, n - 1)
            self.assertAlmostEqual(
                v1["ci95_high"], x.mean() + crit * ref.sem(x), places=5
            )
            self.assertAlmostEqual(v2["p95"], np.quantile(x, 0.95))
            self.assertAlmostEqual(v2["mad"], ref.median_abs_deviation(x))
            self.assertAlmostEqual(v2["cv"], ref.variation(x, ddof=1))
            if n >= 3:
                self.assertAlmostEqual(
                    analysis.describe(x)["skew"], ref.skew(x, bias=False)
                )
        for scale in (1, 1e90, 1e-90):
            x = [i * scale for i in (1, 2, 2, 7, 8)]
            y = [i * scale for i in (1, 1, 3, 4, 7, 12, 15)]
            self.assertAlmostEqual(
                stats.compare(x, y)["p"],
                ref.ttest_ind(
                    np.array(x) / scale, np.array(y) / scale, equal_var=False
                ).pvalue,
                places=10,
            )
        self.assertAlmostEqual(analysis.power(64, 0.5), 0.80145956, places=6)
        self.assertAlmostEqual(analysis.contrast([1, 2], [2, 3])["effect"], 0.75)
        self.assertFalse(
            analysis.describe([1e6] * 9 + [1] * 3 + [2] * 3 + [3] * 3)["convergence"]
        )
        for x in [True, None, math.nan, math.inf]:
            with self.assertRaises(ValueError):
                bench.compute_stats([1, x])
        with self.assertRaises(ValueError):
            analysis.describe([1e308] * 3)

    def test_numeric_limits(self):
        for value in [
            0.0,
            -0.0,
            math.ulp(0.0),
            -math.ulp(0.0),
            1.0,
            -1.0,
            2.0,
            -2.0,
            1e200,
        ]:
            for direction in (math.inf, -math.inf):
                self.assertEqual(
                    abs(
                        science.ordered(value)
                        - science.ordered(math.nextafter(value, direction))
                    ),
                    1,
                )
        self.assertEqual(science.ordered(-0.0), science.ordered(0.0))
        self.assertIsNone(science.numeric("underflow", "0")["ulp"])
        for x in ("1e99999999999999999999999", "1e309", "1e-99999"):
            self.assertEqual(science.numeric("decimal", x)["behavior"], "other")
        self.assertEqual(reference._sin_cos(Decimal("-1e-120"))[0], Decimal("-1e-120"))
        with self.assertRaises(ArithmeticError):
            reference._sin_cos(Decimal("1e220"))
        s = workloads.Suite("mock", (("x", 0.0),), 4)
        self.assertEqual(workloads.check(s, "1e308\n" * 4)["rmse"], 1e308)

    def test_protocol(self):
        r = dict(
            stdout="14\n",
            stderr="",
            stdout_truncated=False,
            returncode=0,
            timed_out=False,
            launch_error=None,
        )
        self.assertTrue(bench.verify_single_result(r, 14)[0])
        w = {"cases": [{"expected": 14}]}
        json.dumps(bench.verify_batch(w, r | dict(stdout="NaN")), allow_nan=False)
        for mod in (
            dict(stderr="err"),
            dict(stdout_truncated=True),
            dict(stdout="14\n14\n"),
            dict(stdout=""),
            dict(stdout="NaN"),
        ):
            self.assertFalse(bench.verify_single_result(r | mod, 14)[0])
            self.assertEqual(bench.verify_batch(w, r | mod)["status"], "failed")
        a = bench.verify_batch({"cases": [{"expected": 0}]}, r | dict(stdout="1e200"))
        self.assertIsNone(a["max_rel_error"])
        self.assertEqual(a["rmse"], 1e200)

    def test_report(self):
        path = self.root / "mock.json"
        out = self.root / "out"
        options = [
            "--results",
            str(path),
            "--out-dir",
            str(out),
            "--correctness",
            str(self.root / "none.json"),
            "--progress",
            str(self.root / "absent.json"),
        ]
        path.write_text(json.dumps({"languages": {"../escape": {}}}))
        with self.assertRaises(ValueError):
            report.main(options)
        self.assertFalse(out.exists())
        data = {
            "languages": {
                "synthetic": {
                    "language": "Synthetic",
                    "status": "failed",
                    "metrics": {},
                }
            }
        }
        path.write_text(json.dumps(data))
        with redirect_stdout(io.StringIO()):
            self.assertEqual(report.main(options), 0)
        self.assertTrue((out / "reports/languages/synthetic.md").is_file())
        bench.write_latest_csv(self.root / "mock.csv", data)

    def test_storage_faults(self):
        p = self.root / "original"
        p.write_text("old")
        for name in ("fsync", "replace"):
            with (
                patch.object(
                    archive.os, name, side_effect=OSError("storage unavailable")
                ),
                self.assertRaises(OSError),
            ):
                archive.atomic(p, "new")
            self.assertEqual(p.read_text(), "old")
        with self.assertRaises(ValueError):
            archive.decode('{"payload":1,"payload":2,"sha256":"invalid"}')
        self.db.execute(
            "CREATE TEMP TRIGGER fault BEFORE INSERT ON raw_samples BEGIN SELECT RAISE(ABORT,'storage fault'); END"
        )
        with self.assertRaisesRegex(sqlite3.IntegrityError, "storage fault"):
            self.ingest()
        self.assertFalse(self.db.execute("SELECT 1 FROM benchmark_runs").fetchone())
        self.db.execute("DROP TRIGGER fault")
        self.ingest()
        with (
            patch.object(release, "export_table", side_effect=OSError("disk full")),
            self.assertRaises(OSError),
        ):
            release.publish(self.path, self.root / "out", "v0.0.1", fixture=True)
        self.assertFalse((self.root / "out/v0.0.1").exists())

    def test_constraints(self):
        self.modern()
        self.ingest()
        for statement in (
            "UPDATE raw_samples SET value=NULL",
            "UPDATE raw_samples SET metric='wrong'",
            "UPDATE aggregated_metrics SET n=NULL",
            "INSERT INTO raw_samples SELECT * FROM raw_samples",
        ):
            with self.assertRaises(sqlite3.IntegrityError), self.db:
                self.db.execute(statement)
        with self.db:
            self.db.execute("UPDATE aggregated_metrics SET mean=mean+100 WHERE n>0")
        self.assertGreater(release.quality(self.db)["summary_mismatches"], 0)
        with self.db:
            self.db.execute("DELETE FROM hardware")
        self.assertEqual(release.quality(self.db)["incomplete_runs"], 1)
        with self.assertRaisesRegex(ValueError, "inconsistent"):
            release.publish(self.path, self.root / "out", "v0.0.1", fixture=True)
        self.db.execute("CREATE VIEW extra AS SELECT 1")
        with self.assertRaises(ValueError), store.connect(self.path):
            pass

    def test_layers(self):
        self.modern()
        self.ingest()
        row = self.db.execute("SELECT * FROM benchmark_runs").fetchone()
        self.assertFalse(evidence.eligible(row))
        with self.db:
            self.db.execute(
                "UPDATE validation SET status='pass',evidence_hash=? WHERE layer NOT IN ('independent','cross_machine')",
                (row["evidence_hash"],),
            )
            evidence.check_layers(self.db, row)
            self.db.execute(
                "UPDATE validation SET evidence_hash='wrong' WHERE layer='schema'"
            )
            with self.assertRaises(ValueError):
                evidence.check_layers(self.db, row)
            self.db.execute(
                "UPDATE validation SET status='pending' WHERE layer='schema'"
            )
            self.db.execute(
                "UPDATE validation SET status='pass' WHERE layer='independent'"
            )
            with self.assertRaises(ValueError):
                evidence.check_layers(self.db, row)

    def test_boundaries(self):
        h = {"Host": "localhost:8000"}
        self.assertTrue(api.permitted(h, 8000))
        for bad in (
            {"Host": "external.invalid"},
            {"Origin": "https://external.invalid"},
            {"Sec-Fetch-Site": "cross-site"},
        ):
            self.assertFalse(api.permitted(h | bad, 8000))
        for value in ("10.20.30.40", "C:/private/2.1", "a@example.org 1.2"):
            self.assertIsNone(runs.tool_version(value))
        self.modern()
        self.row["variant_id"] = "wrong"
        with self.assertRaises(ValueError):
            self.ingest()
        self.row["variant_id"] = "synthetic"
        self.ingest()
        uid, cohort = self.db.execute(
            "SELECT run_id,cohort FROM benchmark_runs"
        ).fetchone()
        self.assertTrue(api.query(self.db, "history", dict(cohort=cohort, runs=uid)))
        with self.assertRaises(ValueError):
            api.query(
                self.db,
                "compare",
                dict(baseline=uid, others=uid, metric="warm_e2e_ms", unexpected="1"),
            )

    def test_measurement(self):
        from benchmarks.v2 import engine

        c = self.plan["config"] | {"maximum": 10}
        result = engine.metrics(self.row, c)
        for k in ("warm_e2e_ms", "persistent_ms"):
            self.assertIsNone(result[k]["stats"]["ci95"])
        for key in ("cold", "warm", "L7", "L8"):
            self.row["runs"][key][0]["protocol"] = False
        result = engine.metrics(self.row, c)
        for key in (
            "cold_e2e_ms",
            "warm_e2e_ms",
            "peak_rss",
            "throughput",
            "growth_bytes",
        ):
            self.assertEqual(result[key]["status"], "unavailable")
        call = self.row["runs"]["warm"][0]
        call["protocol"] = True
        call["trace"] = [
            dict(rss=1, private=None, user_ms=0, system_ms=0, ms=t)
            for t in (call["ms"], 0)
        ]
        with self.assertRaisesRegex(ValueError, "telemetry"):
            archive.validate_call(call, 1)

    def test_migration(self):
        from . import LEGACY, __main__ as cli

        path = self.root / "v1.json"
        path.write_text('{"schema_version":"1.0.0","languages":{}}')
        self.assertFalse(runs.inspect_v1(path)["comparable"])
        with self.assertRaises(ValueError):
            runs.bounded(path, limit=1)
        self.plan["engine"] = "2.0.0"
        self.ingest()
        self.modern()
        self.plan.update(
            schema=LEGACY, engine="3.0.0", numeric_hash=archive.digest(science.CASES)
        )
        self.row["numeric"]["hash"] = self.plan["numeric_hash"]
        self.ingest()
        self.assertEqual(
            self.db.execute(
                "SELECT count(*) FROM benchmark_runs WHERE verification='Development'"
            ).fetchone()[0],
            2,
        )
        with (
            patch("sys.argv", ["v3", "quality", str(self.path)]),
            redirect_stdout(io.StringIO()) as stdout,
        ):
            cli.main()
        self.assertEqual(json.loads(stdout.getvalue())["schema"], 340)

    def test_api_handler(self):
        from types import SimpleNamespace
        from unittest.mock import Mock

        self.modern()
        self.ingest()
        with patch.object(api, "LocalServer") as server:
            api.serve(self.path, 8765)
        address, handler = server.call_args.args
        self.assertEqual(address, ("127.0.0.1", 8765))
        for route, expected in [
            ("/api/v3/benchmarks", 200),
            ("/api/v3/benchmarks?limit=5&limit=2", 400),
            ("/api/v3/no-such-route", 400),
            ("/", 200),
        ]:
            fake = SimpleNamespace(
                server=SimpleNamespace(server_port=8765),
                headers={"Host": "localhost:8765"},
                path=route,
                send_error=Mock(),
                send_response=Mock(),
                send_header=Mock(),
                end_headers=Mock(),
                wfile=io.BytesIO(),
            )
            handler.do_GET(fake)
            if expected == 200:
                fake.send_response.assert_called_once_with(200)
                fake.send_header.assert_any_call("Cache-Control", "no-store")
                self.assertNotIn(b"PRIVATE_SECRET", fake.wfile.getvalue())
            else:
                self.assertEqual(fake.send_error.call_args.args[0], expected)
            fake.headers = {}
            handler.do_GET(fake)
            self.assertEqual(fake.send_error.call_args.args[0], 403)

    def test_integrity_inputs(self):
        for values in ([True, 0], ["1", 2], [[1], [2]]):
            with self.assertRaises(ValueError):
                analysis.describe(values)
        for name in ("com1", "lpt9", "../example"):
            with self.assertRaises(ValueError):
                archive.slug(name)
        self.modern()
        self.row["command"] = ["different"]
        with self.assertRaisesRegex(ValueError, "unbound executable"):
            self.ingest()
        with patch.dict(science.CASES, {}, clear=False):
            original = science.numeric_hash()
            first = next(iter(science.CASES))
            science.CASES[first] = science.CASES.pop(first)
            self.assertNotEqual(science.numeric_hash(), original)

    def test_board_selection(self):
        from benchmarks.v2 import report as boards

        rows = {
            str(i): {
                "metrics": {
                    "warm_e2e_ms": {
                        "stats": stats.summary([i, i + 1]),
                        "raw": [i, i + 1],
                    }
                }
            }
            for i in range(3)
        }
        with (
            patch.object(
                boards, "eligible", side_effect=lambda p, r, k: k == "warm_e2e_ms"
            ),
            patch.object(
                boards, "compare", return_value=dict(verdict="regressed", p=0.02)
            ),
        ):
            result = boards.boards(self.plan, rows)["warm_e2e_ms"]
        self.assertEqual(result[1]["relation"], "inconclusive")
        self.assertEqual(
            boards.composite({"warm_e2e_ms": result}, {"warm_e2e_ms": 1}),
            {"0": 1, "1": 0.5, "2": 0},
        )

    def test_tool_pin(self):
        from benchmarks.v2 import adapters

        cls = runs.LocalSandbox().factory({"pins": {"python": "3.12.0"}})
        obj = object.__new__(cls)
        obj.folder = self.root
        obj.builder = {}
        with (
            patch.object(adapters, "legacy") as legacy,
            patch.object(adapters.CLI, "prepare") as build,
        ):
            legacy.return_value.probe_runtime_versions.return_value = (
                {"python": "Python 3.11.0"},
                {},
            )
            with self.assertRaisesRegex(ValueError, "before build"):
                obj.prepare({})
            build.assert_not_called()

    def test_bulk(self):
        import pyarrow as pa
        import pyarrow.parquet as pq

        n = 100_000
        with self.db:
            w = store.Writer(self.db, "fixture")
            w.add("benchmark_runs", origin="synthetic", verification="Development")
            uid = w.add(
                "aggregated_metrics",
                metric="fixture",
                n=n,
                status="ok",
                mean=(n - 1) / 2,
            )
            self.db.executemany(
                "INSERT INTO raw_samples VALUES(?,?,?,?,?,?,?)",
                (
                    (str(i), "fixture", "fixture", i, float(i), "unit", uid)
                    for i in range(n)
                ),
            )
        self.assertEqual(release.quality(self.db)["sample_count_mismatches"], 0)
        f = self.root / "bulk"
        release.export_table(self.db, f, "raw_samples", 1024)
        with (f / "data.csv").open() as src:
            self.assertEqual(sum(1 for _ in csv.DictReader(src)), n)
        with (f / "data.jsonl").open() as src:
            self.assertEqual(sum(json.loads(x)["value"] for x in src), n * (n - 1) // 2)
        parquet = pq.ParquetFile(f / "data.parquet")
        self.assertEqual(parquet.metadata.num_rows, n)
        parquet.close()
        with pa.memory_map(str(f / "data.arrow"), "r") as src:
            table = pa.ipc.open_file(src)
            sizes = [
                table.get_batch(i).num_rows for i in range(table.num_record_batches)
            ]
            self.assertEqual(sum(sizes), n)
            self.assertLessEqual(max(sizes), 1024)
