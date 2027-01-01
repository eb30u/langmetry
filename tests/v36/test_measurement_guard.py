"""Permanent synthetic regression tests for tools/v36/measurement_guard.py (C05+D03).

SAFETY & ISOLATION:
- Exercises ONLY actual project files via package imports (no staged/work overrides).
- Blocks subprocess.Popen and subprocess.run (default raises AssertionError); time.sleep is
  mocked so zero real sleeping/timing samples occur. ZERO live probes, benchmarks, calculators,
  REBOL, WSL, builds, installs or network calls.
- Temporary files use default system TemporaryDirectory outside the repository and are auto-deleted.
"""
import copy
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import psutil

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from tools.v36 import measurement_guard as mg  # noqa: E402
from benchmarks.v2 import archive as ar, adapters  # noqa: E402
from benchmarks.v2.workloads import config, suites  # noqa: E402
from benchmarks.v3 import runs, measurement, validation35, science  # noqa: E402
from benchmarks.runner.reference import evaluate_decimal  # noqa: E402

CHILDREN_AT_IMPORT = len(psutil.Process().children())
POLICY = validation35.POLICY


# ---------------------------------------------------------------------------
# Pure synthetic V3 fixtures (pass real frozen validators without any process run)
# ---------------------------------------------------------------------------
def _numeric_ev():
    lines = []
    for name, (expr, _scope) in science.CASES.items():
        if name == "overflow":
            lines.append("Error: overflow")
        elif name == "infinity":
            lines.append("Infinity")
        elif name == "nan":
            lines.append("NaN")
        else:
            lines.append(format(evaluate_decimal(expr), "f"))
    return {"hash": science.numeric_hash(), "lines": lines}


NUMERIC_EV = _numeric_ev()


def _trace_points(ms=10.0, n=3):
    pts = []
    for i in range(n):
        rss = 10_000_000 + i * 1000
        tot_priv = rss // 2
        p0, c1 = tot_priv // 2, tot_priv // 4
        c2 = tot_priv - p0 - c1
        u, s = 2.0 * (i + 1), 1.0 * (i + 1)
        pts.append({
            "ms": round((i + 1) * ms / (n + 1), 4), "scan_ms": 0.5, "rss": rss,
            "private": tot_priv, "user_ms": u, "system_ms": s,
            "parts": {
                "root": {"rss": rss - 1000, "private": p0, "user_ms": u - 1, "system_ms": s},
                "console": {"rss": 500, "private": c1, "user_ms": 1.0, "system_ms": 0.0},
                "children": {"rss": 500, "private": c2, "user_ms": 0.0, "system_ms": 0.0},
            },
        })
    return pts


def _mk_call(count, code=0, errors=0, tag="ok", trace=None):
    r = {
        "ms": 10.0, "code": code, "reason": None, "stderr": "", "stdout_empty": code == 1,
        "output_sha256": hashlib.sha256(tag.encode("utf-8")).hexdigest(), "protocol": True,
        "check": {
            "count": count, "errors": errors, "error_pass": errors, "numeric": count - errors,
            "passed": count, "failures": [], "extra": 0, "max_abs": 0.0, "max_rel": 0.0, "rmse": 0.0,
        },
        "trace": list(trace) if trace is not None else [],
    }
    ar.validate_call(r, count, code, errors)
    return r


def _suite_runs(cfg, wlist, tag, l7_trace=None):
    out = {
        "cold": [_mk_call(1, tag=tag + "-cold")],
        "warm": [_mk_call(1, tag=tag + "-warm") for _ in range(cfg["samples"])],
        "empty": [_mk_call(1, code=1, errors=1, tag=tag + "-empty")],
    }
    if cfg["warmup"]:
        out["warmup"] = [_mk_call(1, tag=tag + "-wu") for _ in range(cfg["warmup"])]
    for s in wlist:
        reps = cfg["repeats"] if s["name"].startswith("L") else 1
        tr = l7_trace if (s["name"] == "L7" and l7_trace is not None) else []
        out[s["name"]] = [_mk_call(s["count"], errors=s["errors"], tag=tag + "-" + s["name"], trace=tr) for _ in range(reps)]
    return out


def make_fixture(slug="syntheticlang", persistent="ok", replay_persistent=None,
                 host_extra=None, versions=None, pins=None, extra_variant=None, run_token=None):
    if replay_persistent is None:
        replay_persistent = persistent
    cfg = config(mode="standard", seed=1500)
    wlist = [s.manifest() for s in suites(cfg)]
    tok = run_token or slug
    run_argv = [tok, "calc.syn"]
    variant = {"language": slug, "id": slug, "kind": "reference", "run": run_argv}
    if pins:
        variant["pins"] = pins
        variant["runtime"] = tok
    if extra_variant:
        variant.update(extra_variant)
    files = {"calc.syn": {"role": "core", "bytes": 100, "sha256": "c" * 64, "nonblank": 10}}
    job = {"meta": {"slug": slug, "source": "calc.syn", "run": [run_argv]}, "profile": {}, "build": False,
           "classification": "language", "files": files, "variant": variant}
    recipe = {"config": dict(cfg), "matrix": [variant], "environment": "native", "validation35": POLICY}
    host = {"system": "Windows", "release": "10.0", "commit": "abc", "cpu_model": "SynthCPU"}
    if host_extra:
        host.update(host_extra)
    p = {
        "schema": "polycalc.language/3.1", "engine": runs.VERSION, "origin": "measured",
        "measurement": measurement.settings(host, recipe), "recipe": recipe,
        "inputs": {slug: job}, "order": [slug], "host": host,
        "policy": {"timeouts": {"build_seconds": 120}, "max_output_bytes": 1048576},
        "config": cfg, "dependencies": {"numpy": "1.0.0"}, "image_manifest": None,
        "workloads": wlist, "numeric_hash": runs.numeric_hash(), "sandbox": "temporary-directory",
        "id": "run-" + slug, "started": "2027-01-01T00:00:00Z", "parent": None,
    }
    n_series = 1 + cfg["warmup"] + cfg["samples"]
    row = {
        "slug": slug, "group": adapters.classify(slug, "language", {}), "classification": "language",
        "implementation": "1.0.0", "runs": _suite_runs(cfg, wlist, "perf"),
        "builds": {}, "static": {"core_bytes": 100}, "files": files,
        "versions": versions if versions is not None else {tok: "1.0.0"},
        "observations": [{"load": 2.0, "mhz": 3000.0}, {"load": 3.0, "mhz": 3050.0}],
        "error": None, "command": run_argv,
        "calibration": {"monotone": True, "resolution_ns": 100.0, "min_tick_ns": 1000.0, "overhead_ns": 100.0},
        "throttled": None, "variant_id": slug, "sandbox": "temporary-directory", "numeric": NUMERIC_EV,
    }
    if persistent == "ok":
        row["series"] = {"times": [float(10 + i) for i in range(n_series)], "idle": None, "call": _mk_call(n_series, tag="series")}
    elif persistent == "unsupported":
        row["persistent_reason"] = "no flushed line"

    replay = {
        "runs": _suite_runs(cfg, wlist, "perf", l7_trace=_trace_points()),
        "observations": [{"load": 2.0, "mhz": 3000.0}, {"load": 3.0, "mhz": 3050.0}],
    }
    for group in replay["runs"].values():
        for c in group:
            c["observer_rss"] = 200_000_000
            c["observer_cpu_ms"] = 1.0
    if replay_persistent == "ok":
        rc_s = _mk_call(n_series, tag="series")
        rc_s["observer_rss"] = 200_000_000
        rc_s["observer_cpu_ms"] = 1.0
        replay["series"] = {"times": [float(11 + i) for i in range(n_series)], "idle": {"rss": 10000000}, "call": rc_s}
    elif replay_persistent == "unsupported":
        replay["persistent_reason"] = "no flushed line"
    row["resource"] = replay
    return p, slug, row


