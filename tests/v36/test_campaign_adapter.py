"""Permanent synthetic/mocked tests for C06B tools/v36/campaign_adapter.py (post-E02A repair).

STRICT OFFLINE SAFETY:
- Real engine.measure is NEVER executed (hard-blocked by mock; opt-in plumbing tests substitute a MagicMock
  returning simulated rows — 0 real engine.measure invocations).
- Real calculators, tool probes, builds, REBOL, WSL, Bash, timers and subprocesses are NEVER run.
  subprocess.Popen/run/call/check_output/os.system/os.popen and time.sleep are blocked with raising mocks;
  deterministic fake perf_counter_ns used where frozen collect math reads it.
- Uses REAL five metas (ring, umka, lua, javascript, c) via runs.prepare (pure file reads/hashing) and
  real frozen runs.validate_record / runs.frames / validation35.extract / validation35.grade.
  Simulated rows are NEVER counted or claimed as genuine measurements.
- No work/ dependencies: all temp dirs default to system temp outside repository.
"""
import ast
import copy
import hashlib
import json
import sys
import tempfile
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import psutil

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from tools.v36 import campaign_adapter as ca  # noqa: E402
from tools.v36 import measurement_guard as mg  # noqa: E402
from benchmarks.v2 import archive as ar, adapters as v2_adapters, engine as v2_engine, workloads as v2_workloads  # noqa: E402
from benchmarks.v3 import runs as v3_runs, measurement as v3_measurement, validation35, science as v3_science  # noqa: E402
from benchmarks.runner import bench  # noqa: E402
from benchmarks.runner.reference import evaluate_decimal  # noqa: E402

CHILDREN_AT_IMPORT = len(psutil.Process().children())
POLICY = validation35.POLICY

RING_BANNER = (
    b"===========================================================================\r\n"
    b"Warning (W1): Unrecognized option: --version\r\n"
    b"===========================================================================\r\n"
    b"Ring version 1.28.0\r\n"
)
UMKA_BANNER = (
    b"Umka 2.0 (Dec 18 2026 18:57:48 64 bit)\r\n"
    b"(C) Vasiliy Tereshkov, 2020-2026\r\n"
    b"Usage: umka [<parameters>] <file.um> [<script-parameters>]\r\n"
)


def _numeric_ev():
    lines = []
    for name, (expr, _s) in v3_science.CASES.items():
        if name == "overflow":
            lines.append("Error: overflow")
        elif name == "infinity":
            lines.append("Infinity")
        elif name == "nan":
            lines.append("NaN")
        else:
            lines.append(format(evaluate_decimal(expr), "f"))
    return {"hash": v3_science.numeric_hash(), "lines": lines}


NUMERIC_EV = _numeric_ev()


def _trace_points():
    pts = []
    for i in range(3):
        rss = 10_000_000 + i * 1000
        tot = rss // 2
        p0, c1 = tot // 2, tot // 4
        c2 = tot - p0 - c1
        u, s = 2.0 * (i + 1), 1.0 * (i + 1)
        pts.append({
            "ms": round((i + 1) * 3.0, 4), "scan_ms": 0.5, "rss": rss, "private": tot,
            "user_ms": u, "system_ms": s,
            "parts": {
                "root": {"rss": rss - 1000, "private": p0, "user_ms": u - 1, "system_ms": s},
                "console": {"rss": 500, "private": c1, "user_ms": 1.0, "system_ms": 0.0},
                "children": {"rss": 500, "private": c2, "user_ms": 0.0, "system_ms": 0.0},
            },
        })
    return pts


def _call(count, code=0, errors=0, tag="ok", trace=None):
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
        "cold": [_call(1, tag=tag + "-cold")],
        "warm": [_call(1, tag=tag + "-warm") for _ in range(cfg["samples"])],
        "empty": [_call(1, code=1, errors=1, tag=tag + "-empty")],
    }
    if cfg["warmup"]:
        out["warmup"] = [_call(1, tag=tag + "-wu") for _ in range(cfg["warmup"])]
    for s in wlist:
        reps = cfg["repeats"] if s["name"].startswith("L") else 1
        tr = l7_trace if (s["name"] == "L7" and l7_trace is not None) else []
        out[s["name"]] = [_call(s["count"], errors=s["errors"], tag=tag + "-" + s["name"], trace=tr) for _ in range(reps)]
    return out


def make_simulated_row(plan, key, sandbox, expected_binary_hashes, *, persistent="ok",
                       replay_persistent=None, clock_ok=True, tag="sim", versions=None,
                       command=None, omit_binary_hashes=False):
    """Pure simulated row for offline plumbing ONLY — never a genuine observation."""
    if replay_persistent is None:
        replay_persistent = persistent
    job = plan["inputs"][key]
    variant = job["variant"]
    slug = job["meta"]["slug"]
    cfg, wlist = plan["config"], plan["workloads"]
    files = copy.deepcopy(job["files"])
    core_bytes = sum(v["bytes"] for v in files.values() if v["role"] == "core")
    n_series = 1 + cfg["warmup"] + cfg["samples"]

    row = {
        "slug": slug, "group": v2_adapters.classify(slug, job["classification"], job["profile"]),
        "classification": job["classification"], "implementation": "1.0.0",
        "runs": _suite_runs(cfg, wlist, tag), "builds": {}, "static": {"core_bytes": core_bytes},
        "files": files,
        "versions": dict(versions if versions is not None else (variant.get("pins") or {})),
        "observations": [{"load": 2.0, "mhz": 3000.0}, {"load": 3.0, "mhz": 3050.0}],
        "error": None, "command": list(command if command is not None else variant["run"]),
        "calibration": {"monotone": bool(clock_ok), "resolution_ns": 100.0, "min_tick_ns": 1000.0, "overhead_ns": 100.0},
        "throttled": None, "variant_id": variant["id"], "sandbox": sandbox,
        "numeric": NUMERIC_EV,
    }
    if not omit_binary_hashes:
        row["binary_hashes_verified"] = dict(expected_binary_hashes)
    if job["build"]:
        bcmd = list(variant.get("build") or ["gcc"])
        row["build_command"] = bcmd
        row["build_arguments"] = bcmd[1:]
        for phase in ("clean", "incremental"):
            row["builds"][phase] = {"ms": 12.5, "code": 0, "reason": None, "stderr": ""}
    if persistent == "ok":
        row["series"] = {"times": [10.0 + 0.01 * i for i in range(n_series)], "idle": None, "call": _call(n_series, tag=tag + "-series")}
    else:
        row["persistent_reason"] = "no flushed line"

    replay = {
        "runs": _suite_runs(cfg, wlist, tag, l7_trace=_trace_points()),
        "observations": [{"load": 2.0, "mhz": 3000.0}, {"load": 3.0, "mhz": 3050.0}],
    }
    for group in replay["runs"].values():
        for c in group:
            c["observer_rss"] = 200_000_000
            c["observer_cpu_ms"] = 1.0
    if replay_persistent == "ok":
        rc_s = _call(n_series, tag=tag + "-series")
        rc_s["observer_rss"] = 200_000_000
        rc_s["observer_cpu_ms"] = 1.0
        replay["series"] = {"times": [10.0 + 0.01 * i for i in range(n_series)], "idle": {"rss": 10000000}, "call": rc_s}
    else:
        replay["persistent_reason"] = "no flushed line"
    row["resource"] = replay
    return row


def clean_env(**over):
    d = {"processes": [], "allowed_pids": [], "cpu_window_samples": [2.0, 3.0, 2.5],
         "ram_available_bytes": 16 * 1024**3, "settle_used": False}
    d.update(over)
    return d


def stable_screen(psupp=True):
    return {"cli_outputs": ["14\n", "14\n", "14\n"], "cli_codes": [0, 0, 0],
            "cli_stderrs": ["", "", ""], "persistent_supported": psupp}


def fixed_now():
    return "2027-01-01T00:30:00Z"


def make_ticket(policy_sha=POLICY, prereg_sha="a" * 64, start="2027-01-01T00:00:00Z", end="2027-01-01T02:00:00Z"):
    return mg.make_gate3_ticket(prereg_sha, policy_sha, "c06b-test-owner", start, end)


def host_fixture(**over):
    h = {
        "host_fingerprint": "a" * 64, "system": "Windows", "release": "10.0.22631",
        "cpu_model": "SynthCPU", "cpu_count": 24, "cpu_count_physical": 16,
        "total_ram_bytes": 16 * 1024**3, "power_plan": "Balanced",
        "python_version": "3.12.10", "psutil_version": "7.0.0",
    }
    h.update(over)
    return h


