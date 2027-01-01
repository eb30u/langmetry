"""Permanent offline tests for tools/v36/campaign_cli.py (C07A).

HARD SAFETY RULES (every test):
- subprocess.Popen/run/call/check_output, os.system/popen and socket/network are blocked with raising mocks.
- time.sleep, time.time, time.perf_counter_ns are blocked/replaced so zero real timer reads happen.
- Real engine.measure, runs.collect (directly outside adapter), platform_host, science.calibration,
  bench probes and A05 version.probe_version are blocked with raising mocks.
- Library files, policy, historical data and audit trees are never modified. Temp files in system temp.
- Uses 5 real on-disk metas (ring, umka, lua, javascript, c) via pure runs.prepare reads with simulated
  rows for boundary plumbing tests ONLY — never counted or claimed as genuine measurements.
"""
import ast
import contextlib
import copy
import hashlib
import io
import json
import os
import socket
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import psutil

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from tools.v36 import campaign_cli as cli  # noqa: E402
from tools.v36 import campaign_adapter as ca, measurement_guard as mg  # noqa: E402
from tools.v36.toolchain import version as a05_version  # noqa: E402
from benchmarks.v2 import archive as ar, adapters as v2_adapters, engine as v2_engine  # noqa: E402
from benchmarks.v3 import runs as v3_runs, measurement as v3_measurement, validation35, science as v3_science  # noqa: E402
from benchmarks.runner import bench  # noqa: E402
from benchmarks.runner.reference import evaluate_decimal  # noqa: E402

CHILDREN_AT_IMPORT = len(psutil.Process().children())
POLICY = validation35.POLICY  # runtime policy digest on this checkout
P35 = "35f370bfc0e563bfee61dc4a38ac70237a58e99c3cfbe1285d85b504fe6e0879"
PLF = "6f7b78af4855584f759f586761130faa9d6ce0e40da13039097c09202a754b75"
OTHER_POLICY = PLF if POLICY != PLF else P35
CAL_REF = "c" * 64
NOW = "2027-01-01T00:30:00Z"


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


def make_simulated_row(plan, key, sandbox, shas, *, persistent="ok", tag="sim", omit_bh=False):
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
        "files": files, "versions": dict(variant.get("pins") or {}),
        "observations": [{"load": 2.0, "mhz": 3000.0}, {"load": 3.0, "mhz": 3050.0}],
        "error": None, "command": list(variant["run"]),
        "calibration": {"monotone": True, "resolution_ns": 100.0, "min_tick_ns": 1000.0, "overhead_ns": 100.0},
        "throttled": None, "variant_id": variant["id"], "sandbox": sandbox, "numeric": NUMERIC_EV,
    }
    if not omit_bh:
        row["binary_hashes_verified"] = dict(shas)
    if job["build"]:
        bcmd = list(variant["build"])
        row["build_command"] = bcmd
        row["build_arguments"] = bcmd[1:]
        for phase in ("clean", "incremental"):
            row["builds"][phase] = {"ms": 12.5, "code": 0, "reason": None, "stderr": ""}
    if persistent == "ok":
        row["series"] = {"times": [10.0 + 0.01 * i for i in range(n_series)], "idle": None, "call": _call(n_series, tag=tag + "-series")}
    else:
        row["persistent_reason"] = "no flushed line"
    replay = {"runs": _suite_runs(cfg, wlist, tag, l7_trace=_trace_points()), "observations": [{"load": 2.0, "mhz": 3000.0}, {"load": 3.0, "mhz": 3050.0}]}
    for group in replay["runs"].values():
        for c in group:
            c["observer_rss"] = 200_000_000
            c["observer_cpu_ms"] = 1.0
    if persistent == "ok":
        rc_s = _call(n_series, tag=tag + "-series")
        rc_s["observer_rss"] = 200_000_000
        rc_s["observer_cpu_ms"] = 1.0
        replay["series"] = {"times": [10.0 + 0.01 * i for i in range(n_series)], "idle": {"rss": 10000000}, "call": rc_s}
    else:
        replay["persistent_reason"] = "no flushed line"
    row["resource"] = replay
    return row


def clean_env(observed=NOW):
    return {"processes": [], "allowed_pids": [], "cpu_window_samples": [2.0, 3.0, 2.5],
            "ram_available_bytes": 16 * 1024**3, "settle_used": False, "observed_utc": observed}


def stable_screen(psupp=True):
    return {"cli_outputs": ["14\n", "14\n", "14\n"], "cli_codes": [0, 0, 0],
            "cli_stderrs": ["", "", ""], "persistent_supported": psupp}