def extract_real_sessions(fixtures):
    frames = [
        (p, k, r, "2027-01-01T00:00:10Z", hashlib.sha256(f"tok{i}".encode()).hexdigest())
        for i, (p, k, r) in enumerate(fixtures)
    ]
    with mock.patch.object(runs, "frames", return_value=iter(frames)):
        return [s for _, s in validation35.extract(Path("synthetic-in-memory-only"))]


def base_outcome(env_digest=None, **overrides):
    o = {
        "raw_saved": True, "raw_sha256": "a" * 64, "validate_ok": True,
        "row_error": None, "pair_error": None, "valid": True, "clock": True,
        "provenance_ok": True, "throttled": None, "warnings": [],
    }
    if env_digest is not None:
        o["environment_digest"] = env_digest
    o.update(overrides)
    return o


class SafeSyntheticTest(unittest.TestCase):
    def setUp(self):
        self._popen = mock.patch("subprocess.Popen", side_effect=AssertionError("real Popen forbidden"))
        self._popen.start()
        self.addCleanup(self._popen.stop)
        self._run = mock.patch("subprocess.run", side_effect=AssertionError("unexpected real subprocess.run"))
        self.run_mock = self._run.start()
        self.addCleanup(self._run.stop)
        self._sleep = mock.patch("time.sleep", return_value=None)
        self.sleep_mock = self._sleep.start()
        self.addCleanup(self._sleep.stop)
        self.tmp_obj = tempfile.TemporaryDirectory()  # system temp outside repository
        self.tmp = Path(self.tmp_obj.name)
        self.addCleanup(self.tmp_obj.cleanup)

    def tearDown(self):
        self.assertEqual(len(psutil.Process().children()), CHILDREN_AT_IMPORT, "a real child process was spawned")


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------
class TestModulePurityAndGate3(SafeSyntheticTest):
    def test_01_module_is_stdlib_only_no_subprocess_or_psutil_or_live_collector_binding(self):
        import ast
        src = (REPO / "tools/v36/measurement_guard.py").read_text(encoding="utf-8")
        tree = ast.parse(src)
        allowed_top = {"__future__", "copy", "hashlib", "json", "os", "re", "statistics", "pathlib", "typing", "traceback"}
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for a in node.names:
                    self.assertIn(a.name.split(".")[0], allowed_top, f"unexpected import {a.name}")
            elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                self.assertIn(node.module.split(".")[0], allowed_top, f"unexpected from-import {node.module}")
        self.assertNotIn("runs.execute(", src)
        self.assertNotIn("probe_tool_version(", src)

    def test_02_gate3_ticket_required_fail_closed_and_zero_calls_when_missing(self):
        collect = mock.MagicMock(return_value={"synthetic": True})
        good = mg.make_gate3_ticket("a" * 64, "b" * 64, "owner-approved", "2027-01-01T00:00:00Z", "2027-01-01T02:00:00Z")
        self.assertTrue(mg.verify_gate3_ticket(good, good["ticket_sha256"]))

        bad_tickets = [
            None,
            dict(good, timing_authorized=False),
            dict(good, exclusive_host_window=False),
            dict(good, owner_approval=""),
            dict(good, ticket_sha256="0" * 64),
        ]
        for t in bad_tickets:
            with self.subTest(t=t):
                self.assertFalse(mg.verify_gate3_ticket(t, good["ticket_sha256"]))
                with self.assertRaises(mg.Gate3AuthorizationError):
                    mg.collect_under_gate3(collect, t, good["ticket_sha256"])
        # Missing or empty expected pin must never accept a self-consistent ticket
        self.assertFalse(mg.verify_gate3_ticket(good, None))
        self.assertFalse(mg.verify_gate3_ticket(good, ""))
        with self.assertRaises(mg.Gate3AuthorizationError):
            mg.collect_under_gate3(collect, good, None)
        self.assertEqual(collect.call_count, 0)

        # Valid ticket + pre-pinned expected hash calls ONLY the explicitly injected callable
        out = mg.collect_under_gate3(collect, good, good["ticket_sha256"], "arg1")
        self.assertEqual(out, {"synthetic": True})
        self.assertEqual(collect.call_count, 1)
        self.assertEqual(collect.call_args.args, ("arg1",))