class SafeC06BTest(unittest.TestCase):
    def setUp(self):
        self._mocks = []

        def block(target, **kw):
            p = mock.patch(target, **kw)
            m = p.start()
            self._mocks.append(p)
            return m

        self.popen_m = block("subprocess.Popen", side_effect=AssertionError("Popen forbidden"))
        self.run_m = block("subprocess.run", side_effect=AssertionError("subprocess.run forbidden"))
        block("subprocess.call", side_effect=AssertionError("subprocess.call forbidden"))
        block("subprocess.check_output", side_effect=AssertionError("check_output forbidden"))
        block("os.system", side_effect=AssertionError("os.system forbidden"))
        block("os.popen", side_effect=AssertionError("os.popen forbidden"))
        self.sleep_m = block("time.sleep", side_effect=AssertionError("time.sleep forbidden"))
        self.measure_m = block("benchmarks.v2.engine.measure", side_effect=AssertionError("engine.measure forbidden unless explicitly replaced by pure mock"))
        block("benchmarks.v3.runs.platform_host", side_effect=AssertionError("platform_host forbidden"))
        self.ptv_m = block("benchmarks.runner.bench.probe_tool_version", side_effect=AssertionError("probe_tool_version forbidden"))
        self.prv_m = block("benchmarks.runner.bench.probe_runtime_versions", side_effect=AssertionError("probe_runtime_versions forbidden"))

        self.tmp_obj = tempfile.TemporaryDirectory()  # system temp outside repo
        self.tmp = Path(self.tmp_obj.name)
        self.addCleanup(self.tmp_obj.cleanup)

    def tearDown(self):
        self.assertEqual(len(psutil.Process().children()), CHILDREN_AT_IMPORT)
        for m in (self.popen_m, self.run_m, self.sleep_m, self.ptv_m, self.prv_m, self.measure_m):
            self.assertEqual(m.call_count, 0)

    def env_ctx(self, verified=None, shas=None):
        return {
            "measurement_adapter": "windows-native", "execution_method": "windows-native",
            "sandbox_name": "temporary-directory",
            "verified_versions": dict(verified if verified is not None else {"ring": "1.28.0"}),
            "binary_sha256": dict(shas if shas is not None else {"ring": "1" * 64}),
            "policy_sha256": POLICY, "collector_version": v3_runs.VERSION, "engine_version": v3_runs.VERSION,
        }

    def make_sandbox(self, row_versions=None, shas=None, verify_fn=None, pick_fn=None):
        rv = row_versions or {"ring": "1.28.0"}
        sh = shas or {"ring": "1" * 64}
        vf = verify_fn or (lambda phase, rt, rec: dict(sh))
        return ca.GuardedSandbox(
            row_versions=rv, expected_binary_sha256=sh, verify_binary_fn=vf,
            pick_command_fn=pick_fn or (lambda meta, folder: list(meta["run"][0])),
        )

    def make_adapter(self, collect_fn=None, allow_live=False, sandbox=None, ctx=None):
        return ca.CampaignAdapter(
            host=host_fixture(), environment_context=ctx or self.env_ctx(),
            sandbox=sandbox, collect_fn=collect_fn, allow_live_collector=allow_live,
        )

    def ring_variant(self, ad, psupp=True):
        return ca.build_guarded_variant(
            {"language": "ring", "id": "ring", "kind": "reference", "run": ["ring", "calc.ring"]},
            pins={"ring": "1.28.0"}, expect_persistent=psupp, environment_digest=ad.environment_digest,
        )

    def build_plan(self, ad, variant, plan_id, cal="c" * 64):
        return ad.build_plan(variant, plan_id, calibration_ref=cal)

    def run_ok_slot(self, runner, slug, off, plan, key, row):
        ad = runner.adapter
        orig = ad.collect_fn
        ad.collect_fn = mock.MagicMock(return_value=row)
        t = make_ticket()
        try:
            return runner.run_slot(
                slug, off, plan=plan, key=key, gate3_ticket=t, expected_gate3_ticket_sha256=t["ticket_sha256"],
                now_utc=fixed_now(), env_snapshot=clean_env(), screen_obs=stable_screen("series" in row),
                attempt_dir=None,
            )
        finally:
            ad.collect_fn = orig


class TestB1ArgvAndContract(SafeC06BTest):
    def test_01_static_module_boundaries(self):
        src = (REPO / "tools/v36/campaign_adapter.py").read_text(encoding="utf-8")
        tree = ast.parse(src)
        allowed_top = {"__future__", "copy", "hashlib", "json", "os", "re", "pathlib", "typing", "datetime", "benchmarks", "tools"}
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for a in node.names:
                    self.assertIn(a.name.split(".")[0], allowed_top)
            elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                self.assertIn(node.module.split(".")[0], allowed_top)
            elif isinstance(node, ast.Assign):
                for t in node.targets:
                    if isinstance(t, ast.Attribute) and isinstance(t.value, ast.Name):
                        self.assertNotIn(t.value.id, {"v3_runs", "runs", "v2_engine", "engine", "validation35", "v3_measurement", "mg"})
        self.assertNotIn("probe_tool_version(", src)

    def test_02_B1_sets_self_argv_and_real_frozen_collect_call_persistent_contract(self):
        ad = self.make_adapter()
        plan = self.build_plan(ad, self.ring_variant(ad), "plan-b1-real")
        job = plan["inputs"]["ring"]
        sb = self.make_sandbox()
        RT = sb.factory(job["variant"])
        rt = RT.__new__(RT)
        rt.meta, rt.folder = job["meta"], self.tmp
        rt.build = None
        rt.env = {}
        rt.timeout = 60
        rt.limit = 1048576
        rt.argv = None
        rec = {"runs": {}, "builds": {}}
        rt.prepare(rec)
        self.assertEqual(rt.argv, ["ring", "calc.ring"], "B1 fixed: self.argv must be populated")
        self.assertEqual(rec["command"], ["ring", "calc.ring"])

        # Real frozen v2_engine.collect exercising real CLI.call and CLI.persistent with fake process (no spawns/timers)
        class FakeInteractiveProc:
            def __init__(self, argv, interactive):
                self.argv = argv
                self.interactive = interactive
                self.start = 0
                self.n = 0
                self.observe = False

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def request(self, data, timeout):
                self.n += 1
                return (b"14\n", 9.5)

            def finish(self, data=b""):
                if not self.interactive and len(self.argv) > 1 and self.argv[-1] == "":
                    return {
                        "ms": 5.0, "code": 1, "reason": None, "stderr": "Error: syntax", "stdout": "",
                        "stdout_empty": True, "output_sha256": hashlib.sha256(b"").hexdigest(), "trace": [],
                    }
                n_lines = self.n if self.interactive else 1
                out = b"14\n" * n_lines
                return {
                    "ms": 20.0 if self.interactive else 10.0, "code": 0, "reason": None,
                    "stderr": "", "stdout": out.decode(), "stdout_empty": False,
                    "output_sha256": hashlib.sha256(out).hexdigest(), "trace": [],
                }

        seen_argv = []

        def fake_process(argv, *args):
            interactive = bool(args[4]) if len(args) >= 5 else False
            seen_argv.append(list(argv))
            return FakeInteractiveProc(list(argv), interactive)

        rt.process = fake_process
        row = {"runs": {}, "builds": {}, "versions": {}}
        cfg = dict(plan["config"], samples=2, maximum=2, warmup=1, repeats=1, levels=[1], counters=False)
        simple_suites = [v2_workloads.Suite("L1", (("2+3*4", 14),), 1)]
        tick = {"t": 1_000_000_000}
        with mock.patch("time.perf_counter_ns", side_effect=lambda: tick.__setitem__("t", tick["t"] + 1000) or tick["t"]):
            v2_engine.collect(rt, row, cfg, simple_suites)
        self.assertEqual(len(row["runs"]["warm"]), 2)
        self.assertIn("series", row)
        self.assertTrue(all(v2_engine.valid_call(c) for g in row["runs"].values() for c in g))
        self.assertTrue(v2_engine.valid_call(row["series"]["call"]))
        self.assertTrue(all(a[0] == "ring" for a in seen_argv if a), "every real CLI.call/persistent used resolved argv")

        # Also verify compiled .exe absolute argv case sets self.argv
        sb_c = self.make_sandbox(row_versions={"gcc": "13.2.0"}, shas={"gcc": "4" * 64},
                                 pick_fn=lambda m, f: [str((self.tmp / "calc.exe").resolve()), *list(m["run"][0])[1:]])
        v_c = {"language": "c", "id": "c", "kind": "reference", "run": ["calc.exe"], "compiler": "gcc", "pins": {"gcc": "13.2.0"}}
        RTc = sb_c.factory(v_c)
        rtc = RTc.__new__(RTc)
        rtc.meta = {"slug": "c", "run": [v_c["run"]]}
        rtc.build = None
        rtc.folder = self.tmp
        rtc.argv = None
        rtc.prepare({"runs": {}, "builds": {}})
        self.assertIsInstance(rtc.argv, list)
        self.assertTrue(rtc.argv[0].endswith("calc.exe") and Path(rtc.argv[0]).is_absolute())

    def test_03_B1_collector_TypeError_preclaimed_and_no_repeat_after_crash(self):
        t = make_ticket()
        ad = self.make_adapter(collect_fn=mock.MagicMock(side_effect=TypeError("simulated collector bug")))
        plan = self.build_plan(ad, self.ring_variant(ad), "plan-crash-type")
        st_dir = self.tmp / "st-crash"
        r = ca.CampaignStageRunner(ad, "S1", ["ring"], st_dir)
        adir = st_dir / "attempts" / "ring-0"
        with self.assertRaises(TypeError):
            r.run_slot("ring", 0, plan=plan, key="ring", gate3_ticket=t, expected_gate3_ticket_sha256=t["ticket_sha256"],
                       now_utc=fixed_now(), env_snapshot=clean_env(), screen_obs=stable_screen(True), attempt_dir=None)
        self.assertFalse((adir / "raw_record.json").exists())
        self.assertTrue((adir / "slot_claim.json").is_file(), "slot claim persisted BEFORE collection")
        self.assertFalse(r.can_dispatch("ring", 0)[0], "interrupted/crashed preclaimed slot must not be runnable in memory")
        loaded = ca.CampaignStageRunner.load_state(st_dir / "runner_state.json", ad)
        self.assertFalse(loaded.can_dispatch("ring", 0)[0], "crashed slot must stay non-dispatchable after reload")


