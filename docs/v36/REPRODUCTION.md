# Langmetry V3.6 Independent Reproduction Protocol

> **Preservation notice.** This is an unfinished pre-freeze protocol. See [the pause handoff](../../HANDOFF.md) first. The public export omits restricted inputs. The inline archive check in §5.4 is insufficient to establish authenticity. Do not certify an archive from that snippet. The replacement `tools/v36/verify_archive.py` awaits independent review. No execution approval is implied.

- **Status:** Offline verification procedure is usable on a clean checkout. The timed/resource path is **prospective and not authorized by this document**. No V3.6 measurement may run until **Gate 3** owner/Astra approval, a frozen commit recording the exact protocol and preregistration hashes, an externally pre-pinned Gate-3 ticket, and a reviewed runner integration exist.
- **Frozen baseline preserved:** collector **3.4.0**, language protocol `polycalc.language/3.1`, admission policy **3.5.0** (`docs/v3/METRIC_VALIDATION.md` — historical V3.5.1 recorded policy digest `35f370bfc0e563bfee61dc4a38ac70237a58e99c3cfbe1285d85b504fe6e0879`; raw policy digest is checkout-EOL sensitive, see §4.1 table before asserting hashes on a clean clone), historical datasets and V3.5.1 decisions unchanged.
- **Methodology status:** `docs/v36/PREREGISTRATION.md` is **DRAFT ONLY — NOT IN FORCE** until Gate 3 freeze. Its outer guard rules supplement, and never modify, frozen collector/grader code. **`tools/v36/measurement_guard.py` is implemented and unit-tested but is not wired into any live runner** (§3).
- **Privacy:** all paths below are repository-relative. Public reports must not contain user-profile paths, machine names, host fingerprints, raw plans/transcripts, toolchain caches or private command lines.
- **Pre-freeze Git state (verified at D05 close):** at parent HEAD `8ab0c4e2f3c24ac3287be0a51662d62d49515eee`, `docs/v36/`, `tools/v36/`, `tests/v36/` and `runtimes/toolchains.lock.json` are **untracked in Git** and the working tree is dirty. A clean clone of that HEAD therefore **does not contain** this protocol, `PREREGISTRATION.md`, the guard, the guard tests, `pins.lock.json` or `toolchains.lock.json` at all. Clean-checkout reproduction below is valid **only after the owner creates a Gate-3 freeze commit that actually tracks those files**. Running §5 in the current campaign workspace is local pre-freeze verification only and must never be reported as clean-checkout provenance.

---

## 1. Scope, independence and non-negotiable rules

1. Reproduce **three separate series** and never pool their plans, transcripts or cohorts:
   - **Correctness acceptance** — V3.5 protocol checks (`1,159` base checks; five named implementations have one additional regression check, `1,160` total).
   - **Untimed static/eligibility inventory** — source/artifact facts, non-timing screen eligibility and reasons only.
   - **Timed/resource measurement** — Standard sessions and admission decisions only.
2. An independent operator/reviewer must be distinct from the original author/operator. `Verified` needs separate signed review; `Independently Reproduced` needs a second independent operator **and host** with linked, reviewed concordant results. Never self-promote or automate either status.
3. Preserve every historical file, failed attempt, invalid observation and orphan evidence item. Never weaken tests, tolerances, thresholds, gates or frozen checks. Never retain only favorable observations or rerun to chase a preferred status.
4. The following are prohibited in V3.6: `allow_platform_change=True`; pooling different hosts/platforms/execution methods into one unrestricted ranking; editing `benchmarks/v3/validation35.py` or `docs/v3/METRIC_VALIDATION.md`; Windows live REBOL execution (quarantine remains in force); invoking a bare `bash` shell on Windows; auto-running untrusted install scripts; and changing OS power/security settings without owner authorization.
5. **No local-only data is a public prerequisite.** Gitignored/untracked caches, build outputs, generated binaries, private evidence directories and local toolchain trees are not part of a clean checkout. Use the repository's tracked inputs plus independently provisioned, recorded toolchains and dependencies.

## 2. Evidence classes, privacy and rights boundary

| Class | Examples | Reproduction rule |
|---|---|---|
| **Tracked repository artifacts** | `implementations/`, `tests/vectors/`, `tests/verify_v35.py`, `tests/random_cases.py`, benchmark code under `benchmarks/`, `registry/`, `runtimes/`, `datasets/`, docs under `docs/` | Obtain from the frozen commit only; verify checked-in hashes and bundle manifests. |
| **Restricted private evidence** | Raw measurement plans/records, `environment.json`, CLI transcripts, local command lines, host/user identifiers, calibrated traces, private ledger/receipts | Keep in operator-controlled restricted storage. Never publish or attach as a reproduction prerequisite. |
| **Local-only caches and toolchains** | `.tools/`, `.env/`, local SDKs/packages, build directories, jars, `.exe`/DLL outputs and downloaded archives | Provision independently under approved procedure; never assume presence, copy into releases, or use as public prerequisites. |
| **Sanitized projection** | Dataset tables and explicit status/cohort fields after owner rights and privacy review | May be shared only in the approved scope. A projection cannot recreate the private host conditions or exact private plans. |

- **Rights:** the repository grants no project-wide license, and both dataset cards mark bundles `LOCAL ONLY - PENDING RIGHTS AND USER RELEASE AUTHORIZATION`. Do not publish source bundles, compiled binaries, toolchain archives or datasets without owner/rights review. See `docs/v36/LICENSING.md`.
- **Privacy:** no absolute drive/user-profile paths, hostnames, usernames, API tokens, secret environment values or raw host metadata in public files. `runtimes/policy.json` strips listed secret environment names but still allows variables such as `HOME`, `USERPROFILE` and `APPDATA`; treat process environments and private logs as sensitive.
- The dataset privacy checkers (`scripts/check_beta35.py`, `scripts/check_beta02.py`) scan for user/host/secret patterns, but passing a checker is not a substitute for owner review of host hardware, raw samples and third-party data.

## 3. Draft rules versus actually enforced rules

| Component | Current status | What is actually enforced |
|---|---|---|
| Frozen collector 3.4.0, protocol 3.1, admission policy 3.5.0 | **Frozen / existing code** | `benchmarks/v3/runs.py`, `benchmarks/v3/measurement.py`, `benchmarks/v2/engine.py` and `benchmarks/v3/validation35.py` apply their existing validation/grade logic wherever called. Historical failures and datasets stay unchanged. |
| V3.6 preregistration (`docs/v36/PREREGISTRATION.md`) | **DRAFT — not in force** | Binding only after Gate 3 owner/Astra approval and a frozen commit recording its exact SHA-256. |
| `tools/v36/measurement_guard.py` (guard version `1.0.0`) | **Implemented and unit-tested; not wired live** | Pure helpers, ledger, custody wrapper, stage guard and Gate-3 ticket predicate enforce rules **only when an external caller explicitly calls them**. The module launches no process, sleep or probe. |
| Gate-3 live authorization (`measurement_guard.py` predicate/`collect_under_gate3`) | **Self-hash/shape predicate implemented; no live collector wired** | `collect_under_gate3` refuses an injected callable unless `verify_gate3_ticket` passes against an externally pre-pinned `ticket_sha256` — but `verify_gate3_ticket` binds **only ticket self-hash and field shape** (E04R tested it accepts `policy_sha256="0"*64`, `prereg_sha256="f"*64` and non-ISO window strings when ticket hash matches). It never checks `prereg_sha256` against disk or `policy_sha256` against runtime `validation35.POLICY`. There is no approved V3.6 live timing command in the repository today. |
| Outer adapter `tools/v36/campaign_adapter.py` (`ADAPTER_VERSION = "2.0.0"`, C06B) | **Outer adapter module exists (untracked pre-freeze); default live-collection OFF; not historical runner** | Module docstring (lines 1–14) states outer adapter only, no process/timer/calculator spawning itself, **default mode live-collection OFF**. `_verify_ticket` (lines 815–828) calls `mg.require_gate3_authorization`, enforces single-ticket `bound_ticket_sha256`, checks `ticket["policy_sha256"] == validation35.POLICY` and `plan["recipe"]["validation35"] == ticket["policy_sha256"]`, parses ISO-UTC window and caller `now_utc` requiring `w_end > w_start` and `w_start <= now_dt <= w_end`. Still **lacks `prereg_sha256` disk/commit check** and **uniform raw policy EOL pin** (`validation35.POLICY` itself varies with checkout EOL); `compute_environment_digest` also accepts any caller 64-hex `policy_sha256`. Wrapper must add §7 checks. |
| `tools/v36/verify_archive.py` (`1.0.0`) + `tests/v36/test_verify_archive.py` | **Implemented offline verifier + 22 stdlib unit tests (E04F)** | Strict externally pinned `v0.1-beta` archive verifier (§5.4) and hermetic synthetic unit tests (injected `parquet_reader`, zero third-party imports, zero subprocesses). Launches no calculators/probes/builds and performs no timing. Not a live runner component; not part of `measurement_guard.py`. |
| Historical live entrypoints (`runs.execute`, `benchmarks/v351/campaign.py`, `benchmarks/v351/screen.py`, historical stage scripts) | **NOT V3.6-gated** | They do not call `StageGuard`, `run_custodied_attempt`, environment gates or Gate-3 authorization. They must not be presented as compliant V3.6 reproduction commands. `runs.execute(..., allow_platform_change=True)` remains possible in frozen code and is prohibited for V3.6. |
| Ring/Umka probe specs, untimed determinism and persistent-capability adjudicators | **Proposed/implemented helpers; not wired into live screen** | Pure helpers exist in `measurement_guard.py`; proposed catalog specs are not in live `tools/v36/toolchain/catalog.json`. Legacy first-line/generic probes are unsafe for Ring and Umka. |
| Toolchain lock `runtimes/toolchains.lock.json` | **Corrected lock enforced by offline tests** | Default `targets` contain **0 archive entries** and **20 `system-only` entries**; all **44** `candidate_archives` records are disabled metadata only. The lock authorizes no archive or cached real installation. |

