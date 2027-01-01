"""Offline tests for A06+D01 corrected lock (runtimes/toolchains.lock.json).

CORRECTION CONTRACT: the default lock must NOT enable any untested real archive install
paths. All candidate hashes/paths/upstream/version metadata are offline candidates only.
Lock `targets` contain only explicit `install: "system-only"` entries with no version pins
or archive fields, preserving supported system (PATH) checks without lock-imposed pins.

Run ONLY this module (never full discovery, never live probes/tools):
    py -3.12 -B -m unittest tests.v36.test_pins -v

Evidence separation:
- `DefaultLockDisablesUnverifiedInstallTests` proves against the REAL default lock file that
  CLI `install --apply` (non-dry-run branch), `cache.prepare` non-dry-run, `plan_install`, and
  `install_archive` validation cannot trigger downloads, extraction/installs, subprocesses,
  version probes, or cache-authorized execution from `candidate_archives` entries.
- `SyntheticA05RFixtureCoverageTests` separately tests A05R receipt/layout/executable-subset
  mechanics using an explicitly constructed SYNTHETIC TEST-ONLY `TargetLock` built from
  candidate metadata and hand-written synthetic cache fixtures (never `install_archive`
  extraction, never real archives, never executing fixture binaries).
- Pure `normalize_version` + `verify_pins` functions verify pin math on strings without
  calling `probe_version` at all.
"""
from __future__ import annotations

import contextlib
import copy
import hashlib
import io
import json
import socket
import sys
import tempfile
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from tools.v36.toolchain import (
    Target,
    TargetLock,
    ToolResolution,
    cache,
    check_requirements,
    cli,
    find_cached_install,
    install_archive,
    load_catalog,
    load_lock,
    normalize_version,
    plan_install,
    resolve_command,
    resolve_tool,
    select_alternative,
    verify_pins,
)
from tools.v36.toolchain.model import SAFE_COMPONENT_RE, VERSION_PIN_RE, target_from_id
from tools.v36.toolchain import version as version_mod

LOCK_PATH = REPO / "runtimes" / "toolchains.lock.json"

# Synthetic offline strings for pure normalize_version() checks only (never executed).
SAMPLE_BANNERS = {
    "autohotkey": "AutoHotkey 2.0.36\n",
    "eui": "Euphoria 4.1.0\n",
    "fantom": "fanr 1.0.84\n",
    "purs": "0.15.17\n",
    "ring": "Ring 1.28\n",
    "tl": "0.24.8\n",
    "umka": "Umka 2.0\n",
}

BARE_TOKENS = {
    "autohotkey": ("autohotkey", "AutoHotkey64", "AutoHotkey64.exe"),
    "eui": ("eui",),
    "purs": ("purs",),
    "ring": ("ring",),
    "tl": ("tl",),
    "umka": ("umka",),
}

ARCHIVE_ONLY_FIELDS = {"sha256", "url", "local_path", "archive", "executables", "strip_components", "size"}
HIST_TIER = "historical_archive_layout_verified_pre_a05r"


def _sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _temp_dir():
    return tempfile.TemporaryDirectory(prefix="a06-pin-offline-test-")


class OfflineGuardTestCase(unittest.TestCase):
    """Hard-block network, fetches, subprocesses, and version probes for EVERY test."""

    def setUp(self):
        super().setUp()
        specs = [
            (urllib.request, "urlopen", "urlopen forbidden"),
            (urllib.request.OpenerDirector, "open", "Opener.open forbidden"),
            (socket.socket, "connect", "socket.connect forbidden"),
            (cache, "_fetch_source", "fetch_source forbidden"),
            (cache, "_default_fetcher", "default_fetcher forbidden"),
            (sys.modules["subprocess"], "run", "subprocess.run forbidden"),
            (version_mod, "probe_version", "probe_version forbidden"),
            (cli, "probe_version", "cli.probe_version forbidden"),
        ]
        self._guard_mocks = []
        for obj, attr, msg in specs:
            p = mock.patch.object(obj, attr, side_effect=AssertionError(msg))
            m = p.start()
            self.addCleanup(p.stop)
            self._guard_mocks.append(m)
        self.catalog = load_catalog()
        self.raw = json.loads(LOCK_PATH.read_text(encoding="utf-8"))

    def tearDown(self):
        # Assert zero forbidden side-effects happened even if code under test swallowed exceptions.
        for m in self._guard_mocks:
            self.assertEqual(m.call_count, 0, f"guard mock called: {m}")
        super().tearDown()


