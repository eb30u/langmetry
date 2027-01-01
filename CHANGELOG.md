# Changelog

This file records milestone-level repository changes using **commit and dataset provenance identifiers instead of invented release dates or version tags**. No section below declares a public release, assigns a license, or promotes a metric status. Historical datasets, failed attempts and older benchmark generations remain preserved unchanged (BRIEF §19).

## V3.6 — unreleased recovery, portability and reproducibility campaign (in progress)

V3.6 (`work/v36/BRIEF.txt`) is a recovery, portability and reproducibility milestone — not a new benchmark architecture (`Benchmark V4` is explicitly prohibited), not a website redesign and not an expansion toward 200 languages.

### Completed offline and non-timing work (documented status at E04 snapshot)

- **Frozen baseline verified unchanged:**
  - Collector `3.4.0` (`benchmarks/v3` `VERSION = "3.4.0"`, protocol `polycalc.language/3.1`) and admission policy `3.5.0` (`docs/v3/METRIC_VALIDATION.md`, historical V3.5.1 recorded policy digest `35f370bfc0e563bfee61dc4a38ac70237a58e99c3cfbe1285d85b504fe6e0879`) preserved. `benchmarks/v3/validation35.py` still sets `publish=False` and never auto-assigns `Verified`/`Independently Reproduced`. E04 verified that `validation35.POLICY` hashes raw checkout file bytes and that the policy markdown's original worktree had mixed EOL (`1` CRLF, `20` LF) — clean LF checkout computes `6f7b78af…` and pure CRLF computes `af5ed234…`; content integrity is checked via LF-normalized hash (`6f7b78af…`) and Gate-3 freeze must pin uniform policy-file EOL and resulting `POLICY` rather than editing frozen grader code.
  - `registry/correctness-v35.json` remains 102 passing entries and `118,223` historical checks (`97 × 1,159 + 5 × 1,160`).
- **Toolchain lock and offline tooling (`tools/v36/toolchain/`, `runtimes/toolchains.lock.json`, `docs/v36/TOOLCHAINS.md`):**
  - Default lock corrected to authorize **zero archive installs**: 20 `system-only` tool entries across `windows-x86_64` (8), `linux-x86_64` (6), `linux-arm64` (3) and `macos-arm64` (3); 44 `candidate_archives` records retained as disabled metadata only (`enabled_in_lock: false`).
  - Version-pin normalization, strict resolution safety and offline cache/plan guards covered by stdlib-only offline unit tests (a 65-test selection passes with third-party imports blocked and no `work/`/`.tools/` directories — see `docs/QUICKSTART.md` and `CONTRIBUTING.md`).
- **Outer measurement guard and draft preregistration (`tools/v36/measurement_guard.py` `1.0.0`, `tests/v36/test_measurement_guard.py`, `docs/v36/PREREGISTRATION.md`):**
  - Implemented and covered by 22 synthetic/mocked tests (zero real child processes): pure cohort digest and Gate-3 ticket predicates, environment gate, per-session gate, persistent-capability and determinism adjudicators, append-only ledger, exclusive raw custody before validation, `StageGuard` halt/release state machine.
  - **Explicitly not live-wired:** no historical live runner calls these guards; `docs/v36/PREREGISTRATION.md` remains **DRAFT — not in force** until Gate 3 owner approval and freeze commit.