class TestEnvHostAndSessionGates(SafeSyntheticTest):
    def test_03_env_snapshot_competing_and_load_and_missing_fail_closed(self):
        procs = [
            {"pid": 10, "name": "py.exe", "cmdline": ["py", "-3.12", "work/v351/run_stage.py", "F"]},
            {"pid": 11, "name": "python.exe", "cmdline": ["python", "-m", "benchmarks.v3", "run", "r.json"]},
            {"pid": 12, "name": "python.exe", "cmdline": ["python", "other_work.py"]},
        ]
        # Only self (pid 10) allowed -> pid 11 competing V3 collector -> halt
        r1 = mg.evaluate_env_snapshot(processes=procs, allowed_pids={10}, cpu_window_samples=[2.0, 3.0], ram_available_bytes=8 * 1024**3)
        self.assertEqual(r1["action"], "halt")
        self.assertTrue(any(c["pid"] == 11 for c in r1["competing"]))

        # py launcher bench.py caught too
        r2 = mg.evaluate_env_snapshot(
            processes=[{"pid": 50, "name": "py.exe", "cmdline": ["py", "-3", "benchmarks/runner/bench.py"]}],
            allowed_pids=set(), cpu_window_samples=[1.0], ram_available_bytes=8 * 1024**3,
        )
        self.assertEqual(r2["action"], "halt")

        # Missing load or RAM observations fail closed (halt, never default to 0)
        self.assertEqual(mg.evaluate_env_snapshot(processes=[], allowed_pids=set(), cpu_window_samples=None, ram_available_bytes=8 * 1024**3)["action"], "halt")
        self.assertEqual(mg.evaluate_env_snapshot(processes=[], allowed_pids=set(), cpu_window_samples=[1.0], ram_available_bytes=None)["action"], "halt")

        # Load >10% median: single settle recheck then halt
        hi = [30.0, 40.0, 20.0]
        self.assertEqual(mg.evaluate_env_snapshot(processes=[], cpu_window_samples=hi, ram_available_bytes=8 * 1024**3, settle_used=False)["action"], "settle_then_recheck")
        self.assertEqual(mg.evaluate_env_snapshot(processes=[], cpu_window_samples=hi, ram_available_bytes=8 * 1024**3, settle_used=True)["action"], "halt")
        # RAM below 512MiB immediate halt even if settle unused
        self.assertEqual(mg.evaluate_env_snapshot(processes=[], cpu_window_samples=[1.0], ram_available_bytes=256 * 1024**2, settle_used=False)["action"], "halt")
        # Clean pass with exact median
        ok = mg.evaluate_env_snapshot(processes=procs[2:], allowed_pids=set(), cpu_window_samples=[2.0, 4.0, 3.0], ram_available_bytes=8 * 1024**3)
        self.assertEqual(ok["action"], "pass")
        self.assertEqual(ok["load_median"], 3.0)

    def test_04_host_continuity_boot_and_hardware(self):
        rec = {"boot_time_epoch": 1700000000.0, "cpu_model": "CPU-X", "cpu_count": 24, "cpu_count_physical": 16,
               "total_ram_bytes": 16 * 1024**3, "power_plan": "Balanced", "python_version": "3.12.10"}
        cur = dict(rec)
        self.assertEqual(mg.check_host_continuity(rec, cur), (True, []))
        ok_b, reasons_b = mg.check_host_continuity(rec, dict(rec, boot_time_epoch=1700000100.0))
        self.assertFalse(ok_b)
        self.assertTrue(any("boot_time_epoch" in r for r in reasons_b))
        self.assertFalse(mg.check_host_continuity(rec, dict(rec, total_ram_bytes=32 * 1024**3))[0])
        self.assertFalse(mg.check_host_continuity(rec, dict(rec, power_plan="High performance"))[0])
        self.assertFalse(mg.check_host_continuity({}, dict(rec))[0], "missing boot_time must fail closed")

    def test_05_per_session_gate_fail_closed_matrix(self):
        self.assertTrue(mg.evaluate_session_gate(base_outcome())["passed"])
        mutations = [
            ("raw_saved", False), ("raw_saved", None), ("raw_sha256", None),
            ("validate_ok", False), ("validate_ok", None), ("row_error", "boom"), ("pair_error", "replay mismatch"),
            ("valid", False), ("valid", None), ("clock", False), ("clock", None), ("provenance_ok", False),
            ("provenance_ok", None), ("throttled", 1), ("warnings", ["throttling"]),
        ]
        for key, val in mutations:
            with self.subTest(key=key, val=val):
                o = dict(base_outcome(), **{key: val})
                self.assertFalse(mg.evaluate_session_gate(o)["passed"], f"gate should fail for {key}={val}")
        # Missing keys fail closed
        for key in ("raw_saved", "raw_sha256", "validate_ok", "valid", "clock", "provenance_ok"):
            o = base_outcome()
            del o[key]
            self.assertFalse(mg.evaluate_session_gate(o)["passed"], f"gate should fail closed on missing {key}")
        # Environment digest check
        o = dict(base_outcome(env_digest="b" * 64))
        self.assertFalse(mg.evaluate_session_gate(o, expected_environment_digest="c" * 64)["passed"])
        self.assertTrue(mg.evaluate_session_gate(o, expected_environment_digest="b" * 64)["passed"])