def _candidate_archive_asset(c: dict) -> dict:
    """Build an archive-shaped dict from a candidate for SEPARATE synthetic tests only."""
    return {
        "install": "archive",
        "version": c["normalized_version"],
        "url": c["url"],
        "archive": c["archive"],
        "sha256": c["sha256"],
        "size": c["size"],
        "strip_components": c["strip_components"],
        "executables": dict(c["executables"]),
    }


def _synthetic_test_lock(raw: dict, target_id: str, tool_filter=None) -> TargetLock:
    """Explicit SYNTHETIC TEST-ONLY lock built from candidate metadata (NOT the default lock file)."""
    tools = {}
    for key, c in raw["candidate_archives"].items():
        if c.get("verification_tier") != HIST_TIER or c["target_id"] != target_id or c["tool"] == "fantom":
            continue
        if tool_filter is not None and c["tool"] not in tool_filter:
            continue
        tools[c["tool"]] = _candidate_archive_asset(c)
    return TargetLock(target_id, tools)


def _populate_synthetic_cache(cache_root: Path, tool: str, target_id: str, entry: dict,
                              environment: str = "native") -> tuple[Path, str, dict]:
    """Hand-write a tiny A05R-shaped synthetic cache entry (never install_archive extraction)."""
    dest = cache.install_dir(cache_root, tool, entry["version"], target_id, entry["sha256"], environment=environment)
    dest.mkdir(parents=True, exist_ok=True)
    for rel in entry["executables"].values():
        fp = dest / rel
        fp.parent.mkdir(parents=True, exist_ok=True)
        if fp.name.lower().endswith(".exe"):
            payload = b"MZ\x90\x00FIXTURE_EXE_" + tool.encode() + b"\n"
        else:
            payload = b"\x7fELF\x02\x01\x01FIXTURE_ELF_" + tool.encode() + b"\n"
        fp.write_bytes(payload)
    nonexe_rel = "docs/LICENSE.fixture.txt"
    nonexe = dest / nonexe_rel
    nonexe.parent.mkdir(parents=True, exist_ok=True)
    nonexe.write_bytes(b"synthetic fixture non-executable marker payload\n")

    files = {}
    for p in sorted(dest.rglob("*")):
        if p.is_file() and p.name != "receipt.json":
            rel = p.relative_to(dest).as_posix()
            files[rel] = {"size": p.stat().st_size, "sha256": _sha256(p)}
    env_id = f"{target_id}/{environment}"
    receipt = {
        "schema_version": "1.0.0",
        "tool": tool, "version": entry["version"], "target": target_id,
        "environment": environment, "environment_id": env_id,
        "archive": entry.get("archive") or "zip",
        "sha256": entry["sha256"], "size": entry.get("size") or 1024,
        "url": entry.get("url") or "https://example.invalid/offline",
        "executables": dict(entry["executables"]),
        "files": files,
    }
    (dest / "receipt.json").write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    return dest, nonexe_rel, files


def _cli_json(args):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = cli.main(args)
    text = buf.getvalue()
    return rc, json.loads(text) if text.strip() else {}