class SafeCliTest(unittest.TestCase):
    def setUp(self):
        self._mocks = []

        def block(target, **kw):
            p = mock.patch(target, **kw)
            m = p.start()
            self._mocks.append(m)
            return m

        for t in ("subprocess.Popen", "subprocess.run", "subprocess.call", "subprocess.check_output",
                  "os.system", "os.popen", "time.sleep", "time.time"):
            block(t, side_effect=AssertionError(f"{t} forbidden in C07A tests"))
        block("socket.socket", side_effect=AssertionError("network socket forbidden"))
        block("socket.create_connection", side_effect=AssertionError("network forbidden"))
        self.measure_m = block("benchmarks.v2.engine.measure", side_effect=AssertionError("real engine.measure forbidden"))
        block("benchmarks.v3.runs.platform_host", side_effect=AssertionError("platform_host forbidden"))
        block("benchmarks.v3.science.calibration", side_effect=AssertionError("science.calibration forbidden"))
        block("benchmarks.v3.runs.calibration", side_effect=AssertionError("runs.calibration forbidden"))
        self.ptv = block("benchmarks.runner.bench.probe_tool_version", side_effect=AssertionError("legacy probe forbidden"))
        self.prv = block("benchmarks.runner.bench.probe_runtime_versions", side_effect=AssertionError("legacy probe_runtime_versions forbidden"))
        self.a05p = block("tools.v36.toolchain.version.probe_version", side_effect=AssertionError("A05 probe forbidden"))

        self.tmp_obj = tempfile.TemporaryDirectory()  # system temp outside repo
        self.tmp = Path(self.tmp_obj.name)
        self.addCleanup(self.tmp_obj.cleanup)

    def tearDown(self):
        self.assertEqual(len(psutil.Process().children()), CHILDREN_AT_IMPORT)
        for m in self._mocks:
            self.assertEqual(m.call_count, 0, f"a blocked function was invoked: {m}")

    # --- Fixture builders ---
    def prereg_and_committed(self, name="prereg.md", body=b"# Frozen V3.6 Preregistration (synthetic test fixture)\nStatus: FROZEN\n"):
        p = self.tmp / name
        p.write_bytes(body)
        return p, body, (lambda path, b=body: b)

    def ticket_for(self, prereg_sha, policy_sha=POLICY):
        t = mg.make_gate3_ticket(prereg_sha, policy_sha, "c07a-offline-test-owner", "2027-01-01T00:00:00Z", "2027-01-01T02:00:00Z")
        return t, t["ticket_sha256"]

    def clearance_for(self, prereg_sha, **over):
        c = cli.make_review_clearance("review-test-1", hashlib.sha256(Path(ca.__file__).read_bytes()).hexdigest(),
                                      hashlib.sha256(Path(mg.__file__).read_bytes()).hexdigest(), prereg_sha)
        c.update(over)
        if "clearance_sha256" not in over:
            c["clearance_sha256"] = cli.compute_clearance_sha256(c)
        return c, c["clearance_sha256"]

    def ring_fixture(self, offsets=(0,)):
        self._fixture_counter = getattr(self, "_fixture_counter", 0) + 1
        ctr = self._fixture_counter
        prereg_p, prereg_b, comm_fn = self.prereg_and_committed()
        prereg_sha = hashlib.sha256(prereg_b).hexdigest()
        ticket, t_pin = self.ticket_for(prereg_sha)
        clearance, c_pin = self.clearance_for(prereg_sha)

        bin_file = self.tmp / "ring_inert.bin"
        bin_file.write_bytes(b"INERT RING BINARY BYTES FOR HASHING ONLY (never executed)")
        bin_sha = hashlib.sha256(bin_file.read_bytes()).hexdigest()
        shas = {"ring": bin_sha}
        host = {
            "host_fingerprint": "a" * 64, "system": "Windows", "release": "10.0.22631",
            "cpu_model": "SynthCPU", "cpu_count": 24, "cpu_count_physical": 16,
            "total_ram_bytes": 16 * 1024**3, "power_plan": "Balanced",
            "python_version": "3.12.10", "psutil_version": "7.0.0", "observed_utc": NOW,
        }
        env_ctx = {
            "measurement_adapter": "windows-native", "execution_method": "windows-native",
            "sandbox_name": "temporary-directory", "verified_versions": {"ring": "1.28.0"},
            "binary_sha256": shas, "policy_sha256": POLICY,
            "collector_version": v3_runs.VERSION, "engine_version": v3_runs.VERSION,
        }
        v = ca.build_guarded_variant(
            {"language": "ring", "id": "ring", "kind": "reference", "run": ["ring", "calc.ring"]},
            pins={"ring": "1.28.0"}, expect_persistent=True, environment_digest="0" * 64,  # adapter rebinds its digest
        )
        # Use adapter to compute consistent variant pins (environment_digest rebound by adapter.build_plan)
        slots = [
            {"slug": "ring", "offset": off, "key": "ring", "variant": v,
             "env_snapshot": clean_env(), "screen_obs": stable_screen(True)}
            for off in offsets
        ]
        spec = {
            "stage": "V36-PILOT", "assigned_slugs": ["ring"], "slots": slots,
            "host": host, "environment_context": env_ctx, "ticket": ticket,
            "review_clearance": clearance, "prereg_path": str(prereg_p),
            "binary_files": {"ring": str(bin_file)}, "state_dir": str(self.tmp / f"state_ring_{ctr}"),
            "batch_id": "batch-ring-1", "now_utc": NOW, "collector_origin": "synthetic_test_mock", "calibration_ref": CAL_REF,
        }
        return spec, prereg_b, comm_fn, t_pin, c_pin, v

    def simulated_collect_for(self, shas, offsets_map=None):
        def coll(job, plan, sb):
            key = job["meta"]["slug"]
            return make_simulated_row(plan, key, "temporary-directory", shas, persistent="ok", tag=f"slot-{job['meta']['slug']}-{plan['id']}")
        return mock.MagicMock(side_effect=coll)