class TestB2InterruptionPreclaim(SafeC06BTest):
    def test_04_B2_keyboardinterrupt_collect_and_validate_never_recollect(self):
        t = make_ticket()
        # Case A: KeyboardInterrupt in collect
        ad_a = self.make_adapter(collect_fn=mock.MagicMock(side_effect=KeyboardInterrupt()))
        pa = self.build_plan(ad_a, self.ring_variant(ad_a), "plan-ki-a")
        ra = ca.CampaignStageRunner(ad_a, "S1", ["ring"], self.tmp / "st_ki_a")
        with self.assertRaises(KeyboardInterrupt):
            ra.run_slot("ring", 0, plan=pa, key="ring", gate3_ticket=t, expected_gate3_ticket_sha256=t["ticket_sha256"],
                        now_utc=fixed_now(), env_snapshot=clean_env(), screen_obs=stable_screen(True), attempt_dir=None)
        self.assertFalse(ra.can_dispatch("ring", 0)[0])
        ra2 = ca.CampaignStageRunner.load_state(ra.state_dir / "runner_state.json", ad_a)
        self.assertFalse(ra2.can_dispatch("ring", 0)[0])

        # Retry with a DIFFERENT caller attempt_dir -> refused before collect, never recollects
        retry_collect = mock.MagicMock()
        ad_a.collect_fn = retry_collect
        res = ra2.run_slot("ring", 0, plan=pa, key="ring", gate3_ticket=t, expected_gate3_ticket_sha256=t["ticket_sha256"],
                           now_utc=fixed_now(), env_snapshot=clean_env(), screen_obs=stable_screen(True),
                           attempt_dir=ra2.state_dir / "attempts/different-dir")
        self.assertFalse(res["dispatched"])
        self.assertEqual(retry_collect.call_count, 0)
        # Retry with canonical dir (attempt_dir=None) also refuses (already preclaimed)
        res2 = ra2.run_slot("ring", 0, plan=pa, key="ring", gate3_ticket=t, expected_gate3_ticket_sha256=t["ticket_sha256"],
                            now_utc=fixed_now(), env_snapshot=clean_env(), screen_obs=stable_screen(True), attempt_dir=None)
        self.assertFalse(res2["dispatched"])
        self.assertEqual(retry_collect.call_count, 0)

        # Case B: KeyboardInterrupt in validate_fn AFTER raw saved -> no recollection on reload
        calls_b = mock.MagicMock()
        ad_b = self.make_adapter(collect_fn=None)
        pb = self.build_plan(ad_b, self.ring_variant(ad_b), "plan-ki-b")
        def sim_collect(j, p, sb):
            calls_b(j, p, sb)
            return make_simulated_row(p, "ring", sb.name if sb else "temporary-directory", ad_b.env_context["binary_sha256"])
        ad_b.collect_fn = sim_collect
        def ki_val(plan, key, row):
            raise KeyboardInterrupt()
        ad_b.validate_fn = ki_val
        rb = ca.CampaignStageRunner(ad_b, "S1", ["ring"], self.tmp / "st_ki_b")
        with self.assertRaises(KeyboardInterrupt):
            rb.run_slot("ring", 0, plan=pb, key="ring", gate3_ticket=t, expected_gate3_ticket_sha256=t["ticket_sha256"],
                        now_utc=fixed_now(), env_snapshot=clean_env(), screen_obs=stable_screen(True), attempt_dir=None)
        raw_file = rb.state_dir / "attempts" / "ring-0" / "raw_record.json"
        self.assertTrue(raw_file.is_file())
        raw_bytes_before = raw_file.read_bytes()
        self.assertEqual(len(rb.guard.ledger.records), 0)

        ad_b.validate_fn = lambda plan, key, row: v3_runs.validate_record(plan, key, row)
        rb2 = ca.CampaignStageRunner.load_state(rb.state_dir / "runner_state.json", ad_b)
        # Alternate dir retry raises/refuses without recollect
        alt = rb2.run_slot("ring", 0, plan=pb, key="ring", gate3_ticket=t, expected_gate3_ticket_sha256=t["ticket_sha256"],
                           now_utc=fixed_now(), env_snapshot=clean_env(), screen_obs=stable_screen(True),
                           attempt_dir=rb2.state_dir / "attempts/raw-dir2")
        self.assertFalse(alt["dispatched"])
        canon = rb2.run_slot("ring", 0, plan=pb, key="ring", gate3_ticket=t, expected_gate3_ticket_sha256=t["ticket_sha256"],
                             now_utc=fixed_now(), env_snapshot=clean_env(), screen_obs=stable_screen(True), attempt_dir=None)
        self.assertFalse(canon["dispatched"])
        self.assertEqual(calls_b.call_count, 1, "collector called ONCE across crash + 2 retry attempts")
        self.assertEqual(raw_file.read_bytes(), raw_bytes_before, "interrupted raw row preserved byte-identical")


class TestB3PinsCompilerAndCommands(SafeC06BTest):
    def test_05_B3_compiler_pin_compiled_c_absolute_command_passes_validate(self):
        meta_c = json.loads((REPO / "implementations/c/meta.json").read_text(encoding="utf-8-sig"))
        shas = {"gcc": "4" * 64}
        ad = self.make_adapter(ctx=self.env_ctx(verified={"gcc": "13.2.0"}, shas=shas))
        run = ca.select_run_argv_from_meta(meta_c)
        build = ca.select_build_argv_from_meta(meta_c)
        self.assertEqual(run, ["calc.exe"])
        self.assertEqual(build[0], "gcc")
        v = ca.build_guarded_variant(
            {"language": "c", "id": "c", "kind": "reference", "run": run, "build": build},
            pins={"gcc": "13.2.0"}, expect_persistent=False, environment_digest=ad.environment_digest,
        )
        self.assertEqual(v.get("compiler"), "gcc")
        self.assertNotIn("runtime", v, "path-resolving calc.exe must NOT force runtime='calc.exe'")

        plan = self.build_plan(ad, v, "plan-c-compiler-pin")
        bfolder = self.tmp / "c_art"
        bfolder.mkdir()
        (bfolder / "calc.exe").write_bytes(b"MZ dummy inert artifact never executed")
        picked = bench.pick_command(plan["inputs"]["c"]["meta"]["run"], bfolder)  # pure path resolution only
        self.assertIsNotNone(picked)
        self.assertTrue(Path(picked[0]).is_absolute())

        row = make_simulated_row(plan, "c", "temporary-directory", shas, persistent="unsupported", command=picked)
        ad.collect_fn = mock.MagicMock(return_value=row)
        r = ca.CampaignStageRunner(ad, "S1", ["c"], self.tmp / "st_c_ok")
        res = self.run_ok_slot(r, "c", 0, plan, "c", row)
        self.assertTrue(res["outcome"]["validate_ok"], res["outcome"])
        self.assertTrue(res["session_passed"], res["outcome"])
        self.assertNotIn("c", r.guard.failed_slugs, "compiler pin variant must not burn C slug via unbound executable")

        # Direct frozen runs.validate_record also passes
        v3_runs.validate_record(plan, "c", row)

    def test_06_B3_multipin_roles_and_unsupported_fail_closed_and_powershell_4part(self):
        ad = self.make_adapter()
        # Compiler pin on non-build variant -> fail closed PreflightError
        with self.assertRaises(ca.PreflightError):
            ca.build_guarded_variant(
                {"language": "javascript", "id": "javascript", "kind": "reference", "run": ["node", "calc.js"]},
                pins={"gcc": "13.2.0"}, expect_persistent=False, environment_digest=ad.environment_digest, compiler="gcc",
            )
        # Unsupported non-build multi-pin (node + gcc on non-build) -> fail closed, never silently dropped
        with self.assertRaises(ca.PreflightError):
            ca.build_guarded_variant(
                {"language": "javascript", "id": "javascript", "kind": "reference", "run": ["node", "calc.js"]},
                pins={"node": "22.18.0", "gcc": "13.2.0"}, expect_persistent=False, environment_digest=ad.environment_digest,
            )
        # Explicit runtime label mismatch with path-resolving calc.exe -> fail closed
        with self.assertRaises(ca.PreflightError):
            ca.build_guarded_variant(
                {"language": "c", "id": "c", "kind": "reference", "run": ["calc.exe"], "build": ["gcc", "-O2", "calc.c", "-o", "calc", "-lm"]},
                pins={"calc.exe": "13.2.0"}, expect_persistent=False, environment_digest=ad.environment_digest,
            )
        # Supported 2-pin runtime+compiler build variant where run[0] is bare token (e.g. node running wrapper script with compiler step)
        v_two = ca.build_guarded_variant(
            {"language": "javascript", "id": "javascript", "kind": "reference", "run": ["node", "calc.js"],
             "build": ["gcc", "-O2", "helper.c", "-o", "helper", "-lm"]},
            pins={"node": "22.18.0", "gcc": "13.2.0"}, expect_persistent=False, environment_digest=ad.environment_digest,
            compiler="gcc", runtime="node",
        )
        self.assertEqual(v_two.get("runtime"), "node")
        self.assertEqual(v_two.get("compiler"), "gcc")
        self.assertEqual(set(v_two["pins"]), {"node", "gcc"})

        # PowerShell 4-part version remains unrepresentable in frozen runs.tool_version -> fail closed (never fake truncation)
        catalog = json.loads((REPO / "tools/v36/toolchain/catalog.json").read_text(encoding="utf-8"))
        import re as _re
        m = _re.search(catalog["tools"]["powershell"]["version_pattern"], "5.1.22621.4249")
        self.assertIsNotNone(m)
        with self.assertRaises(ca.PreflightError):
            ca.fixed_point_pin("5.1.22621.4249", "powershell")