class LockSchemaAndPinTests(OfflineGuardTestCase):
    def test_lock_loads_all_targets_with_zero_enabled_archive_entries(self):
        self.assertEqual(self.raw["schema_version"], "1.0.0")
        self.assertEqual(self.raw["provenance"]["fresh_archive_install_validated_under_a05r"], False)
        archive_total = 0
        system_only_total = 0
        for tid in self.raw["targets"]:
            lk = load_lock(LOCK_PATH, tid)
            self.assertEqual(lk.pins, {}, f"default lock must impose zero version pins on {tid}")
            for tool, e in lk.tools.items():
                self.assertEqual(e["install"], "system-only", f"{tid}/{tool} must be system-only until real A05R install verified")
                archive_total += int(e["install"] == "archive")
                system_only_total += int(e["install"] == "system-only")
                self.assertFalse(ARCHIVE_ONLY_FIELDS & set(e.keys()))
                self.assertIsNone(e.get("version"))
        self.assertEqual(archive_total, 0)
        self.assertGreaterEqual(system_only_total, 20)
        default_lk = load_lock(target_id="windows-x86_64")
        self.assertTrue(all(v["install"] == "system-only" for v in default_lk.tools.values()))

    def test_candidate_normalized_versions_pure_math_and_verify_pins(self):
        # Pure string normalization + verify_pins only; probe_version is globally mocked/blocked.
        for key, c in self.raw["candidate_archives"].items():
            nv = c.get("normalized_version")
            if nv is None:
                continue
            tool = c["tool"]
            with self.subTest(candidate=key):
                self.assertEqual(normalize_version(c["sample_probe_banner"], tool, self.catalog), nv)
                self.assertEqual(normalize_version(nv, tool, self.catalog), nv)
                self.assertEqual(verify_pins({tool: nv}, {tool: nv}, catalog=self.catalog), [])
                self.assertEqual([d.code for d in verify_pins({tool: nv}, {tool: "999.999.999"}, catalog=self.catalog)], ["PIN_MISMATCH"])
                self.assertEqual(c["sample_banner_is_synthetic"], True)

    def test_temurin_plus2_never_used_as_pin_and_eui_never_upstream_verified(self):
        java_cands = [c for k, c in self.raw["candidate_archives"].items() if k.startswith("java|")]
        self.assertTrue(java_cands)
        for c in java_cands:
            self.assertEqual(c["upstream_version"], "17.0.21.1+2")
            self.assertEqual(c["normalized_version"], "17.0.21.1")
            self.assertFalse(c["enabled_in_lock"])
        self.assertEqual([d.code for d in verify_pins({"java": "17.0.21.1+2"}, {"java": "17.0.21.1"}, catalog=self.catalog)], ["PIN_MISMATCH"])
        self.assertEqual(verify_pins({"java": "17.0.21.1"}, {"java": "17.0.21.1"}, catalog=self.catalog), [])

        for key, c in self.raw["candidate_archives"].items():
            if c["tool"] == "eui":
                self.assertFalse(c["upstream_published_checksum_matched"], f"{key} must not claim upstream checksum match")
                self.assertFalse(c["independent_upstream_checksum_matched"], f"{key} must never be independent upstream verified")
                self.assertEqual(c["candidate_sha256_basis"], "local_computed_download_sha256_only_not_upstream_verified")
                self.assertIn("not", c["checksum_note"].lower())
            elif c.get("verification_tier") == HIST_TIER:
                self.assertTrue(c["independent_upstream_checksum_matched"], f"{key} expected asset.digest match")