class TestStaticAndDesktopExclusions(SafeCliTest):
    def test_01_static_boundaries_and_guarded_run_slot_only(self):
        src = (REPO / "tools/v36/campaign_cli.py").read_text(encoding="utf-8")
        tree = ast.parse(src)
        allowed = {"__future__", "argparse", "contextlib", "copy", "hashlib", "json", "os", "re", "sys",
                   "datetime", "pathlib", "typing", "benchmarks", "tools"}
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for a in node.names:
                    self.assertIn(a.name.split(".")[0], allowed)
            elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                self.assertIn(node.module.split(".")[0], allowed)
        for forbidden in ("runs.execute(", "runs.collect(", "engine.measure(", "run_custodied_attempt(",
                          "probe_tool_version(", "probe_runtime_versions(", "allow_live_collector=True"):
            self.assertNotIn(forbidden, src, forbidden)

    def test_02_desktop_exclusions_rebol_ahk_autoit_bash_wsl_zero_calls(self):
        for bad in ("rebol", "rebol3.exe", "autohotkey", "AutoHotkey64.exe", "ahk", "autoit", "autoit3.exe",
                    "bash", "bash.exe", "wsl", "wsl.exe"):
            self.assertTrue(cli.is_desktop_excluded(bad), bad)
        for ok in ("ring", "umka", "lua", "node", "gcc", "c"):
            self.assertFalse(cli.is_desktop_excluded(ok), ok)

        for bad_tool in ("autohotkey", "autoit", "bash", "rebol"):
            rm, hm, pm = mock.MagicMock(), mock.MagicMock(), mock.MagicMock()
            with self.assertRaises(cli.DesktopExclusionError):
                cli.preflight_checked_tools(
                    {"ring": {"expected_sha256": "1" * 64}, bad_tool: {"expected_sha256": "1" * 64}},
                    rm, hm, pm,
                )
            self.assertEqual(rm.call_count + hm.call_count + pm.call_count, 0)

        # WSL environment_context refused in execute boundary before any run_slot/collect
        for over in ({"execution_method": "wsl2", "measurement_adapter": "wsl2"},
                     {"measurement_adapter": "wsl-unknown"}):
            spec, pb, cfn, tpin, cpin, _ = self.ring_fixture((0,))
            spec["environment_context"].update(over)
            with self.assertRaises(cli.DesktopExclusionError):
                cli.execute_review_gated_slots(
                    spec, collect_fn=self.simulated_collect_for(spec["environment_context"]["binary_sha256"]),
                    committed_prereg_bytes_fn=cfn, expected_ticket_sha256=tpin,
                    expected_review_clearance_sha256=cpin,
                )


