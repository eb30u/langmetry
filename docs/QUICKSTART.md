# Langmetry Quick Start

This quick start gets a new checkout from `git clone` to **safe offline validation in minutes**, without assuming local caches, running benchmarks or launching unreviewed toolchains. Langmetry was formerly named **Polycalc**; older docs and records use that name.

- Repository URL: `https://github.com/eb30u/langmetry`
- Long-term goal: independent implementations of one calculator contract across many programming languages (historical target 1,500 in BRIEF §4), studied with explicit correctness and measurement provenance. During V3.6, language count is **not** expanded toward 200.
- **License and dataset status (read first):** no project-wide license has been granted; check individual files and dependency notices before reuse (`docs/v36/LICENSING.md`). Both dataset bundles `datasets/v0.1-beta` and `datasets/v0.2-beta` are marked **`LOCAL ONLY - PENDING RIGHTS AND USER RELEASE AUTHORIZATION`** — do not redistribute or upload them as public artifacts. `work/` and private evidence directories are local operational state, **not** part of a clean clone and **not** prerequisites for anything on this page.

## 1. What you need (and what you do not)

**Minimum for offline manifest, unit and registry checks (zero calculator toolchains needed):**
- Python **3.12** (`py -3.12` on Windows with Python Launcher; `python` / `python3` 3.12 on other platforms — invoke from PowerShell as `py -3.12` or `python` as applicable).
- Git (to clone/checkout a specific commit).

**Not needed for offline checks — and never assumed present:**
- Gitignored `.tools/` or `.env/` directories, `env.ps1` local cache activation, local prebuilt calculator `.exe`/ELF files, or `work/` mission directories.
- Benchmark timing tools or a quiet benchmark machine. **Never run benchmarks as part of a quick start.**

**Additional prerequisites only for frozen dataset bundle checks (optional, local):** `pyarrow` (and `numpy`/`scipy`/`psutil` per `benchmarks/v3/requirements.lock` for the full V3.5 guard unit tests). Provision Python packages in an isolated virtual environment beforehand using owner-approved pinned versions — do not install packages during a benchmark/timing window. Full guard tests (`tests.v36.test_measurement_guard`) additionally import `psutil`, `numpy` and `scipy`; they are intentionally not part of the zero-install 65-test suite below.

## 2. Clone and inspect a specific commit

For reproducible work always record the exact commit, not a moving branch name. Clone from canonical URL into a new directory and check it out in PowerShell:

```powershell
# Example only: set $CommitSha to a full 40-hex commit SHA supplied by the project/owner.
# Leave empty to inspect the default branch without claiming frozen-commit reproduction.
$CommitSha = ''
git clone https://github.com/eb30u/langmetry.git langmetry-work
Set-Location langmetry-work
if ($CommitSha -ne '') {
  git checkout --detach $CommitSha
  if ($LASTEXITCODE -ne 0) { throw "Commit checkout failed" }
}
git rev-parse HEAD
git status --porcelain=v1
```

On a clean fresh clone `git status --porcelain=v1` prints nothing. **Never run `git checkout`/`git restore` inside an existing dirty workspace to "make it clean"** — that can discard uncommitted work. Use a separate clone directory instead.

**Pre-freeze note for V3.6:** at the current pre-freeze campaign parent commit (`8ab0c4e2f3c24ac3287be0a51662d62d49515eee`), V3.6 protocol files, `tools/v36/`, `tests/v36/` and `runtimes/toolchains.lock.json` are still untracked local workspace additions. They must be included by the owner's Gate-3/freeze commit before a clean clone contains them and before `.github/workflows/offline-validation.yml` can run the 65-test unit step on GitHub. Steps 3–4 below work on any clean checkout that has those files committed; if a test module or lock file is absent, that checkout predates their commit — report it missing rather than creating fake substitutes.

## 3. Run safe offline checks (no calculators, no benchmarks, no probes)

Run from the repository root in PowerShell. On non-Windows shells use `python` or `python3` (Python 3.12) with the same script/module arguments — never run Windows REBOL and never invoke bare `bash` on Windows.