class CandidateMetadataAndLicenseTests(OfflineGuardTestCase):
    def test_all_44_candidates_disabled_and_all_16_historical_layouts_preserved(self):
        cands = self.raw["candidate_archives"]
        self.assertEqual(len(cands), 44)
        self.assertFalse(any(c["enabled_in_lock"] for c in cands.values()))
        self.assertFalse(any(c.get("default_lock_install_authorized", False) for c in cands.values()))
        for c in cands.values():
            self.assertFalse(c.get("fresh_a05r_archive_install_validated", True))
        hist = [c for c in cands.values() if c["verification_tier"] == HIST_TIER]
        self.assertEqual(len(hist), 16)
        for c in hist:
            self.assertEqual(c["symlink_count_historical"], 0)
            self.assertEqual(c["link_or_special_count_historical"], 0)
            self.assertRegex(c["sha256"], r"^[0-9a-f]{64}$")
            self.assertEqual(c["strip_components"], 0)
            tool = c["tool"]
            self.assertIn(tool, c["executables"])
            rel = c["executables"][tool]
            self.assertFalse(rel.startswith("/") or ".." in rel.split("/"))
            self.assertTrue(c["url"].startswith("https://"))
            self.assertIsInstance(c["size"], int)
            # All 16 must map to an explicit system-only lock entry in their target (never archive).
            lk_tools = self.raw["targets"][c["target_id"]]["tools"]
            self.assertIn(tool, lk_tools)
            self.assertEqual(lk_tools[tool]["install"], "system-only")

    def test_system_only_targets_preserve_no_host_pins_and_candidate_fields_stay_out(self):
        for tid, tdata in self.raw["targets"].items():
            for tool, e in tdata["tools"].items():
                self.assertEqual(set(e.keys()), {"install"})
                self.assertEqual(e["install"], "system-only")
        # Candidate-only tools are absent from targets.tools (never leak url/sha into lock tools).
        for tool in ("node", "java", "go", "zig", "nu", "pwsh", "rebol3", "elm"):
            for tid, tdata in self.raw["targets"].items():
                self.assertNotIn(tool, tdata["tools"])

    def test_checksum_algorithms_and_sidecar_distinction(self):
        for key, c in self.raw["candidate_archives"].items():
            sha = c.get("sha256")
            if sha is not None:
                self.assertRegex(sha, r"^[0-9a-f]{64}$")
            if c["verification_tier"] == "npm_sri_sha512_and_packaging_disabled":
                self.assertIsNone(sha)
                self.assertTrue(c["integrity_sri"].startswith("sha512-"))
                self.assertRegex(c["shasum_sha1"], r"^[0-9a-f]{40}$")
            if c["tool"] == "elm":
                self.assertTrue(c["has_install_lifecycle_script"])
        for key in ("purs|windows-x86_64", "purs|linux-x86_64", "purs|linux-arm64", "purs|macos-arm64"):
            c = self.raw["candidate_archives"][key]
            self.assertRegex(c["sidecar_sha1_not_sha256"], r"^[0-9a-f]{40}$")
            self.assertNotEqual(c["sidecar_sha1_not_sha256"], c["sha256"])

    def test_license_and_provenance_metadata_honest(self):
        lics = self.raw["licenses"]
        for t in ("autohotkey", "eui", "fantom", "purs", "ring", "tl", "umka", "node", "go", "java", "nu", "pwsh"):
            self.assertTrue(lics[t]["license_text_verified"])
            self.assertRegex(lics[t]["license_text_sha256"], r"^[0-9a-f]{64}$")
        for t in ("zig", "rebol3", "spago", "coffeescript", "livescript", "rescript", "elm"):
            self.assertFalse(lics[t]["license_text_verified"])
        self.assertTrue(any("LGPL" in x and "GMP" in x for x in lics["purs"]["caveats"]))
        prov = self.raw["provenance"]
        self.assertFalse(prov["fresh_archive_install_validated_under_a05r"])
        self.assertFalse(prov["real_archive_binaries_executed"])
        self.assertFalse(prov["real_cache_installs_performed_by_a06_final"])
        self.assertFalse(prov["default_lock_authorizes_archive_install"])
        self.assertFalse(prov["default_lock_authorizes_cached_real_install_from_lock"])
        self.assertEqual(prov["default_lock_archive_entries_enabled"], 0)


