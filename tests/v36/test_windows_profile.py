"""Offline non-timing tests for tools/v36/windows_profile.ps1 (A02 per-process Windows PATH helper).

Scope: command selection, child ambient PATH verification, Bash-only Git PATH isolation,
fail-closed wrong-executable rejection, per-process PATH non-mutation, exit-status preservation,
lightweight direct smoke (single expressions only), and version provenance via probed --version.
Never runs WSL, builds, installs, 1,159 suites, or timing measurements.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "tools/v36/windows_profile.ps1"
A02_TMP = REPO / "work/v36/A02/test_tmp"

EXPECTED_REL = {
    "nushell": ".tools/v35/nushell/nu.exe",
    "ring": ".tools/v35/ring/ring/bin/ring.exe",
    "umka": ".tools/v35/umka-lang/umka_2.0_windows_msvc/umka.exe",
}


def base_controlled_env():
    env = dict(os.environ)
    # Controlled PATH WITHOUT nu/ring/umka/Git directories so helper must supply them per-process.
    env["PATH"] = os.pathsep.join([r"C:\Windows\System32", r"C:\Windows"])
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env


def invoke_helper(args, env=None, timeout=60):
    cmd = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(SCRIPT), *args]
    return subprocess.run(cmd, cwd=str(REPO), env=env or base_controlled_env(),
                          capture_output=True, text=True, timeout=timeout, errors="replace")


def check_only_json(slug, extra=(), env=None):
    r = invoke_helper(["-Slug", slug, "-CheckOnly", "-AsJson", *list(extra)], env=env)
    txt = r.stdout.strip()
    start = txt.find("{")
    obj = json.loads(txt[start:]) if start >= 0 else None
    return r, obj


class TestWindowsProfileHelper(unittest.TestCase):
    def test_01_script_exists_and_ps_syntax_clean(self):
        self.assertTrue(SCRIPT.is_file(), "tools/v36/windows_profile.ps1 missing (RED before implementation)")
        code = (
            "$e=$null; [void][System.Management.Automation.Language.Parser]::ParseFile("
            f"'{str(SCRIPT)}',[ref]$null,[ref]$e); if($e.Count){{exit 1}}else{{exit 0}}"
        )
        r = subprocess.run(["powershell", "-NoProfile", "-Command", code], capture_output=True, timeout=30)
        self.assertEqual(r.returncode, 0, "PowerShell AST parse errors")

    def test_02_checkonly_resolution_child_ambient_and_bash_git_isolation(self):
        for slug in ("nushell", "ring", "umka", "bash"):
            with self.subTest(slug=slug):
                r, obj = check_only_json(slug)
                self.assertEqual(r.returncode, 0, f"{slug} CheckOnly failed: {r.stderr} {r.stdout}")
                self.assertIsNotNone(obj)
                self.assertTrue(obj.get("ok"), obj)
                self.assertTrue(obj.get("child_ambient_verified"), "child ambient PATH resolution not verified")
                pstr = obj["path"]
                pl = pstr.lower()
                if slug in EXPECTED_REL:
                    exp = (REPO / EXPECTED_REL[slug]).resolve()
                    got = Path(obj["resolved"]["tool"]).resolve()
                    self.assertEqual(got, exp)
                    # Git bash dirs must NOT be injected for non-bash profiles (Bash Git PATH isolated)
                    self.assertNotIn("git\\usr\\bin", pl)
                    self.assertNotIn("git\\bin", pl)
                else:
                    bash_path = Path(obj["resolved"]["bash"])
                    awk_path = Path(obj["resolved"]["awk"])
                    self.assertTrue(bash_path.is_file())
                    self.assertTrue(awk_path.is_file())
                    self.assertIn("git\\usr\\bin", str(bash_path).lower())
                    self.assertIn("git\\usr\\bin", str(awk_path).lower())
                    for bad in ("system32", "syswow64", "windowsapps"):
                        self.assertNotIn(bad, str(bash_path).lower())
                    self.assertIn("git\\usr\\bin", pl)

    def test_03_per_process_only_no_parent_or_inprocess_path_mutation(self):
        before = os.environ["PATH"]
        # In-process & invocation inside one PowerShell process: $env:Path must be unchanged after call
        ps_script = (
            "$before = $env:Path; "
            f"$null = & '{str(SCRIPT)}' -Slug bash -CheckOnly; "
            "if ($before -ceq $env:Path) { 'PATH_UNCHANGED_TRUE' } else { 'PATH_CHANGED_FALSE' }"
        )
        r = subprocess.run(["powershell", "-NoProfile", "-Command", ps_script],
                           env=base_controlled_env(), capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("PATH_UNCHANGED_TRUE", r.stdout, f"helper mutated $env:Path in calling scope: {r.stdout}")
        self.assertEqual(os.environ["PATH"], before)

    def test_04_fail_closed_on_wrong_or_missing_executables(self):
        with tempfile.TemporaryDirectory(dir=str(A02_TMP)) as td:
            tmp = Path(td)
            # Case A: fake repo with non-PE text nu.exe -> must fail closed, never run wrong exe
            fake_repo = tmp / "fake_repo"
            nu_fake = fake_repo / ".tools/v35/nushell/nu.exe"
            nu_fake.parent.mkdir(parents=True)
            nu_fake.write_bytes(b"echo HACKED > marker.txt")
            fake_meta = fake_repo / "implementations/nushell"
            fake_meta.mkdir(parents=True)
            shutil.copy2(REPO / "implementations/nushell/meta.json", fake_meta / "meta.json")
            r_a, obj_a = check_only_json("nushell", extra=["-RepoRoot", str(fake_repo)])
            self.assertNotEqual(r_a.returncode, 0, f"non-PE wrong nu accepted: {r_a.stdout}")
            self.assertFalse((fake_meta / "marker.txt").exists())

            # Case B: fake GitRoot with non-PE bash.exe -> fail closed
            fake_git = tmp / "fake_git"
            (fake_git / "usr/bin").mkdir(parents=True)
            (fake_git / "usr/bin/bash.exe").write_bytes(b"not a PE binary")
            (fake_git / "usr/bin/awk.exe").write_bytes(b"not a PE binary")
            r_b, _ = check_only_json("bash", extra=["-GitRoot", str(fake_git)])
            self.assertNotEqual(r_b.returncode, 0)

            # Case C: fake GitRoot with PE-header bash but missing awk.exe -> fail closed on awk dependency
            fake_git2 = tmp / "fake_git_no_awk"
            (fake_git2 / "usr/bin").mkdir(parents=True)
            (fake_git2 / "usr/bin/bash.exe").write_bytes(b"MZ" + b"\x00" * 256)
            r_c, _ = check_only_json("bash", extra=["-GitRoot", str(fake_git2)])
            self.assertNotEqual(r_c.returncode, 0, "bash profile accepted Git root without awk.exe")

    def test_05_lightweight_direct_smoke_and_exit_status_preserved(self):
        # Single-expression direct smoke on original manifests (no timing recorded, no 1159)
        for slug in ("nushell", "ring", "umka", "bash"):
            with self.subTest(slug=slug):
                r_ok = invoke_helper(["-Slug", slug, "-ExtraArgs", "2+3*4"])
                self.assertEqual(r_ok.returncode, 0, f"{slug} smoke failed rc={r_ok.returncode}: {r_ok.stderr[-200:]}")
                lines = [ln for ln in r_ok.stdout.splitlines() if ln.strip()]
                self.assertTrue(lines, f"{slug} empty stdout")
                self.assertAlmostEqual(float(lines[-1].strip()), 14.0, delta=1e-9)

        # Exit status pass-through: '1/0' returns exit code 1 per calculator CLI protocol
        for slug in ("nushell", "bash"):
            with self.subTest(err_slug=slug):
                r_err = invoke_helper(["-Slug", slug, "-ExtraArgs", "1/0"])
                self.assertEqual(r_err.returncode, 1,
                                 f"{slug} exit status not preserved (want 1, got {r_err.returncode}): out={r_err.stdout} err={r_err.stderr}")

        # Argument with spaces passed as one ExtraArgs element (native quoting check)
        r_sp = invoke_helper(["-Slug", "nushell", "-ExtraArgs", "2 + 3 * 4"])
        self.assertEqual(r_sp.returncode, 0, r_sp.stderr)
        self.assertAlmostEqual(float(r_sp.stdout.strip().splitlines()[-1]), 14.0, delta=1e-9)

    def test_06_version_provenance_on_launched_path(self):
        # Child Python runs with ambient PATH = helper path; bench.probe_tool_version must find real versions
        sys.path.insert(0, str(REPO))
        from benchmarks.runner import bench as bench_mod
        results = {}
        for slug in ("nushell", "ring", "umka", "bash"):
            r, obj = check_only_json(slug)
            self.assertEqual(r.returncode, 0, r.stderr)
            path_val = obj["path"]
            meta = json.loads((REPO / f"implementations/{slug}/meta.json").read_text(encoding="utf-8-sig"))
            tools = list(meta.get("toolchain") or [])
            # Run probe in child Python whose os.environ['PATH'] is exactly the helper path
            child_code = (
                "import json, os, sys; sys.path.insert(0, sys.argv[1]); "
                "from benchmarks.runner import bench as b; "
                "tools = json.loads(sys.argv[2]); "
                "out = {t: b.probe_tool_version(t, sys.argv[3], dict(os.environ)) for t in tools}; "
                "print(json.dumps({t: {'status': d['status'], 'version': d['version'], 'resolved': d['resolved_executable']} for t, d in out.items()}))"
            )
            env_c = dict(os.environ, PATH=path_val)
            rc = subprocess.run([sys.executable, "-B", "-X", "utf8", "-c", child_code,
                                 str(REPO), json.dumps(tools), str(REPO / f"implementations/{slug}")],
                                env=env_c, capture_output=True, text=True, timeout=120, errors="replace")
            self.assertEqual(rc.returncode, 0, rc.stderr[-300:])
            info = json.loads(rc.stdout.strip())
            results[slug] = info
            for t, d in info.items():
                if slug == "umka" and t == "umka":
                    # Umka 2.0 treats every CLI arg as a script path and prints its version banner with rc=1
                    # only when run with NO arguments. bench.probe_tool_version requires rc==0 for
                    # --version/-version/version, so it reports 'unavailable' — documented bench limitation.
                    self.assertTrue(d["resolved"], "umka resolved path missing")
                    env_u = dict(os.environ, PATH=path_val)
                    ru = subprocess.run([d["resolved"]], cwd=str(REPO / "implementations/umka"), env=env_u,
                                        input=b"", capture_output=True, text=True, timeout=20, errors="replace")
                    lines_u = [ln.strip() for ln in (ru.stdout or "").splitlines() if ln.strip()]
                    import re as _re
                    m_u = _re.search(r"Umka\s+\d+\.\d+", lines_u[0] if lines_u else "")
                    self.assertIsNotNone(m_u, f"umka no-arg version banner not found: rc={ru.returncode} out={ru.stdout[:200]!r}")
                    d["usage_banner_version_line"] = lines_u[0]
                    d["version_from_usage_banner"] = m_u.group(0)
                    d["bench_probe_note"] = "bench.probe_tool_version rc==0 restriction cannot probe Umka no-arg banner (rc=1); banner verified directly"
                    results[slug] = info
                    continue
                self.assertEqual(d["status"], "passed", f"{slug} tool {t} probe failed: {d}")
                self.assertTrue(d["version"], f"{slug} tool {t} version None")
                self.assertTrue(d["resolved"], f"{slug} tool {t} resolved None")
            if slug == "bash":
                bv = info["bash"]["version"]
                self.assertIn("bash", bv.lower())
                self.assertNotIn("wsl", bv.lower())
                self.assertIn("git\\usr\\bin", info["bash"]["resolved"].lower().replace("/", "\\"))
                self.assertIn("git\\usr\\bin", info["awk"]["resolved"].lower().replace("/", "\\"))
            else:
                expected_dir = (REPO / EXPECTED_REL[slug]).parent.resolve()
                self.assertEqual(Path(next(iter(info.values()))["resolved"]).parent.resolve(), expected_dir)
        out_dir = REPO / "work/v36/A02/evidence"
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "version_provenance_probe.json").write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    unittest.main(verbosity=2)
