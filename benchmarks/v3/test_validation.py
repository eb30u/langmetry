"""No real CLI launches. Cover generation, protocol and reporting with isolated fixtures."""

import io
import json
import math
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from benchmarks.runner import bench, reference, report
from benchmarks.workloads import generate
from benchmarks.v3 import runs


class Validation(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(
            patch("subprocess.Popen", side_effect=AssertionError("offline only"))
        )

    def test_workloads(self):
        for kind in generate.KINDS:
            count = 1 if kind == "single" else 100
            w = generate.generate_workload(kind, count, 1500)
            copy = generate.generate_workload(kind, count, 1500)
            self.assertEqual(generate.dumps_workload(w), generate.dumps_workload(copy))
            self.assertEqual(len({c["id"] for c in w["cases"]}), count)
            self.assertEqual(json.loads(generate.dumps_workload(w)), w)
            for c in w["cases"]:
                if "error" in c:
                    with self.assertRaises(reference.RefError) as err:
                        reference.evaluate(c["expr"])
                    self.assertEqual(err.exception.kind, c["error"])
                else:
                    self.assertTrue(math.isfinite(c["expected"]))
        with self.assertRaises(ValueError):
            generate.generate_workload("mixed", 0)

    def test_versions(self):
        for raw, expected in [
            (
                "The Glorious Glasgow Haskell Compilation System, version 9.10.1",
                "9.10.1",
            ),
            ('openjdk version "17.0.20.1" 2026-08-18', "17.0.20.1"),
            ("javac 17.0.20.1", "17.0.20.1"),
            ('openjdk version "17.0.20.1', None),
            ("10.0.0.1", None),
            ("python 10.0.0.1", None),
            ("javac 17.0.20.1/path", None),
        ]:
            self.assertEqual(runs.tool_version(raw), expected)

    def simulate(self, mode):
        meta = dict(
            slug="fixture",
            language="Fixture",
            source="main.py",
            run=[["mock"]],
            build=[["build"]],
            toolchain=["mock"],
        )
        (self.root / "main.py").write_text("# sample\nx=2\n")
        args = SimpleNamespace(
            quick=True,
            mode="dev",
            effective_samples=3,
            effective_repeats=2,
            timeout=1,
            single_expression_specs=bench.SINGLE_EXPRESSION_WORKLOADS[:1],
        )
        workload = generate.generate_workload("single", 1)

        def fake(argv, *_, input_text=None, **kw):
            batch = input_text is not None
            base = dict(
                stdout="14\n",
                stderr="",
                returncode=0,
                timed_out=False,
                launch_error=None,
                stdout_truncated=False,
                stderr_truncated=False,
                duration_ms=3.0,
                duration_seconds=0.003,
                peak_rss_bytes=1048576,
                memory_polls=2,
                cpu_total_ms=1.0,
                cpu_user_ms=0.75,
                cpu_system_ms=0.25,
                cpu_polls=1,
                peak_threads=1,
                cpu_utilization_percent=33.0,
            )
            if batch:
                base["stdout"] = str(workload["cases"][0]["expected"]) + "\n"
            if mode == "timeout" and batch:
                base.update(timed_out=True, returncode=None)
            if mode == "wrong" and batch:
                base.update(stdout="999999\n")
            if mode == "build" and argv[0] == "build":
                base.update(returncode=2, stderr="error")
            return base

        with (
            patch.object(bench, "pick_command", side_effect=lambda x, cwd: x[0]),
            patch.object(
                bench, "probe_runtime_versions", return_value=({"mock": "1.2"}, {})
            ),
            patch.object(bench, "run_process", side_effect=fake),
        ):
            return bench.bench_language(
                "fixture",
                self.root,
                meta,
                args,
                {},
                {},
                {},
                [workload],
                None,
                "missing",
            )

    def test_legacy_integration(self):
        for mode in ["ok", "timeout", "wrong", "build"]:
            row = self.simulate(mode)
            self.assertEqual(row["status"] == "passed", mode == "ok", row.get("error"))
            result = {"languages": {"fixture": row}}
            raw = self.root / "test.json"
            raw.write_text(json.dumps(result, allow_nan=False))
            missing = str(self.root / "absent.json")
            with redirect_stdout(io.StringIO()):
                self.assertEqual(
                    report.main(
                        [
                            "--out-dir",
                            str(self.root / mode),
                            "--results",
                            str(raw),
                            "--progress",
                            missing,
                            "--correctness",
                            missing,
                        ]
                    ),
                    0,
                )
            self.assertIn(
                "Fixture",
                (self.root / mode / "reports/languages/fixture.md").read_text(
                    encoding="utf8"
                ),
            )
            bench.write_latest_csv(self.root / (mode + ".csv"), result)

    def test_v1_cli(self):
        from unittest.mock import Mock

        row = self.simulate("ok")
        path = self.root / "result.json"
        with (
            patch.multiple(
                bench,
                discover_languages=Mock(
                    return_value={"fixture": (self.root, {"slug": "fixture"})}
                ),
                bench_language=Mock(return_value=row),
                hardware_info=Mock(return_value={}),
                load_correctness_report=Mock(return_value=(None, "missing")),
                RESULTS_DIR=self.root,
                LATEST_JSON=self.root / "latest.json",
                LATEST_CSV=self.root / "latest.csv",
            ),
            redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(
                bench.main(
                    [
                        "--quick",
                        "--no-report",
                        "--lang",
                        "fixture",
                        "--output",
                        str(path),
                    ]
                ),
                0,
            )
        self.assertEqual(
            json.loads(path.read_text(encoding="utf8"))["summary"]["languages_total"], 1
        )
        self.assertEqual(path.read_bytes(), (self.root / "latest.json").read_bytes())
        self.assertTrue((self.root / "latest.csv").stat().st_size > 100)

    def fixture_source(self):
        for name, doc in [
            (
                "registry/languages.json",
                {"languages": [{"slug": "mock", "classification": "language"}]},
            ),
            ("runtimes/policy.json", {}),
            (
                "implementations/mock/meta.json",
                {"slug": "mock", "source": "sample", "run": [["mock"]]},
            ),
        ]:
            p = self.root / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(json.dumps(doc))
        (self.root / "implementations/mock/sample").write_text("opaque fixture")
        return {
            "config": {"mode": "smoke"},
            "matrix": [
                dict(
                    id="test",
                    language="mock",
                    kind="reference",
                    run=["mock"],
                    runtime="mock",
                    pins={"mock": "1.2"},
                )
            ],
        }

    def test_v2_plan(self):
        from benchmarks.v2 import __main__ as cli

        self.fixture_source()
        with (
            patch.object(cli, "ROOT", self.root),
            patch.object(cli, "ARCHIVE", self.root / "archive"),
            patch.object(cli.adapters, "host", return_value={}),
            patch.object(cli, "checkpoint") as checkpoint,
            patch("sys.argv", ["v2", "run", "--languages", "mock", "--mode", "smoke"]),
            redirect_stdout(io.StringIO()),
        ):
            cli.main()
            self.assertEqual(checkpoint.call_args.args[1]["order"], ["mock"])
            with patch("sys.argv", ["v2", "run", "--languages", "mock", "mock"]):
                with self.assertRaisesRegex(ValueError, "duplicate"):
                    cli.main()

    def test_v3_checkpoint(self):
        recipe = self.fixture_source()
        private = self.root / "private"
        with (
            patch.object(runs, "ROOT", self.root),
            patch.object(runs, "PRIVATE", private),
            patch.object(runs, "platform_host", return_value={"commit": "fixture"}),
            patch.object(runs, "pins", return_value={}),
            patch.object(runs, "collect", side_effect=InterruptedError) as launch,
            redirect_stdout(io.StringIO()),
        ):
            with self.assertRaises(InterruptedError):
                runs.execute(recipe)
            folder = next(private.iterdir())
            self.assertFalse((folder / "records").exists())
            with self.assertRaises(InterruptedError):
                runs.execute(recipe, resume=folder.name)
            recipe["config"]["seed"] = 12
            with self.assertRaisesRegex(ValueError, "incompatible resume"):
                runs.execute(recipe, resume=folder.name)
            with self.assertRaisesRegex(ValueError, "incompatible reproduction"):
                runs.execute(recipe, reproduce=folder.name)
            self.assertEqual(launch.call_count, 2)

    def test_pipe_cap_and_count_files(self):
        from benchmarks.v2 import adapters
        from unittest.mock import Mock

        fake = Mock(
            stdin=io.BytesIO(), stdout=io.BytesIO(b"x" * 400), stderr=io.BytesIO()
        )
        fake.wait.return_value = 0
        fake.poll.return_value = 0
        with (
            patch.object(adapters, "legacy", return_value=Mock(psutil=None)),
            patch("subprocess.Popen", return_value=fake),
        ):
            with adapters.Process(["fixture"], self.root, {}, 2, 12) as proc:
                self.assertEqual(proc.finish()["reason"], "output cap")
        obj = object.__new__(adapters.CLI)
        obj.folder = self.root
        obj.argv = ["mock"]
        obj.limit = 4096
        obj.env = {}
        obj.timeout = 2
        with (
            patch.object(adapters.platform, "system", return_value="Linux"),
            patch.object(adapters.shutil, "which", return_value="perf"),
            patch.object(adapters, "Process") as process,
        ):

            def capture(data):
                cmd = process.call_args.args[0]
                target = Path(cmd[cmd.index("-o") + 1])
                self.assertNotEqual(target.parent, self.root)
                target.write_text("123;;cycles;1;100.00\n234;;instructions;1;100.00")
                return dict(reason=None, code=0)

            process.return_value.__enter__.return_value.finish.side_effect = capture
            self.assertEqual(obj.counters(b"", 1)[1]["instructions"], 234)
            process.return_value.__enter__.return_value.finish.side_effect = lambda _: (
                dict(reason=None, code=0)
            )
            self.assertIsNone(obj.counters(b"", 1))

    def test_tree_sampling(self):
        from benchmarks.v2 import adapters
        from unittest.mock import Mock

        root = Mock()
        child = Mock()
        root.children.return_value = [child]
        for p in (root, child):
            p.memory_info.return_value = SimpleNamespace(rss=12, private=8)
            p.cpu_times.return_value = SimpleNamespace(user=0.04, system=0.01)
        self.assertEqual(
            adapters.sample(root), dict(rss=24, private=16, user_ms=80, system_ms=20)
        )
        child.memory_info.side_effect = ProcessLookupError
        self.assertIsNone(adapters.sample(root))
        with patch.object(adapters, "legacy") as legacy:
            sysinfo = legacy.return_value.psutil
            sysinfo.cpu_freq.return_value.current = 0
            sysinfo.cpu_percent.return_value = 7
            sysinfo.sensors_temperatures.return_value = {}
            sample = adapters.snapshot()
            self.assertEqual(sample["load"], 7)
            self.assertIsNone(sample["mhz"])
            self.assertIsNone(sample["temperature_c"])

    def test_adapter_lifecycle(self):
        from benchmarks.v2 import adapters

        meta = dict(run=[["mock"]], build=[["builder", "-c"]])
        policy = bench.load_policy()
        with (
            patch.object(adapters, "legacy") as legacy,
            patch.object(runs.measurement, "Timing") as proc,
        ):
            b = legacy.return_value
            b.build_env.return_value = ({}, [])
            b.pick_command.side_effect = lambda commands, folder: commands[0]
            b.probe_runtime_versions.return_value = ({"mock": "1.0"}, {})
            runtime = runs.LocalSandbox().factory({"pins": {"mock": "1.0"}})(
                self.root, meta, policy, dict(timeout=2)
            )
            child = proc.return_value.__enter__.return_value
            child.finish.side_effect = lambda *a: dict(
                code=0, reason=None, stdout="14\n"
            )
            row = dict(builds={})
            runtime.prepare(row)
            self.assertEqual(set(row["builds"]), {"clean", "incremental"})
            self.assertEqual(runtime.call()["stdout"], "14\n")
            child.start = 0
            child.request.return_value = (b"14\n", 0.25)
            child.root = None
            times, idle, result = runtime.persistent(3)
            self.assertEqual(times[1:], [0.25, 0.25])
            self.assertIsNone(idle)
            child.finish.side_effect = lambda *a: dict(code=2, reason=None, stdout="")
            with self.assertRaisesRegex(OSError, "clean build failed"):
                runtime.prepare(dict(builds={}))
            b.pick_command.side_effect = lambda *a: None
            with self.assertRaisesRegex(OSError, "compiler unavailable"):
                adapters.CLI(self.root, meta, policy, dict(timeout=2))

    def test_worker_limits(self):
        from benchmarks.v3 import api
        from unittest.mock import Mock

        with patch.object(api.ThreadingHTTPServer, "__init__", return_value=None):
            server = api.LocalServer(None, None)
        request = Mock()
        with (
            patch.object(server, "shutdown_request") as close,
            patch.object(api.ThreadingHTTPServer, "process_request") as start,
        ):
            for i in range(9):
                server.process_request(request, ("localhost", i))
            self.assertEqual(start.call_count, 8)
            close.assert_called_once_with(request)
            with (
                patch.object(
                    api.ThreadingHTTPServer,
                    "process_request_thread",
                    side_effect=ConnectionError,
                ),
                self.assertRaises(ConnectionError),
            ):
                server.process_request_thread(request, None)
            start.side_effect = OSError
            with self.assertRaises(OSError):
                server.process_request(request, None)
            self.assertTrue(server.slots.acquire(False))

    def test_review_ledger(self):
        # In-memory SQL state machine only. No fixture file or observation can be exported.
        import sqlite3
        from benchmarks.v3 import store, evidence

        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.row_factory = sqlite3.Row
        store.migrate(db)
        path = self.root / "review.json"

        def receipt(key, reviewer):
            path.write_text(
                json.dumps(
                    dict(
                        run_id=key,
                        reviewer=reviewer,
                        assessment="accepted",
                        evidence_hash=key,
                        rationale="Unit test receipt for the isolated SQL state machine.",
                        replica="b",
                        replica_hash="b",
                        independent_operator=True,
                        machine_evidence="unit fixture",
                    )
                )
            )

        for key in ("a", "b"):
            with db:
                w = store.Writer(db, key)
                w.add(
                    "benchmark_runs",
                    origin="measured",
                    verification="Experimental",
                    batch=key,
                    source_hash="src",
                    workload_hash="work",
                    protocol=runs.PROTOCOL,
                    engine=runs.VERSION,
                    language="fixture",
                    kind="reference",
                    variant="mock",
                    cohort="mock",
                    git_commit="revision",
                    evidence_hash=key,
                    parent="a" if key == "b" else None,
                )
                for layer in (
                    "statistics",
                    "integrity",
                    "environment",
                    "schema",
                    "reproducibility",
                    "correctness",
                ):
                    w.add("validation", layer=layer, status="pass", evidence_hash=key)
                for layer in ("cross_machine", "independent"):
                    w.add("validation", layer=layer, status="pending")
                w.add("implementations", recipe_hash="recipe")
                w.add("compilers", flags_hash="flags")
                w.add("runtimes", tool="mock", version="1.0", pinned=1)
                w.add(
                    "environments",
                    config="original",
                    policy_hash="policy",
                    deps=json.dumps(runs.locked_dependencies()),
                )
            receipt(key, "operator-" + key)
            evidence.review(db, key, path)
        for reviewer in [" OPERATOR-A ", "operator-b"]:
            receipt("a", reviewer)
            with self.assertRaisesRegex(ValueError, "same reviewer"):
                evidence.review(db, "a", path, True)
        receipt("a", "third")
        with db:
            db.execute("update environments set config='changed' where run_id='b'")
        with self.assertRaisesRegex(ValueError, "changed replication"):
            evidence.review(db, "a", path, True)
        with db:
            db.execute("update environments set config=NULL")
        with self.assertRaisesRegex(ValueError, "missing tool"):
            evidence.review(db, "a", path, True)
        with db:
            db.execute("update environments set config='original'")
            db.execute("update benchmark_runs set git_commit=NULL")
        with self.assertRaisesRegex(ValueError, "missing run"):
            evidence.review(db, "a", path, True)
        with db:
            db.execute("update benchmark_runs set git_commit='revision'")
        evidence.review(db, "a", path, True)
        row = db.execute("select * from benchmark_runs where run_id='a'").fetchone()
        self.assertEqual(row["verification"], "Independently reproduced")
        evidence.check_layers(db, row)

    def test_buffered_and_failed_runtime(self):
        from benchmarks.v2 import engine, workloads, test_unit

        self.fixture_source()
        folder = self.root / "implementations/mock"
        meta = json.loads((folder / "meta.json").read_text())
        cfg = workloads.config("smoke", levels=[7], counters=True)

        class Buffered(test_unit.Fake):
            def persistent(self, n):
                raise TimeoutError("no flushed line")

            def counters(self, data, count):
                return self.call(data=data), {"instructions": 100, "cycles": 80}

        def measure(profile):
            return engine.measure(
                folder,
                meta,
                "language",
                profile,
                {},
                cfg,
                list(workloads.suites(cfg)),
                Buffered,
                lambda: dict(load=0, mhz=2000),
            )

        result = measure({})
        self.assertIsNone(result["error"])
        metrics = engine.metrics(result, cfg)
        self.assertEqual(metrics["persistent_ms"]["status"], "unavailable")
        self.assertEqual(metrics["throughput"]["status"], "ok")
        self.assertEqual(metrics["instructions"]["raw"], [100])
        failed = measure({"generated_outputs": ["sample"]})
        self.assertIn("overlaps", failed["error"])
        self.assertEqual(
            engine.metrics(failed, cfg)["accuracy"]["status"], "unavailable"
        )

    def test_dependent_series(self):
        from benchmarks.v3 import analysis
        from benchmarks.v2 import stats
        import numpy as np

        x = [1, 1, 1, 4, 4, 4]
        with patch.object(
            analysis, "_boot_ci", side_effect=AssertionError("IID resampling")
        ):
            result = analysis.describe(x, independent=False)
        self.assertIsNone(result["mean_ci"])
        self.assertEqual(result["mean"], 2.5)
        rng = np.random.default_rng(1500)
        samples = rng.standard_normal((5000, 3, 30))
        for i in range(1, 30):
            samples[:, :, i] = 0.6 * samples[:, :, i - 1] + 0.8 * samples[:, :, i]

        def coverage(x):
            n = x.shape[1]
            width = (
                stats._student_t_critical_95(n - 1) * x.std(axis=1, ddof=1) / np.sqrt(n)
            )
            return np.mean(np.abs(x.mean(axis=1)) <= width)

        self.assertLess(coverage(samples[:, 0, :]), 0.75)
        self.assertTrue(0.93 < coverage(samples.mean(axis=2)) < 0.97)
        self.assertLess(
            coverage(samples.mean(axis=2) + rng.standard_normal((5000, 1)) * 0.5), 0.85
        )

    def test_monitor_grid(self):
        from unittest.mock import Mock
        from benchmarks.v2 import adapters

        self.assertEqual(runs.next_poll(0, 31_000_000), 40_000_000)
        self.assertEqual(runs.next_poll(0, 10_000_000), 20_000_000)
        self.assertEqual(runs.next_poll(5, 6), 10_000_005)
        p = object.__new__(runs.GridProcess)
        p.start = 0
        p.trace = []
        p.root = None
        p.stop = Mock()
        p.stop.is_set.side_effect = [False, False, True]
        with (
            patch.object(adapters, "sample", return_value={"rss": 1}),
            patch.object(
                runs.time, "perf_counter_ns", side_effect=[0, 31000000, 32000000]
            ),
            patch.object(runs.time, "sleep") as sleep,
        ):
            p.poll()
            sleep.assert_called_once_with(0.008)
        self.assertEqual(p.trace[0]["ms"], 31)

    def test_old_engine_keeps_own_cohort(self):
        from benchmarks.v3 import test_unit, evidence

        case = test_unit.Fixture()
        case.setUp()
        self.addCleanup(case.doCleanups)
        case.modern()
        for version in ("3.1.0", "3.3.0"):
            case.plan.update(engine=version, id="session" + version.replace(".", ""))
            case.ingest()
        rows = list(
            case.db.execute(
                "SELECT engine,cohort,ci_low,bootstrap_low FROM benchmark_runs JOIN measurement_uncertainty USING(run_id) WHERE metric='warm_e2e_ms' ORDER BY engine"
            )
        )
        self.assertNotEqual(rows[0]["cohort"], rows[1]["cohort"])
        self.assertIsNotNone(rows[0]["ci_low"])
        self.assertEqual(tuple(rows[1][2:]), (None, None))
        self.assertFalse(
            evidence.eligible(
                dict(
                    engine=runs.VERSION, origin="measured", verification="Experimental"
                )
            )
        )