class TestB4MandatoryBinaryVerification(SafeC06BTest):
    def test_07_B4_verify_binary_mandatory_prebuild_and_prerun_order_and_hashes_bound(self):
        with self.assertRaises(ValueError):
            ca.GuardedSandbox(row_versions={"gcc": "13.2.0"}, expected_binary_sha256={"gcc": "4" * 64}, verify_binary_fn=None)

        shas = {"gcc": "4" * 64, "c_bin": "5" * 64}
        events = []
        verify_responses = {
            "pre_build": dict(shas),
            "pre_run": dict(shas),
        }
        def verify_fn(phase, rt, record):
            events.append(f"VERIFY_{phase}")
            return dict(verify_responses[phase])

        class FakeBuildProc:
            def __enter__(self):
                events.append("BUILD_ENTER")
                return self

            def __exit__(self, *a):
                return False

            def finish(self, *a):
                events.append("BUILD_EXECUTED")
                return {"ms": 5.0, "code": 0, "reason": None, "stdout": "ok", "stderr": ""}

        sb = ca.GuardedSandbox(row_versions={"gcc": "13.2.0"}, expected_binary_sha256=shas,
                               verify_binary_fn=verify_fn, pick_command_fn=lambda m, f: [str(self.tmp / "calc.exe")])
        variant = {"language": "c", "id": "c", "kind": "reference", "run": ["calc.exe"],
                   "build": ["gcc", "-O2", "c.c", "-o", "calc.exe"], "compiler": "gcc", "pins": {"gcc": "13.2.0"}}
        RT = sb.factory(variant)
        rt = RT.__new__(RT)
        rt.meta = {"slug": "c", "run": [variant["run"]], "build": [variant["build"]]}
        rt.build = list(variant["build"])
        rt.folder = self.tmp
        rt.builder = {}
        rt.build_timeout = 120
        rt.limit = 1048576
        rt.process = lambda *a, **kw: FakeBuildProc()
        rec = {"runs": {}, "builds": {}}
        rt.prepare(rec)

        self.assertEqual(events[0], "VERIFY_pre_build")
        self.assertLess(events.index("VERIFY_pre_build"), events.index("BUILD_EXECUTED"))
        self.assertLess(events.index("BUILD_EXECUTED"), events.index("VERIFY_pre_run"))
        self.assertEqual(rt.argv, [str(self.tmp / "calc.exe")])
        self.assertEqual(rec["binary_hashes_verified"], shas, "verified binary hashes recorded into row record")

        # Pre-build verifier raises on tampered compiler -> ZERO builds executed
        events.clear()
        def bad_pre_build(phase, r, rec_):
            events.append(f"VERIFY_{phase}")
            if phase == "pre_build":
                raise ValueError("compiler sha256 mismatch")
            return dict(shas)
        sb_bad = ca.GuardedSandbox(row_versions={"gcc": "13.2.0"}, expected_binary_sha256=shas,
                                   verify_binary_fn=bad_pre_build, pick_command_fn=lambda m, f: ["calc.exe"])
        RTb = sb_bad.factory(variant)
        rtb = RTb.__new__(RTb)
        rtb.meta, rtb.build, rtb.folder, rtb.builder = rt.meta, rt.build, self.tmp, {}
        rtb.build_timeout, rtb.limit = 120, 1048576
        rtb.process = lambda *a, **kw: FakeBuildProc()
        with self.assertRaises(ValueError):
            rtb.prepare({"runs": {}, "builds": {}})
        self.assertNotIn("BUILD_EXECUTED", events)

        # Provenance_ok rejects self-reported versions with missing/mismatched verified binary hashes
        ad = self.make_adapter(ctx=self.env_ctx(verified={"ring": "1.28.0"}, shas={"ring": "1" * 64}))
        plan = self.build_plan(ad, self.ring_variant(ad), "plan-b4-prov")
        ticket = make_ticket()
        for mod in ("omit", "wrong"):
            row = make_simulated_row(plan, "ring", "temporary-directory", {"ring": "1" * 64}, omit_binary_hashes=(mod == "omit"))
            if mod == "wrong":
                row["binary_hashes_verified"] = {"ring": "9" * 64}
            ad.collect_fn = mock.MagicMock(return_value=row)
            r = ca.CampaignStageRunner(ad, "S1", ["ring"], self.tmp / f"st_prov_{mod}")
            res = self.run_ok_slot(r, "ring", 0, plan, "ring", row)
            self.assertFalse(res["outcome"]["provenance_ok"])
            self.assertFalse(res["session_passed"])
            self.assertIn("ring", r.guard.failed_slugs)

        # Live adapter rejects sandbox whose verify_binary_fn was cleared to None (defense in depth)
        sb_bad.verify_binary_fn = None
        with self.assertRaises(ValueError):
            self.make_adapter(allow_live=True, sandbox=sb_bad)


class TestCalibrationTicketAndWholeBatchRebol(SafeC06BTest):
    def test_08_calibration_ref_required_and_bound(self):
        ad = self.make_adapter()
        v = self.ring_variant(ad)
        with self.assertRaises(ca.PreflightError):
            ad.build_plan(v, "p-nocal", calibration_ref=None)
        with self.assertRaises(ca.PreflightError):
            ad.build_plan(v, "p-badcal", calibration_ref="not-a-hash")
        p = self.build_plan(ad, v, "p-cal", cal="c" * 64)
        self.assertEqual(p["recipe"]["calibration_ref"], "c" * 64)
        self.assertEqual(p["measurement"]["calibration_ref"], "c" * 64)
        # calibration_ref flows into frozen measurement.settings (inside frozen validation35 cohort via plan measurement)
        self.assertIn("measurement", p)

        # run_slot refuses hand-crafted plan lacking valid calibration_ref before collect
        bad_p = copy.deepcopy(p)
        bad_p["recipe"]["calibration_ref"] = None
        bad_p["measurement"]["calibration_ref"] = None
        ticket = make_ticket()
        collect_m = mock.MagicMock()
        ad.collect_fn = collect_m
        r = ca.CampaignStageRunner(ad, "S1", ["ring"], self.tmp / "st_calref")
        with self.assertRaises(ca.PreflightError):
            r.run_slot("ring", 0, plan=bad_p, key="ring", gate3_ticket=ticket, expected_gate3_ticket_sha256=ticket["ticket_sha256"],
                       now_utc=fixed_now(), env_snapshot=clean_env(), screen_obs=stable_screen(True), attempt_dir=None)
        self.assertEqual(collect_m.call_count, 0)

    def test_09_ticket_policy_and_window_binding_and_ticket_uniqueness(self):
        t = make_ticket()
        # Wrong policy in ticket with recomputed self-hash + pre-pinned expected sha -> refused (policy check independent of pin)
        t_wrong_pol = make_ticket(policy_sha="b" * 64)
        ad = self.make_adapter(collect_fn=mock.MagicMock())
        p = self.build_plan(ad, self.ring_variant(ad), "p-ticket")
        cases = [
            (t_wrong_pol, t_wrong_pol["ticket_sha256"], fixed_now()),  # policy mismatch
            (make_ticket(start="2000-01-01T00:00:00Z", end="2000-01-01T01:00:00Z"), None, fixed_now()),  # expired window
            (make_ticket(start="2028-01-01T00:00:00Z", end="2028-01-01T02:00:00Z"), None, fixed_now()),  # future window
            (make_ticket(start="2027-01-01T02:00:00Z", end="2027-01-01T01:00:00Z"), None, fixed_now()),  # inverted window
            (t, t["ticket_sha256"], None),  # missing now_utc fails closed
        ]
        # fill expected sha for window tickets
        resolved_cases = []
        for tk, exp_sha, now_s in cases:
            resolved_cases.append((tk, exp_sha if exp_sha is not None else tk["ticket_sha256"], now_s))

        for idx, (tk, exp_sha, now_s) in enumerate(resolved_cases):
            with self.subTest(case=idx):
                ad.collect_fn.reset_mock()
                st = self.tmp / f"st-tk-{idx}"
                r = ca.CampaignStageRunner(ad, "S1", ["ring"], st)
                with self.assertRaises(mg.Gate3AuthorizationError):
                    r.run_slot("ring", 0, plan=p, key="ring", gate3_ticket=tk, expected_gate3_ticket_sha256=exp_sha,
                               now_utc=now_s, env_snapshot=clean_env(), screen_obs=stable_screen(True), attempt_dir=None)
                self.assertEqual(ad.collect_fn.call_count, 0)

        # Valid ticket runs once; second slot with a different ticket hash refused (one ticket bound per stage/cohort)
        row = make_simulated_row(p, "ring", "temporary-directory", ad.env_context["binary_sha256"])
        ad.collect_fn = mock.MagicMock(return_value=row)
        r = ca.CampaignStageRunner(ad, "S1", ["ring"], self.tmp / "st-tk-valid")
        ok = r.run_slot("ring", 0, plan=p, key="ring", gate3_ticket=t, expected_gate3_ticket_sha256=t["ticket_sha256"],
                        now_utc=fixed_now(), env_snapshot=clean_env(), screen_obs=stable_screen(True), attempt_dir=None)
        self.assertTrue(ok["dispatched"])
        t_other = make_ticket(prereg_sha="d" * 64)
        with self.assertRaises(mg.Gate3AuthorizationError):
            r.run_slot("ring", 2, plan=p, key="ring", gate3_ticket=t_other, expected_gate3_ticket_sha256=t_other["ticket_sha256"],
                       now_utc=fixed_now(), env_snapshot=clean_env(), screen_obs=stable_screen(True), attempt_dir=None)
        self.assertEqual(ad.collect_fn.call_count, 1)

    def test_10_whole_batch_rebol_and_dict_keys_excluded(self):
        self.assertTrue(ca.is_rebol_target({"rebol": "3.0.0"}))
        with self.assertRaises(ca.RebolExcludedError):
            self.make_adapter(ctx=self.env_ctx(verified={"rebol": "3.0.0"}, shas={"rebol": "2" * 64}))

        res_m, hash_m, probe_m = mock.MagicMock(return_value="ring.exe"), mock.MagicMock(return_value="1" * 64), mock.MagicMock()
        with self.assertRaises(ca.RebolExcludedError):
            ca.preflight_tools(
                {"ring": {"expected_sha256": "1" * 64}, "rebol": {"expected_sha256": "1" * 64}},
                res_m, hash_m, probe_m,
            )
        self.assertEqual(res_m.call_count + hash_m.call_count + probe_m.call_count, 0, "whole-batch REBOL check before ANY tool callable")

        with self.assertRaises(ca.RebolExcludedError):
            ca.CampaignStageRunner(self.make_adapter(), "S1", ["ring", "rebol"], self.tmp / "st_reb_assigned")