## 4. Clean source, frozen inputs and version provenance

### 4.1 Clean source and freeze record

Before Gate 3, the frozen commit must include this protocol, `docs/v36/PREREGISTRATION.md`, the guard module and its tests, acceptance inputs, benchmark code, lock/policy files and dataset checksums as required by the owner. For a reproduction attempt:

1. Use a fresh clone/checkout of the **exact frozen commit** in a new controlled directory. Do not copy untracked or ignored caches, local binaries or private evidence into it. Confirm with `git ls-files` that every freeze file is **tracked in that commit**, not merely present on disk (§5.1 checks this automatically).
2. Record in the private run record:
   - repository URL `https://github.com/eb30u/langmetry` and full commit SHA (`git rev-parse HEAD`), plus expected frozen commit SHA from the Gate-3 owner record;
   - clean-tree check (`git status --porcelain=v1` must be empty, including no untracked files) and `git diff --stat` (must be empty for frozen tracked inputs);
   - SHA-256 of this protocol, `docs/v36/PREREGISTRATION.md`, `tools/v36/measurement_guard.py`, `runtimes/toolchains.lock.json`, `runtimes/policy.json`, `benchmarks/v3/requirements.lock`, `docs/v3/METRIC_VALIDATION.md`, `tests/verify_v35.py`, `tests/random_cases.py`, `registry/correctness-v35.json`, and benchmark workload/collector files (exact command in §5.1);
   - SHA-256 of `datasets/v0.1-beta/checksums/sha256.json` and `datasets/v0.2-beta/checksums/sha256.json`.
3. Never rewrite historical files to make a reproduction match. Preserve both the original and new evidence and report the discrepancy. Note that `git archive` of a dirty/uncommitted tree omits untracked files; only a commit-based clone/checkout is valid clean-source evidence.

Known baseline identifiers to verify (not substitutes for the full freeze record):

| Item | Frozen value / fact |
|---|---|
| Admission policy | version `3.5.0`. **EOL-sensitive policy digest (E04 verified):** frozen `validation35.py:11–13` computes `POLICY` as SHA-256 of **raw worktree bytes** of `docs/v3/METRIC_VALIDATION.md`. Historical V3.5.1 recorded digest `35f370bfc0e563bfee61dc4a38ac70237a58e99c3cfbe1285d85b504fe6e0879` corresponds to the original machine's mixed-EOL worktree file (`1` CRLF + `20` lone LF, `i/lf w/mixed`). The pure-LF git blob hashes to `6f7b78af4855584f759f586761130faa9d6ce0e40da13039097c09202a754b75` (= LF-normalized hash on all layouts), and an all-CRLF materialization hashes to `af5ed234ca14606189ef0ca5e5833d3c07d271731210c65b52ab3123c497cf7a`. Content integrity check is `lf_sha` (`6f7b78af…`); Gate-3 freeze must pin checkout EOL for this file (or `.gitattributes` rule) and pin the resulting `validation35.POLICY` in ticket/preregistration so every cohort host computes the identical digest — never edit frozen `validation35.py` and never relabel historical `35f370…` records |
| Collector / language protocol | `benchmarks/v3` `VERSION = "3.4.0"`; `PROTOCOL = "polycalc.language/3.1"` |
| Guard | `tools/v36/measurement_guard.py`, `GUARD_VERSION = "1.0.0"` |
| Toolchain lock | `runtimes/toolchains.lock.json` SHA-256 `3db31407d2791c3e2dc44d48ad6f70ae514575583997775f6f936ede40e83750`; 0 archive / 20 system-only entries; 44 disabled candidate records |
| Toolchain pins lock | `tools/v36/toolchain/pins.lock.json` has empty `targets`; exact pins must come from verified releases, never fabricated |
| V3.5.1 milestone-100 dataset metadata | source commit `289993f57921f7c02918431774212fa0e9858b58`; export HEAD `f080a408b2f754262e8ca6efebe32049526643ce`; preregistration SHA-256 `6dcd63c414e57512e893685aae359a27c0179d310680ec7bd39a3234300f7d7f` |
| `datasets/v0.1-beta` | 92 files, 91 checksum-manifest entries; preserved unchanged |
| `datasets/v0.2-beta` | 55 files (54 checksum entries), 11 tables, 20,256 total rows; no Verified/Independently Reproduced statuses; local-only release status |
| `registry/correctness-v35.json` | 102 passing entries; total `118,223` checks; `static=136` for every entry; pre-freeze file SHA-256 `12c6dd97c72c6f6dc2ccbfbd6f52a9603a097d447929dc12f0372d523f8eb1d1` |
| `tests/verify_v35.py` / `tests/random_cases.py` | pre-freeze SHA-256 `1f7742f95e4a80d0156f5f6bc50f91b4fcb5f96c239b1e04b2520e476d0d7898` / `6d9710c753427318148acb1de286b02b6ca94e1a9a0085d9b0ef3d022836da2f` |
| `tools/v36/measurement_guard.py` | pre-freeze file SHA-256 `1b153af8be5f9671a67326098ad0be8626896ad29c254fb4ce459ad6ac04c7a8` (re-verify after any reviewed change before Gate 3) |
| Frozen `datasets/v0.2-beta` `implementations` / `validation` tables | `implementations`: 102 rows = **100 `language` + 2 `dialect`**; `validation`: 1,326 metric decisions = **221 Stable, 356 Experimental, 107 Insufficient Evidence, 564 Unavailable, 78 Unsupported**, **0 Verified / Independently Reproduced** |

### 4.2 Correctness acceptance inputs and exact `1,159` / `1,160` difference

The V3.5 protocol is defined by `tests/verify_v35.py`, `tests/random_cases.py`, `tests/vectors/*.json` and `registry/correctness-v35.json`:

- `tests/vectors/*.json`: 9 files, 136 entries; one blank-expression entry is filtered by the test stream, leaving **135 non-empty fixed vector checks**. The registry's `static` field is `len(vectors) = 136`, not the stream count.
- Fixed edge cases: **13** boundary/extras checks.
- Randomized cases: **1,000** distinct non-empty valid expressions: `verify_v35.py` calls `generate_cases(4000, 1500)`, keeps items containing `"expected"`, deduplicates by `expr`, and stops at 1,000.
- Single-shot CLI checks: **10** (including empty input, flag orders, errors and `ans`).
- Stateful stdin `ans` session: **1**.
- Base total: `135 + 13 + 1,000 + 10 + 1 = 1,159` checks.
- Five named slugs add exactly one language-specific regression counter each: **`fantom`, `fish`, `nickle`, `pike`, `ring`** → **1,160** checks each.
- Aggregate: `97 × 1,159 + 5 × 1,160 = 118,223` checks over 102 passing implementations.

**`tests` is logical checks, not subprocess invocations.** The base suite spawns **14** subprocess calls (3 stream groups + 10 single-shot CLI + 1 stdin `ans` session). `fantom`, `nickle`, `pike` and `ring` spawn **15** calls; **`fish` spawns 16 calls** because its single regression check runs a second `call([], "1/00\n")`. Never assert `len(calls.json) == tests`.

Do not treat 1,159 as universal for those five slugs, and do not weaken or replace the named regressions. For each slug, verify `meta_sha256` (SHA-256 of `implementations/<slug>/meta.json` bytes — note angle brackets here are notation, not PowerShell syntax), `sources` hashes, `passed=true`, `failures=[]`, `static=136`, `randomized=1000`, `seed=1500`, and `tests` equal to `1159` or `1160` as above. `transcript_sha256` in the registry is the SHA-256 of raw `calls.json` bytes; **`results.json` contains neither `meta_sha256` nor `transcript_sha256`** (its fields are `language, passed, tests, static, randomized, seed, sources, failures`, verified on archived evidence), so compute those two hashes externally as in §6.

**Verified pre-freeze source drift (do not misread as registry corruption):** against `registry/correctness-v35.json` in the D05 workspace (HEAD `8ab0c4e2…`), **2 `meta_sha256`** values differ (`angelscript`, `beanshell`, whose manifests/wrappers are being modified by V3.6 workers) and **12 declared source files across 10 slugs** differ (`cobol/build.cmd`, `euphoria/run.py`, `fantom/run.py`, `gorillascript/build.cjs`, `oberon/build.cmd`, `oberon/run.py`, `octave/run.py`, `purescript/src/Main.js`, `purescript/src/Main.purs`, `rebol/run.py`, `red/calc.red`, `rhai/src/main.rs`). Separately, 2 `source_sha256` values in `datasets/v0.1-beta` (`icon`, `purescript`) differ from **this dirty worktree** — but for different root causes traced in D05B (§5.4): `purescript` differs **only** from uncommitted campaign edits (`src/Main.purs` constant-stack `runLineLoopFFI` refactor; its HEAD blob `31ea31f2…` still equals frozen v0.1), whereas `icon` is **pre-existing committed provenance drift** (frozen `c3181f9e…` is the pre-subnormal-fix blob from commit `2187a482…`; commit `fb129910…` changed `calc.icn` and `registry/correctness-v35.json` together before `289993f`/`f080a4`, so `icon` fails line-47 even on clean historical snapshot commits). Moreover, raw-byte line-47 hashes are EOL-dependent because `.gitattributes` enforces LF only on `datasets/v0.2-beta`, not on `implementations/**`: a clean uniform-LF checkout matches only **58/90** v0.1 source hashes and a clean all-CRLF checkout matches only **30/90** (empirically verified on raw-blob LF and archive-CRLF layouts). Never treat `check_beta35.py` line 47 as a clean-checkout pass gate or overwrite frozen files to chase it. Finally, in frozen `datasets/v0.2-beta` `implementations.jsonl`, the historical `angelscript` build and `beanshell` run command strings reference `../../.tools/v35/...` (gitignored, absent from clean checkout); V3.6 wrapper changes do not make those historical `.tools` paths public prerequisites.

