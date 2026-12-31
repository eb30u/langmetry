# Langmetry independent review handoff

**Historical review record** · [eb30u/langmetry](https://github.com/eb30u/langmetry) · `main`

The owner subsequently authorized public visibility for the reviewed repository. The private-review instructions below describe the original handoff at `757a0f0f67eb0dc2836ef65e2bd3f233daca7d9e`. Use that commit in place of `HEAD` for the historical comparison. The visibility change grants no additional license and excludes the local evidence listed below.

**Reviewed content SHA** `389667cf9b44742d05795caca87f5746dd313367` ([immutable snapshot](https://github.com/eb30u/langmetry/tree/389667cf9b44742d05795caca87f5746dd313367)). The following commit adds only this handoff. Verify that relationship with `git diff --name-only 389667cf9b44742d05795caca87f5746dd313367 HEAD`. Use `git rev-parse HEAD` for the enclosing commit, whose hash depends on this file.

**Original local base** `8ab0c4e2f3c24ac3287be0a51662d62d49515eee` on `langmetry-beta`, plus working files as of 31 December 2026. This separate history preserves the original repository locally. The source branch had 75 commits, 35 ahead of local `origin/main`. Six tracked changes covered attributes, citation, README, registry guide and progress, and the website entry point. The new reader, tests, branding, reports and captures were untracked. No existing branch was reset or pushed.

## Read first

The [status report](PROJECT_STATUS.md) covers all 147 entries. All 102 implementations (100 distinct languages plus two dialects) passed 118,223 saved checks. V3.5.1 produced 65 measured implementations (63 distinct). Eleven sessions failed. Of 1,326 decisions, 684 have numeric medians, only 221 are Stable and none is Verified or publishable. One host and uncalibrated resource replay limit interpretation.

The historical results overstate three-session coverage and understate repeated failures. Check Groovy, PowerShell, the C/C++ launcher amendment, missing build artifacts, Rust pilot staleness and the Icon baseline change. Keep native screening failures separate from correctness. No new runs, public distribution, public website, implementation work or V4 are authorized.

## What is in the private tree

- `spec/`, `implementations/`, `runtimes/`, `tests/`, `tools/` and `scripts/` contain the specification, all 102 calculator source directories, manifests, test logic and research utilities. `calc.asm` is historical.
- `registry/languages.json`, `correctness-v35.json`, `metrics-v35.json` and `progress.json` preserve different generations of coverage. [project-status.json](registry/project-status.json) contains the recount, metric-level grades, reasons, warnings, medians, failed sessions, V1 snapshot hashes and frozen manifest digests. Its SHA-256 is `077a6c109c6ac254fe3639b4e7727231ac23f5eae1d89ba7281169b997355cff`.
- `benchmarks/runner/`, `workloads/`, `v2/`, `v3/` and `v351/` contain engine code. Read `docs/v3/AUDIT_V31.md`, the V3 validation notes, `docs/v351/PRE_REGISTRATION_V351.md`, all three amendments and `RESULTS_V351.md` alongside the corrections in the status report.
- `website/langmetry/` contains the current 3D reader source, original graphics, fonts and OFL notices. See [desktop and mobile captures](docs/TRANSIT_REVIEW.md). The restricted data file is absent, so the clone alone cannot render the live reader. `website/README.md` and [release audit](docs/LANGMETRY_RELEASE.md) describe the full local environment. Historical links may require that checkout.

## Local evidence and exclusions

The following paths refer to the owner's original checkout. Use them only with authorized local access. A private GitHub copy grants no publication rights.

- V1 raw and processed evidence lives in `benchmarks/results/raw/`, `benchmarks/results/latest.json`, `latest.csv`, `correctness.json` and `benchmarks/reports/`. Results contain machine paths. No standalone `benchmarks/archive-v2/` was found.
- V3.2 through V3.5 private stores live under `work/v32/private/` through `work/v35/private/`. Saved conformance calls and results live at `work/v35/evidence/<id>/`. V3.5.1 session stores live in `work/v351/private/` and `work/v351/smoke_private/`. File counts are not accepted session counts.
- `datasets/v0.1-beta/` and `datasets/v0.2-beta/` each include `checksums/sha256.json`, metadata and CSV, JSONL and Parquet tables. The latter's `jsonl/` includes `raw_samples.jsonl`, `measurements.jsonl`, `stage_validation.jsonl`, `validation.jsonl`, `sessions.jsonl`, `languages.jsonl` and `correctness_results.jsonl`. Both manifests restrict distribution. `website/langmetry/data.js` embeds sorted observations and remains local with the standalone archives. `registry/candidates.json` is provisional and excluded pending provenance review.
- Original operational context remains in `HANDOFF.md`, `RELEASE_HANDOFF.md`, `work/v351/langmetry-release-audit.md` and historical reports. The older handoffs describe earlier states. Keep logs, portable toolchains, caches, compiled outputs, CI workflows, unrelated projects and working files local.
- No project-wide license was found. 100 implementation licenses are unspecified. Hy and ReScript declare MIT. Private review authorization covers owner project material only. Withheld dependencies include `fennel/fennel.lua`, `modula-2/libc.def`, `modula-2/libm.def` and `squirrel/sq-double.exe` under `implementations/`. The first three are hash-referenced sources. The review checkout is incomplete for builds. Rights, attribution and consent still require review.
- The local scan inventoried tracked and untracked files, excluded ignored groups and examined all 83 reachable commits and 1,237 blobs across local refs. Historical author addresses, paths and binaries rule out forwarding that history. Pattern matches included synthetic credentials and a parser variable. A host-specific test fixture was anonymized only in the export. Project-relative assumptions, standard build paths and dummy test paths remain. Pattern screening cannot prove absence of all secrets.

## Independent review procedure

1. Verify private visibility, commit ancestry and the status digest. Disable execution of workflows and treat scripts as untrusted until reviewed. Do not push to `eb30u/calc`.
2. Reconcile registry IDs against `implementations/*/meta.json` and the correctness record. Count dialects separately. Compare source hashes against exact Git blobs to avoid checkout line-ending changes. Record missing dependencies explicitly.
3. Group `languages[*].metrics` in the status JSON by status and count non-null medians separately. Reconcile failed attempts against `failed_sessions`. Do not add panel rows to final rows or combine V1 with V3 timing values.
4. With authorized local access, verify the frozen checksums, then run only offline checks `py -3.12 -B scripts/check_beta02.py datasets/v0.2-beta` and `py -3.12 -B tests/verify_v35.py --audit`. Compare each raw series count and median to its final row. Otherwise state that source-level replication remains outstanding.
5. Return findings with file paths, affected IDs, severity and uncertainty. Flag missing evidence, portability assumptions, review rights and any discrepancy before suggesting another campaign.