class TestB5B6CustodyFramesAndPlanUniqueness(SafeC06BTest):
    def test_11_B5_canonical_slot_dirs_and_no_cross_slot_aliasing_or_metadata_overwrite(self):
        ad = self.make_adapter(collect_fn=None)
        p0 = self.build_plan(ad, self.ring_variant(ad), "plan-dir-0")
        p2 = self.build_plan(ad, self.ring_variant(ad), "plan-dir-2")
        r = ca.CampaignStageRunner(ad, "S1", ["ring"], self.tmp / "st_alias_fix")
        row0 = make_simulated_row(p0, "ring", "temporary-directory", ad.env_context["binary_sha256"], tag="raw0")

        res1 = self.run_ok_slot(r, "ring", 0, p0, "ring", row0)
        self.assertTrue(res1["dispatched"])
        canon0 = r.state_dir / "attempts" / "ring-0"
        self.assertEqual(Path(res1["raw_path"]), canon0 / "raw_record.json")
        meta_bytes_before = (canon0 / "attempt_meta.json").read_bytes()
        plan_bytes_before = (canon0 / "plan.json").read_bytes()

        # Offset 2 tries to pass offset 0's directory explicitly -> refused BEFORE collect (even non-canonical dir refused)
        m2 = mock.MagicMock(return_value=row0)
        ad.collect_fn = m2
        with self.assertRaises(ca.AdapterRefusalError):
            r.run_slot("ring", 2, plan=p2, key="ring", gate3_ticket=make_ticket(),
                       expected_gate3_ticket_sha256=make_ticket()["ticket_sha256"],
                       now_utc=fixed_now(), env_snapshot=clean_env(), screen_obs=stable_screen(True), attempt_dir=canon0)
        self.assertEqual(m2.call_count, 0)
        self.assertEqual(len(r.guard.ledger.records), 1)
        self.assertEqual((canon0 / "attempt_meta.json").read_bytes(), meta_bytes_before)
        self.assertEqual((canon0 / "plan.json").read_bytes(), plan_bytes_before)

        # Normal canonical run for offset 2 in its OWN dir succeeds with different raw sha
        row2 = make_simulated_row(p2, "ring", "temporary-directory", ad.env_context["binary_sha256"], tag="raw2")
        res2 = self.run_ok_slot(r, "ring", 2, p2, "ring", row2)
        self.assertTrue(res2["dispatched"])
        self.assertNotEqual(res1["raw_sha256"], res2["raw_sha256"])
        self.assertEqual(len(r.guard.ledger.records), 2)

    def test_12_B6_real_frames_layout_and_frames_derived_grading_no_mocks(self):
        ad = self.make_adapter(collect_fn=None)
        r = ca.CampaignStageRunner(ad, "S1", ["ring"], self.tmp / "st_frames")
        for off in (0, 2, 4):
            p = self.build_plan(ad, self.ring_variant(ad), f"plan-unique-{off}")
            row = make_simulated_row(p, "ring", "temporary-directory", ad.env_context["binary_sha256"], tag=f"t{off}")
            res = self.run_ok_slot(r, "ring", off, p, "ring", row)
            self.assertTrue(res["session_passed"], res)
            adir = Path(res["raw_path"]).parent
            # Real frozen runs.frames on disk WITHOUT any mock
            frames = list(v3_runs.frames(adir))
            self.assertEqual(len(frames), 1)
            fp, fk, frow, fend, ftok = frames[0]
            self.assertEqual(fp["id"], f"plan-unique-{off}")
            self.assertEqual(ftok, ar.digest(fp))
            self.assertEqual(frow, json.loads((adir / "raw_record.json").read_text(encoding="utf-8")))
            # Real frozen validation35.extract on disk WITHOUT any mock
            ext = list(validation35.extract(adir))
            self.assertEqual(len(ext), 1)
            self.assertTrue(ext[0][1]["valid"] and ext[0][1]["clock"])

        g = ad.grade_language("ring", "S1", "warm_e2e_ms", r)
        self.assertEqual(g["status"], "Stable", g)
        self.assertFalse(g["publish"])
        self.assertEqual(g["policy_sha256"], POLICY)

        # Nonpersistent expected -> Unsupported persistent_ms + Stable warm via real frames/extract
        ad_np = self.make_adapter(collect_fn=None)
        r_np = ca.CampaignStageRunner(ad_np, "S1", ["ring"], self.tmp / "st_frames_np")
        for off in (0, 2, 4):
            p = self.build_plan(ad_np, self.ring_variant(ad_np, psupp=False), f"plan-np-{off}")
            row = make_simulated_row(p, "ring", "temporary-directory", ad_np.env_context["binary_sha256"], persistent="unsupported")
            self.assertTrue(self.run_ok_slot(r_np, "ring", off, p, "ring", row)["session_passed"])
        self.assertEqual(ad_np.grade_language("ring", "S1", "persistent_ms", r_np)["status"], "Unsupported")
        self.assertEqual(ad_np.grade_language("ring", "S1", "warm_e2e_ms", r_np)["status"], "Stable")

    def test_13_B6_forged_ledger_entry_or_tampered_raw_refused_before_grade(self):
        ad = self.make_adapter(collect_fn=None)
        r_ring = ca.CampaignStageRunner(ad, "S1", ["ring"], self.tmp / "st_ring")
        for off in (0, 2, 4):
            p = self.build_plan(ad, self.ring_variant(ad), f"pr-{off}")
            self.run_ok_slot(r_ring, "ring", off, p, "ring", make_simulated_row(p, "ring", "temporary-directory", ad.env_context["binary_sha256"], tag=f"r{off}"))

        # Build separate Lua slots via runner for lua (real lua meta via build_plan)
        ad_lua = self.make_adapter(collect_fn=None, ctx=self.env_ctx(verified={"lua": "5.4.7"}, shas={"lua": "5" * 64}))
        v_lua = ca.build_guarded_variant({"language": "lua", "id": "lua", "kind": "reference", "run": ["lua", "calc.lua"]},
                                         pins={"lua": "5.4.7"}, expect_persistent=True, environment_digest=ad_lua.environment_digest)
        r_lua = ca.CampaignStageRunner(ad_lua, "S1", ["lua"], self.tmp / "st_lua")
        lua_rows = []
        for off in (0, 2, 4):
            pl = self.build_plan(ad_lua, v_lua, f"pl-{off}")
            rl = make_simulated_row(pl, "lua", "temporary-directory", ad_lua.env_context["binary_sha256"], versions={"lua": "5.4.7"}, tag=f"l{off}")
            lua_rows.append(self.run_ok_slot(r_lua, "lua", off, pl, "lua", rl))

        # Forge ledger entry in ring runner pointing to lua's custodied attempt dir (with valid AttemptLedger hash via append)
        lua_adir = Path(lua_rows[0]["raw_path"]).parent
        fake_outcome = dict(lua_rows[0]["outcome"])
        fake_outcome["plan_id"] = "pr-0-forged"
        fake_outcome["plan_sha256"] = "9" * 64
        fake_outcome["attempt_dir"] = str(lua_adir)
        r_ring.guard.ledger.append(dict(fake_outcome, slug="ring", offset=0, stage="S1", attempt_id="forged-ring-entry"))

        with mock.patch.object(validation35, "grade", side_effect=AssertionError("grade must not be called on forged attribution")) as gm:
            with self.assertRaises(ca.CohortMismatchError):
                ad.grade_language("ring", "S1", "warm_e2e_ms", r_ring)
        self.assertEqual(gm.call_count, 0)

        # Tamper raw_record.json on disk after clean run -> sha mismatch vs ledger -> refused before grade
        tamper_ad = self.make_adapter(collect_fn=None)
        r_t = ca.CampaignStageRunner(tamper_ad, "S1", ["ring"], self.tmp / "st_tamper_g")
        for off in (0, 2, 4):
            p = self.build_plan(tamper_ad, self.ring_variant(tamper_ad), f"pt-{off}")
            self.run_ok_slot(r_t, "ring", off, p, "ring", make_simulated_row(p, "ring", "temporary-directory", tamper_ad.env_context["binary_sha256"], tag=f"t{off}"))
        victim_raw = r_t.state_dir / "attempts" / "ring-0" / "raw_record.json"
        victim_raw.write_bytes(b'{"tampered": true}')
        with mock.patch.object(validation35, "grade", side_effect=AssertionError("grade must not run on tampered raw")) as gm2:
            with self.assertRaises((ca.CohortMismatchError, mg.CustodyError)):
                tamper_ad.grade_language("ring", "S1", "warm_e2e_ms", r_t)
        self.assertEqual(gm2.call_count, 0)

        # Cross-runner wrong slug runner (passing lua runner into ring grade) -> cannot yield Stable for ring
        with self.assertRaises(ca.AdapterRefusalError):
            ad.grade_language("ring", "S1", "warm_e2e_ms", r_lua)

    def test_14_B6_unique_plan_id_enforced_across_slots_and_after_reload(self):
        ad = self.make_adapter(collect_fn=None)
        shared_id = "shared-plan-id"
        p0 = self.build_plan(ad, self.ring_variant(ad), shared_id)
        p2 = self.build_plan(ad, self.ring_variant(ad), shared_id)
        r = ca.CampaignStageRunner(ad, "S1", ["ring"], self.tmp / "st_planid")
        row0 = make_simulated_row(p0, "ring", "temporary-directory", ad.env_context["binary_sha256"])
        self.assertTrue(self.run_ok_slot(r, "ring", 0, p0, "ring", row0)["session_passed"])

        # Same plan['id'] on a different slot refused BEFORE preclaim/collect (slot not burned)
        spy = mock.MagicMock()
        ad.collect_fn = spy
        with self.assertRaises(ca.AdapterRefusalError):
            r.run_slot("ring", 2, plan=p2, key="ring", gate3_ticket=make_ticket(), expected_gate3_ticket_sha256=make_ticket()["ticket_sha256"],
                       now_utc=fixed_now(), env_snapshot=clean_env(), screen_obs=stable_screen(True), attempt_dir=None)
        self.assertEqual(spy.call_count, 0)
        self.assertTrue(r.guard.should_run("ring", 2)[0], "duplicate-plan-id config refusal must not burn slot")

        # Persisted used_plan_ids also blocks after reload
        loaded = ca.CampaignStageRunner.load_state(r.state_dir / "runner_state.json", ad)
        with self.assertRaises(ca.AdapterRefusalError):
            loaded.run_slot("ring", 2, plan=p2, key="ring", gate3_ticket=make_ticket(), expected_gate3_ticket_sha256=make_ticket()["ticket_sha256"],
                            now_utc=fixed_now(), env_snapshot=clean_env(), screen_obs=stable_screen(True), attempt_dir=None)
        self.assertEqual(spy.call_count, 0)

        # With fresh unique plan['id'], slot 2 succeeds cleanly
        p2u = self.build_plan(ad, self.ring_variant(ad), "unique-plan-2")
        row2 = make_simulated_row(p2u, "ring", "temporary-directory", ad.env_context["binary_sha256"], tag="u2")
        self.assertTrue(self.run_ok_slot(loaded, "ring", 2, p2u, "ring", row2)["session_passed"])
        self.assertEqual(spy.call_count, 0, "only run_ok_slot injected collect called; stale spy still 0")


