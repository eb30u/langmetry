"""Synthetic split-pass contracts. No calculators or real subprocesses."""

import unittest
from types import SimpleNamespace as Obj
from unittest.mock import patch, MagicMock
import sqlite3
import tempfile
from pathlib import Path

import numpy as np

from benchmarks.v3 import analysis as stats, measurement as m, store, release
from scripts.update_progress import milestones


class Split(unittest.TestCase):
    def test_no_probe(self):
        child = MagicMock()
        child.wait.return_value = 0
        with patch.object(m.a.subprocess, "Popen", return_value=child), patch.object(
            m.a, "legacy", side_effect=AssertionError
        ), patch.object(m.a, "sample", side_effect=AssertionError), patch.object(
            m.Timing,
            "thread",
            return_value=Obj(join=lambda t: None, is_alive=lambda: False),
        ) as threads:
            with m.Timing([], None, {}, 20, 100) as p:
                self.assertIsNone(p.root)
                self.assertIsNone(p.monitor)
                self.assertEqual(threads.call_count, 2)
                self.assertEqual(p.finish()["trace"], [])

    def test_replay_grid(self):
        p = object.__new__(m.sampler(20))
        p.stop = MagicMock()
        p.stop.is_set.side_effect = [False, False, True]
        p.trace = []
        p.start = 0
        p.root = object()
        with patch.object(
            m.time, "perf_counter_ns", side_effect=[0, 0, 45000000]
        ), patch.object(m.time, "sleep") as sleep, patch.object(
            m, "partition", return_value={"rss": 4}
        ):
            p.poll()
        self.assertEqual(p.trace, [dict(rss=4, ms=45.0, scan_ms=45.0)])
        sleep.assert_called_once_with(0.015)
        p.cpu_start = 0
        with patch.object(m.a.Process, "finish", return_value={}), patch.object(
            m.time, "process_time_ns", return_value=3400000
        ):
            self.assertEqual(p.finish()["observer_cpu_ms"], 3.4)

    def test_profile(self):
        from benchmarks.v2 import engine, test_unit as fake

        runtime = MagicMock()
        runtime.call.return_value = fake.raw("14\n")
        runtime.counters.return_value = (fake.raw("14\n"), {"instructions": 3})
        evidence = m.profile(runtime, engine.SINGLE)
        self.assertIs(runtime.process, m.Timing)
        self.assertEqual(evidence["counts"]["instructions"], 3)
        self.assertTrue(engine.valid_call(evidence["call"]))
        proc = object.__new__(m.Profile)
        proc.root = Obj(
            memory_info=lambda: Obj(num_page_faults=100),
            num_ctx_switches=lambda: (1, 3),
            cpu_num=lambda: 2,
        )
        proc.start = 0
        proc.stop = MagicMock()
        proc.stop.is_set.side_effect = [False, True]
        proc.trace = []
        proc.poll()
        self.assertEqual(proc.trace[0]["switches"], 4)
        self.assertEqual(proc.trace[0]["faults"], 100)

    def test_partition(self):
        def proc(name, x):
            return Obj(
                name=lambda: name,
                memory_info=lambda: Obj(rss=x, private=x - 1),
                cpu_times=lambda: Obj(user=x, system=2 * x),
            )

        p = proc("runtime", 10)
        p.children = lambda recursive: [proc("CONHOST.EXE", 4), proc("worker", 7)]
        point = m.partition(p)
        self.assertEqual(point["rss"], 21)
        self.assertEqual(point["private"], 18)
        self.assertEqual(point["parts"]["console"]["rss"], 4)
        self.assertEqual(point["parts"]["children"]["user_ms"], 7000)
        p.children = lambda recursive: []
        self.assertEqual(m.partition(p)["parts"]["console"]["rss"], 0)

    def test_adapters(self):
        h = dict(system="Linux", release="6.6-microsoft-standard-WSL2")
        self.assertEqual(m.platform_adapter(h, {}), "wsl2")
        with self.assertRaises(ValueError):
            m.settings(h, dict(environment="native"))
        h["release"] = "6.6"
        self.assertEqual(m.platform_adapter(h, dict(environment="vm")), "linux-vm")
        self.assertEqual(
            m.platform_adapter(h, dict(environment="native")), "linux-native"
        )
        for r in (
            dict(resource_interval_ms=True),
            dict(calibration_ref="private"),
            dict(environment="local"),
        ):
            with self.assertRaises(ValueError):
                m.settings(h, r)

    def test_archive(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "old.db"
            db = sqlite3.connect(path)
            for sql in store.ddl(store.OLD):
                db.execute(sql)
            db.execute("PRAGMA user_version=310")
            db.close()
            before = path.read_bytes()
            with store.connect(path) as db:
                self.assertEqual(release.quality(db)["schema"], 310)
            with self.assertRaises(ValueError), store.connect(path, True):
                pass
            self.assertEqual(before, path.read_bytes())

    def test_serial(self):
        x = np.arange(8)
        res = stats.dependence(x)
        self.assertAlmostEqual(res["acf"][1], 0.625)
        self.assertTrue(1 <= res["ess"] < 8)
        self.assertIsNone(stats.dependence([1] * 5)["ess"])
        for y in ([0, 1], [None] * 5, [1, 2, np.nan]):
            with self.assertRaises(ValueError):
                stats.dependence(y)
        with self.assertRaises(ValueError):
            stats.dependence(x, 8)
        rng = np.random.default_rng(1)
        for method in ("moving", "stationary"):
            idx = stats.block_indices(rng, 30, 3, (5, 100), method)
            self.assertEqual(idx.shape, (5, 100, 30))
            self.assertTrue((idx >= 0).all() and (idx < 30).all())
            if method == "moving":
                self.assertTrue((np.diff(idx.reshape(-1, 3), axis=1) == 1).all())
            else:
                self.assertTrue(0.63 < np.mean(np.diff(idx, axis=-1) % 30 == 1) < 0.74)
        with self.assertRaises(ValueError):
            stats.block_indices(rng, 5, 5, (1,), "moving")
        with self.assertRaises(ValueError):
            stats.block_indices(rng, 5, 2, (1,), "invalid")

    def test_development(self):
        row = dict(
            registry_status="implemented",
            test_status="passed",
            executable=True,
            benchmark_status=None,
        )
        state = milestones(row)
        self.assertTrue(state["correctness_verified"])
        self.assertFalse(state["development_benchmarked"])
        row.update(benchmark_status="passed")
        state = milestones(row)
        self.assertTrue(state["development_benchmarked"])
        self.assertFalse(
            state["scientifically_validated"] or state["independently_reproduced"]
        )