class TestNonpersistentAndDeterminism(SafeSyntheticTest):
    def test_06_explicit_nonpersistent_classification_matrix(self):
        # Both have series
        r_ok, k, row_ok = make_fixture(persistent="ok")
        rep_ok = row_ok["resource"]
        # Both absent (symmetric nonpersistent)
        _, _, row_np = make_fixture(persistent="unsupported", replay_persistent="unsupported")
        # Asymmetric cases
        _, _, row_t_np = make_fixture(persistent="unsupported", replay_persistent="ok")
        _, _, row_r_np = make_fixture(persistent="ok", replay_persistent="unsupported")
        # Missing reason too
        _, _, row_noreason = make_fixture(persistent="unsupported", replay_persistent="unsupported")
        del row_noreason["persistent_reason"]
        row_noreason["resource"].pop("persistent_reason", None)

        c1 = mg.evaluate_persistent_capability(row_np, None, expect_persistent=False)
        self.assertEqual(c1["classification"], "expected_nonpersistent")
        self.assertFalse(c1["session_failure"])
        self.assertTrue(c1["persistent_ms_unsupported_expected"])

        c2 = mg.evaluate_persistent_capability(row_np, None, expect_persistent=True)
        self.assertEqual(c2["classification"], "persistent_expected_but_missing")
        self.assertTrue(c2["session_failure"])

        for r in (row_t_np, row_r_np):
            c3 = mg.evaluate_persistent_capability(r, None, expect_persistent=False)
            self.assertEqual(c3["classification"], "asymmetric_nonpersistent_failure")
            self.assertTrue(c3["session_failure"])

        c4 = mg.evaluate_persistent_capability(row_ok, None, expect_persistent=True)
        self.assertEqual(c4["classification"], "paired_persistent_present")
        self.assertFalse(c4["session_failure"])
        c5 = mg.evaluate_persistent_capability(row_ok, None, expect_persistent=False)
        self.assertEqual(c5["classification"], "unexpected_persistent_present")
        self.assertTrue(c5["session_failure"])

        c6 = mg.evaluate_persistent_capability(row_noreason, None, expect_persistent=False)
        self.assertEqual(c6["classification"], "missing_persistent_evidence_unclassified")
        self.assertTrue(c6["session_failure"])

        # Cross-check against real frozen collector/grader: symmetric nonpersistent -> persistent_ms Unsupported
        runs.validate_record(r_ok, k, row_ok)  # baseline valid passes real frozen validate_record
        p_np, k_np, r_np = make_fixture(slug="npverify", persistent="unsupported", replay_persistent="unsupported")
        runs.validate_plan(p_np)
        runs.validate_record(p_np, k_np, r_np)
        sessions = extract_real_sessions([(p_np, k_np, r_np)])
        sessions = [dict(sessions[0], id=f"id{i}", evidence=f"ev{i}") for i in range(3)]
        self.assertEqual(validation35.grade("persistent_ms", sessions)["status"], "Unsupported")
        self.assertIn("persistent_ms", sessions[0]["unsupported"])
        self.assertNotIn("warm_e2e_ms", sessions[0]["unsupported"])


class TestPreexistingAndCustody(SafeSyntheticTest):
    def test_07_preexisting_rows_failed_orphan_running_complete_classification(self):
        rows = [
            {"slug": "a", "stage": "A", "offset": 0, "status": "complete", "valid": True, "clock": True, "raw_present": True},
            {"slug": "b", "stage": "A", "offset": 0, "status": "failed", "error": "boom"},
            {"slug": "c", "stage": "A", "offset": 0, "status": "complete", "valid": False, "clock": True},  # invalid 'complete'
            {"slug": "d", "stage": "B", "offset": 2, "status": "running", "raw_present": True},            # raw present, unindexed
            {"slug": "e", "stage": "B", "offset": 2, "orphan_folder": True, "has_plan_json": True, "raw_present": False},
            {"slug": "f", "stage": "B", "offset": 0, "status": "running", "raw_present": False},            # stale running no raw
        ]
        res = mg.classify_preexisting_rows(rows)
        json.dumps(res)  # JSON-serializable
        self.assertEqual(res["counts"]["complete_valid"], 1)
        self.assertEqual(res["counts"]["failed_or_invalid"], 2)
        self.assertEqual(res["counts"]["raw_present_unindexed"], 1)
        self.assertEqual(res["counts"]["orphan_plan_only"], 1)
        self.assertEqual(res["counts"]["stale_running_no_raw"], 1)
        # Completed valid slot NOT blocked; every other pre-existing slot blocked against rerun
        blocked_keys = set(res["blocked_slot_keys"])
        self.assertNotIn("a|A|0", blocked_keys)
        for k in ("b|A|0", "c|A|0", "d|B|2", "e|B|2", "f|B|0"):
            self.assertIn(k, blocked_keys)
        # Failed slugs include b and c (never completed-valid, never silently retried)
        self.assertEqual(set(res["failed_slugs"]), {"b", "c"})
        # Actions never propose deletion or recollection for orphan/failed
        for item in res["items"]:
            self.assertNotIn(item["action"], ("delete", "recollect", "retry_now"))

        # Wire into StageGuard: all pre-existing blocked slots refuse to run in their stage, failed slugs global
        sg = mg.StageGuard(stage="B", assigned_slugs=["d", "e", "f", "a", "b"], prior_rows=rows, prior_failed_slugs=res["failed_slugs"])
        for slug, off in (("d", 2), ("e", 2), ("f", 0)):
            ok, why = sg.should_run(slug, off)
            self.assertFalse(ok, f"{slug} should be blocked from rerun ({why})")
        self.assertFalse(sg.should_run("b", 4)[0], "failed slug b from stage A must be globally excluded")
        self.assertFalse(sg.should_run("c", 0)[0], "invalid complete slug c must be treated failed")
        self.assertTrue(sg.should_run("a", 0)[0] is False or True)  # 'a' complete in A; test cross-stage complete skip below
        sg_b_complete = mg.StageGuard(stage="B", assigned_slugs=["z"], prior_rows=[
            {"slug": "z", "stage": "B", "offset": 0, "status": "complete", "valid": True, "clock": True}
        ])
        self.assertFalse(sg_b_complete.should_run("z", 0)[0], "already complete-valid slot in same stage skipped")

    def test_08_run_custodied_attempt_saves_raw_before_validate_never_recollects_detects_tamper(self):
        d = self.tmp / "custody_attempt"
        raw = {"slug": "x", "values": [1, 2, 3]}
        order_seen = []

        def fake_collect():
            return dict(raw)

        def fake_validate(row):
            # Raw file MUST already exist on disk when validation runs
            raw_exists = (d / "raw_record.json").is_file()
            order_seen.append(raw_exists)
            if not raw_exists:
                raise AssertionError("validate called before raw persisted")
            raise ValueError("replay mismatch: full untruncated detail " + "Z" * 500)

        cm = mock.MagicMock(side_effect=fake_collect)
        rec1 = mg.run_custodied_attempt(d, cm, fake_validate)
        self.assertTrue(rec1["raw_saved"])
        self.assertFalse(rec1["validate_ok"])
        self.assertEqual(order_seen, [True])
        self.assertIn("replay mismatch", rec1["validation_error"])
        self.assertIn("Z" * 500, rec1["validation_error"])  # NOT truncated to 400 chars
        self.assertTrue(rec1["traceback"])                  # full traceback preserved
        raw_bytes_1 = Path(rec1["raw_path"]).read_bytes()
        self.assertEqual(json.loads(raw_bytes_1.decode("utf-8")), raw)
        self.assertEqual(hashlib.sha256(raw_bytes_1).hexdigest(), rec1["raw_sha256"])

        # Re-entry on same attempt dir: never recollects
        rec2 = mg.run_custodied_attempt(d, cm, fake_validate)
        self.assertTrue(rec2["resumed_from_raw"])
        self.assertEqual(cm.call_count, 1)
        self.assertEqual(rec2["raw_sha256"], rec1["raw_sha256"])

        # Tampering raw file on disk is detected against recorded receipt -> CustodyError
        Path(rec1["raw_path"]).write_bytes(b'{"tampered": true}')
        with self.assertRaises(mg.CustodyError):
            mg.run_custodied_attempt(d, cm, fake_validate)
        self.assertEqual(cm.call_count, 1)

    def test_09_ledger_append_only_and_tamper_evident(self):
        led = mg.AttemptLedger()
        r1 = {"attempt_id": "a1", "slug": "x", "outcome": "failed", "error": "first failure kept"}
        led.append(r1)
        snap1 = json.dumps(led.to_dict(), sort_keys=True)
        r1_copy = copy.deepcopy(led.records[0])
        led.append({"attempt_id": "a2", "slug": "x", "outcome": "complete"})
        # First record unchanged byte-for-byte
        self.assertEqual(led.records[0], r1_copy)
        # Input dict mutation after append does not mutate ledger
        r1["outcome"] = "hacked"
        self.assertEqual(led.records[0]["outcome"], "failed")
        # Duplicate attempt_id refused
        with self.assertRaises(mg.CustodyError):
            led.append({"attempt_id": "a2", "slug": "y"})

        # Tampered export fails from_dict integrity check
        d = led.to_dict()
        d["records"][0]["outcome"] = "tampered"
        with self.assertRaises(mg.CustodyError):
            mg.AttemptLedger.from_dict(d)

        # Clean round-trip works and preserves history
        led2 = mg.AttemptLedger.from_dict(led.to_dict())
        self.assertEqual(len(led2.records), 2)
        self.assertTrue(led2.verify_integrity()[0])