- **Non-timing Windows recovery and acceptance evidence (`docs/v36/PORTABILITY.md`):**
  - Original manifests preserved with per-process PATH verification (`A02`, `C04A`) for `nushell`, `ring` (1,160), `umka` and `teal` (clean `tl gen` build); `bash` passed 1,159 checks within numeric tolerance via isolated Git Bash PATH with a documented 1-ULP MSYS awk difference on 1 of 1,000 lines (`transcript_exact_match=false`).
  - Integrated live worktree (uncommitted relative to HEAD; registry `sources`/`meta_sha256` reconciliation pending owner/E03 gate) and verified non-timing with exact historical transcripts: `angelscript`, `cobol`, `gorillascript`, `oberon` (`C04`); `beanshell`, `euphoria`, `fantom` (1,160), `octave` (`C04E`); `red`, `purescript` (`C04F`, after refreshing stale offline `spago` output); `rhai` (`C04D`/`C04G`, stack-depth fix replacing L4 `0xC00000FD` failure, locked offline build refresh).
  - Staged-only candidates with clean-fixture non-timing verification:
    - `squirrel` (`C04H`): hash-pinned `sq-double.exe` added to `source_files` — staged 1,159 exact; awaits owner rights and source-metric review of `.exe` packaging.
    - `sibilant` (`C04I`, completed after earlier B03 staged attempt): `build` = `node build.js` single cross-platform command (survives V3 `variant_for` `build[0]` narrowing where B03's `build.py` fallback at `build[1]` was silently dropped), `source_files` = `["calc.sibilant", "build.js"]` — fresh offline build from zero pre-existing `calc.js`, clean screen `eligible=true`, targeted L3/L7 `valid_call` pass, and verbatim **1,159 exact transcript**. C04I itself left live files and registry untouched (`PASS_STAGED_ONLY`); at E04 snapshot the C04I patch has been applied to the live worktree (live `meta.json`/`build.js` hashes byte-identical to verified staged hashes), while `registry/correctness-v35.json` still records pre-promotion hashes pending owner/E03 registry gate. Live execution verified on Windows native only.
  - Harness hardening (offline/hermetic verified): `C04B` runner WSL-spawn guard and registry-driven expected check counts; `C04P` fixture/containment helpers; `C04E` local repair of I06 missing reference-module chain and Job Object constant collision; `C04R` PowerShell 5.1 script and hermetic wrapper test fixes (full acceptance rerun not performed by C04R).
- **Portability research boundaries established (A01, A03, B02, B03, B05, C04I):**
  - WSL2 `Ubuntu` verified via explicit distro selection; 5 B02 Linux ELF runtimes verified at basic/error smoke level only (no WSL2 full suites or fresh builds); 3 B05 WSL bridges verified on prebuilt artifacts only (builds unexecuted, overlay mutation warning).
  - Native Linux, containerized Linux and macOS remain **unverified** (and macOS has no `execution_method` key in current guard `EXEC_METHOD_ADAPTERS`). Windows live REBOL remains quarantined.
- **Reproducibility protocol and bundle verification (`docs/v36/REPRODUCTION.md`, D05/D05B/E04):**
  - Documented `1,159` vs `1,160` counts, 14/15/16 subprocess-call distinction, external `meta_sha256`/`transcript_sha256` computation (`results.json` contains neither), separate reporting of tolerance pass vs transcript-byte identity, and `verify_v35.py` non-sandbox/env-inheritance behavior.
  - D05B root-cause trace of `check_beta35.py` `v0.1-beta` source-hash mismatches:
    - `purescript` mismatch is uncommitted worktree edits only (HEAD blob equals frozen hash).
    - `icon` mismatch is pre-existing committed bundle-metadata drift (frozen hash belongs to pre-subnormal-fix commit `2187a4829cac68c66eb1617b31c0e2ab60be1f41`; fix commit `fb129910429123bfebd6dd0d03845aa006de114a` updated `calc.icn` and `registry/correctness-v35.json` before snapshot commits).
    - EOL dependency of v0.1 raw hashes documented with empirically verified layout counts (current dirty worktree 88/90 source match; clean LF 58/90; clean CRLF 30/90), plus line-20 text checksum facts (91 raw matches on preserved current worktree, 89 on CRLF checkout, 20 on LF checkout because two `.md` frozen hashes recorded local mixed-EOL bytes).
  - Separate portable `v0.1-beta` bundle-internal validator added to `docs/v36/REPRODUCTION.md` §5.4 (20/20 exact Parquet SHA-256 anchors + full CSV/JSONL/Parquet row equality + schema/privacy/count checks) — verified PASS on all three byte layouts without modifying upstream `scripts/check_beta35.py` or frozen data. `check_beta02.py` verified passing on a clean checkout simulation.
- **Documentation and offline CI (E04):**
  - Added `CONTRIBUTING.md`, `CHANGELOG.md`, `ROADMAP.md`, `docs/QUICKSTART.md`, updated active `docs/ARCHITECTURE.md`, and added narrow read-only offline workflow `.github/workflows/offline-validation.yml` (no installs, benchmarks, calculator runs, uploads, network steps or `work/`/`.tools` dependencies).
  - Dirty `CITATION.cff` and `README.md` preserved: proposed updates for them were prepared as separate staged diffs for owner review rather than applied in place. (Local coordination staging directories are private handoff state, not public prerequisites.)

### Not in V3.6 so far (explicitly excluded or pending)

- **No V3.6 benchmark timings collected; no Gate-3 freeze commit or Gate-3 ticket; no metric recovery or promotion.** V3.5.1 decisions remain as frozen in `datasets/v0.2-beta` (`Unavailable` 564 of 1,326 decisions; zero `Verified`/`Independently Reproduced`).
- No license selected or relicensing; no public dataset redistribution; no push or deployment performed by campaign workers.

## Frozen V3.5.1 milestone (`datasets/v0.2-beta` and related frozen records)

- Dataset manifest identifiers: source commit `289993f57921f7c02918431774212fa0e9858b58`, export HEAD commit `f080a408b2f754262e8ca6efebe32049526643ce`, preregistration SHA-256 `6dcd63c414e57512e893685aae359a27c0179d310680ec7bd39a3234300f7d7f` (recorded in `datasets/v0.2-beta/metadata/manifest.json`).
- Bundle contents preserved unchanged: 55 files (54 checksum-manifest entries), 11 tables, 20,256 total rows, LF enforced via `/datasets/v0.2-beta/** text eol=lf` in `.gitattributes`. Release status `LOCAL ONLY - PENDING RIGHTS AND USER RELEASE AUTHORIZATION`.
- Frozen validation outcomes: 1,326 metric decisions (`221 Stable`, `356 Experimental`, `107 Insufficient Evidence`, `564 Unavailable`, `78 Unsupported`, `0 Verified`, `0 Independently Reproduced`). Historical Amendment-01 panels and rerun/selection rules are historical facts — V3.6 preregistration corrects methodology prospectively only (`docs/v36/PREREGISTRATION.md` §9).
- Historical collector/admission policy and `scripts/check_beta02.py` bundle verifier remain the supported offline checks.

## Frozen V3.5 / v0.1-beta records and earlier generations

- `datasets/v0.1-beta` (92 files, 91 checksum entries, 20 tables, 90 `languages` rows) and `registry/correctness-v35.json` (102 passing entries, `118,223` checks) are frozen historical records. Their release status is `LOCAL ONLY` (`scientific_publication: false` in v0.1 manifest).
- Known frozen v0.1 metadata limitations (preserved unchanged, never rewritten): raw-byte checksums and live `source_sha256` values reflect original Windows worktree line-ending mixtures and pre-fix `icon` `source_sha256` vs post-fix registry sources (see `docs/v36/REPRODUCTION.md` §5.3–§5.4). Historical v1/v2/v3 benchmark code, reports and datasets are retained for audit continuity and are not relabeled as V3.5.1 or V3.6 results.