```powershell
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:PYTHONHASHSEED = '0'

# A. Validate all implementation manifests against schema and cross-field rules (stdlib only)
py -3.12 -B scripts/validate_manifests.py
if ($LASTEXITCODE -ne 0) { throw "Manifest validation failed" }

# B. Stdlib-only offline unit suite (65 tests: toolchain resolution/pins/cache + static metrics)
#    Verified to pass with third-party imports blocked and without work/ or .tools/.
py -3.12 -B -m unittest tests.v36.test_toolchain_cache_cli tests.v36.test_pins tests.v36.test_toolchain_remediation tests.v36.test_static_metrics
if ($LASTEXITCODE -ne 0) { throw "Offline unit tests failed" }

# C. Frozen policy and default lock content hashes (LF-normalized so checkout CRLF/LF settings do not cause false failures)
$pyHashes = @'
import hashlib
expected = {
    "docs/v3/METRIC_VALIDATION.md": "6f7b78af4855584f759f586761130faa9d6ce0e40da13039097c09202a754b75",
    "runtimes/toolchains.lock.json": "3db31407d2791c3e2dc44d48ad6f70ae514575583997775f6f936ede40e83750",
}
for rel, want in expected.items():
    b = open(rel, "rb").read()
    raw_h = hashlib.sha256(b).hexdigest()
    lf_h = hashlib.sha256(b.replace(b"\r\n", b"\n")).hexdigest()
    print(rel, "raw=", raw_h, "lf_norm=", lf_h)
    assert lf_h == want, f"frozen content hash mismatch: {rel}"
'@
$pyHashes | py -3.12 -B -
if ($LASTEXITCODE -ne 0) { throw "Frozen policy/lock content check failed" }
```

Expected results:
- **A:** `PASS: schema and 102 manifest(s) are valid`, exit `0`.
- **B:** `Ran 65 tests` and `OK`, exit `0`.
- **C:** `lf_norm` values equal `6f7b78af4855584f759f586761130faa9d6ce0e40da13039097c09202a754b75` (frozen metric admission policy 3.5.0 document content) and `3db31407d2791c3e2dc44d48ad6f70ae514575583997775f6f936ede40e83750` (default `system-only` toolchain lock), and exit is `0`. The `raw` hash for the policy file equals what frozen `validation35.POLICY` computes on that checkout — on a clean LF checkout it is `6f7b78af…` rather than historical V3.5.1's `35f370…` (which came from a mixed-EOL local file; see `docs/v36/REPRODUCTION.md` §4.1). Any `lf_norm` difference means file content changed — investigate before proceeding.

The narrow public CI equivalent is `.github/workflows/offline-validation.yml` (`permissions: contents: read`, no `pip install`, no benchmark/build/calculator runs, no uploads and no `work/`/`.tools/` access). Legacy workflows such as `.github/workflows/correctness.yml` run cross-language toolchains and `tests/engine.py` and are a separate, older CI track.

## 4. Optional local frozen bundle checks (requires `pyarrow`; private, read-only)

Datasets are `LOCAL ONLY`; run these locally only, never as public redistribution steps.

- **v0.2-beta (`v0.2-beta` bundle):** from repository root run `py -3.12 -B scripts/check_beta02.py datasets/v0.2-beta`. Expected output `54 checksums, 11 tables, 20256 total rows: bundle consistency checks passed`, exit `0`. It checks hashes, CSV/JSONL/Parquet equality, per-field schemas and privacy patterns, and is checkout-line-ending portable.
- **v0.1-beta (`v0.1-beta` bundle):** use the self-contained portable validator in **`docs/v36/REPRODUCTION.md` §5.4** (`V01_PORTABLE_BUNDLE_INTEGRITY PASS`, exit `0` on clean LF, clean CRLF and current worktree layouts).
  - Do **not** expect upstream `py -3.12 -B scripts/check_beta35.py datasets/v0.1-beta` to exit 0 on a clean checkout: its raw-byte checksum and live-source hash lines depend on original Windows worktree line-ending mixtures and stale pre-fix `icon` source hash (§5.3–§5.4). The original script and frozen metadata must stay untouched; **never** pass its `--website` flag (it overwrites website files).

## 5. Running a calculator's correctness tests (optional, launches a subprocess)

This is **not** part of offline CI. Running correctness tests executes an implementation with its own interpreter/compiler toolchain. Choose only a language whose toolchain you have independently installed and verified, and work on a clean isolated copy — never run correctness concurrently with any benchmark window.

