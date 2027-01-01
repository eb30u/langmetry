"""Permanent offline mock regression tests for Sibilant portable build wrapper.

Promoted from C04I reviewed fix:
- build = [["node", "build.js"]] (single command; survives V3 first-command narrowing)
- build.js resolves cached Sibilant 0.5.6 bin/sibilant offline and spawns via
  process.execPath (real node binary) with shell: false.

These tests never launch Node, Sibilant, compilers, or subprocesses: all process
APIs are hard-blocked via mocks. Wrapper contract tests use dependency-injected
fake spawn functions and synthetic package marker files only. Tests that touch
local campaign evidence skip cleanly on a clean checkout without work/v36.
"""
from __future__ import annotations

import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path, PurePosixPath
from unittest import mock

sys.dont_write_bytecode = True

ROOT = Path(__file__).resolve().parents[2]
IMPL_DIR = ROOT / "implementations" / "sibilant"
META_PATH = IMPL_DIR / "meta.json"
BUILD_JS_PATH = IMPL_DIR / "build.js"
C04I_SUMMARY = ROOT / "work" / "v36" / "C04I" / "C04I_SUMMARY.json"

EXPECTED_META_SHA256 = "34837d9f4eb2aab2384ec3e2a73f92fe267c475d60b481bb33bc02428cd32ac3"
EXPECTED_BJS_SHA256 = "1c5a60a3d67a9551f97462f7bb9c94c2f35cfacd02763a0bcea9090df02f9320"
CORE_SOURCE_SHA256 = "be03d3c80f4463cd070785956963d25c5438653434208e8f597e4c9a88528f30"


def _sha(p: Path) -> str:
    import hashlib
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


def _make_fake_pkg(root: Path, version: str, rel_pkg_dir: tuple[str, ...] = (".tools", "v35", "npm", "node_modules", "sibilant")) -> Path:
    pkg_dir = root.joinpath(*rel_pkg_dir)
    (pkg_dir / "bin").mkdir(parents=True, exist_ok=True)
    (pkg_dir / "package.json").write_text(json.dumps({"name": "sibilant", "version": version, "bin": {"sibilant": "./bin/sibilant"}}), encoding="utf-8")
    entry = pkg_dir / "bin" / "sibilant"
    entry.write_text("#!/usr/bin/env node\n// synthetic marker; never executed\n", encoding="utf-8")
    return entry.resolve()


def _mock_find_entry(script_dir: Path, path_env: str, delimiter: str) -> Path | None:
    """Pure-Python model of build.js findSibilantEntry .tools marker contract (never runs code)."""
    def valid(entry: Path):
        try:
            if not entry.is_file():
                return None
            pkg = json.loads(entry.parent.parent.joinpath("package.json").read_text(encoding="utf-8"))
            return entry.resolve() if pkg.get("version") == "0.5.6" else None
        except Exception:
            return None

    marker = tuple(p for p in (".tools", "v35", "npm", "node_modules", "sibilant", "bin", "sibilant"))
    starts = [script_dir.resolve()]
    for e in path_env.split(delimiter):
        if e and e.strip():
            starts.append(Path(e).resolve())
    seen: set[str] = set()
    for start in starts:
        cur = start
        while True:
            if str(cur) in seen:
                break
            seen.add(str(cur))
            hit = valid(cur.joinpath(*marker))
            if hit:
                return hit
            if cur.parent == cur:
                break
            cur = cur.parent
    return None