### 4.3 Standard measurement inputs and known configuration

- Workload version: `benchmarks/v2/workloads.py` `VERSION = "stdin/2.0"`; Standard mode (`config(mode="standard", seed=1500)`) fixes `levels=L1..L8`, `size=10000`, `precision=0.0`, `timeout=60`, `warmup=3`, `samples=30`, `maximum=30`, `repeats=5`, `counters=False`.
- Persistent protocol: `1 + 3 + 30` responses; 30 post-warmup latencies analyzed. Persistent `series` is expected only when predeclared from the untimed screen; nonpersistent implementations must record `persistent_reason` in both passes and grade `persistent_ms` as `Unsupported`.
- Resource replay: paired pass only, `resource_interval_ms=20`, `Timing.observe=False`; process-tree resource metrics remain uncalibrated (`Experimental` at best).
- Frozen files to verify: `benchmarks/v2/workloads.py`, `benchmarks/v2/engine.py`, `benchmarks/v2/adapters.py`, `benchmarks/v3/runs.py`, `benchmarks/v3/measurement.py`, `benchmarks/v3/science.py`, `benchmarks/v3/validation35.py`, `benchmarks/v3/requirements.lock`, `runtimes/policy.json`, and `docs/v3/METRIC_VALIDATION.md`.

### 4.4 Python and toolchain provenance

- Use **Python 3.12** (`py -3.12 -B` in repository documents) and record the exact patch/implementation/executable and full installed distribution freeze (§5.1 records interpreter identity and relevant installed distributions via stdlib `importlib.metadata`, with no pip network check). `benchmarks/v3/requirements.lock` pins only four direct packages: `numpy==2.2.6`, `scipy==1.17.0`, `pyarrow==20.0.0`, `psutil==7.2.2`; other imports (`radon`, `jsonschema`, CI `pyyaml`/`hy`) and transitive dependencies are not pinned in tracked files. Record them, do not silently substitute versions, and do not use network installs during a timing window. `radon` is lazily imported only in the static complexity path (`benchmarks/v2/engine.py`) and is not needed for §5 offline checks; `pyarrow` is required by both bundle checkers, while the guard tests import `psutil`, `numpy` and `scipy` via frozen `runs`/`measurement`/`analysis` modules.
- Record for every resolved tool: exact normalized version, executable binary SHA-256, resolution source (verified system/cache path) and environment identity. Normalized versions must match `^\d+(?:\.\d+){1,3}(?:_\d+)?$` (no banners, `v` prefixes, `"build-1"`, `"===="` or single integers). Pins must be populated and enforced before and after preparation; verify binary hashes before probes and after build/prepare.
- **Ring:** only a single `[exe, "--version"]` probe with the approved anchored `Ring version` pattern; never accept the `"===="` separator. **Umka:** only `[exe]` with **zero** arguments (a positional `"version"` argument is a script filename), allow nonzero usage-banner code, use the approved anchored `Umka <version>` pattern. Probe only from a clean empty working directory. These are proposals until separately reviewed/integrated; do not use legacy generic probes.
- Default lock resolution is `system-only`; it authorizes no archive download/install and no cached archive hit. Candidate metadata (including checksum-only, packaging-incompatible or npm entries) cannot be selected for `install --apply`. Promote a candidate only after owner lock review, approved download/install in isolated cache, real layout/receipt verification, real version-probe verification and post-install launch smoke on the target environment. OpenEuphoria candidate hashes are local-computed only, never upstream-verified; `eui` annotations must stay honest.

### 4.5 Unverified platforms and environments

- Historical V3.5.1 measurements in `datasets/v0.2-beta` are from **one Windows-native machine**; that is not cross-platform evidence. No V3.6 live platform is experimentally verified yet.
- Linux native, WSL2, containerized Linux and future macOS support are declared targets only. The toolchain lock's Linux/macOS entries are `system-only` metadata with no real archive-install evidence; the guard's `compute_environment_digest` execution-method vocabulary has no macOS value; `runtimes/docker/Dockerfile` uses mutable base tag `FROM ubuntu:24.04`, unpinned `apt-get install` package versions and no `.dockerignore` (its own header states versions are not pinned for reproducible official benchmarks). Do not claim platform compatibility without explicit experimental verification.
- Every environment/host/platform is a **separate cohort** with its own calibration and cohort digest. Never pool Windows native, WSL2, Linux native, container or VM observations into one ranking. WSL/VM/container labels require a real corresponding sandbox; `temporary-directory` is not acceptable for such labels.
- Windows live REBOL remains quarantined and excluded from screens, probes, correctness/benchmark runs unless a separate owner authorization establishes an isolated non-interactive path. Do not invoke bare `bash` on Windows; use the repository's PowerShell commands and explicit platform tooling.

## 5. Offline verification commands (safe; no calculators, timings, probes, builds or installs)