class TestB7HaltReleasesAndFiveMetas(SafeC06BTest):
    def test_15_B7_no_second_halt_while_halted_and_independent_per_halt_and_batch_releases(self):
        ad = self.make_adapter(collect_fn=None)
        p = self.build_plan(ad, self.ring_variant(ad), "plan-throttle-halt")
        row_hot = make_simulated_row(p, "ring", "temporary-directory", ad.env_context["binary_sha256"])
        row_hot["throttled"] = 1
        r = ca.CampaignStageRunner(ad, "S1", ["ring", "other"], self.tmp / "st_dual_halt")
        r1 = self.run_ok_slot(r, "ring", 0, p, "ring", row_hot)
        self.assertTrue(r1["halted"])
        guard_hid = r.guard.halt_flag["halt_id"]
        self.assertIsNone(r.halt_flag)

        # Ordering fix: calling run_slot while guard-halted with hot env does NOT create second adapter halt
        hot_env = clean_env(cpu_window_samples=[50.0, 60.0, 55.0], settle_used=True)
        r_no_new = r.run_slot("ring", 2, plan=p, key="ring", gate3_ticket=make_ticket(), expected_gate3_ticket_sha256=make_ticket()["ticket_sha256"],
                              now_utc=fixed_now(), env_snapshot=hot_env, screen_obs=stable_screen(True), attempt_dir=None)
        self.assertFalse(r_no_new["dispatched"])
        self.assertIsNone(r.halt_flag, "while already halted, env gate must not create second adapter halt")

        # Simulate legacy persisted dual-halt state (two distinct halt_ids) for release compatibility
        r.halt_flag = {"halt_id": "e" * 32, "stage": "S1", "reason": "legacy env halt", "operator_decision_required": True}
        r.save_state()
        loaded = ca.CampaignStageRunner.load_state(r.state_dir / "runner_state.json", ad)
        env_hid = loaded.halt_flag["halt_id"]
        self.assertNotEqual(guard_hid, env_hid)

        # Bogus release changes nothing
        bad_rel = mg.make_operator_release("0" * 32, "bogus", "owner", "2027-01-01T03:00:00Z")
        self.assertFalse(loaded.release(bad_rel))
        self.assertTrue(loaded._is_halted())

        # Independent release of guard halt only -> guard cleared, env halt still active, reload consistent
        rel_guard = mg.make_operator_release(guard_hid, "release throttle halt", "owner", "2027-01-01T03:00:00Z")
        self.assertTrue(loaded.release(rel_guard))
        self.assertIsNone(loaded.guard.halt_flag)
        self.assertIsNotNone(loaded.halt_flag)
        loaded2 = ca.CampaignStageRunner.load_state(loaded.state_dir / "runner_state.json", ad)
        self.assertTrue(loaded2._is_halted())
        self.assertFalse(loaded2.can_dispatch("other", 0)[0])

        # Independent release of adapter env halt -> all halts cleared; failed slug stays failed
        rel_env = mg.make_operator_release(env_hid, "release env halt", "owner", "2027-01-01T03:00:00Z")
        self.assertTrue(loaded2.release(rel_env))
        self.assertFalse(loaded2._is_halted())
        self.assertTrue(loaded2.can_dispatch("other", 0)[0])
        self.assertFalse(loaded2.can_dispatch("ring", 0)[0])

        # Batch release of two halts via list argument also supported all-or-nothing
        r_b = ca.CampaignStageRunner(ad, "S1", ["a", "b"], self.tmp / "st_batch_rel")
        r_b.halt_flag = {"halt_id": "1" * 32, "stage": "S1", "reason": "h1"}
        r_b.guard.halt_flag = {"halt_id": "2" * 32, "stage": "S1", "reason": "h2"}
        r_b.guard.halted = True
        r_b.save_state()
        lb = ca.CampaignStageRunner.load_state(r_b.state_dir / "runner_state.json", ad)
        r1_rel = mg.make_operator_release("1" * 32, "ok1", "owner", "2027-01-01T04:00:00Z")
        r2_rel = mg.make_operator_release("2" * 32, "ok2", "owner", "2027-01-01T04:00:00Z")
        # Batch with one bogus member must be all-or-nothing False
        self.assertFalse(lb.release([r1_rel, bad_rel]))
        self.assertTrue(lb._is_halted())
        self.assertTrue(lb.release([r1_rel, r2_rel]))
        self.assertFalse(lb._is_halted())

    def test_16_default_off_and_optin_real_runs_collect_to_mocked_measure(self):
        t = make_ticket()
        # Default off even with valid ticket and clean gates
        ad_def = self.make_adapter(collect_fn=None, allow_live=False)
        p_def = self.build_plan(ad_def, self.ring_variant(ad_def), "plan-def-off")
        r_def = ca.CampaignStageRunner(ad_def, "S1", ["ring"], self.tmp / "st_def_off")
        with self.assertRaises(ca.LiveCollectionDisabledError):
            r_def.run_slot("ring", 0, plan=p_def, key="ring", gate3_ticket=t, expected_gate3_ticket_sha256=t["ticket_sha256"],
                           now_utc=fixed_now(), env_snapshot=clean_env(), screen_obs=stable_screen(True), attempt_dir=None)
        self.assertEqual(self.measure_m.call_count, 0)

        # Live opt-in plumbing: REAL runs.collect runs, but engine.measure is replaced by a pure MagicMock
        sb = self.make_sandbox()  # has valid verify_fn + expected_binary_sha256
        ad_live = self.make_adapter(allow_live=True, sandbox=sb, collect_fn=None)
        self.assertIsNotNone(ad_live.collect_fn)
        p_live = self.build_plan(ad_live, self.ring_variant(ad_live), "plan-live-optin")
        synth_row = make_simulated_row(p_live, "ring", "temporary-directory", ad_live.env_context["binary_sha256"])

        with mock.patch("benchmarks.v2.engine.measure", return_value=synth_row) as measure_mock, \
             mock.patch.object(v3_runs, "calibration", return_value={"monotone": True, "resolution_ns": 100.0, "min_tick_ns": 1000.0, "overhead_ns": 100.0}), \
             mock.patch.object(v3_runs, "thermal_counter", return_value=None), \
             mock.patch.object(v3_runs, "throttle", return_value=None):
            r_live = ca.CampaignStageRunner(ad_live, "S1", ["ring"], self.tmp / "st_live_optin")
            res = r_live.run_slot("ring", 0, plan=p_live, key="ring", gate3_ticket=t, expected_gate3_ticket_sha256=t["ticket_sha256"],
                                  now_utc=fixed_now(), env_snapshot=clean_env(), screen_obs=stable_screen(True), attempt_dir=None)
            self.assertEqual(measure_mock.call_count, 1, "real runs.collect should call injected engine.measure mock once")
            # Verify runs.collect passed our GuardedSandbox Runtime factory into measure
            self.assertIn("runtime", measure_mock.call_args.kwargs)
        self.assertTrue(res["dispatched"] and res["session_passed"], res)

        # Bad ticket on live adapter -> runs.collect never called
        with mock.patch.object(v3_runs, "collect", side_effect=AssertionError("runs.collect must not run on bad ticket")) as rc_m:
            with self.assertRaises(mg.Gate3AuthorizationError):
                r_live.run_slot("ring", 2, plan=p_live, key="ring", gate3_ticket=None, expected_gate3_ticket_sha256=t["ticket_sha256"],
                                now_utc=fixed_now(), env_snapshot=clean_env(), screen_obs=stable_screen(True), attempt_dir=None)
        self.assertEqual(rc_m.call_count, 0)