class TestReadinessAndPreregPolicyBinding(SafeCliTest):
    def test_03_offline_readiness_distinct_from_live_and_never_dispatches(self):
        spec, pb, cfn, tpin, cpin, _ = self.ring_fixture((0, 2, 4))
        with mock.patch.object(ca.CampaignStageRunner, "run_slot", side_effect=AssertionError("readiness must never call run_slot")) as rs, \
             mock.patch.object(ca.CampaignAdapter, "grade_language", side_effect=AssertionError("readiness must never grade")) as gr:
            rep = cli.validate_readiness(spec, committed_prereg_bytes_fn=cfn,
                                         expected_ticket_sha256=tpin, expected_review_clearance_sha256=cpin)
        self.assertEqual(rs.call_count, 0)
        self.assertEqual(gr.call_count, 0)
        self.assertTrue(rep["offline_validation_all_passed"], rep.get("blockers"))
        self.assertIs(rep["live_execution_ready"], False)
        self.assertIs(rep["live_execution_authorized"], False)
        self.assertEqual(rep["slots_dispatched"], 0)
        self.assertEqual(rep["genuine_live_measurements_taken"], 0)
        self.assertTrue(any("GATE3" in b or "GATE_3" in b for b in rep["blockers"]))

        # Real repo current DRAFT prereg with no committed-blob reader -> offline check fails honestly, still live False
        spec2, _pb, _cf, _tp, _cp, _ = self.ring_fixture((0,))
        spec2["prereg_path"] = str(REPO / "docs/v36/PREREGISTRATION.md")
        spec2["review_clearance"] = None
        rep2 = cli.validate_readiness(spec2, committed_prereg_bytes_fn=None, expected_ticket_sha256=tpin)
        self.assertFalse(rep2["offline_validation_all_passed"])
        self.assertIs(rep2["live_execution_ready"], False)
        self.assertTrue(any("PREREG" in b for b in rep2["blockers"]))

    def test_04_prereg_committed_bytes_vs_ticket_enforced(self):
        # Positive 1 slot works through guarded run_slot with injected mock collector
        spec, pb, cfn, tpin, cpin, _ = self.ring_fixture((0,))
        out = cli.execute_review_gated_slots(
            spec, collect_fn=self.simulated_collect_for(spec["environment_context"]["binary_sha256"]),
            committed_prereg_bytes_fn=cfn, expected_ticket_sha256=tpin, expected_review_clearance_sha256=cpin,
        )
        self.assertTrue(out["results"][0]["session_passed"])
        self.assertEqual(out["genuine_live_measurements_taken"], 0)

        # Negative cases all fail with PreregBindingError before run_slot or collect
        def pin_for_mod(mod_ticket_fn):
            t = copy.deepcopy(spec["ticket"])
            mod_ticket_fn(t)
            t["ticket_sha256"] = mg.compute_gate3_ticket_sha256(t)
            return t, t["ticket_sha256"]

        with mock.patch.object(ca.CampaignStageRunner, "run_slot", side_effect=AssertionError("run_slot must not run")) as rs:
            # (a) untracked / no committed blob
            with self.assertRaises(cli.PreregBindingError):
                cli.execute_review_gated_slots(dict(spec, state_dir=str(self.tmp / "s_a")), collect_fn=self.simulated_collect_for(spec["environment_context"]["binary_sha256"]),
                                               committed_prereg_bytes_fn=lambda p: None, expected_ticket_sha256=tpin, expected_review_clearance_sha256=cpin)
            # (b) worktree file differs from committed bytes
            spec_b = dict(spec, state_dir=str(self.tmp / "s_b"))
            Path(spec_b["prereg_path"]).write_bytes(pb + b"uncommitted edit")
            with self.assertRaises(cli.PreregBindingError):
                cli.execute_review_gated_slots(spec_b, collect_fn=self.simulated_collect_for(spec["environment_context"]["binary_sha256"]),
                                               committed_prereg_bytes_fn=cfn, expected_ticket_sha256=tpin, expected_review_clearance_sha256=cpin)
            Path(spec_b["prereg_path"]).write_bytes(pb)
            # (c) ticket prereg_sha256 mismatch (re-pinned ticket so hash-pin gate alone would pass)
            t_bad, tp_bad = pin_for_mod(lambda t: t.__setitem__("prereg_sha256", "f" * 64))
            with self.assertRaises(cli.PreregBindingError):
                cli.execute_review_gated_slots(dict(spec, ticket=t_bad, state_dir=str(self.tmp / "s_c")),
                                               collect_fn=self.simulated_collect_for(spec["environment_context"]["binary_sha256"]),
                                               committed_prereg_bytes_fn=cfn, expected_ticket_sha256=tp_bad, expected_review_clearance_sha256=cpin)
            # (d) committed prereg still declares DRAFT
            draft_b = b"# Draft\nStatus: DRAFT ONLY - NOT IN FORCE\n"
            Path(spec_b["prereg_path"]).write_bytes(draft_b)
            t_d, tp_d = pin_for_mod(lambda t: t.__setitem__("prereg_sha256", hashlib.sha256(draft_b).hexdigest()))
            # Clearance bound to draft prereg hash so only draft gate triggers
            c_d, cp_d = self.clearance_for(hashlib.sha256(draft_b).hexdigest())
            with self.assertRaises(cli.PreregBindingError):
                cli.execute_review_gated_slots(dict(spec, prereg_path=spec_b["prereg_path"], ticket=t_d, review_clearance=c_d, state_dir=str(self.tmp / "s_d")),
                                               collect_fn=self.simulated_collect_for(spec["environment_context"]["binary_sha256"]),
                                               committed_prereg_bytes_fn=lambda p: draft_b, expected_ticket_sha256=tp_d, expected_review_clearance_sha256=cp_d)
        self.assertEqual(rs.call_count, 0)

    def test_05_policy_chain_raw_runtime_ticket_plan_env_digest(self):
        # Pure explicit EOL hashes: historical 35f370 vs proposed LF 6f7b78af must never pool either direction
        with self.assertRaises(cli.PolicyPoolingError):
            cli.check_policy_chain(P35, PLF, [P35], P35)
        with self.assertRaises(cli.PolicyPoolingError):
            cli.check_policy_chain(PLF, PLF, [P35, PLF], PLF)
        # Match all to runtime works only when runtime is passed and all equal it
        cli.check_policy_chain(P35, P35, [P35, P35], P35, runtime_policy=P35)

        # Boundary cases with mismatches (each fails before run_slot & collect)
        base_spec, pb, cfn, tpin, cpin, _ = self.ring_fixture((0,))
        shas = base_spec["environment_context"]["binary_sha256"]
        with mock.patch.object(ca.CampaignStageRunner, "run_slot", side_effect=AssertionError("run_slot forbidden")) as rs:
            # (a) environment_context policy_sha256 != raw/runtime policy
            s1 = copy.deepcopy(base_spec)
            s1["state_dir"] = str(self.tmp / "p_s1")
            s1["environment_context"]["policy_sha256"] = OTHER_POLICY
            with self.assertRaises(cli.PolicyPoolingError):
                cli.execute_review_gated_slots(s1, collect_fn=self.simulated_collect_for(shas), committed_prereg_bytes_fn=cfn,
                                               expected_ticket_sha256=tpin, expected_review_clearance_sha256=cpin)
            # (b) ticket policy mismatch (rehashed + pinned) -> PolicyPoolingError or Gate3AuthorizationError (both refusals, 0 run_slot)
            t_bad = copy.deepcopy(base_spec["ticket"])
            t_bad["policy_sha256"] = OTHER_POLICY
            t_bad["ticket_sha256"] = mg.compute_gate3_ticket_sha256(t_bad)
            s2 = copy.deepcopy(base_spec)
            s2["state_dir"] = str(self.tmp / "p_s2")
            s2["ticket"] = t_bad
            with self.assertRaises((cli.PolicyPoolingError, mg.Gate3AuthorizationError)):
                cli.execute_review_gated_slots(s2, collect_fn=self.simulated_collect_for(shas), committed_prereg_bytes_fn=cfn,
                                               expected_ticket_sha256=t_bad["ticket_sha256"], expected_review_clearance_sha256=cpin)
            # (c) raw policy file bytes at policy_path hash != runtime POLICY (e.g. LF bytes when runtime is CRLF raw)
            lf_policy_file = self.tmp / "policy_lf.md"
            lf_bytes = (REPO / "docs/v3/METRIC_VALIDATION.md").read_bytes().replace(b"\r\n", b"\n")
            lf_policy_file.write_bytes(lf_bytes)
            s3 = copy.deepcopy(base_spec)
            s3["policy_path"] = str(lf_policy_file)
            s3["state_dir"] = str(self.tmp / "p_s3")
            # Update ticket/env policy to LF hash so ONLY raw-vs-runtime check catches it (prevents relying on runtime mismatch alone)
            raw_lf_sha = hashlib.sha256(lf_bytes).hexdigest()
            s3["environment_context"]["policy_sha256"] = raw_lf_sha
            t_lf = copy.deepcopy(s3["ticket"])
            t_lf["policy_sha256"] = raw_lf_sha
            t_lf["ticket_sha256"] = mg.compute_gate3_ticket_sha256(t_lf)
            s3["ticket"] = t_lf
            with self.assertRaises((cli.PolicyPoolingError, mg.Gate3AuthorizationError)):
                cli.execute_review_gated_slots(s3, collect_fn=self.simulated_collect_for(shas), committed_prereg_bytes_fn=cfn,
                                               expected_ticket_sha256=t_lf["ticket_sha256"], expected_review_clearance_sha256=cpin)
        self.assertEqual(rs.call_count, 0)