Run from the repository root in **Windows PowerShell** on a clean checkout, with `py -3.12` available and bytecode writes disabled. Precondition: Python 3.12 with the four locked packages in `benchmarks/v3/requirements.lock` (`numpy`, `scipy`, `pyarrow`, `psutil`) already provisioned offline — never run a network install to make a check pass. All commands below only read/validate files (or run the guard's mocked pure-function tests using temporary directories outside the repo that the tests clean up). They launch **zero calculators**, perform **zero tool version probes**, run **zero builds/installs** and measure **zero benchmark timings**.

### 5.1 Clean source and environment identification (PowerShell 5.1+ tested)

Set `$expectedHead` to the 40-hex frozen commit from the Gate-3 owner record before running on a reproduction clone. Save the printed objects to your **private** run record; `Origin` and platform strings are repository/OS facts, while full host inventories must stay private.

```powershell
$env:PYTHONDONTWRITEBYTECODE = '1'
$expectedHead = 'REPLACE_WITH_FROZEN_COMMIT_SHA'
$freezeFiles = @(
  'docs/v36/REPRODUCTION.md', 'docs/v36/PREREGISTRATION.md',
  'docs/v3/METRIC_VALIDATION.md', 'benchmarks/v3/__init__.py',
  'benchmarks/v3/runs.py', 'benchmarks/v3/measurement.py',
  'benchmarks/v3/science.py', 'benchmarks/v3/validation35.py',
  'benchmarks/v3/requirements.lock', 'benchmarks/v2/workloads.py',
  'benchmarks/v2/engine.py', 'runtimes/policy.json',
  'runtimes/toolchains.lock.json', 'tools/v36/toolchain/pins.lock.json',
  'tools/v36/measurement_guard.py', 'tests/verify_v35.py',
  'tests/random_cases.py', 'tests/v36/test_measurement_guard.py',
  'registry/correctness-v35.json',
  'datasets/v0.1-beta/checksums/sha256.json',
  'datasets/v0.2-beta/checksums/sha256.json'
)
$head = (git rev-parse HEAD).Trim()
$porcelain = @(git status --porcelain=v1)
$trackedFreeze = @(git ls-files -- $freezeFiles)
$missingFreeze = @($freezeFiles | Where-Object { -not (Test-Path -LiteralPath $_ -PathType Leaf) })
$hashes = @{}
foreach ($f in $freezeFiles) {
  if (Test-Path -LiteralPath $f -PathType Leaf) {
    $hashes[$f] = (Get-FileHash -Algorithm SHA256 -LiteralPath $f).Hash.ToLowerInvariant()
  }
}
# EOL-independent LF-normalized content hash for policy markdown (validation35.POLICY
# itself hashes RAW worktree bytes, so both raw and LF-normalized values are recorded).
$lfSha = @{}
$pyLfSha = @'
import hashlib
for rel in ("docs/v3/METRIC_VALIDATION.md", "runtimes/toolchains.lock.json"):
    b = open(rel, "rb").read()
    print(rel, hashlib.sha256(b.replace(b"\r\n", b"\n")).hexdigest())
'@
$pyLfOut = $pyLfSha | py -3.12 -B -
if ($LASTEXITCODE -ne 0) { throw "LF-normalized hash check failed" }
foreach ($line in $pyLfOut) {
  $parts = $line -split '\s+'
  $lfSha[$parts[0]] = $parts[1]
}
[pscustomobject]@{
  Head = $head
  ExpectedHeadMatches = ($head -eq $expectedHead)
  CleanTree = ($porcelain.Count -eq 0)
  PorcelainLineCount = $porcelain.Count
  TrackedFreezeFileCount = $trackedFreeze.Count
  AllFreezeFilesTracked = ($trackedFreeze.Count -eq $freezeFiles.Count)
  MissingFreezeFileCount = $missingFreeze.Count
  PolicyContentLfHashMatches = ($lfSha['docs/v3/METRIC_VALIDATION.md'] -eq '6f7b78af4855584f759f586761130faa9d6ce0e40da13039097c09202a754b75')
  PolicyRawSha256OnThisCheckout = $hashes['docs/v3/METRIC_VALIDATION.md']
  PolicyRawMatchesHistoricalV351Digest = ($hashes['docs/v3/METRIC_VALIDATION.md'] -eq '35f370bfc0e563bfee61dc4a38ac70237a58e99c3cfbe1285d85b504fe6e0879')
  LockHashMatches = ($lfSha['runtimes/toolchains.lock.json'] -eq '3db31407d2791c3e2dc44d48ad6f70ae514575583997775f6f936ede40e83750')
  LockRawSha256OnThisCheckout = $hashes['runtimes/toolchains.lock.json']
  LockRawMatchesLfPinnedDigest = ($hashes['runtimes/toolchains.lock.json'] -eq '3db31407d2791c3e2dc44d48ad6f70ae514575583997775f6f936ede40e83750')
  PolicyRawMatchesProposedLfFreezeDigest = ($hashes['docs/v3/METRIC_VALIDATION.md'] -eq '6f7b78af4855584f759f586761130faa9d6ce0e40da13039097c09202a754b75')
  Origin = (git remote get-url origin).Trim()
} | Format-List
$hashes.GetEnumerator() | Sort-Object Name | Format-Table -AutoSize
git diff --stat -- benchmarks/v3 benchmarks/v2/engine.py docs/v3/METRIC_VALIDATION.md datasets

$pyIdentity = @'
import sys, platform, importlib.metadata as m
print("python", sys.version.split()[0], platform.python_implementation())
print("os", platform.system(), platform.release())
for d in sorted(m.distributions(), key=lambda d: (d.metadata.get("Name") or "").lower()):
    name = d.metadata.get("Name")
    if name and name.lower() in {"numpy", "scipy", "pyarrow", "psutil", "radon", "jsonschema"}:
        print(f"{name}=={d.version}")
'@
$pyIdentity | py -3.12 -B -
if ($LASTEXITCODE -ne 0) { throw "Python identity check failed" }
```

**Pass criteria for pre-freeze normalized content vs Gate-3 raw runtime freeze identity (kept distinct):**
- **Pre-freeze content check:** `PolicyContentLfHashMatches` and `LockHashMatches` (both now compare `$lfSha` LF-normalized content, fixing E04R's finding that raw `Get-FileHash` lock check failed on CRLF checkouts) must be `$true`, along with `MissingFreezeFileCount -eq 0` and Python/packages checks. This proves file **content** equality only — it does **not** prove `validation35.POLICY` equals a fixed raw digest on this checkout (E04R showed `lf_sha` CI passes on CRLF while raw `POLICY` becomes `af5ed234…`). `LockRawSha256OnThisCheckout` / `PolicyRawSha256OnThisCheckout` print the actual raw bytes hashes for the record.
- **Gate-3 raw runtime freeze identity:** `PolicyRawSha256OnThisCheckout` is exactly what frozen `validation35.POLICY` computes on this checkout (`validation35.py:11–13` hashes raw file bytes). `PolicyRawMatchesHistoricalV351Digest` (`35f370…`) is `$true` only on the original 1-CRLF mixed-EOL worktree bytes and is expected `$false` on clean LF and clean CRLF checkouts — historical `35f370…` stays immutable in V3.5.1 datasets and is **never** the V3.6 `POLICY` pin. Once the owner applies the staged `.gitattributes` `text eol=lf` rule in a clean freeze commit, fresh clean clones must satisfy **`PolicyRawMatchesProposedLfFreezeDigest = $true`** (raw sha == `6f7b78af…`) and `LockRawMatchesLfPinnedDigest = $true`, and ticket `policy_sha256` must equal raw file sha and `validation35.POLICY` (§7.1). Never edit `METRIC_VALIDATION.md` content or `validation35.py` to force historical `35f370…`. Also note the remote mapping: BRIEF's canonical repository URL is `https://github.com/eb30u/langmetry`, while the local campaign workspace's `origin` still reports `https://github.com/eb30u/calc.git` (legacy project-name URL). Record the actual `origin` URL and full commit SHA together, and perform the clean clone from the canonical URL (or an explicitly owner-confirmed mirror) so commit provenance — not a local directory name — is what binds. On the pre-freeze D05 workspace this block intentionally reports `ExpectedHeadMatches=False`, `CleanTree=False` and `AllFreezeFilesTracked=False` (only 15 of the 21 freeze files are tracked at parent HEAD `8ab0c4e2…`) — do not edit the block to hide that.

### 5.2 Offline registry/vector invariants and live-tree source-hash comparison

This block asserts frozen registry/vector invariants (exit non-zero on failure) and prints how many current live-tree `meta_sha256` / `sources` hashes diverge from the registry. On the frozen reproduction snapshot matching `registry/correctness-v35.json`, **both mismatch counts must be `0`**; on an evolved pre-freeze tree, compare against the drift disclosed in §4.2 rather than overwriting registry files.

```powershell
$env:PYTHONDONTWRITEBYTECODE = '1'
$pyRegistry = @'
import hashlib, json, pathlib
r = pathlib.Path(".")
reg = json.loads((r / "registry/correctness-v35.json").read_text(encoding="utf-8-sig"))
extra = sorted(k for k, v in reg.items() if v["tests"] == 1160)
assert len(reg) == 102 and extra == ["fantom", "fish", "nickle", "pike", "ring"]
assert sum(v["tests"] for v in reg.values()) == 118223
assert all(v["passed"] is True and v["failures"] == [] and v["static"] == 136
           and v["randomized"] == 1000 and v["seed"] == 1500 and v["tests"] in (1159, 1160)
           for v in reg.values())
vecs = [x for p in sorted((r / "tests/vectors").glob("*.json"))
        for x in json.loads(p.read_text(encoding="utf-8-sig"))]
assert len(vecs) == 136 and sum(1 for x in vecs if x["expr"].strip()) == 135
mm = [s for s, v in reg.items()
      if hashlib.sha256((r / "implementations" / s / "meta.json").read_bytes()).hexdigest() != v["meta_sha256"]]
sm = [s + "/" + f for s, v in reg.items() for f, h in v["sources"].items()
      if not (r / "implementations" / s / f).is_file()
      or hashlib.sha256((r / "implementations" / s / f).read_bytes()).hexdigest() != h]
print("REGISTRY_INVARIANTS_OK entries=102 total=118223 base1159=97 extra1160=5 vectors=136/135")
print("LIVE_META_MISMATCH", len(mm), mm)
print("LIVE_SOURCE_MISMATCH", len(sm), sm)
'@
$pyRegistry | py -3.12 -B -
if ($LASTEXITCODE -ne 0) { throw "Registry/vector invariant check failed" }
```

### 5.3 Manifest, frozen dataset and guard unit-test checks

```powershell
$env:PYTHONDONTWRITEBYTECODE = '1'

# Static manifest validation (102 implementation manifests; no calculator runs; stdlib only)
py -3.12 -B scripts/validate_manifests.py
if ($LASTEXITCODE -ne 0) { throw "validate_manifests.py failed" }

# Frozen v0.2-beta bundle: checksums, CSV/JSONL/Parquet equality, per-field schemas,
# row counts and privacy patterns. Requires pyarrow. No website writes.
py -3.12 -B scripts/check_beta02.py datasets/v0.2-beta
if ($LASTEXITCODE -ne 0) { throw "check_beta02.py failed" }

# Frozen v0.1-beta: do NOT put scripts/check_beta35.py in a pass-expected clean-checkout
# block. Run the separate portable internal validator in §5.4 instead. Upstream checker
# is preserved unmodified; see §5.4 for why its raw checksum and source lines fail on clean clones.

# Pure guard/ledger/custody/Gate-3-predicate tests (Popen/run/sleep mocked; zero real
# child processes, network or sleeps). Expected: Ran 22 tests, OK, exit 0.
py -3.12 -B -m unittest tests.v36.test_measurement_guard -v
if ($LASTEXITCODE -ne 0) { throw "measurement_guard unit tests failed" }
```

Expected results and evidence-backed status of these checks:
- `validate_manifests.py` prints `PASS: schema and 102 manifest(s) are valid` and exits `0`. **D05 ran this offline check in the pre-freeze workspace: PASS** (local log `work/v36/D05/logs/validate_manifests.log`; local evidence, not a public prerequisite).
- `check_beta02.py` prints `54 checksums, 11 tables, 20256 total rows: bundle consistency checks passed` and exits `0` (verified by `dataset02.verify_bundle`, which checks SHA-256, CSV/JSONL/Parquet equality, per-field schema types, manifest row counts and its 6 privacy regexes — not host anonymity by itself). **D05 ran this offline check: PASS** (local log `work/v36/D05/logs/check_beta02.log`); **E04 also ran it on a clean git-archive checkout simulation (no `work/` or `.tools/`) and it passed unchanged** — v0.2 is checkout-EOL-portable because `.gitattributes` pins `/datasets/v0.2-beta/** text eol=lf` and `check_beta02.py` never compares live source files.
- **Correction of earlier D05 text on `check_beta35.py` (D05B finding, E04 verified):** an earlier draft of this section stated `check_beta35.py` exits `0` on a matching clean historical commit. **That is false on clean checkouts and has been removed.** The frozen v0.1 bundle (91 checksum entries, 20 tables, **90** language rows) remains intact and internally consistent (§5.4 PASS), but upstream `scripts/check_beta35.py` (preserved byte-unchanged, SHA-256 `71e85f3acffa5558626e666881c8565726872ec1f3dced13d1fee59c0f00a6a2`) performs two local-state-dependent raw-byte assertions that cannot both pass on a generic clean checkout:
  - **Line 20 (`sha256.json` raw file hashes):** 20 binary `.parquet` hashes are EOL-independent; 71 text hashes encode the original machine's worktree layout — **69 pure-CRLF text files** plus **2 mixed-EOL `.md` files** (`METHODOLOGY.md` with 1 CRLF + 20 lone LF vs pure-LF git blob; `STATIC_STAGES_V35.md` with 1 CRLF + 7 lone LF vs pure-LF git blob). Checkout CRLF normalization produces only **89/91** raw hash matches (fails on those 2 mixed docs), and pure-LF checkout produces only **20/91** (fails on all 71 text files before line 43 is reached).
  - **Line 43–47 (`source_sha256` vs live `implementations/<slug>/<source>`):** checks raw worktree bytes of `source` only. Because `.gitattributes` leaves `implementations/**` EOL-unspecified (`core.autocrlf=true` on the original Windows host), the 90 frozen `source_sha256` values encode **58 LF, 30 CRLF and 1 mixed-EOL (`freebasic`, `w/mixed`) worktree files plus 1 stale pre-fix `icon` blob** — totaling **90** (`58 + 30 + 1 + 1 = 90`). Clean LF checkout matches **58/90**; clean all-CRLF checkout matches **30/90**. On current dirty worktree 88/90 match (2 fail: `icon` and `purescript`).
  - **Do NOT add `--website`**: lines 56–69 write `website/explorer-data.js` and `website/polycalc-beta.zip`. If you run upstream `check_beta35.py` read-only for provenance comparison, preserve its non-zero exit/AssertionError in private logs and report it honestly — never report it as PASS and never edit it, the frozen bundle or `.gitattributes` to force exit 0. Use §5.4 for the portable PASS/FAIL gate.
- Guard unit tests print `Ran 22 tests` and `OK` and exit `0` (tests assert before/after child-process counts and mock `subprocess.Popen`, `subprocess.run` and `time.sleep`). **D05 ran these mocked tests: 22/22 PASS** (local log `work/v36/D05/logs/test_measurement_guard.log`).
- Record command outputs and hashes in the private run record; do not copy raw local paths into public reports. Passing privacy regexes in a checker is never a substitute for owner review.

**Not a public prerequisite:** `tests/verify_v35.py --audit` rescores archived correctness transcripts under the restricted private evidence tree. A clean public checkout does not contain those transcripts; do not add them to public bundles or claim the audit ran without them.

### 5.4 Portable exact historical `v0.1-beta` archive validation (`tools/v36/verify_archive.py`)

Implemented in **`tools/v36/verify_archive.py`** (`ARCHIVE_VERIFIER_VERSION = "1.0.0"`) with stdlib-only unit tests in **`tests/v36/test_verify_archive.py`** (**22 tests, zero third-party imports, zero child processes** — tests inject a fake `parquet_reader` over hermetic synthetic bundles so CI can run them without `pyarrow` and without restricted `datasets/`). It replaces E04's inline snippet, whose non-fatal text hashes were correctly shown by E04R to allow tampered PASS. Full live-bundle runs require `pyarrow` for real Parquet reading (default lazy `pyarrow.parquet` reader; if `pyarrow` is missing or fails, CLI exits `1` with `FAIL` on stderr — never skips Parquet checks silently).

**Non-weakened PASS gate (all checks must pass or exit `1` with zero `PASS` on stdout):**
1. **Independently pinned sums manifest:** `checksums/sha256.json` itself is verified against pinned LF-normalized SHA-256 `PINNED_V01_SUMS_SHA256 = bfbf5f8d54f15bbbbf54c77ccf8e79061ebcfc2e8611b1efea6a91f568a83650` (hash of LF-normalized bytes of `sha256.json` = git blob content bytes) **before** trusting any `sums` entry. Why LF-normalized pin rather than raw file hash: on original worktree `sha256.json` is pure CRLF (92 CRLF; raw hash `70c496bb…` — recorded separately as `HISTORICAL_CRLF_SUMS_RAW_SHA256`, informational only) while git blob is pure LF (`bfbf5f8d…`); LF normalization hashes the exact JSON characters without checkout CRLF/LF variance. `verify_bundle` refuses `expected_sums_sha256=None` or non-64-hex pins — an un-pinned call never runs. Never compute the expected pin from the bundle under test.
2. **Exact 91/91 reconstructed historical `sums` hashes on every LF/CRLF/mixed layout (zero non-fatal hash exceptions):**
   - **20 `.parquet` binaries:** exact raw SHA-256 == `sums[rel]` (20/20).
   - **69 canonical text files** (20 CSV, 20 JSONL, 20 schema JSON, `metadata/manifest.json` — note `.json` schemas and `manifest.json` have no trailing newline and this is handled exactly): normalize input CRLF/LF to LF and re-materialize canonical CRLF; SHA-256 must equal `sums[rel]`.
   - **2 known mixed-EOL docs** reconstructed to their exact historical bytes by placing CRLF on exactly one 1-based line and LF on all others (verified by byte hashing on worktree):
     - `METHODOLOGY.md` -> **CRLF only on line 21** -> SHA-256 `35f370bfc0e563bfee61dc4a38ac70237a58e99c3cfbe1285d85b504fe6e0879` (it is the bundle copy of the same 21-line policy document content as `docs/v3/METRIC_VALIDATION.md`, which is why its hash equals historical `35f370…` — verified byte equality by hash, not coincidence).
     - `STATIC_STAGES_V35.md` -> **CRLF only on line 8** -> SHA-256 `a2b82e2e5858224944cdcf696eb07c235528b7b54f2a4a3daf0707422182ccef`.
   - Because all 91 reconstructed SHA-256 values must match `sums` and `sums` itself is pinned to `bfbf5f8d…`, **any** content edit to any `.md`, schema JSON, `manifest.json` field (`policy`, `release`, etc.), CSV, JSONL or Parquet changes reconstructed bytes and fails. Any EOL mixture of LF/CRLF over identical lines reconstructs to the exact same 91/91 historical hashes; **lone CR (`\r` not followed by `\n`), UTF-8 BOM, NUL bytes, invalid UTF-8, non-canonical or path-escaping `sums` keys (`..`, backslash, leading `/`, `.`), symlinks inside bundle, extra/missing files, unknown `mixed_crlf_lines` spec files or out-of-range line specs fail closed** (`ArchiveVerificationError`).
3. **Strict schema, manifest and row checks (independent of hashes):** every schema value must be one of `{"bool","int64","double","string","null"}` (unknown schema types rejected even with re-pinned sums in unit tests); exact schema/JSONL/Parquet table sets and `expected_table_count=20`; every row key set matches schema and non-null values match declared base type (`bool` strict bool — rejects `True == 1`; `int64` strict int; `double` int/float; `string` str; `"null"` columns only null); `parquet_rows == jsonl_rows`; CSV header field set and stringified rows == JSONL; `metadata/manifest.json["rows"]` equals exact table counts, `release == "LOCAL ONLY"` and `scientific_publication is False` (all additionally hash-locked by step 2); `inventory352` and `diagnostic352` each have 30 unique `Stable` languages; `languages` has 90 well-formed slugs and path-contained `source` paths; original `check_beta35.py` privacy regexes and private host/user token checks run on every text file.

**Run full bundle validation (offline, read-only; `pyarrow` already provisioned; no `--website` or write modes exist):**

```powershell
$env:PYTHONDONTWRITEBYTECODE = '1'
py -3.12 -B tools/v36/verify_archive.py datasets/v0.1-beta
if ($LASTEXITCODE -ne 0) { throw "v0.1 exact archive verification failed" }
```

**Run its stdlib-only unit suite (no `pyarrow`, no datasets, no `work/`, no `.tools/`, zero child processes):**

```powershell
$env:PYTHONDONTWRITEBYTECODE = '1'
py -3.12 -B -m unittest -v tests.v36.test_verify_archive
if ($LASTEXITCODE -ne 0) { throw "verify_archive unit tests failed" }
```

**Observed real-bundle results (E04F `pyarrow` 20.0.0 in-process with subprocess/socket/urlopen blocked — exit 0):**
- First two stdout lines on **all four tested layouts** (pure LF from HEAD blobs, pure CRLF from HEAD blobs, arbitrary mixed LF/CRLF bundle layout, and current worktree copy):
  - `V01_BUNDLE_HASHES EXACT_MANIFEST_MATCH matched=91/91 sums_sha256_verified=bfbf5f8d54f1 parquet_exact=20`
  - `V01_BUNDLE_INTEGRITY PASS tables=20 schemas=20 rows=16799 csv_jsonl_parquet_equal=True strict_schema_and_manifest=True (bundle bytes only; not live calculator sources)`
- Default `report` third line observed live-source counts (informational only): `58/90` on pure LF HEAD sources, `30/90` on pure CRLF HEAD sources, `88/90` on current worktree sources (`icon`, `purescript` — current dirty-worktree observation).
- Unit tests: **22 tests OK** (TDD RED `ModuleNotFoundError` exit 1 preserved in local logs, intermediate TDD failures preserved, final green exit 0). Real-bundle negative controls: **7/7 rejected with exit 1 and zero `PASS` on stdout**, including E04R's previously undetected cases: editing `"3.5.0"` to `"9.9.9"` in `METHODOLOGY.md` on LF layout (previously byte-identical PASS stdout), schema `int64` -> `double`, `manifest.json` `"policy"` edit, `CHANGELOG.md` edit, coordinated Parquet+JSONL+CSV+`sums` edit with default pinned sums, and JSONL-only cell edit.

#### Limits vs exact live source validation (state both explicitly)

- **What bundle `PASS` proves:** exact original historical bytes of all 91 bundle files match `sums` (anchored to the independently pinned `sums` LF hash), all 20 table contents agree across Parquet/JSONL/CSV, schema/manifest/count/privacy invariants hold. It says **nothing** about whether `implementations/<slug>/<source>` on this checkout matches `source_sha256` inside `languages`, and **nothing** about whether `source_sha256` values correspond to a real blob at a particular git commit.
- **Optional strict live source validation (`--strict-live-sources` CLI flag or `live_sources="strict"` API):** additionally requires **exact raw-byte SHA-256 equality** of all 90 live `implementations/<slug>/<source>` files against v0.1 `source_sha256`; any mismatch exits `1` with `FAIL` on stderr and no `PASS` line. `--no-live-sources` skips even informational comparison.
  - **Observed limit on clean checkouts:** `--strict-live-sources` on clean pure-LF layout **exits 1** (58/90 match; 32 mismatch) and on pure CRLF HEAD layout matches only 30/90 (60 mismatch). Raw `source_sha256` recorded original mixed-EOL worktree bytes for 58 LF + 30 CRLF + 1 `freebasic` mixed file plus 1 stale pre-fix `icon`. Thus `--strict-live-sources` can pass only in an environment that reproduces the exact original byte-level worktree files (EOL and pre-fix icon included) — it is **not** a clean Linux checkout gate and must not be used to label clean LF checkouts broken data bundles. Even when it passes, it proves only current live byte equality, not git blob provenance.
  - **Historical `icon` source provenance (separate git-object check):** pre-subnormal-fix `calc.icn` (`26,127` B, SHA-256 `c3181f9e…`, frozen v0.1 `source_sha256`) exists as an LF blob at commit `2187a4829cac68c66eb1617b31c0e2ab60be1f41` — verify read-only via `git show 2187a4829cac68c66eb1617b31c0e2ab60be1f41:implementations/icon/calc.icn` hashed with SHA-256 (pipe into `py -3.12 -B` `hashlib` or `Get-FileHash` on a temp file outside datasets, never modifying `implementations/`). Post-fix icon (`f412fdab…`, `26,516` B, from commit `fb129910…` onward and in `registry/correctness-v35.json`) is a **different source provenance cohort** — never pool or relabel them. `purescript` v0.1 `source_sha256` (`31ea31f2…`) matches clean HEAD LF blob (uncommitted worktree `src/Main.purs`/`src/Main.js` differ).
- **Preservation and upstream `check_beta35.py`:** `tools/v36/verify_archive.py` is a **new separate verifier**; `scripts/check_beta35.py` (SHA-256 `71e85f3a…`), frozen `datasets/v0.1-beta` bytes, `sha256.json` and metadata are **byte-unchanged**. Upstream checker still fails line 20 raw checksum on clean LF (20/91 raw match) / fresh CRLF (89/91 raw match) and line 47 live sources (`58/90` LF, `30/90` CRLF) — report its non-zero exit honestly if run read-only, never claim upstream exit 0 and never add `--website`.
- **Dataset rights boundary:** `datasets/v0.1-beta` and `datasets/v0.2-beta` are `LOCAL ONLY` (`docs/v36/LICENSING.md`). Public CI runs only `test_verify_archive.py` synthetic stdlib unit tests and never reads restricted datasets.

## 6. Correctness reproduction (restricted execution; never timed; NOT run by D05)

Correctness reproduction launches calculators, so it requires an approved isolated environment and clean checkout; it is **not** a timed benchmark and must **never** run concurrently with any timing window. **D05 did not execute any command in this section**; the block below is for a separately authorized operator on a frozen checkout.

Read `tests/verify_v35.py` before using it — its actual behavior creates four operator obligations:
- **It never builds.** It reads `meta.json["run"]` only (prefixing `cmd[0]` with the implementation dir when it starts with `./`) and never executes `meta.json["build"]`. The operator must build beforehand from declared inputs in a fresh isolated copy using the approved toolchain, then verify binary/source hashes.
- **It has no built-in REBOL quarantine and no `bash` guard.** Passing `rebol` or `bash` as arguments will attempt to launch them. On Windows native, exclude `rebol` unconditionally (quarantine) and do not invoke bare `bash` or run the `bash` calculator via ad-hoc Windows shells; the guard below rejects both on Windows native. `benchmarks/runner/bench.py` guards do not wrap this script.
- **It is not sandboxed and does not apply `runtimes/policy.json`.** Its `sp.run` passes **no `env=`**, so calculators inherit the full parent process environment (including any secrets not explicitly removed), with hardcoded per-call `timeout=100`, `cwd=p` where `p = Path.cwd()/implementations/<slug>`, and `root = Path.cwd()` for evidence. Run from the isolated checkout root, strip secret variables from the operator shell first, and use an approved OS-isolated VM/container for untrusted code.
- **Evidence is append-only per timestamp directory, but under gitignored `work/v35/evidence/<slug>/<time_ns>/`.** Never delete failed evidence, and keep the directory private (`calls.json` contains full argv/stdout/stderr; process environments or test paths can leak local details).

1. Verify the clean source freeze record (§4.1/§5.1), manifest schema, zero live-tree source-hash drift for the frozen registry (§5.2), and approved toolchain versions/binary hashes (§4.4). Provision dependencies independently — never treat `.tools/`, `.env/`, local SDKs or pre-existing binaries as public prerequisites. For Windows native correctness runs, also exclude `bash` unless run under its own separately approved non-bare shell/cohort procedure.
2. Run the declared build for the target slug(s) in the fresh isolated copy **before** calling `verify_v35.py` (one slug at a time below so each new `<time_ns>` evidence folder is identified unambiguously). The block uses a real PowerShell array variable — never write angle-bracket placeholders such as `<slug>` in PowerShell (`<` is a reserved operator and fails parsing).

   ```powershell
   # RESTRICTED — launches calculators sequentially (NOT an offline check, NOT timed).
   # Run only in a fresh isolated copy after the declared build has completed.
   $slugs = @('ada')  # replace with reviewed slugs for this isolated run
   $regAll = Get-Content registry/correctness-v35.json -Raw | ConvertFrom-Json
   foreach ($s in $slugs) {
     if ($s -notmatch '^[a-z0-9][a-z0-9._-]*$' -or $s -eq 'rebol' -or $s -eq 'bash') {
       throw "Slug rejected by shape/quarantine guard: $s"
     }
     $ref = $regAll.$s
     if ($null -eq $ref) { throw "Slug not in frozen correctness registry: $s" }
     $dirParent = "work/v35/evidence/$s"
     $before = @(Get-ChildItem $dirParent -Directory -ErrorAction SilentlyContinue | ForEach-Object Name)
     py -3.12 -B tests/verify_v35.py $s
     $rc = $LASTEXITCODE
     $after = @(Get-ChildItem $dirParent -Directory | ForEach-Object Name)
     $newDirs = @($after | Where-Object { $before -notcontains $_ })
     if ($newDirs.Count -ne 1) { throw "Expected 1 new evidence dir for $s, found $($newDirs.Count)" }
     $dir = "$dirParent/$($newDirs[0])"
     $res = Get-Content "$dir/results.json" -Raw | ConvertFrom-Json
     $callsSha = (Get-FileHash -Algorithm SHA256 "$dir/calls.json").Hash.ToLowerInvariant()
     $metaSha = (Get-FileHash -Algorithm SHA256 "implementations/$s/meta.json").Hash.ToLowerInvariant()
     $srcKeysRef = @($ref.sources.PSObject.Properties.Name)
     $srcKeysGot = @($res.sources.PSObject.Properties.Name)
     $srcMatch = ($srcKeysRef.Count -eq $srcKeysGot.Count)
     foreach ($k in $srcKeysRef) {
       if ($res.sources.$k -ne $ref.sources.$k) { $srcMatch = $false }
     }
     [pscustomobject]@{
       Slug = $s
       ExitCode = $rc
       Passed = ($res.passed -eq $true -and @($res.failures).Count -eq 0)
       Tests = $res.tests
       ExpectedTests = $ref.tests
       SourcesMatchFrozenRegistry = $srcMatch
       MetaHashMatchesRegistry = ($metaSha -eq $ref.meta_sha256)
       TranscriptHashMatchesRegistry = ($callsSha -eq $ref.transcript_sha256)
       PrivateEvidenceDir = $dir
     } | Format-List
     # Preserve every file in $dir regardless of pass/fail; never delete a failed run.
   }
   ```
3. Interpret the two levels of comparison honestly and separately:
   - **Protocol correctness pass for that source snapshot:** requires `$rc -eq 0` (`exit=0`), `passed=true`, `failures=[]` (empty), `SourcesMatchFrozenRegistry=True`, `MetaHashMatchesRegistry=True` (i.e. unchanged frozen source/meta) and `Tests == ExpectedTests` (`1159`, or `1160` for `fantom`, `fish`, `nickle`, `pike`, `ring`; `static=136`, `randomized=1000`, `seed=1500`).
   - **Historical transcript identity:** `TranscriptHashMatchesRegistry=True` additionally requires byte-identical `calls.json` (same argv sequence, return codes, stdout and stderr strings). A different OS/runtime/CLI build can pass all 1,159/1,160 checks yet emit differently formatted stdout and therefore a different `transcript_sha256`. Report both booleans — never claim exact historical transcript reproduction from check counts alone, and never label a changed-source run a reproduction of the frozen registry entry.
4. A failing run is preserved as a failure; never delete it, weaken tests/tolerances, change `tests` counts, or overwrite the frozen registry to make it pass. For a V3.6-changed implementation, preserve pre-change failure evidence, run its named language regression and full suite, and update registry status **only after owner-approved review** (BRIEF §12); write new evidence in fresh paths rather than modifying historical evidence. `tests/verify_v35.py --audit` is a separate **private-evidence** rescore (§5 note), not a substitute for a live run and not a public prerequisite.
5. Review the full transcript and error stream privately; publish only owner-approved, sanitized summaries (no `calls.json` raw paths, local env values, host identifiers or user-profile strings).

## 7. Prospective V3.6 timed/resource protocol (Gate 3 only)

There is **no approved live V3.6 timing command** today: the guard is not wired into live runners. A reviewed integration wrapper must be added at Gate 3 before any live session. Until then, reproducing V3.6 timing is blocked; using historical entrypoints directly is non-compliant. When Gate 3 is satisfied, the wrapper must implement all of the following:

1. **Gate-3 authorization before any collector call (raw freeze identity must bind ticket -> disk -> runtime)**
   - Owner/Astra approval, exclusive-host authorization and a frozen commit recording exact SHA-256 of `docs/v36/PREREGISTRATION.md` (after owner applies reviewed corrections — candidate pre-commit file hash is never the ticket pin), this protocol and the admission policy. All untracked V3.6 files required by CI/wrapper must be committed in that freeze commit.
   - **Pin uniform raw policy EOL in `.gitattributes` in the freeze commit:** add `/docs/v3/METRIC_VALIDATION.md text eol=lf` (and `/runtimes/toolchains.lock.json text eol=lf`, `/runtimes/policy.json text eol=lf`) — staged proposal held separately for owner review, **not applied by E04F**. On fresh clean clones after that commit, `validation35.POLICY` is deterministically **`6f7b78af4855584f759f586761130faa9d6ce0e40da13039097c09202a754b75`** on Windows and Linux alike (`METRIC_VALIDATION.md` content and git blob are already pure LF; frozen `validation35.py` is unchanged). Historical V3.5.1 `35f370bfc0e563bfee61dc4a38ac70237a58e99c3cfbe1285d85b504fe6e0879` remains immutable in historical datasets and is **never** the V3.6 `policy_sha256` pin.
   - A Gate-3 ticket contains `gate="G3"`, `timing_authorized=true`, `exclusive_host_window=true`, 64-hex `prereg_sha256` (raw sha256 of **committed** `PREREGISTRATION.md` bytes) and `policy_sha256` (`6f7b78af…` = raw policy file sha == `validation35.POLICY`), non-empty `owner_approval`, and ISO-UTC window start/end; `ticket_sha256` matches an **externally pre-pinned** 64-hex value on an independent trusted channel. Hash pin is not a digital signature; never hardcode expected ticket in runner source.
   - **Standalone `measurement_guard.py` predicate is NOT sufficient:** `verify_gate3_ticket` checks ticket self-hash/shape only (accepts arbitrary 64-hex `policy_sha256`/`prereg_sha256` and non-ISO date strings if ticket hash matches) and `collect_under_gate3` does not read disk files. `tools/v36/campaign_adapter.py` (`2.0.0`, default live-collection OFF) `_verify_ticket` (lines 815–828) already enforces guard predicate, single-ticket binding, `ticket["policy_sha256"] == validation35.POLICY` and plan recipe `validation35`, and ISO-UTC window bounds (`w_end > w_start`, `w_start <= now_dt <= w_end`), but lacks `prereg_sha256` disk check and uniform EOL pin. The reviewed Gate-3 wrapper (using `campaign_adapter` or equivalent reviewed code) MUST additionally verify at entry and on every resume, failing closed before any collector call:
     - fresh clean clone at exact frozen commit: `git rev-parse HEAD` equals frozen commit, `git status --porcelain=v1` empty, `git ls-files` confirms every freeze file tracked, and committed blob hash of `PREREGISTRATION.md` equals working file bytes;
     - `sha256(Path("docs/v36/PREREGISTRATION.md").read_bytes()).hexdigest() == ticket["prereg_sha256"]` (raw bytes of committed prereg file on disk — guard and `campaign_adapter._verify_ticket` never check this);
     - `sha256(Path("docs/v3/METRIC_VALIDATION.md").read_bytes()).hexdigest() == ticket["policy_sha256"] == validation35.POLICY` (all three identical — raw policy file bytes, ticket and runtime `validation35.POLICY`);
     - ticket window active at fresh `now_utc` and runner bound to single `ticket_sha256` (as `campaign_adapter._verify_ticket` does);
     - `compute_environment_digest(..., policy_sha256=validation35.POLICY, ...)` always receives runtime `validation35.POLICY` — never the unchecked ticket string.
2. **Untimed preflight and screen**
   - Run the non-timing eligibility screen sequentially in fresh isolated copies: resolve build/run, one build if declared, three CLI checks, persistent probe; record booleans/reasons only. Do not require persistent support for general eligibility.
   - Evaluate at least 2 (target 3) fresh identical CLI runs for byte-identical stdout, clean `rc=0` and empty `stderr` (`evaluate_untimed_determinism`); unstable stdout excludes from paired-replay Standard timing before any timed slot. Record `expect_persistent` from the screen (`evaluate_persistent_capability`).
   - Verify toolchain versions and binary hashes as in §4.4; resolve pins and bind verified versions into row versions; re-verify after build. Exclude REBOL.
3. **Environment, host and cohort gates**
   - Capture fresh, honest host fields required by `compute_environment_digest`: `host_fingerprint`, `system`, `release`, `cpu_model`, positive integer `cpu_count` and `cpu_count_physical`, `total_ram_bytes`, `power_plan`, `python_version`, `psutil_version`; plus explicit `execution_method`, `measurement_adapter`, `sandbox_name`, `verified_versions`, `binary_sha256`, `policy_sha256`, `collector_version` and `engine_version`. Missing/invalid fields fail closed.
   - Evaluate fresh environment snapshots with `evaluate_env_snapshot`: missing samples/RAM -> halt; non-allowed competing process matching the documented finite regex -> halt; available RAM `<512 MiB` -> halt; 10-second window median load `>10%` -> at most one `settle_then_recheck` (persist `settle_used`), failure -> halt.
   - Check host continuity on every start/resume (`boot_time_epoch`, CPU model/counts, total RAM, power plan, Python version); any missing/change -> halt/new cohort after operator decision.
   - Bind the cohort digest to each variant (`bind_cohort_to_variant`) before `runs.prepare`, and require uniform `environment_digest`, uniform frozen `sess["cohort"]` and non-degenerate tool versions (`validate_cohort_consistency`) before any grade. SQLite `benchmark_runs.cohort` alone is not cohort evidence. VM/container methods (`vm-*`, `container-*`) are rejected on `temporary-directory` **or** `local-copy` `sandbox_name` values and require `vm`/`container` in the sandbox label (`measurement_guard.py:361–367`). Never pool V3.5.1 historical observations (or V3.5.1 Amendment-01 A/B/C/F panels) into V3.6 cohorts or grades.
   - Generate/record a fresh per-stage calibration file on this host and reference its SHA-256; record per-session `science.calibration()` (257 reads) and require `clock_ok` true. Do not claim thermal clearance: on the Windows host `thermal_counter` is absent and `throttled` is `None`.
4. **Session order and anti-retry rules**
   - One language per plan/session, 3 Standard sessions at rotation offsets `0, 2, 4`, each in a fresh process with fresh temporary materialization; execute strictly sequentially within the assigned stage.
   - A slug belongs to its earliest assigned stage. A gate failure adds it to cohort-global `failed_slugs` and blocks all remaining offsets/later stages. Never repeat a failed/blocked slot, never replace failed slots, and never use latest-stage replacement selection.
   - Classify pre-existing rows non-destructively: `complete_valid` is skipped; failed/invalid/clock-failed, raw-present-unindexed, orphan-plan-only, stale-running-no-raw and unrecognized rows are preserved and blocked pending operator audit. Never delete or auto-recollect raw-less attempts.
5. **Per-session admission and custody**
   - Use raw custody before validation (`run_custodied_attempt`): persist canonical JSON with exclusive `"xb"` creation, hash it, then call validation; never overwrite or recollect an existing raw record; record full untruncated validation error/traceback in the receipt. Exact code semantics (`measurement_guard.py:755–809`): if `raw_record.json` already exists, `collect_fn` is **never** called again — if `attempt_receipt.json` also exists its `raw_sha256` must match the file bytes or `CustodyError` is raised, and if no receipt exists the existing raw is still re-validated (never recollected). `validate_fn` failing means raising an exception **or** returning literal `False` (`ret is not False`); `KeyboardInterrupt`/`SystemExit` (`BaseException`) propagate after raw persistence, so the wrapper must still preserve the attempt directory.
   - **Callable signature adapters are required in the integration wrapper:** `run_custodied_attempt` invokes `collect_fn()` (0 args) and `validate_fn(row)` (1 arg), whereas frozen `runs.collect(job, plan, sandbox)` and `runs.validate_record(p, key, row)` each take 3 args (`runs.py:299,425`). The Gate-3 wrapper must bind `job, plan, sandbox` and `p, key` in closures — never assume direct function-reference compatibility. Also `receipt["raw_path"] = str(raw_path)` stores the passed path string verbatim: pass controlled paths and keep receipts private because absolute paths leak local directory/user structure.
   - Gate every session on `raw_saved=true`, 64-hex `raw_sha256`, `validate_ok=true`, no row/pair error, `valid=true`, `clock=true`, `provenance_ok=true`, matching environment digest, no `calibration_failed`, and no throttling event. Missing/`None` flags fail closed. Handle persistent capability expectation as in §4.3.
   - Append every result to the tamper-evident `AttemptLedger`; duplicate IDs/slots or hash mismatch raise `CustodyError`. Record shared halt triggers (environment halt, clock failures in more than one distinct slug, throttle event, custody failure, unresolved prior halt) in the private stage state and `halt_flag.json`. A halted stage refuses all new slots until a valid operator release with matching `halt_id` and recomputed `decision_sha256`.
   - Hashes in the ledger/receipts/state are unkeyed SHA-256, not signatures. Restrict write authority over the state directory to the runner/operator, keep untrusted subprocesses in separate temp folders, and externally anchor ledger/state digests if local-write tamper resistance is needed. `decision_sha256` proves release-content integrity, not human identity.
6. **Grading and status**
   - Grade only with frozen `benchmarks/v3/validation35.py` policy 3.5.0 after outer cohort consistency passes. Do not edit or monkeypatch grader behavior; `grade` always sets `publish=False`.
   - **Explicit pre-grade policy equality check required:** frozen `validation35.grade` checks `any(s["policy"] != POLICY for s in sessions)` at `validation35.py:110–112` and merely caps status at `"Experimental"` with reason `"replay only"` rather than `Invalid`, while `grade` output row `policy_sha256` is written from grader host's runtime `POLICY` (`validation35.py:176`). `validation35.extract` sets `s["policy"]` from `p["recipe"]["validation35"]` only for `origin=="measured"` and `cfg["mode"]=="standard"` (`validation35.py:224–228`) — so on mismatched-EOL collection vs grading hosts, `POLICY` differs. Wrapper must verify `all(s["policy"] == validation35.POLICY == ticket["policy_sha256"] for s in sessions)` **before** calling `grade` and fail closed on any mismatch (never rely on grader's `"replay only"` downgrade, never mix V3.5.1 rows whose policy digest was `35f370…`).
   - **No cross-campaign row adoption:** `classify_preexisting_rows` / `complete_valid` reuse is only for same-campaign restart of a V3.6 run inside the same frozen cohort — never adopt V3.5.1 historical `complete` rows (`35f370…` policy) or V3.5.1 panels into a V3.6 cohort. Keep V3.6 writes in fresh V3.6 directories.
   - Final statuses come only from the frozen vocabulary: `Unavailable`, `Unsupported`, `Invalid`, `Insufficient Evidence`, `Experimental`, `Stable`; `Verified` and `Independently Reproduced` only from separate evidence-backed review with independent operator/host where required. Missingness is never a measured zero; failed/invalid evidence is never relabeled `Unsupported` or `Unavailable` to hide a defect.
   - Preserve raw observations, reasons, warnings, empirical ranges, CV/group IDs and failures. Report `Insufficient Evidence`, `Experimental` and invalid outcomes honestly; never turn `Experimental` into `Stable`/`Verified` by retrying or post-hoc selection.

## 8. Isolation and stopping requirements

- **Host exclusivity is mandatory and external to the guard.** Before and during a timing window: suspend all other campaign workers, builds, correctness runs, scans/indexing, heavy user workloads and concurrent benchmark sessions; perform no parallel calculations; leave OS power/security settings unchanged. The guard's process regex covers only the documented finite alternatives, skips `allowed_pids`, and misses many compilers, VMs/WSL processes, browsers, indexers and renamed scripts; `allowed_pids` must contain only verified runner/infrastructure PIDs.
- `LocalSandbox` (`temporary-directory`) isolates working directories only, not OS/network/resources. `runtimes/policy.json` `network_access=false` and memory values are policy defaults unless externally enforced. For untrusted implementations/toolchains, use an approved offline VM/container with verified image digest and recorded environment; do not claim a working-directory sandbox is a security boundary. Keep untrusted copies separate from ledger/state storage.
- Thermal events may be uninstrumented on Windows; `thermal unknown` is an explicit warning, not clearance. Resource tree sampling is uncalibrated and may miss short peaks; inferential confidence intervals remain unavailable (`null`). Never infer independence or coverage not measured.
- **Stop, do not retry to improve results:** on execution/integrity/clock/environment/custody failure, stop the slug/appropriate shared stage as specified, preserve raw evidence and record the failure/halt. Restart/resume only per reviewed guard rules; changed host/environment requires a new cohort after operator decision. Never overwrite or delete the failed record.

## 9. Reporting and acceptance checklist

A reproduction report is acceptable only when it records:

- [ ] Frozen commit, clean-tree verification, proof that all freeze files are **tracked in that commit** (`AllFreezeFilesTracked=True`, not merely untracked local files), freeze-record hashes and exact protocol/preregistration/policy identifiers.
- [ ] Offline checks passed (`validate_manifests.py`, `check_beta02.py`, `tools/v36/verify_archive.py` exact **91/91** reconstructed historical hashes + strict schema/manifest/row checks, its 22 stdlib unit tests, and guard tests) with outputs preserved privately, plus registry/vector invariants. Live `source_sha256` comparisons are reported separately (or gated explicitly via `--strict-live-sources` whose raw-byte EOL limits are stated) with explicit root-cause classification (`icon` pre-fix commit `2187a482` vs post-fix `fb129910`; `purescript` clean HEAD LF blob vs dirty worktree; 58 LF / 30 CRLF / `freebasic` mixed). Upstream `check_beta35.py` non-zero exits are never misreported as PASS; zero frozen files or checkers modified.
- [ ] Correctness evidence shows exact counts (`1,159` base; `1,160` for `fantom`, `fish`, `nickle`, `pike`, `ring`; not confused with subprocess call counts), unchanged source/meta hashes, and `results.json` pass status reported separately from externally computed `calls.json` transcript-hash identity. Windows REBOL and bare Bash were excluded; secret environment values were not exposed to calculators.
- [ ] Every measurement is first classified by series, environment digest and platform/execution method; no cross-platform/cross-environment pooling; no `allow_platform_change=True`; no Windows REBOL; no bare Bash.
- [ ] Gate-3 ticket, frozen freeze commit with `.gitattributes` LF EOL pin on policy/lock files and reviewed integration wrapper exist before any timed collection; wrapper explicitly verifies ticket `prereg_sha256` == committed prereg disk sha and ticket `policy_sha256` == raw policy disk sha == runtime `validation35.POLICY` (`6f7b78af…`), passes runtime `POLICY` into `compute_environment_digest`, and enforces pre-grade `s["policy"] == validation35.POLICY`. Otherwise timing is reported **BLOCKED**, never attempted via historical entrypoints or bare `measurement_guard` self-hash predicates.
- [ ] Every attempted slot has preserved raw custody, ledger/receipt integrity and honest gate outcomes; no retries or deletion of failures.
- [ ] Statuses follow policy 3.5.0; zero automated `Verified`/`Independently Reproduced`; limitations (thermal unknown, uncalibrated resources, no CIs, single-host evidence, unpinned Python dependencies, working-directory isolation and open rights) are stated explicitly.
- [ ] Public artifacts pass owner rights/privacy review; private logs, host identifiers, local paths, transcripts and caches are excluded.

Report a **PASS** only for checks actually executed and observed; report **BLOCKED** for missing approvals/private evidence/toolchains; report **FAIL** with preserved counter-evidence when validation differs. An unverified platform or status must remain unverified, not be inferred from a projection or another host.

---

## 10. References

- `docs/v36/PREREGISTRATION.md` — draft V3.6 preregistration, enforced-vs-proposed table (§10) and blockers (§11).
- `docs/v36/TOOLCHAINS.md` — corrected toolchain lock, disabled candidates, checksum/license/privacy caveats.
- `docs/v36/DEPENDENCIES.md` and `docs/v36/LICENSING.md` — dependency, local-cache, rights and privacy inventory.
- `docs/v3/METRIC_VALIDATION.md` — frozen metric admission policy 3.5.0.
- `docs/v3/REPRODUCTION.md` — historical private V3 batch reproduction/limitations reference.
- `datasets/v0.2-beta/REPRODUCIBILITY.md`, `DATASET_CARD.md`, `LIMITATIONS.md` — frozen V3.5.1 bundle scope, commands and limitations.
- `tests/verify_v35.py`, `tests/random_cases.py`, `tests/vectors/` — correctness acceptance protocol and named regressions.
- `benchmarks/v3/validation35.py`, `benchmarks/v3/runs.py`, `benchmarks/v2/workloads.py`, `runtimes/policy.json` — frozen collector/admission/workload/runtime policy code.
- `tools/v36/measurement_guard.py`, `tests/v36/test_measurement_guard.py` — implemented outer guard helpers and synthetic offline tests (not live-wired).