class DefaultLockDisablesUnverifiedInstallTests(OfflineGuardTestCase):
    """Prove the REAL default lock cannot authorize real installs even with --apply."""

    def test_cli_install_apply_non_dry_run_branch_never_installs_or_fetches(self):
        for tid in self.raw["targets"]:
            with _temp_dir() as td_s, mock.patch.object(cli, "install_archive") as m_cli_install, \
                 mock.patch.object(cache, "install_archive") as m_cache_install, \
                 mock.patch.dict("os.environ", {"PATH": ""}, clear=True):
                m_cli_install.side_effect = AssertionError("cli.install_archive must never be called")
                m_cache_install.side_effect = AssertionError("cache.install_archive must never be called")
                cdir = Path(td_s) / "cache"
                rc, env = _cli_json(["install", "--apply", "--target", tid, "--lock", str(LOCK_PATH), "--cache", str(cdir), "--json"])
                self.assertEqual(rc, 0, env)
                self.assertTrue(env["ok"], env)
                self.assertFalse(env["data"]["dry_run"], "test must exercise the actual non-dry-run --apply branch")
                self.assertTrue(env["data"]["results"])
                self.assertTrue(all(r["status"] == "manual-system-only" for r in env["data"]["results"]), env["data"]["results"])
                self.assertEqual(m_cli_install.call_count, 0)
                self.assertEqual(m_cache_install.call_count, 0)
                self.assertFalse(cdir.exists(), "manual-system-only --apply must not create cache dir")

    def test_cli_install_apply_candidate_only_tools_blocked_without_install_archive(self):
        with _temp_dir() as td_s, mock.patch.object(cli, "install_archive") as m_cli_install, \
             mock.patch.object(cache, "install_archive") as m_cache_install, \
             mock.patch.dict("os.environ", {"PATH": ""}, clear=True):
            m_cli_install.side_effect = AssertionError("must not install candidate-only tools")
            m_cache_install.side_effect = AssertionError("must not install candidate-only tools")
            cdir = Path(td_s) / "cache"
            rc, env = _cli_json([
                "install", "--apply", "--tools", "node", "java", "go", "zig", "rebol3",
                "--target", "windows-x86_64", "--lock", str(LOCK_PATH), "--cache", str(cdir), "--json",
            ])
            self.assertNotEqual(rc, 0)
            self.assertFalse(env["ok"])
            self.assertEqual(m_cli_install.call_count, 0)
            self.assertEqual(m_cache_install.call_count, 0)
            self.assertFalse(cdir.exists())

    def test_prepare_non_dry_run_never_calls_install_archive(self):
        # Function-level non-dry-run prepare against default lock: all entries system-only -> resolve system tool path.
        with _temp_dir() as td_s, mock.patch.object(cache, "install_archive") as m_install, \
             mock.patch("tools.v36.toolchain.resolve.resolve_tool") as m_rt:
            m_install.side_effect = AssertionError("archive install forbidden")
            m_rt.side_effect = lambda tool, *a, **kw: ToolResolution(tool, None, None, "missing", None, ())
            lk = load_lock(LOCK_PATH, "windows-x86_64")
            target = target_from_id("windows-x86_64")
            cdir = Path(td_s) / "cache"
            state = Path(td_s) / "state" / "state.json"
            report = cache.prepare(target, sorted(lk.tools), lk, self.catalog, cdir,
                                   resume=True, state_path=state, offline=True, env={"PATH": ""}, probe=False)
            self.assertEqual(m_install.call_count, 0)
            self.assertFalse(report.ok)  # no system tools on empty PATH -> manual install needed, none auto-run
            self.assertTrue(all(r["status"] == "failed" for r in report.results))
            self.assertTrue(all("TOOL_NOT_FOUND" in (r.get("error") or "") or "not found" in (r.get("error") or "").lower() for r in report.results))
            # Every file written is confined to the auto-deleted temp state/cache paths (state JSON only).
            written = [p for p in Path(td_s).rglob("*") if p.is_file()]
            self.assertTrue(all(p.is_relative_to(state.parent) for p in written), [str(p) for p in written])

    def test_plan_install_all_manual_system_only_and_system_only_entries_rejected_by_install_archive(self):
        for tid in self.raw["targets"]:
            lk = load_lock(LOCK_PATH, tid)
            target = target_from_id(tid)
            with _temp_dir() as td_s:
                cdir = Path(td_s) / "cache"
                plan = plan_install(lk, target, self.catalog, cache_dir=cdir)
                self.assertEqual(plan.diagnostics, [])
                self.assertTrue(plan.entries)
                self.assertTrue(all(item["action"] == "manual-system-only" for item in plan.entries), plan.entries)
                self.assertFalse(cdir.exists())
                # Direct install_archive on a lock targets entry fails CHECKSUM_REQUIRED before fetch/mkdir.
                for tool, e in lk.tools.items():
                    asset = dict(e, tool=tool, target=tid, environment="native")
                    with self.assertRaises(Exception) as cm:
                        install_archive(asset, cdir, dry_run=False, offline=True)
                    self.assertIn(getattr(cm.exception, "diagnostic", None).code, {"CONFIG_INVALID", "CHECKSUM_REQUIRED"})
                    # Even with a version supplied, missing sha256 still fails before fetch/mkdir.
                    asset2 = dict(asset, version="0.0.0")
                    with self.assertRaises(Exception) as cm2:
                        install_archive(asset2, cdir, dry_run=False, offline=True)
                    self.assertEqual(getattr(cm2.exception, "diagnostic", None).code, "CHECKSUM_REQUIRED")
                self.assertFalse(cdir.exists())

    def test_default_lock_never_authorizes_cache_hits_even_with_populated_synthetic_cache(self):
        # Populate synthetic caches using candidate layouts, then verify DEFAULT lock refuses them.
        for tid in ("windows-x86_64", "linux-x86_64"):
            with _temp_dir() as td_s:
                td = Path(td_s)
                croot = td / "cache"
                cwd = td / "cwd"
                cwd.mkdir()
                synth_lk = _synthetic_test_lock(self.raw, tid)
                self.assertTrue(synth_lk.tools)
                for tool, e in synth_lk.tools.items():
                    _populate_synthetic_cache(croot, tool, tid, e, environment="native")
                default_lk = load_lock(LOCK_PATH, tid)
                target = target_from_id(tid)

                for tool, e in synth_lk.tools.items():
                    # Positive control: synthetic test-only lock DOES find the verified synthetic fixture.
                    rt_synth = resolve_tool(tool, target, synth_lk, self.catalog, env={"PATH": ""}, cache_dir=croot)
                    self.assertEqual(rt_synth.source, "cache")
                    # Default lock refuses cache lookup (no pin/sha on system-only entries).
                    rt_def = resolve_tool(tool, target, default_lk, self.catalog, env={"PATH": ""}, cache_dir=croot)
                    self.assertNotEqual(rt_def.source, "cache", f"default lock authorized cache for {tool}")
                    self.assertIsNone(rt_def.executable)
                    self.assertIsNone(rt_def.expected_version)

                    rc_def = resolve_command([tool, "calc"], cwd, target, env={"PATH": ""},
                                             lock=default_lk, catalog=self.catalog, cache_dir=croot)
                    self.assertNotEqual(rc_def.source, "cache")
                    self.assertFalse(rc_def.ok)

                meta = {"run": [[next(iter(synth_lk.tools)), "calc"]]}
                sel = select_alternative(meta, "run", cwd, target, env={"PATH": ""},
                                         lock=default_lk, catalog=self.catalog, cache_dir=croot)
                self.assertFalse(sel.ok, "default lock select_alternative must not pull from unverified cache")
                diags = check_requirements(meta, target, default_lk, self.catalog, env={"PATH": ""}, cwd=cwd, cache_dir=croot, probe=False)
                self.assertIn("TOOL_NOT_FOUND", {d.code for d in diags if d.severity == "error"})

    def test_supported_system_checks_via_path_preserved_without_lock_pins(self):
        # Synthetic PATH executables are never executed (subprocess.run and probe_version blocked globally).
        tid = "windows-x86_64"
        with _temp_dir() as td_s:
            bindir = Path(td_s) / "system bin"
            bindir.mkdir()
            for name in ("tl.exe", "lua.exe", "umka.exe"):
                (bindir / name).write_bytes(b"MZ-fixture-system-exe")
            env = {"PATH": str(bindir), "PATHEXT": ".EXE"}
            lk = load_lock(LOCK_PATH, tid)
            target = target_from_id(tid)
            cwd = Path(td_s)

            rc_tl = resolve_command(["tl", "gen", "calc.tl"], cwd, target, env=env, lock=lk, catalog=self.catalog, cache_dir=Path(td_s) / "nocache")
            self.assertTrue(rc_tl.ok)
            self.assertEqual(rc_tl.source, "path")
            self.assertIsNone(rc_tl.version)

            rt_umka = resolve_tool("umka", target, lk, self.catalog, env=env, cache_dir=Path(td_s) / "nocache")
            self.assertEqual(rt_umka.source, "path")
            self.assertIsNone(rt_umka.version)
            self.assertIsNone(rt_umka.expected_version)

            meta = {"slug": "teal", "toolchain": ["tl"], "run": [["lua", "calc.lua"]], "build": [["tl", "gen", "calc.tl"]]}
            diags = check_requirements(meta, target, lk, self.catalog, env=env, cwd=cwd, cache_dir=Path(td_s) / "nocache", probe=False)
            self.assertFalse([d for d in diags if d.severity == "error"], [d.as_dict() for d in diags])
            self.assertNotIn("PIN_UNVERIFIED", {d.code for d in diags})