class TestFiveRealMetasMockedEndToEnd(SafeC06BTest):
    def test_17_five_real_metas_plumbing_never_claimed_as_genuine(self):
        candidate_specs = [
            ("ring", "ring", "1.28.0"),
            ("umka", "umka", "2.0"),
            ("lua", "lua", "5.4.7"),
            ("javascript", "node", "22.18.0"),
            ("c", "gcc", "13.2.0"),
        ]
        summary = {
            "five_real_metas_tested_offline": True,
            "simulated_rows_used_for_offline_plumbing": 0,
            "genuine_live_measurements_taken": 0,
            "genuine_candidates_declared_timing_ready": 0,
            "per_slug": {},
        }
        digests = set()
        for slug, tool_tok, ver in candidate_specs:
            with self.subTest(slug=slug):
                meta = json.loads((REPO / "implementations" / slug / "meta.json").read_text(encoding="utf-8-sig"))
                self.assertEqual(meta["slug"], slug)
                ca.assert_not_rebol(slug)

                sha = hashlib.sha256(f"mock-binary-{slug}".encode()).hexdigest()
                pre = ca.preflight_tools(
                    {tool_tok: {"expected_sha256": sha, "expected_version": ver}},
                    resolve_fn=mock.MagicMock(return_value=f"C:/mocked_toolchains/{tool_tok}.exe"),
                    hash_fn=mock.MagicMock(return_value=sha),
                    probe_fn=mock.MagicMock(return_value={"status": "passed", "version": ver, "command": [tool_tok, "--version"]}),
                )
                pin = pre[tool_tok]["pin"]
                self.assertIsNotNone(pin)

                run_argv = ca.select_run_argv_from_meta(meta)
                build_argv = ca.select_build_argv_from_meta(meta)
                base_v = {"language": slug, "id": slug, "kind": "reference", "run": run_argv}
                if build_argv is not None:
                    base_v["build"] = build_argv
                shas = {tool_tok: sha}
                ctx = self.env_ctx(verified={tool_tok: pin}, shas=shas)
                ad = self.make_adapter(collect_fn=None, ctx=ctx)
                v = ca.build_guarded_variant(base_v, pins={tool_tok: pin}, expect_persistent=True,
                                             environment_digest=ad.environment_digest)
                if slug == "c":
                    self.assertEqual(v.get("compiler"), "gcc")
                    self.assertNotIn("runtime", v)
                else:
                    self.assertEqual(v.get("runtime"), run_argv[0])
                digests.add(ad.environment_digest)

                r = ca.CampaignStageRunner(ad, "S1", [slug], self.tmp / f"st_five_{slug}")
                bfolder = self.tmp / f"bfolder_{slug}"
                bfolder.mkdir()
                if slug == "c":
                    (bfolder / "calc.exe").write_bytes(b"MZ simulated inert file")
                for off in (0, 2, 4):
                    p = self.build_plan(ad, v, f"plan-five-{slug}-{off}", cal=hashlib.sha256(f"cal-{slug}".encode()).hexdigest())
                    row = make_simulated_row(p, slug, "temporary-directory", shas, persistent="ok", tag=f"{slug}-{off}-sim")
                    if slug == "c":
                        picked = bench.pick_command(p["inputs"][slug]["meta"]["run"], bfolder)
                        row["command"] = picked
                        # build_command consistent with plan variant build
                        bcmd = list(v["build"])
                        row["build_command"] = bcmd
                        row["build_arguments"] = bcmd[1:]
                    res = self.run_ok_slot(r, slug, off, p, slug, row)
                    self.assertTrue(res["outcome"]["validate_ok"], (slug, off, res["outcome"]))
                    self.assertTrue(res["session_passed"], (slug, off, res["outcome"]))
                    summary["simulated_rows_used_for_offline_plumbing"] += 1
                g = ad.grade_language(slug, "S1", "warm_e2e_ms", r)
                self.assertEqual(g["status"], "Stable", (slug, g))
                summary["per_slug"][slug] = {
                    "real_meta_slug": meta["slug"], "builder_compiler": v.get("compiler"), "builder_runtime": v.get("runtime"),
                    "simulated_validate_ok_3_of_3": True, "simulated_warm_grade": g["status"],
                    "genuine_observation": False,
                }

        self.assertEqual(len(digests), 5, "5 distinct tool/pin provenance maps yield 5 distinct cohort environment digests")
        self.assertEqual(summary["simulated_rows_used_for_offline_plumbing"], 15)
        self.assertEqual(summary["genuine_live_measurements_taken"], 0)
        self.assertEqual(summary["genuine_candidates_declared_timing_ready"], 0)
        self.assertEqual(bench.probe_tool_version.call_count, 0)
        self.assertEqual(self.measure_m.call_count, 0)
        # Save test-only summary under system temp (never in work/E02A, never claimed genuine)
        (self.tmp / "five_metas_simulated_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")