class SibilantBuildMockTests(unittest.TestCase):
    def setUp(self):
        self._patches = [
            mock.patch("subprocess.Popen", side_effect=AssertionError("Popen forbidden")),
            mock.patch("subprocess.run", side_effect=AssertionError("subprocess.run forbidden")),
            mock.patch("subprocess.call", side_effect=AssertionError("subprocess.call forbidden")),
            mock.patch("subprocess.check_call", side_effect=AssertionError("check_call forbidden")),
            mock.patch("subprocess.check_output", side_effect=AssertionError("check_output forbidden")),
            mock.patch("os.system", side_effect=AssertionError("os.system forbidden")),
        ]
        for p in self._patches:
            p.start()

    def tearDown(self):
        for p in self._patches:
            p.stop()

    def test_01_manifest_single_command_survives_first_command_narrowing(self):
        meta = json.loads(META_PATH.read_text(encoding="utf-8"))
        self.assertEqual(meta["build"], [["node", "build.js"]], "build must have exactly one alternative [node, build.js]")
        self.assertEqual(meta["run"], [["node", "calc.js"]], "native node run command must be preserved")
        self.assertEqual(meta["source"], "calc.sibilant")
        self.assertEqual(meta["source_files"], ["calc.sibilant", "build.js"])
        self.assertEqual(meta["compiler"]["version"], "0.5.6")
        self.assertTrue(BUILD_JS_PATH.is_file())

        from benchmarks.v351 import campaign
        v = campaign.variant_for("sibilant", meta)
        self.assertEqual(v["build"], ["node", "build.js"])
        self.assertEqual(v["run"], ["node", "calc.js"])
        # runs.py sets job meta[field] = [v[field]] and requires equality with meta[field].
        narrowed = dict(meta, build=[v["build"]], run=[v["run"]])
        self.assertEqual(narrowed["build"], meta["build"])
        self.assertEqual(narrowed["run"], meta["run"])

        # B03-style appended fallback at index 1 is dropped by narrowing — regression fixture only.
        b03_like = dict(meta, build=[["sibilant", "-o", ".", "calc.sibilant"], ["py", "-3", "build.py"]])
        self.assertEqual(campaign.variant_for("sibilant", b03_like)["build"], ["sibilant", "-o", ".", "calc.sibilant"])

    def test_02_manifest_schema_and_live_sources_validate_offline(self):
        spec = importlib.util.spec_from_file_location("vm_test_sibilant", ROOT / "scripts" / "validate_manifests.py")
        vm = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(vm)
        errors = vm.Errors()
        schema = vm.load_json(vm.SCHEMA_PATH, errors)
        meta = json.loads(META_PATH.read_text(encoding="utf-8"))
        vm.validate_manifest(meta, META_PATH, IMPL_DIR, schema, errors)
        self.assertEqual(errors.items, [])
        self.assertEqual(_sha(IMPL_DIR / "calc.sibilant"), CORE_SOURCE_SHA256)

    def test_03_pick_command_resolves_node_without_real_lookup(self):
        eng = _load_module("test_sibilant_engine_for_pick", ROOT / "tests" / "engine.py")
        meta = json.loads(META_PATH.read_text(encoding="utf-8"))

        def fake_which(name):
            return f"/mock/bin/{name}" if name in ("node", "sibilant") else None

        with mock.patch.object(eng.shutil, "which", side_effect=fake_which):
            chosen = eng.pick_command(meta["build"], Path("/synthetic/cwd"))
        self.assertEqual(chosen, ["node", "build.js"], "bare 'node' argv must pass through resolve_command unchanged")

        # If node were missing, pick_command fails closed (returns None) without subprocess.
        with mock.patch.object(eng.shutil, "which", side_effect=lambda name: None):
            self.assertIsNone(eng.pick_command(meta["build"], Path("/synthetic/cwd")))

    def test_04_build_js_exact_reviewed_hash_and_offline_cross_platform_statics(self):
        self.assertEqual(_sha(META_PATH), EXPECTED_META_SHA256)
        self.assertEqual(_sha(BUILD_JS_PATH), EXPECTED_BJS_SHA256)
        src = BUILD_JS_PATH.read_text(encoding="utf-8")
        code_lines = "\n".join(ln for ln in src.splitlines() if not ln.strip().startswith("//"))
        low = code_lines.lower()
        for forbidden in ("cmd.exe", "cmd /c", "powershell", "wsl", "npm install", "child_process.exec", "c:\\", "d:\\"):
            self.assertNotIn(forbidden, low)
        self.assertNotIn('split(";")', src)
        for required in (
            'const EXPECTED_VERSION = "0.5.6";',
            "process.execPath",
            "path.delimiter",
            "pkg.version !== EXPECTED_VERSION",
            "shell: false",
            'cwd: scriptDir',
            'stdio: "inherit"',
            'require.main === module',
            '[entry, "-o", ".", "calc.sibilant"]',
            'require.resolve("sibilant/package.json", { paths: [base] })',
        ):
            self.assertIn(required, src)

    def test_05_mock_wrapper_contract_cases_with_fake_spawn(self):
        fake_exec = "node"  # stand-in for process.execPath; never invoked

        def run_mock_main(script_dir, path_env, delimiter, fake_spawn):
            entry = _mock_find_entry(script_dir, path_env, delimiter)
            if not entry:
                return 1, []  # fail closed, 0 spawns
            calls = []

            def record_call(cmd, args, opts):
                calls.append((cmd, args, opts))
                return fake_spawn(cmd, args, opts)

            rc = record_call(fake_exec, [str(entry), "-o", ".", "calc.sibilant"],
                             {"cwd": str(script_dir.resolve()), "stdio": "inherit", "shell": False})
            return rc, calls

        with tempfile.TemporaryDirectory(prefix="sib_mock_") as td:
            base = Path(td)
            # 1) PATH-ancestor discovery from external sandbox outside repo, with spaces in repo path
            fake_repo = base / "repo with spaces"
            exp_entry = _make_fake_pkg(fake_repo, "0.5.6")
            ext_sandbox = base / "external_sandbox"
            ext_sandbox.mkdir()
            found = _mock_find_entry(ext_sandbox, str(fake_repo / "some" / "bin"), "|")
            self.assertEqual(found, exp_entry)

            # 2) Exact argv / cwd / shell:false contract and rc passthrough via injected fake spawn
            calls_seen = []
            def fake_spawn_ok(cmd, args, opts):
                calls_seen.append((cmd, args, opts))
                return 0
            rc, _ = run_mock_main(ext_sandbox, str(fake_repo), "|", fake_spawn_ok)
            self.assertEqual(rc, 0)
            self.assertEqual(len(calls_seen), 1)
            c_cmd, c_args, c_opts = calls_seen[0]
            self.assertEqual(c_cmd, fake_exec)
            self.assertEqual(c_args, [str(exp_entry), "-o", ".", "calc.sibilant"])
            self.assertEqual(c_opts["cwd"], str(ext_sandbox.resolve()))
            self.assertIs(c_opts["shell"], False)
            rc9, _ = run_mock_main(ext_sandbox, str(fake_repo), "|", lambda *a: 9)
            self.assertEqual(rc9, 9)

            # 3) Wrong version fails closed with zero spawns
            bad_repo = base / "repo_old"
            _make_fake_pkg(bad_repo, "0.4.9")
            rc_bad, calls_bad = run_mock_main(ext_sandbox, str(bad_repo), "|", fake_spawn_ok)
            self.assertEqual(rc_bad, 1)
            self.assertEqual(calls_bad, [])

            # 4) Custom delimiter splits PATH entries properly
            decoy = base / "no_marker_dir"
            decoy.mkdir()
            found_delim = _mock_find_entry(ext_sandbox, f"{decoy}|{fake_repo}", "|")
            self.assertEqual(found_delim, exp_entry)

            # 5) ScriptDir own checkout discovery with empty PATH
            script_in_repo = fake_repo / "implementations" / "sibilant"
            script_in_repo.mkdir(parents=True)
            self.assertEqual(_mock_find_entry(script_in_repo, "", "|"), exp_entry)

    def test_06_local_c04i_evidence_consistency_when_present(self):
        if not C04I_SUMMARY.is_file():
            self.skipTest("local work/v36/C04I evidence not present on this checkout (clean checkout)")
        summary = json.loads(C04I_SUMMARY.read_text(encoding="utf-8"))
        self.assertEqual(summary["staged_hashes_sha256"]["meta.json"], EXPECTED_META_SHA256)
        self.assertEqual(summary["staged_hashes_sha256"]["build.js"], EXPECTED_BJS_SHA256)
        self.assertEqual(summary["v3_narrowing"]["build"], ["node", "build.js"])
        self.assertEqual(summary["results"]["verify1159"]["calls_sha256"], "ccc79d5c943ec5131241e20eb8a369b21859ac339d630148f8378a60d93903e2")


if __name__ == "__main__":
    unittest.main(verbosity=2)