class SyntheticA05RFixtureCoverageTests(OfflineGuardTestCase):
    """SEPARATE synthetic coverage of A05R receipt/layout/executable mechanics.

    Uses an explicit in-memory TargetLock built from candidate metadata — NEVER the default
    lock file and never an enabled entry in the default lock file.
    """

    def test_synthetic_test_lock_layout_receipt_and_executables_all_12(self):
        count_checked = 0
        for tid in self.raw["targets"]:
            synth_lk = _synthetic_test_lock(self.raw, tid)
            if not synth_lk.tools:
                continue
            with _temp_dir() as td_s:
                td = Path(td_s)
                croot = td / "cache root"
                cwd = td / "cwd"
                cwd.mkdir()
                target = target_from_id(tid)
                for tool, entry in synth_lk.tools.items():
                    with self.subTest(target=tid, tool=tool):
                        count_checked += 1
                        dest, nonexe_rel, files = _populate_synthetic_cache(croot, tool, tid, entry, environment="native")
                        self.assertEqual(dest.parent.name, f"{tid}--native")
                        self.assertEqual(dest.name, entry["sha256"].lower()[:12])
                        found = find_cached_install(croot, tool, tid, entry["version"], entry, environment="native", token=tool)
                        self.assertIsNotNone(found)
                        rt = resolve_tool(tool, target, synth_lk, self.catalog, env={"PATH": ""}, cache_dir=croot)
                        self.assertEqual(rt.source, "cache")
                        self.assertIsNone(rt.version)
                        self.assertEqual(rt.expected_version, entry["version"])
                        self.assertEqual(rt.archive_sha256, entry["sha256"])
                        self.assertEqual(rt.verified_sha256, _sha256(rt.executable))
                        for tok in BARE_TOKENS[tool]:
                            rc = resolve_command([tok, "calc"], cwd, target, env={"PATH": "", "PATHEXT": ".EXE"},
                                                 lock=synth_lk, catalog=self.catalog, cache_dir=croot)
                            self.assertEqual(rc.source, "cache")
                            self.assertEqual(rc.argv[1:], ["calc"])
                        ph = resolve_command([f"{{tool:{tool}}}/{entry['executables'][tool]}", "ok"], cwd, target, env={"PATH": ""},
                                             lock=synth_lk, catalog=self.catalog, cache_dir=croot)
                        self.assertTrue(ph.ok)
                        bad = resolve_command([f"{{tool:{tool}}}/../outside.txt"], cwd, target, env={"PATH": ""},
                                              lock=synth_lk, catalog=self.catalog, cache_dir=croot)
                        self.assertFalse(bad.ok)
                        self.assertIn("TOOL_PLACEHOLDER_ESCAPE", {d.code for d in bad.rejections})
        self.assertEqual(count_checked, 12)

    def test_synthetic_tamper_inventory_receipt_env_and_subset_rules(self):
        entry = _synthetic_test_lock(self.raw, "windows-x86_64").tools["tl"]
        with _temp_dir() as td_s:
            croot = Path(td_s) / "cache"
            dest, nonexe_rel, _ = _populate_synthetic_cache(croot, "tl", "windows-x86_64", entry, environment="native")
            exe_fp = dest / entry["executables"]["tl"]
            orig_exe = exe_fp.read_bytes()
            nonexe_fp = dest / nonexe_rel
            orig_nonexe = nonexe_fp.read_bytes()
            receipt_fp = dest / "receipt.json"
            orig_receipt = receipt_fp.read_bytes()

            def hit():
                return find_cached_install(croot, "tl", "windows-x86_64", entry["version"], entry, environment="native", token="tl")

            self.assertIsNotNone(hit())
            exe_fp.write_bytes(orig_exe + b"tamper")
            self.assertIsNone(hit())
            exe_fp.write_bytes(orig_exe)
            nonexe_fp.write_bytes(orig_nonexe + b"tamper")
            self.assertIsNone(hit())
            nonexe_fp.write_bytes(orig_nonexe)
            extra = dest / "extra_untracked.bin"
            extra.write_bytes(b"x")
            self.assertIsNone(hit())
            extra.unlink()
            self.assertIsNotNone(hit())
            rj = json.loads(receipt_fp.read_text(encoding="utf-8"))
            rj["environment"] = "wsl2"
            receipt_fp.write_text(json.dumps(rj), encoding="utf-8")
            self.assertIsNone(hit())
            receipt_fp.write_bytes(orig_receipt)
            self.assertIsNone(find_cached_install(croot, "tl", "windows-x86_64", entry["version"], entry, environment="wsl2", token="tl"))
            self.assertIsNone(find_cached_install(croot, "tl", "windows-x86_64", entry["version"], entry, environment="container-linux", token="tl"))
            wsl_dest = cache.install_dir(croot, "tl", entry["version"], "windows-x86_64", entry["sha256"], environment="wsl2")
            self.assertTrue(wsl_dest.parent.name.endswith("--wsl2"))
            bad_entry = copy.deepcopy(entry)
            bad_entry["executables"] = {"tl": nonexe_rel}
            self.assertIsNone(find_cached_install(croot, "tl", "windows-x86_64", entry["version"], bad_entry, environment="native", token="tl"))

    def test_synthetic_check_requirements_cache_resolution_probe_false_only(self):
        entry = _synthetic_test_lock(self.raw, "windows-x86_64").tools["tl"]
        with _temp_dir() as td_s:
            td = Path(td_s)
            croot = td / "cache"
            _populate_synthetic_cache(croot, "tl", "windows-x86_64", entry, environment="native")
            synth_lk = TargetLock("windows-x86_64", {"tl": entry})
            meta = {"run": [["tl", "gen", "calc.tl"]], "build": [["tl", "gen", "calc.tl"]], "toolchain": ["tl"]}
            # probe=False ONLY (no version probes anywhere in these tests).
            diags = check_requirements(meta, target_from_id("windows-x86_64"), synth_lk, self.catalog,
                                       env={"PATH": ""}, cwd=td, cache_dir=croot, probe=False)
            self.assertNotIn("TOOL_NOT_FOUND", {d.code for d in diags if d.severity == "error"})
            self.assertIn("PIN_UNVERIFIED", {d.code for d in diags})