class TestC06CResidualRepairs(SafeC06BTest):
    def test_18_c06c_b4_prebuild_full_coverage_equality_and_no_phase_overwrite(self):
        shas = {"gcc": "4" * 64, "c_bin": "5" * 64}
        variant = {"language": "c", "id": "c", "kind": "reference", "run": ["calc.exe"],
                   "build": ["gcc", "-O2", "c.c", "-o", "calc.exe"], "compiler": "gcc", "pins": {"gcc": "13.2.0"}}

        def build_sb_and_rt(verify_fn):
            sb = ca.GuardedSandbox(row_versions={"gcc": "13.2.0"}, expected_binary_sha256=shas,
                                   verify_binary_fn=verify_fn, pick_command_fn=lambda m, f: ["calc.exe"])
            RT = sb.factory(variant)
            folder = self.tmp / f"pre_{id(verify_fn)}"
            folder.mkdir(exist_ok=True)
            rt = RT(folder, {"slug": "c", "run": [variant["run"]], "build": [variant["build"]]},
                    v3_runs.read_json(REPO / "runtimes/policy.json"), v3_runs.config(mode="standard", seed=1500))
            rt.build = list(variant["build"])
            spawns = []

            class BP:
                def __enter__(self):
                    spawns.append("BUILD_SPAWN")
                    return self

                def __exit__(self, *a):
                    return False

                def finish(self, data=b""):
                    return {"ms": 5.0, "code": 0, "reason": None, "stdout": "", "stderr": ""}

            rt.process = lambda *a, **kw: BP()
            return rt, spawns

        # 1. Honest wrong compiler hash reported by pre_build -> rejected with ZERO build spawns
        rt1, sp1 = build_sb_and_rt(lambda ph, r, rec: ({"gcc": "f" * 64, "c_bin": "5" * 64} if ph == "pre_build" else dict(shas)))
        with self.assertRaises(ValueError):
            rt1.prepare({"runs": {}, "builds": {}})
        self.assertEqual(sp1, [], "wrong pre_build hash must block before first build spawn")

        # 2. Missing expected label in pre_build -> rejected with ZERO build spawns (cannot be filled later by pre_run)
        rt2, sp2 = build_sb_and_rt(lambda ph, r, rec: ({"gcc": "4" * 64, "other": "8" * 64} if ph == "pre_build" else dict(shas)))
        with self.assertRaises(ValueError):
            rt2.prepare({"runs": {}, "builds": {}})
        self.assertEqual(sp2, [], "missing pre_build expected label must block before build")

        # 3. Phase-to-phase conflict (pre_build right, pre_run disagrees) -> ValueError, never overwritten, no run spawns
        rec3 = {"runs": {}, "builds": {}}
        rt3, sp3 = build_sb_and_rt(lambda ph, r, rec: (dict(shas) if ph == "pre_build" else {"gcc": "f" * 64, "c_bin": "5" * 64}))
        rt3.run_probe = mock.MagicMock()
        with self.assertRaises(ValueError):
            rt3.prepare(rec3)
        self.assertNotIn("binary_hashes_verified", rec3, "conflicting pre_run must never overwrite pre_build into verified map")

        # 4. Happy phases with full expected match on pre_build succeed
        rt4, sp4 = build_sb_and_rt(lambda ph, r, rec: dict(shas))
        rec4 = {"runs": {}, "builds": {}}
        rt4.prepare(rec4)
        self.assertEqual(len(sp4), 2)
        self.assertEqual(rec4["binary_hashes_verified"], shas)
        self.assertEqual(rt4.argv, ["calc.exe"])

    def test_19_c06c_b6_validate_plan_foreign_digest_and_grading_frame_digest(self):
        shas = {"ring": "1" * 64}
        ctx = self.env_ctx(verified={"ring": "1.28.0"}, shas=shas)
        ad_a = ca.CampaignAdapter(host=host_fixture(cpu_count_physical=16), environment_context=ctx)
        ad_b = ca.CampaignAdapter(host=host_fixture(cpu_count_physical=4), environment_context=ctx)
        self.assertNotEqual(ad_a.environment_digest, ad_b.environment_digest)
        v_a = self.ring_variant(ad_a)
        v_b = ca.build_guarded_variant({"language": "ring", "id": "ring", "kind": "reference", "run": ["ring", "calc.ring"]},
                                       pins={"ring": "1.28.0"}, expect_persistent=True, environment_digest=ad_b.environment_digest)

        # 1. Mutated detached plan failing validate_plan -> refused BEFORE preclaim & collector
        p_mut = self.build_plan(ad_a, v_a, "plan-mut")
        p_mut_bad = copy.deepcopy(p_mut)
        p_mut_bad["measurement"]["interval"] = 50
        with self.assertRaises(ValueError):
            v3_runs.validate_plan(p_mut_bad)
        collect_m = mock.MagicMock()
        ad_a.collect_fn = collect_m
        r = ca.CampaignStageRunner(ad_a, "S1", ["ring"], self.tmp / "st_mut")
        ticket = make_ticket()
        with self.assertRaises(ca.AdapterRefusalError):
            r.run_slot("ring", 0, plan=p_mut_bad, key="ring", gate3_ticket=ticket, expected_gate3_ticket_sha256=ticket["ticket_sha256"],
                       now_utc=fixed_now(), env_snapshot=clean_env(), screen_obs=stable_screen(True), attempt_dir=None)
        self.assertEqual(collect_m.call_count, 0)
        self.assertFalse((r.state_dir / "attempts" / "ring-0" / "slot_claim.json").exists(), "no preclaim written for invalid plan")
        self.assertTrue(r.can_dispatch("ring", 0)[0], "refused invalid plan before preclaim leaves slot unburned")

        # 2. Foreign environment_digest plan (even if validate_plan passes) -> refused before preclaim & collect
        p_foreign = ad_b.build_plan(v_b, "plan-foreign-b", calibration_ref="c" * 64)
        with self.assertRaises(ca.CohortMismatchError):
            r.run_slot("ring", 0, plan=p_foreign, key="ring", gate3_ticket=ticket, expected_gate3_ticket_sha256=ticket["ticket_sha256"],
                       now_utc=fixed_now(), env_snapshot=clean_env(), screen_obs=stable_screen(True), attempt_dir=None)
        self.assertEqual(collect_m.call_count, 0)
        self.assertFalse((r.state_dir / "attempts" / "ring-0" / "slot_claim.json").exists())

        # Also handcrafted plan with foreign variant digest in BOTH inputs and recipe matrix (passes validate_plan)
        p_custom = copy.deepcopy(self.build_plan(ad_a, v_a, "plan-custom-foreign"))
        p_custom["inputs"]["ring"]["variant"]["environment_digest"] = ad_b.environment_digest
        p_custom["recipe"]["matrix"] = [p_custom["inputs"]["ring"]["variant"]]
        v3_runs.validate_plan(p_custom)  # frozen plan validator alone allows environment_digest value; adapter check must catch
        with self.assertRaises(ca.CohortMismatchError):
            r.run_slot("ring", 0, plan=p_custom, key="ring", gate3_ticket=ticket, expected_gate3_ticket_sha256=ticket["ticket_sha256"],
                       now_utc=fixed_now(), env_snapshot=clean_env(), screen_obs=stable_screen(True), attempt_dir=None)
        self.assertEqual(collect_m.call_count, 0)

        # 3. Grading independently rejects frame whose variant environment_digest differs from adapter
        row_ok = make_simulated_row(self.build_plan(ad_a, v_a, "plan-clean-grade"), "ring", "temporary-directory", shas)
        ad_a.collect_fn = mock.MagicMock(return_value=row_ok)
        runner_clean = ca.CampaignStageRunner(ad_a, "S1", ["ring"], self.tmp / "st_grade_frame")
        for off in (0, 2, 4):
            p = self.build_plan(ad_a, v_a, f"plan-clean-{off}")
            row = make_simulated_row(p, "ring", "temporary-directory", shas, tag=f"clean{off}")
            self.run_ok_slot(runner_clean, "ring", off, p, "ring", row)
        entry0 = next(e for e in runner_clean.guard.ledger.records if e.get("offset") == 0)
        adir0 = Path(entry0["attempt_dir"])
        real_frames = list(v3_runs.frames(adir0))
        fp, fk, frow, fend, ftok = real_frames[0]
        fp_foreign = copy.deepcopy(fp)
        fp_foreign["inputs"][fk]["variant"]["environment_digest"] = "9" * 64
        # Align claim/entry plan_sha256 with fp_foreign to isolate the frame-variant digest check
        new_sha = ca._canon_sha(fp_foreign)
        entry_iso = dict(entry0, plan_sha256=new_sha)
        claim = json.loads((adir0 / "slot_claim.json").read_text(encoding="utf-8"))
        claim["plan_sha256"] = new_sha
        (adir0 / "slot_claim.json").write_text(json.dumps(claim), encoding="utf-8")
        try:
            with mock.patch.object(v3_runs, "frames", return_value=iter([(fp_foreign, fk, frow, fend, ftok)])):
                with self.assertRaises(ca.CohortMismatchError):
                    ad_a._custody_sessions_for_slot("ring", "S1", entry_iso, runner_clean)
        finally:
            # Restore claim file from untouched plan on disk so temp cleanup unaffected
            claim["plan_sha256"] = entry0["plan_sha256"]
            (adir0 / "slot_claim.json").write_text(json.dumps(claim), encoding="utf-8")

    def test_20_c06c_partial_claim_can_dispatch_consistent_same_process_and_reload(self):
        ad = self.make_adapter(collect_fn=mock.MagicMock())
        p = self.build_plan(ad, self.ring_variant(ad), "plan-partial-c06c")
        r = ca.CampaignStageRunner(ad, "S1", ["ring"], self.tmp / "st_pc_cons")
        r.save_state()
        real_excl = ca._exclusive_json_write
        calls = {"n": 0}

        def fail_second(path, data):
            calls["n"] += 1
            if calls["n"] == 2:
                raise OSError("partial claim failure after slot_claim.json")
            return real_excl(path, data)

        ticket = make_ticket()
        with mock.patch.object(ca, "_exclusive_json_write", side_effect=fail_second):
            with self.assertRaises(OSError):
                r.run_slot("ring", 0, plan=p, key="ring", gate3_ticket=ticket, expected_gate3_ticket_sha256=ticket["ticket_sha256"],
                           now_utc=fixed_now(), env_snapshot=clean_env(), screen_obs=stable_screen(True), attempt_dir=None)
        # Immediately in the SAME in-memory process, can_dispatch agrees slot is not runnable (False)
        self.assertFalse(r.can_dispatch("ring", 0)[0], "can_dispatch must be False as soon as on-disk slot_claim.json exists")
        # Retry in same process refuses with 0 collect
        with self.assertRaises(ca.AdapterRefusalError):
            r.run_slot("ring", 0, plan=p, key="ring", gate3_ticket=ticket, expected_gate3_ticket_sha256=ticket["ticket_sha256"],
                       now_utc=fixed_now(), env_snapshot=clean_env(), screen_obs=stable_screen(True), attempt_dir=None)
        self.assertEqual(ad.collect_fn.call_count, 0)
        # After reload: can_dispatch False and run_slot structured refusal with 0 collect
        loaded = ca.CampaignStageRunner.load_state(r.state_dir / "runner_state.json", ad)
        self.assertFalse(loaded.can_dispatch("ring", 0)[0])
        rr = loaded.run_slot("ring", 0, plan=p, key="ring", gate3_ticket=ticket, expected_gate3_ticket_sha256=ticket["ticket_sha256"],
                             now_utc=fixed_now(), env_snapshot=clean_env(), screen_obs=stable_screen(True), attempt_dir=None)
        self.assertFalse(rr["dispatched"])
        self.assertEqual(ad.collect_fn.call_count, 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