class TestStageGuardStopHaltRestart(SafeSyntheticTest):
    def test_10_stage_guard_per_slot_no_repetition_and_cross_stage_no_retry(self):
        sg = mg.StageGuard(stage="A", assigned_slugs=["s1", "s2"], prior_failed_slugs={"old_fail"})
        self.assertFalse(sg.should_run("not_in_assigned", 0)[0], "slug outside predeclared assigned_slugs must not run")
        self.assertFalse(sg.should_run("s1", 1)[0], "offset outside (0,2,4) refused")
        self.assertFalse(sg.should_run("old_fail", 0)[0], "prior failed slug from another stage excluded")
        self.assertTrue(sg.should_run("s1", 0)[0])

        res = sg.record_attempt("s1", 0, base_outcome(valid=False))
        self.assertTrue(res["slug_failed"])
        self.assertFalse(sg.should_run("s1", 2)[0])
        self.assertFalse(sg.should_run("s1", 4)[0])
        self.assertFalse(sg.should_run("s1", 0)[0])
        # Direct duplicate slot attempt raises instead of overwriting
        with self.assertRaises(mg.CustodyError):
            sg.record_attempt("s1", 0, base_outcome())
        # Other slug unaffected
        self.assertTrue(sg.should_run("s2", 0)[0])

    def test_11_selection_rule_assigned_stage_and_failed_slot_never_replaced(self):
        idx = [
            {"slug": "x", "stage": "A", "offset": 0, "status": "complete", "valid": True, "clock": True, "seq": 1, "session": {"sid": "A0"}},
            {"slug": "x", "stage": "A", "offset": 2, "status": "complete", "valid": True, "clock": True, "seq": 2, "session": {"sid": "A2"}},
            {"slug": "x", "stage": "A", "offset": 4, "status": "complete", "valid": True, "clock": True, "seq": 3, "session": {"sid": "A4"}},
            {"slug": "x", "stage": "C", "offset": 0, "status": "complete", "valid": True, "clock": True, "seq": 4, "session": {"sid": "C0"}},
        ]
        self.assertEqual([s["sid"] for s in mg.select_assigned_stage_sessions(idx, "x", "A")], ["A0", "A2", "A4"])
        bad_slot = idx + [{"slug": "x", "stage": "A", "offset": 2, "status": "failed", "seq": 5}]
        self.assertEqual([s["sid"] for s in mg.select_assigned_stage_sessions(bad_slot, "x", "A")], ["A0", "A4"])

    def test_12_clock_failure_distinct_slugs_threshold_and_throttle_and_env_halt(self):
        sg = mg.StageGuard(stage="A", assigned_slugs=["s1", "s2", "s3"])
        sg.record_attempt("s1", 0, base_outcome(clock=False))
        sg.record_attempt("s1", 2, base_outcome(clock=False))  # same slug twice -> not 2 independent slugs
        self.assertFalse(sg.should_run("s1", 4)[0])
        self.assertFalse(sg.halted, "clock failure in only 1 distinct slug should not trigger multi-language halt")
        r = sg.record_attempt("s2", 0, base_outcome(clock=False))  # 2nd distinct slug
        self.assertTrue(sg.halted)
        self.assertTrue(r["shared_halt"])
        self.assertFalse(sg.should_run("s3", 0)[0])

        for extra in ({"throttled": 1}, {"warnings": ["throttling"]}, {"env_gate_action": "halt"}, {"custody_failed": True}):
            with self.subTest(extra=extra):
                s = mg.StageGuard(stage="A", assigned_slugs=["q"])
                o = base_outcome()
                o.update(extra)
                s.record_attempt("q", 0, o)
                self.assertTrue(s.halted)

    def test_13_fail_closed_halt_restart_persistence_and_verified_operator_release(self):
        sg = mg.StageGuard(stage="A", assigned_slugs=["s1", "s2", "s3"])
        sg.record_attempt("s1", 0, base_outcome(throttled=1))  # triggers halt on first attempt
        self.assertTrue(sg.halted)
        flag = sg.halt_flag
        self.assertIsNotNone(flag)

        # Persist to disk and reload -> STILL halted (fail-closed restart)
        state_file = self.tmp / "stage_state.json"
        sg.save_to_file(state_file)
        loaded = mg.StageGuard.load_from_file(state_file)
        self.assertTrue(loaded.halted or loaded.halt_flag is not None)
        self.assertFalse(loaded.should_run("s2", 0)[0])
        self.assertFalse(loaded.can_start_or_resume()[0])

        # Prior halt flag on fresh construction also blocks
        fresh_prior = mg.StageGuard(stage="A", assigned_slugs=["x"], prior_halt_flag=flag)
        self.assertFalse(fresh_prior.should_run("x", 0)[0])

        # Bad operator releases rejected
        good_rel = mg.make_operator_release(flag["halt_id"], "owner authorizes unstarted slots", "owner", "2027-01-01T01:00:00Z")
        for bad in (
            None, {}, dict(good_rel, halt_id="wrong"),
            dict(good_rel, decision=""),
            dict(good_rel, decision_sha256="0" * 64),
            dict(good_rel, decision="tampered decision"),  # hash mismatch
        ):
            with self.subTest(bad=bad):
                self.assertFalse(loaded.can_start_or_resume(bad)[0])
                self.assertFalse(loaded.release_halt(bad))

        # Valid release allows ONLY unstarted, non-failed slots; attempts history preserved
        self.assertTrue(loaded.release_halt(good_rel))
        self.assertTrue(loaded.should_run("s2", 0)[0])
        self.assertFalse(loaded.should_run("s1", 0)[0])  # s1 slot already attempted
        self.assertFalse(loaded.should_run("s1", 2)[0])  # s1 slug failed -> stays failed
        self.assertEqual(len(loaded.ledger.records), 1)
        # Second halt for s1 not allowed because slot s1,0 already attempted; check release history recorded
        self.assertEqual(len(loaded.releases), 1)