class DryRunPlannerTests(OfflineGuardTestCase):
    def test_dry_run_planners_on_default_lock_report_manual_only_and_write_nothing(self):
        for tid in self.raw["targets"]:
            lk = load_lock(LOCK_PATH, tid)
            target = target_from_id(tid)
            with _temp_dir() as td_s:
                cdir = Path(td_s) / "no_cache"
                plan = plan_install(lk, target, self.catalog, cache_dir=cdir)
                self.assertEqual(plan.diagnostics, [])
                self.assertTrue(all(e["action"] == "manual-system-only" for e in plan.entries))
                self.assertFalse(cdir.exists())

    def test_cli_dry_run_install_prepare_list_manual_only(self):
        for tid in ("windows-x86_64", "linux-x86_64", "linux-arm64", "macos-arm64"):
            for cmd_args in (["install", "--dry-run"], ["prepare", "--dry-run", "--offline"], ["list"]):
                with _temp_dir() as td_s, mock.patch.dict("os.environ", {"PATH": ""}, clear=True):
                    cdir = Path(td_s) / "no_cache"
                    rc, env = _cli_json(cmd_args + ["--target", tid, "--lock", str(LOCK_PATH), "--cache", str(cdir), "--json"])
                    self.assertEqual(rc, 0, env.get("diagnostics"))
                    self.assertTrue(env["ok"])
                    self.assertFalse(cdir.exists())
                    if cmd_args[0] != "list":
                        self.assertTrue(env["data"]["dry_run"])
                        self.assertTrue(all(e["action"] == "manual-system-only" for e in env["data"]["entries"]))


if __name__ == "__main__":
    unittest.main()