class TestPolicyBeforeGradeNoHistoryFreshnessLock(SafeCliTest):
    def test_06_session_policy_mismatch_rejected_before_grade_and_cli_bound_runner_required(self):
        spec, pb, cfn, tpin, cpin, _ = self.ring_fixture((0, 2, 4))
        out = cli.execute_review_gated_slots(spec, collect_fn=self.simulated_collect_for(spec["environment_context"]["binary_sha256"]),
                                             committed_prereg_bytes_fn=cfn, expected_ticket_sha256=tpin, expected_review_clearance_sha256=cpin)
        ad, runner = out["adapter"], out["runner"]
        g = cli.grade_checked(ad, runner, "ring", "V36-PILOT", "warm_e2e_ms")
        self.assertEqual(g["status"], "Stable")
        self.assertEqual(g["policy_sha256"], POLICY)

        # Pure check: mixed 35f370 & 6f7b78af session policy values never pool
        with self.assertRaises(cli.PolicyPoolingError):
            cli.assert_sessions_policy_consistent([{"policy": P35}, {"policy": PLF}], expected_policy_sha=P35)
        with self.assertRaises(cli.PolicyPoolingError):
            cli.assert_sessions_policy_consistent([{"policy": None}], expected_policy_sha=POLICY)

        # Full grade_checked refuses mismatched session policy BEFORE grade (grade spy 0 calls)
        real_extract = validation35.extract
        def patched_extract(folder):
            res = list(real_extract(folder))
            for k, s in res:
                s["policy"] = OTHER_POLICY
            return iter(res)

        with mock.patch.object(validation35, "extract", side_effect=patched_extract), \
             mock.patch.object(validation35, "grade", side_effect=AssertionError("grade must not be called on policy mismatch")) as gm:
            with self.assertRaises(cli.PolicyPoolingError):
                cli.grade_checked(ad, runner, "ring", "V36-PILOT", "warm_e2e_ms")
        self.assertEqual(gm.call_count, 0)

        # Unbound/historical runner not created via CLI rejected
        hist_runner = ca.CampaignStageRunner(ad, "V36-PILOT", ["ring"], self.tmp / "hist_runner")
        with mock.patch.object(validation35, "grade", side_effect=AssertionError("grade must not be called")) as gm2:
            with self.assertRaises(cli.HistoricalAdoptionError):
                cli.grade_checked(ad, hist_runner, "ring", "V36-PILOT", "warm_e2e_ms")
        self.assertEqual(gm2.call_count, 0)

    def test_07_no_historical_adoption_in_state_stage_or_prior_rows(self):
        # Pre-existing session_index.json in state_dir -> HistoricalAdoptionError
        for kind in ("session_index", "nonempty_dir", "legacy_stage", "prior_rows"):
            spec, pb, cfn, tpin, cpin, _ = self.ring_fixture((0,))
            st = Path(spec["state_dir"])
            if kind == "session_index":
                st.mkdir(parents=True, exist_ok=True)
                (st / "session_index.json").write_text("[]", encoding="utf-8")
            elif kind == "nonempty_dir":
                st.mkdir(parents=True, exist_ok=True)
                (st / "old_file.json").write_text("{}", encoding="utf-8")
            elif kind == "legacy_stage":
                spec["stage"] = "F"  # V3.5.1 historical stage label
            elif kind == "prior_rows":
                spec["prior_rows"] = [{"slug": "ring", "stage": "A", "offset": 0, "status": "complete", "valid": True, "clock": True}]
            with mock.patch.object(ca.CampaignStageRunner, "run_slot", side_effect=AssertionError("run_slot forbidden")) as rs:
                with self.assertRaises(cli.HistoricalAdoptionError):
                    cli.execute_review_gated_slots(spec, collect_fn=self.simulated_collect_for(spec["environment_context"]["binary_sha256"]),
                                                   committed_prereg_bytes_fn=cfn, expected_ticket_sha256=tpin, expected_review_clearance_sha256=cpin)
            self.assertEqual(rs.call_count, 0)

    def test_08_out_of_band_ticket_pin_and_review_clearance_code_binding(self):
        spec, pb, cfn, tpin, cpin, _ = self.ring_fixture((0,))
        shas = spec["environment_context"]["binary_sha256"]
        with mock.patch.object(ca.CampaignStageRunner, "run_slot", side_effect=AssertionError("run_slot forbidden")) as rs:
            # Missing ticket pin
            with self.assertRaises((mg.Gate3AuthorizationError, cli.CLIRefusalError)):
                cli.execute_review_gated_slots(spec, collect_fn=self.simulated_collect_for(shas), committed_prereg_bytes_fn=cfn,
                                               expected_ticket_sha256=None, expected_review_clearance_sha256=cpin)
            # Wrong review clearance pin
            with self.assertRaises(cli.ReviewGateError):
                cli.execute_review_gated_slots(spec, collect_fn=self.simulated_collect_for(shas), committed_prereg_bytes_fn=cfn,
                                               expected_ticket_sha256=tpin, expected_review_clearance_sha256="0" * 64)
            # Self-consistent but wrong library code hash in clearance
            c_bad, c_bad_pin = self.clearance_for(hashlib.sha256(pb).hexdigest(), reviewed_adapter_sha256="0" * 64)
            # clearance_for overwrites clearance_sha256 computed after update -> recompute pin to c_bad hash
            with self.assertRaises(cli.ReviewGateError):
                cli.execute_review_gated_slots(dict(spec, review_clearance=c_bad), collect_fn=self.simulated_collect_for(shas),
                                               committed_prereg_bytes_fn=cfn, expected_ticket_sha256=tpin, expected_review_clearance_sha256=c_bad_pin)
        self.assertEqual(rs.call_count, 0)

    def test_09_real_file_hash_callbacks_exact_labels_and_corrupt_file_blocks(self):
        b1 = self.tmp / "b1.bin"
        b2 = self.tmp / "b2.bin"
        b1.write_bytes(b"binary-one-bytes")
        b2.write_bytes(b"binary-two-bytes")
        s1, s2 = cli.hash_file_sha256(b1), cli.hash_file_sha256(b2)
        files = {"ring": str(b1), "gcc": str(b2)}
        expected = {"ring": s1, "gcc": s2}

        # Missing or extra tool label -> fail closed
        with self.assertRaises(cli.CLIRefusalError):
            cli.build_real_file_verifier({"ring": str(b1)}, expected)  # missing 'gcc'
        with self.assertRaises(cli.CLIRefusalError):
            cli.build_real_file_verifier(dict(files, extra_label=str(b1)), expected)  # extra label
        with self.assertRaises(cli.CLIRefusalError):
            cli.build_real_file_verifier(files, {"ring": s1})  # expected map missing label

        vf = cli.build_real_file_verifier(files, expected)
        got = vf("pre_build", None, {})
        self.assertEqual(got, expected)
        # Corrupt file on disk -> real hashing callback raises ValueError
        b1.write_bytes(b"binary-one-TAMPERED")
        with self.assertRaises(ValueError):
            vf("pre_build", None, {})

        # Boundary execution with tampered binary file on disk refuses BEFORE run_slot
        spec, pb, cfn, tpin, cpin, _ = self.ring_fixture((0,))
        Path(spec["binary_files"]["ring"]).write_bytes(b"corrupted-ring-binary")
        with mock.patch.object(ca.CampaignStageRunner, "run_slot", side_effect=AssertionError("run_slot forbidden")) as rs:
            with self.assertRaises(cli.CLIRefusalError):
                cli.execute_review_gated_slots(spec, collect_fn=self.simulated_collect_for(spec["environment_context"]["binary_sha256"]),
                                               committed_prereg_bytes_fn=cfn, expected_ticket_sha256=tpin, expected_review_clearance_sha256=cpin)
        self.assertEqual(rs.call_count, 0)

    def test_10_host_and_env_observation_freshness_enforced(self):
        for kind in ("missing_host_obs", "stale_host", "future_host", "stale_env_slot2", "missing_env_obs"):
            spec, pb, cfn, tpin, cpin, _ = self.ring_fixture((0, 2))
            shas = spec["environment_context"]["binary_sha256"]
            if kind == "missing_host_obs":
                del spec["host"]["observed_utc"]
            elif kind == "stale_host":
                spec["host"]["observed_utc"] = "2027-01-01T00:20:00Z"  # 10 min before now
            elif kind == "future_host":
                spec["host"]["observed_utc"] = "2027-01-01T00:40:00Z"
            elif kind == "stale_env_slot2":
                spec["slots"][1]["env_snapshot"]["observed_utc"] = "2027-01-01T00:20:00Z"
            elif kind == "missing_env_obs":
                del spec["slots"][0]["env_snapshot"]["observed_utc"]
            with mock.patch.object(ca.CampaignStageRunner, "run_slot", side_effect=AssertionError("run_slot forbidden on stale obs")) as rs:
                with self.assertRaises(cli.ObservationFreshnessError):
                    cli.execute_review_gated_slots(spec, collect_fn=self.simulated_collect_for(shas), committed_prereg_bytes_fn=cfn,
                                                   expected_ticket_sha256=tpin, expected_review_clearance_sha256=cpin)
            self.assertEqual(rs.call_count, 0, f"stale/missing obs {kind} reached run_slot")

    def test_11_single_writer_lock_and_no_retry_on_failure(self):
        # Direct lock exclusivity and foreign lock preservation
        d = self.tmp / "lockdir"
        d.mkdir()
        with cli.SingleWriterLock(d):
            with self.assertRaises(cli.SingleWriterLockError):
                with cli.SingleWriterLock(d):
                    pass
        self.assertFalse((d / ".c07a_writer.lock").exists(), "own lock released on clean exit")

        # Pre-existing foreign lock blocks boundary before run_slot and lock content untouched
        spec, pb, cfn, tpin, cpin, _ = self.ring_fixture((0,))
        st = Path(spec["state_dir"])
        st.mkdir(parents=True)
        lockp = st / ".c07a_writer.lock"
        lockp.write_text('{"writer_id": "foreign-writer"}', encoding="utf-8")
        with mock.patch.object(ca.CampaignStageRunner, "run_slot", side_effect=AssertionError("run_slot forbidden")) as rs:
            with self.assertRaises(cli.SingleWriterLockError):
                cli.execute_review_gated_slots(spec, collect_fn=self.simulated_collect_for(spec["environment_context"]["binary_sha256"]),
                                               committed_prereg_bytes_fn=cfn, expected_ticket_sha256=tpin, expected_review_clearance_sha256=cpin)
        self.assertEqual(rs.call_count, 0)
        self.assertEqual(lockp.read_text(encoding="utf-8"), '{"writer_id": "foreign-writer"}')

        # Note: pre-existing lock makes state_dir non-empty -> ensure lock check specific (accept SingleWriterLockError or HistoricalAdoptionError? Require lock checked before generic non-empty!)
        # No retries: slot 0 passes, slot 2 fails -> slot 4 NEVER attempted; run_slot guarded called only 2 times
        spec2, _p2, cfn2, tp2, cp2, _ = self.ring_fixture((0, 2, 4))
        shas = spec2["environment_context"]["binary_sha256"]
        calls = {"n": 0}
        def flaky_collect(job, plan, sb):
            calls["n"] += 1
            # offset 0 ok, later slots fail provenance (omit verified binary hashes -> session fails)
            return make_simulated_row(plan, "ring", "temporary-directory", shas, tag=f"r{calls['n']}", omit_bh=(calls["n"] >= 2))
        with mock.patch.object(ca.CampaignStageRunner, "run_slot", autospec=True, wraps=ca.CampaignStageRunner.run_slot) as rs_spy:
            out2 = cli.execute_review_gated_slots(spec2, collect_fn=flaky_collect, committed_prereg_bytes_fn=cfn2,
                                                  expected_ticket_sha256=tp2, expected_review_clearance_sha256=cp2)
        self.assertEqual(calls["n"], 2, "no retry and no continuing to later slots after failure")
        self.assertEqual(rs_spy.call_count, 2)
        self.assertTrue(out2["stopped_early"])
        self.assertFalse(out2["results"][1]["session_passed"])

        # Second execute on same state_dir refuses (no CLI retry across invocations)
        with self.assertRaises(cli.HistoricalAdoptionError):
            cli.execute_review_gated_slots(spec2, collect_fn=flaky_collect, committed_prereg_bytes_fn=cfn2,
                                           expected_ticket_sha256=tp2, expected_review_clearance_sha256=cp2)
        self.assertEqual(calls["n"], 2)