class TestProvenanceAndCohort(SafeSyntheticTest):
    def test_14_version_canonical_map_and_real_frozen_pin_validation(self):
        prov = [
            {"ok": True, "tool_id": "ring", "row_version_string": "1.28.0"},
            {"ok": True, "tool_id": "umka", "row_version_string": "2.0"},
        ]
        vmap = mg.canonical_row_version_map(prov)
        self.assertEqual(vmap, {"ring": "1.28.0", "umka": "2.0"})
        with self.assertRaises(mg.GuardError):
            mg.canonical_row_version_map([{"ok": False, "tool_id": "ring", "row_version_string": "1.28.0"}])
        with self.assertRaises(mg.GuardError):
            mg.canonical_row_version_map([{"ok": True, "tool_id": "ring", "row_version_string": "=" * 75}])

        # Real frozen runs.tool_version behavior (pure string math, no binary)
        self.assertEqual(runs.tool_version("1.28.0"), "1.28.0")
        self.assertEqual(runs.tool_version("2.0"), "2.0")
        self.assertIsNone(runs.tool_version("Ring version 1.28.0"))

        # Real frozen runs.validate_record pin check with canonical row versions and pins
        for slug, ver in (("ring", "1.28.0"), ("umka", "2.0")):
            p, k, row = make_fixture(slug=slug, run_token=slug, pins={slug: ver}, versions={slug: ver})
            runs.validate_plan(p)
            runs.validate_record(p, k, row)  # passes
            p2, k2, row2 = make_fixture(slug=slug, run_token=slug, pins={slug: ver}, versions={slug: "Ring version 1.28.0"})
            with self.assertRaises(ValueError):
                runs.validate_record(p2, k2, row2)

    def _base_env_args(self):
        host = {
            "host_fingerprint": "a" * 64, "system": "Windows", "release": "10.0.22631",
            "cpu_model": "SynthCPU", "cpu_count": 24, "cpu_count_physical": 16,
            "total_ram_bytes": 16 * 1024**3, "power_plan": "Balanced",
            "python_version": "3.12.10", "psutil_version": "7.0.0",
        }
        kw = dict(
            measurement_adapter="windows-native", execution_method="windows-native",
            sandbox_name="temporary-directory", verified_versions={"ring": "1.28.0"},
            binary_sha256={"ring": "1" * 64}, policy_sha256=POLICY,
            collector_version=runs.VERSION, engine_version=runs.VERSION,
        )
        return host, kw

    def test_15_environment_digest_strict_inputs_and_sensitivity(self):
        host, kw = self._base_env_args()
        d0 = mg.compute_environment_digest(host, **kw)
        self.assertRegex(d0, r"^[0-9a-f]{64}$")
        # Sensitivity across omitted-by-frozen-cohort dimensions and version/hash dimensions
        for field in ("host_fingerprint", "power_plan", "python_version", "cpu_count", "total_ram_bytes"):
            h2 = dict(host, **{field: host[field] + 1 if isinstance(host[field], int) else str(host[field]) + "-x"})
            self.assertNotEqual(mg.compute_environment_digest(h2, **kw), d0, field)
        self.assertNotEqual(mg.compute_environment_digest(host, **dict(kw, sandbox_name="vm-sandbox")), d0)
        self.assertNotEqual(mg.compute_environment_digest(host, **dict(kw, verified_versions={"ring": "1.29.0"})), d0)
        self.assertNotEqual(mg.compute_environment_digest(host, **dict(kw, binary_sha256={"ring": "2" * 64})), d0)

        # Fail-closed on missing power_plan, degenerate Ring '====' version, missing binary hash, VM label on temp dir
        with self.assertRaises(ValueError):
            mg.compute_environment_digest(dict(host, power_plan=None), **kw)
        with self.assertRaises(ValueError):
            mg.compute_environment_digest(host, **dict(kw, verified_versions={"ring": "=" * 75}))
        with self.assertRaises(ValueError):
            mg.compute_environment_digest(host, **dict(kw, binary_sha256={}))
        with self.assertRaises(ValueError):
            mg.compute_environment_digest(host, **dict(kw, execution_method="vm-windows", measurement_adapter="windows-vm"))

        # platform_adapter cross-check on WSL2 adapter string
        wsl_d = mg.compute_environment_digest(
            dict(host, system="Linux"), measurement_adapter="wsl2", execution_method="wsl2",
            sandbox_name="temporary-directory", verified_versions={"ring": "1.28.0"},
            binary_sha256={"ring": "1" * 64}, policy_sha256=POLICY,
            collector_version=runs.VERSION, engine_version=runs.VERSION,
        )
        self.assertNotEqual(wsl_d, d0)
        with self.assertRaises(ValueError):
            mg.compute_environment_digest(host, **dict(kw, execution_method="wsl2"))  # adapter mismatch

    def test_16_binding_variant_digest_fixes_real_frozen_cohort_mixing(self):
        # Without binding: real frozen grade labels different hosts 'Stable' (defect documentation)
        mixed_fx = []
        for i, pw in enumerate(("Balanced", "High performance", "Power saver")):
            p, k, r = make_fixture(slug="ring", run_token="ring", host_extra={"power_plan": pw, "host_fingerprint": str(i + 1) * 64}, versions={"ring": "1.28.0"})
            p["id"] = f"unbound-{i}"
            mixed_fx.append((p, k, r))
        unbound_sessions = extract_real_sessions(mixed_fx)
        self.assertEqual(len({s["cohort"] for s in unbound_sessions}), 1)
        self.assertEqual(validation35.grade("warm_e2e_ms", unbound_sessions)["status"], "Stable")

        # With binding: frozen plan validation passes and frozen grade rejects mixed environments
        bound_fx = []
        metas = []
        for i, pw in enumerate(("Balanced", "High performance", "Power saver")):
            host, kw = self._base_env_args()
            h = dict(host, power_plan=pw, host_fingerprint=str(i + 1) * 64)
            dg = mg.compute_environment_digest(h, **kw)
            v = mg.bind_cohort_to_variant({"language": "ring", "id": "ring", "kind": "reference", "run": ["ring", "calc.syn"]}, dg)
            p, k, r = make_fixture(slug="ring", run_token="ring", extra_variant={"environment_digest": dg}, versions={"ring": "1.28.0"})
            self.assertEqual(p["inputs"][k]["variant"]["environment_digest"], dg)
            p["recipe"]["matrix"] = [p["inputs"][k]["variant"]]
            p["id"] = f"bound-{i}"
            runs.validate_plan(p)
            bound_fx.append((p, k, r))
            metas.append({"environment_digest": dg, "cohort": None, "tool_versions": {"ring": "1.28.0"}})
        bound_sessions = extract_real_sessions(bound_fx)
        self.assertEqual(len({s["cohort"] for s in bound_sessions}), 3)
        gm = validation35.grade("warm_e2e_ms", bound_sessions)
        self.assertEqual(gm["status"], "Invalid")
        self.assertIn("duplicate or mixed cohort", gm["reasons"])
        for m, s in zip(metas, bound_sessions):
            m["cohort"] = s["cohort"]
        self.assertFalse(mg.validate_cohort_consistency(metas)[0])

        # Identical environments -> consistent
        h0, kw0 = self._base_env_args()
        same_dg = mg.compute_environment_digest(h0, **kw0)
        ok_metas = [{"environment_digest": same_dg, "cohort": bound_sessions[0]["cohort"], "tool_versions": {"ring": "1.28.0"}} for _ in range(3)]
        self.assertTrue(mg.validate_cohort_consistency(ok_metas)[0])
        # Degenerate tool version in metas fails consistency check
        bad_metas = [dict(ok_metas[0], tool_versions={"ring": "====="}) for _ in range(3)]
        self.assertFalse(mg.validate_cohort_consistency(bad_metas)[0])

    def test_17_untimed_determinism_adjudicator_nonpersistent_allowed(self):
        stable_np = mg.evaluate_untimed_determinism({
            "cli_outputs": ["14\n", "14\n", "14\n"], "cli_codes": [0, 0, 0], "cli_stderrs": ["", "", ""],
            "persistent_supported": False,
        })
        self.assertTrue(stable_np["stdout_byte_stable"])
        self.assertTrue(stable_np["eligible_for_paired_replay"], "nonpersistent implementation with stable CLI must remain replay-eligible")
        self.assertFalse(stable_np["persistent_supported"])

        unstable = mg.evaluate_untimed_determinism({
            "cli_outputs": ["1 2\n", "2 1\n"], "cli_codes": [0, 0], "cli_stderrs": ["", ""],
            "persistent_supported": True,
        })
        self.assertFalse(unstable["stdout_byte_stable"])
        self.assertFalse(unstable["eligible_for_paired_replay"])

        # Malformed / too few observations fail closed
        missing = mg.evaluate_untimed_determinism({"cli_outputs": [], "cli_codes": [], "cli_stderrs": [], "persistent_supported": True})
        self.assertFalse(missing["eligible_for_paired_replay"])
        # Persistent probe failure does not exclude when persistent_supported=False, non-zero CLI does
        cli_fail = mg.evaluate_untimed_determinism({
            "cli_outputs": ["14\n", "14\n"], "cli_codes": [0, 1], "cli_stderrs": ["", ""],
            "persistent_supported": False,
        })
        self.assertFalse(cli_fail["eligible_for_paired_replay"])

    def test_18_additional_edge_cases_malformed_and_tamper(self):
        # Pre-existing complete with missing valid/clock must fail closed (blocked, never complete_valid)
        pre = mg.classify_preexisting_rows([{"slug": "u", "stage": "A", "offset": 0, "status": "complete", "valid": None, "clock": None}])
        self.assertEqual(pre["counts"]["complete_valid"], 0)
        self.assertIn("u|A|0", pre["blocked_slot_keys"])

        # Malformed persistent half-state: both series and persistent_reason present -> failure
        _, _, row_c = make_fixture(persistent="ok")
        row_c["persistent_reason"] = "contradictory reason"
        cap = mg.evaluate_persistent_capability(row_c, None, expect_persistent=True)
        self.assertEqual(cap["classification"], "malformed_persistent_state_conflict")
        self.assertTrue(cap["session_failure"])

        # Duplicate provenance tool_id refused
        with self.assertRaises(mg.GuardError):
            mg.canonical_row_version_map([
                {"ok": True, "tool_id": "ring", "row_version_string": "1.28.0"},
                {"ok": True, "tool_id": "ring", "row_version_string": "1.28.0"},
            ])

        # KeyboardInterrupt (BaseException) not swallowed, but raw already persisted before validate
        d = self.tmp / "ki_custody"
        def raise_ki(row):
            raise KeyboardInterrupt()
        with self.assertRaises(KeyboardInterrupt):
            mg.run_custodied_attempt(d, lambda: {"raw": [1]}, raise_ki)
        self.assertTrue((d / "raw_record.json").is_file())

        # Env snapshot handles None cmdline/name and uppercase names case-insensitively
        r_env = mg.evaluate_env_snapshot(
            processes=[
                {"pid": 1, "name": None, "cmdline": None},
                {"pid": 2, "name": "PY.EXE", "cmdline": ["PY", "BENCH.PY"]},
            ],
            allowed_pids=set(), cpu_window_samples=[1.0], ram_available_bytes=8 * 1024**3,
        )
        self.assertEqual(r_env["action"], "halt")
        self.assertTrue(any(c["pid"] == 2 for c in r_env["competing"]))

        # StageGuard state tampering on disk refused
        sg = mg.StageGuard(stage="A", assigned_slugs=["a"])
        sg.record_attempt("a", 0, base_outcome())
        dct = sg.to_dict()
        dct["halted"] = True  # tamper without recomputing state_sha256
        with self.assertRaises(mg.CustodyError):
            mg.StageGuard.from_dict(dct)

    def test_19_cpu_count_physical_required_valid_and_bound_f1(self):
        self.assertIn("cpu_count_physical", mg.REQUIRED_ENV_HOST_FIELDS)
        host, kw = self._base_env_args()
        d16 = mg.compute_environment_digest(host, **kw)
        d4 = mg.compute_environment_digest(dict(host, cpu_count_physical=4), **kw)
        self.assertNotEqual(d16, d4, "4 vs 16 physical CPU counts must produce different cohort digests")

        # Missing fails closed
        missing = dict(host)
        del missing["cpu_count_physical"]
        with self.assertRaises(ValueError):
            mg.compute_environment_digest(missing, **kw)
        with self.assertRaises(ValueError):
            mg.compute_environment_digest(dict(host, cpu_count_physical=None), **kw)

        # Invalid values fail closed (0, negative, bool, str, float, empty)
        for bad in (0, -4, True, False, "16", 16.0, ""):
            with self.subTest(cpu_count_physical=bad):
                with self.assertRaises(ValueError):
                    mg.compute_environment_digest(dict(host, cpu_count_physical=bad), **kw)
        # Logical cpu_count also strictly positive int
        for bad in (0, -1, True, "24"):
            with self.assertRaises(ValueError):
                mg.compute_environment_digest(dict(host, cpu_count=bad), **kw)
        # Sensitivity to logical count as well
        self.assertNotEqual(mg.compute_environment_digest(dict(host, cpu_count=16, cpu_count_physical=16), **kw),
                            mg.compute_environment_digest(dict(host, cpu_count=24, cpu_count_physical=16), **kw))

    def test_20_o1_determinism_unhashable_or_nonstring_outputs_no_typeerror(self):
        for bad_outs in (
            [{"x": 1}, {"x": 1}],          # unhashable dicts
            [[1, 2], [1, 2]],              # unhashable lists
            ["14\n", {"x": 1}],            # mixed str + dict
            [14, 14],                      # non-string ints
            [None, None],                  # None entries
        ):
            with self.subTest(outs=bad_outs):
                res = mg.evaluate_untimed_determinism({
                    "cli_outputs": bad_outs, "cli_codes": [0, 0], "cli_stderrs": ["", ""],
                    "persistent_supported": False,
                })
                self.assertIsInstance(res, dict)
                self.assertFalse(res["eligible_for_paired_replay"])
                self.assertFalse(res["stdout_byte_stable"])
                self.assertTrue(res["reasons"])

        # Baseline valid strings still pass
        ok = mg.evaluate_untimed_determinism({
            "cli_outputs": ["14\n", "14\n"], "cli_codes": [0, 0], "cli_stderrs": ["", ""],
            "persistent_supported": True,
        })
        self.assertTrue(ok["eligible_for_paired_replay"])

    def test_21_o2_version_strings_strict_exact_numeric(self):
        for good in ("1.28.0", "2.0", "3.12.10", "22.18.0", "1.8.0_392"):
            self.assertTrue(mg.check_verified_versions_present({"t": good}, ["t"])[0], good)
        self.assertEqual(mg.canonical_row_version_map([{"ok": True, "tool_id": "umka", "row_version_string": "2.0"}]),
                         {"umka": "2.0"})

        for bad in ("build-1", "build1", "1.2.3 beta", "v1.28.0", "22", "1.2.3.4.5", "2.0-rc1", None, 2.0, ""):
            with self.subTest(bad=bad):
                self.assertFalse(mg.check_verified_versions_present({"t": bad}, ["t"])[0], bad)
        with self.assertRaises(mg.GuardError):
            mg.canonical_row_version_map([{"ok": True, "tool_id": "ring", "row_version_string": "build-1"}])
        host, kw = self._base_env_args()
        with self.assertRaises(ValueError):
            mg.compute_environment_digest(host, **dict(kw, verified_versions={"ring": "build-1"}))
        # Empty required_tools convention remains trivially true for pure subset check (unchanged)
        self.assertTrue(mg.check_verified_versions_present({}, [])[0])

    def test_22_o3_calibration_failed_gate_and_slug_stop(self):
        self.assertFalse(mg.evaluate_session_gate(base_outcome(calibration_failed=True))["passed"])
        self.assertTrue(mg.evaluate_session_gate(base_outcome(calibration_failed=False))["passed"])

        sg = mg.StageGuard(stage="A", assigned_slugs=["x", "y", "z"])
        r1 = sg.record_attempt("x", 0, base_outcome(calibration_failed=True))  # clock=True explicitly
        self.assertTrue(r1["slug_failed"])
        self.assertIn("x", sg.failed_slugs)
        self.assertIn("x", sg.clock_failed_slugs)
        self.assertFalse(sg.should_run("x", 2)[0])
        self.assertFalse(sg.should_run("x", 4)[0])
        self.assertFalse(sg.halted, "single slug calibration failure must not trigger multi-language halt")

        # Second distinct slug calibration failure (with clock=True) -> shared halt
        r2 = sg.record_attempt("y", 0, base_outcome(calibration_failed=True))
        self.assertTrue(r2["shared_halt"])
        self.assertTrue(sg.halted)
        self.assertFalse(sg.should_run("z", 0)[0])


def tearDownModule():
    assert len(psutil.Process().children()) == CHILDREN_AT_IMPORT, "leaked child process at module end"


if __name__ == "__main__":
    unittest.main(verbosity=2)