Before running `tests/verify_v35.py` note three behaviors verified from source (`docs/v36/REPRODUCTION.md` §6):
1. It **never builds** — run the manifest's declared `build` yourself first if the language needs compilation.
2. It **has no built-in REBOL quarantine and no environment sandbox** — it spawns the manifest `run[0]` command inheriting your full shell environment (`sp.run` without `env=`). Never pass `rebol` (quarantined on Windows) or `bash` (bare Bash restriction on Windows), and never expose secrets in the parent environment.
3. It writes new private transcripts to `work/v35/evidence/<slug>/<timestamp>/` (`results.json` and `calls.json`) — keep that folder local and private. `results.json` contains `language, passed, tests, static, randomized, seed, sources, failures` (not `meta_sha256` or `transcript_sha256`; compute those externally from `meta.json` and `calls.json`).

Example for the **Python** implementation (its `run` uses Python itself; verify `implementations/python/meta.json` first). PowerShell example with explicit slug guard:

```powershell
$Slug = 'python'
if ($Slug -notmatch '^[a-z0-9][a-z0-9._-]*$' -or $Slug -eq 'rebol' -or $Slug -eq 'bash') {
  throw 'Rejected or quarantined slug'
}
py -3.12 -B tests/verify_v35.py $Slug
if ($LASTEXITCODE -ne 0) { Write-Warning "Acceptance reported failures — preserve the new evidence folder for inspection" }
```

Interpretation: pass means `exit 0`, `passed=true`, `failures=[]` and expected `tests` (`1,159` base; `1,160` for `fantom`, `fish`, `nickle`, `pike`, `ring`). Exact historical `calls.json` hash equality with `registry/correctness-v35.json` is a stricter check — report both separately and never edit the frozen registry yourself to record a local result.

## 6. Repository map and where to go next

| Path | What it contains | Notes |
|---|---|---|
| `spec/SPEC.md`, `spec/manifest.schema.json`, `docs/MANIFEST.md` | Normative calculator CLI/stdin contract and manifest schema | Read before editing any calculator |
| `implementations/<slug>/` | Independent source files and `meta.json` | Only `source` + `source_files` are copied into clean sandboxes |
| `tests/vectors/`, `tests/random_cases.py`, `tests/verify_v35.py` | Vectors (136 raw entries / 135 non-blank streamed), deterministic generator, V3.5 acceptance | Named extra regressions give 1,160 on 5 slugs |
| `tests/engine.py`, `benchmarks/runner/bench.py` | Legacy V1/V2 correctness and benchmark engines | Indicative/dev paths — not Gate-3 V3.6 timing |
| `benchmarks/v2/`, `benchmarks/v3/`, `benchmarks/v351/` | Frozen V2/V3.4/V3.5.1 workloads, collector 3.4.0, policy 3.5.0 grader, campaign/screen/dataset code | Frozen collector and grader — do not edit or monkeypatch |
| `docs/v3/METRIC_VALIDATION.md` | Frozen metric admission policy 3.5.0 | SHA-256 pinned in reproduction protocol; never edit to relax gates |
| `tools/v36/` | V3.6 guard (`measurement_guard.py`, pure/unwired), toolchain resolution (`toolchain/`), Windows PATH helper (`windows_profile.ps1`), static metrics | Untracked pre-freeze until owner commits |
| `runtimes/policy.json`, `runtimes/toolchains.lock.json` | Policy defaults and `system-only` lock | Policy `network_access=false` is intent, not OS isolation |
| `website/` | Static HTML/JS playground and research pages | Static site only — does not run benchmarks itself |

**Next documents:**
- Contribute a fix or language change: `CONTRIBUTING.md`
- Understand active architecture layers (V1/V2 vs V3/V3.5.1/V3.6 and guard wiring): `docs/ARCHITECTURE.md`
- Full independent reproduction protocol and clean freeze rules: `docs/v36/REPRODUCTION.md`
- Which platforms/slugs are tested vs staged vs unverified: `docs/v36/PORTABILITY.md`
- Toolchain lock and pin rules: `docs/v36/TOOLCHAINS.md`
- Dependencies, rights and licenses: `docs/v36/DEPENDENCIES.md`, `docs/v36/LICENSING.md`
- Milestones and Gate-3 path: `CHANGELOG.md`, `ROADMAP.md`