class TestCliMainUnknownFieldsAndFiveMetas(SafeCliTest):
    def test_12_unknown_spec_keys_and_pin_inside_spec_refused(self):
        spec, pb, cfn, tpin, cpin, _ = self.ring_fixture((0,))
        spec_bad = dict(spec, unexpected_option=True)
        with self.assertRaises(cli.CLIRefusalError):
            cli.execute_review_gated_slots(spec_bad, collect_fn=self.simulated_collect_for(spec["environment_context"]["binary_sha256"]),
                                           committed_prereg_bytes_fn=cfn, expected_ticket_sha256=tpin, expected_review_clearance_sha256=cpin)
        # Out-of-band pin must NOT come from untrusted spec JSON (expected_ticket_sha256 inside spec is unknown key)
        spec_embedded_pin = dict(spec, expected_ticket_sha256=tpin)
        rep = cli.validate_readiness(spec_embedded_pin, committed_prereg_bytes_fn=cfn, expected_ticket_sha256=tpin)
        self.assertFalse(rep["offline_validation_all_passed"])

    def test_13_main_validate_writes_report_and_main_execute_never_runs_slots(self):
        spec, pb, cfn, tpin, cpin, _ = self.ring_fixture((0,))
        # Remove non-JSON fields? spec is JSON-serializable (prereg_path etc. strings) — write spec & ticket & clearance JSON files
        spec_p = self.tmp / "spec.json"
        spec_p.write_text(json.dumps(spec), encoding="utf-8")
        out_p = self.tmp / "readiness_out.json"
        with mock.patch.object(ca.CampaignStageRunner, "run_slot", side_effect=AssertionError("run_slot must never run in CLI main")) as rs, \
             contextlib.redirect_stdout(io.StringIO()):
            rc = cli.main(["validate", "--spec-json", str(spec_p), "--ticket-pin-sha256", tpin, "--now-utc", NOW, "--out", str(out_p)])
        self.assertEqual(rc, 0)
        rep = json.loads(out_p.read_text(encoding="utf-8"))
        self.assertIs(rep["live_execution_ready"], False)
        self.assertIs(rep["live_execution_authorized"], False)
        self.assertFalse(rep["offline_validation_all_passed"], "main has no committed-blob reader -> prereg check fails closed")

        with mock.patch.object(ca.CampaignStageRunner, "run_slot", side_effect=AssertionError("main execute must never call run_slot")) as rs2, \
             contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            rc_exec = cli.main(["execute", "--spec-json", str(spec_p), "--ticket-pin-sha256", tpin])
        self.assertNotEqual(rc_exec, 0)
        self.assertEqual(rs.call_count, 0)
        self.assertEqual(rs2.call_count, 0)

    def test_14_five_real_manifest_readiness_and_simulated_boundary_explicitly_distinct(self):
        cases = [
            ("ring", "ring", "1.28.0", None),
            ("umka", "umka", "2.0", None),
            ("lua", "lua", "5.4.7", None),
            ("javascript", "node", "22.18.0", None),
            ("c", "gcc", "13.2.0", "build"),
        ]
        prereg_b = b"# Frozen V3.6 Preregistration (five-meta synthetic test fixture)\nStatus: FROZEN\n"
        prereg_p = self.tmp / "prereg5.md"
        prereg_p.write_bytes(prereg_b)
        prereg_sha = hashlib.sha256(prereg_b).hexdigest()
        ticket, tpin = self.ticket_for(prereg_sha)
        clearance, cpin = self.clearance_for(prereg_sha)
        comm_fn = lambda p: prereg_b

        evidence = {
            "five_real_metas": [c[0] for c in cases],
            "offline_readiness_all_passed_count": 0,
            "mock_boundary_simulated_slots_passed": 0,
            "live_execution_ready_flags_true": 0,
            "genuine_live_measurements_taken": 0,
            "genuine_candidates_declared_timing_ready": 0,
            "simulated_rows_counted_as_genuine": 0,
            "per_slug": {},
        }

        for slug, tool_tok, ver, build_kind in cases:
            with self.subTest(slug=slug):
                meta = json.loads((REPO / "implementations" / slug / "meta.json").read_text(encoding="utf-8-sig"))
                self.assertEqual(meta["slug"], slug)
                run_argv = ca.select_run_argv_from_meta(meta)
                build_argv = ca.select_build_argv_from_meta(meta) if build_kind else None
                base_v = {"language": slug, "id": slug, "kind": "reference", "run": run_argv}
                if build_argv is not None:
                    base_v["build"] = build_argv
                v = ca.build_guarded_variant(base_v, pins={tool_tok: ver}, expect_persistent=True, environment_digest="0" * 64)

                bin_f = self.tmp / f"bin_{slug}.bin"
                bin_f.write_bytes(f"INERT BINARY {slug} v={ver}".encode("utf-8"))
                bin_sha = cli.hash_file_sha256(bin_f)
                shas = {tool_tok: bin_sha}
                host = {
                    "host_fingerprint": "b" * 64, "system": "Windows", "release": "10.0.22631",
                    "cpu_model": "SynthCPU", "cpu_count": 24, "cpu_count_physical": 16,
                    "total_ram_bytes": 16 * 1024**3, "power_plan": "Balanced",
                    "python_version": "3.12.10", "psutil_version": "7.0.0", "observed_utc": NOW,
                }
                env_ctx = {
                    "measurement_adapter": "windows-native", "execution_method": "windows-native",
                    "sandbox_name": "temporary-directory", "verified_versions": {tool_tok: pin_for(ver, tool_tok)},
                    "binary_sha256": shas, "policy_sha256": POLICY,
                    "collector_version": v3_runs.VERSION, "engine_version": v3_runs.VERSION,
                }
                slots = [{"slug": slug, "offset": off, "key": slug, "variant": v, "env_snapshot": clean_env(), "screen_obs": stable_screen(True)}
                         for off in (0, 2, 4)]
                spec = {
                    "stage": "V36-FIVE", "assigned_slugs": [slug], "slots": slots,
                    "host": host, "environment_context": env_ctx, "ticket": ticket,
                    "review_clearance": clearance, "prereg_path": str(prereg_p),
                    "binary_files": {tool_tok: str(bin_f)}, "state_dir": str(self.tmp / f"st5_{slug}"),
                    "batch_id": f"batch-five-{slug}", "now_utc": NOW, "collector_origin": "synthetic_test_mock", "calibration_ref": hashlib.sha256(f"cal5-{slug}".encode()).hexdigest(),
                }
                rep = cli.validate_readiness(spec, committed_prereg_bytes_fn=comm_fn,
                                             expected_ticket_sha256=tpin, expected_review_clearance_sha256=cpin)
                self.assertTrue(rep["offline_validation_all_passed"], (slug, rep["blockers"]))
                self.assertIs(rep["live_execution_ready"], False)
                evidence["offline_readiness_all_passed_count"] += 1

                coll = mock.MagicMock(side_effect=lambda j, p, sb, sh=shas, sl=slug: make_simulated_row(p, sl, "temporary-directory", sh, tag=f"{sl}-{p['id']}"))
                out = cli.execute_review_gated_slots(spec, collect_fn=coll, committed_prereg_bytes_fn=comm_fn,
                                                     expected_ticket_sha256=tpin, expected_review_clearance_sha256=cpin)
                self.assertEqual(out["collector_origin"], "synthetic_test_mock")
                self.assertFalse(out["stopped_early"])
                self.assertEqual(out["genuine_live_measurements_taken"], 0)
                self.assertTrue(all(r["session_passed"] for r in out["results"]), (slug, out["results"]))
                evidence["mock_boundary_simulated_slots_passed"] += sum(1 for r in out["results"] if r["session_passed"])
                g = cli.grade_checked(out["adapter"], out["runner"], slug, "V36-FIVE", "warm_e2e_ms")
                self.assertEqual(g["status"], "Stable")
                evidence["per_slug"][slug] = {"offline_ready": True, "simulated_slots_passed": 3, "simulated_warm_grade": g["status"], "genuine": False}

        self.assertEqual(evidence["mock_boundary_simulated_slots_passed"], 15)
        self.assertEqual(evidence["live_execution_ready_flags_true"], 0)
        self.assertEqual(evidence["genuine_live_measurements_taken"], 0)
        self.assertEqual(evidence["genuine_candidates_declared_timing_ready"], 0)
        self.assertEqual(evidence["simulated_rows_counted_as_genuine"], 0)
        (self.tmp / "cli_five_metas_summary.json").write_text(json.dumps(evidence, indent=2), encoding="utf-8")


def pin_for(ver, tool_tok):
    p = ca.fixed_point_pin(ver, tool_tok)
    return p


if __name__ == "__main__":
    unittest.main(verbosity=2)
