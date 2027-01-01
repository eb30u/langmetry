# Polycalc V3.5.1 Milestone-100 Benchmark & v0.2-beta Dataset Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Unify all 102 implementations' correctness to V3.5 where provably possible, run a pre-registered sequential V3.5-policy Standard benchmark campaign (5 -> 15 -> 30 -> all qualifying native-sandbox implementations) with per-metric independent admission and rich descriptive statistics, and produce `datasets/v0.2-beta/` plus `RELEASE_HANDOFF.md` without touching `v0.1-beta` or pushing to GitHub.

**Architecture:** Reuse frozen collector 3.4.0 (`runs.execute`, `engine.measure`) and frozen grader `validation35.py` (policy 3.5.0). Add clean `benchmarks/v351/` modules for descriptive statistics (`stats35.py`), non-timing sandbox eligibility screening (`screen.py`), sequential Standard session orchestration over `runs.execute` (`campaign.py`), and dataset export/checking (`dataset02.py`, `scripts/check_beta02.py`). Private campaign checkpoints/raw logs live gitignored in `work/v351/`; exported tables are privacy-scrubbed and stored in CSV/JSONL/Parquet with schemas, checksums and markdown cards.

**Tech Stack:** Python 3.12 (`py -3.12`), stdlib `statistics`/`json`/`csv`/`hashlib`/`subprocess`, existing `pyarrow` (Parquet), `psutil` (already in V3.5 deps), Node.js (existing dashboard test only), PowerShell `env.ps1` environment.

**Spec:** `docs/v351/PRE_REGISTRATION_V351.md` plus user brief "Polycalc V3.5.1 — Milestone 100 Final Benchmark" (sections 1–8).

## Global Constraints

- NO `git push` and NO public release/upload without explicit user authorization.
- `datasets/v0.1-beta/` must remain byte-for-byte untouched (`git diff --exit-code datasets/v0.1-beta`); never run `scripts/check_beta35.py ... --website`.
- Benchmark engine and frozen `validation35.py` / `docs/v3/METRIC_VALIDATION.md` are NOT modified.
- Never fabricate measurements; never report `Experimental` as `Verified`; never auto-assign `Verified` or `Independently Reproduced`; `publish=False` everywhere.
- Never delete outliers for statistical convenience; raw numeric samples all preserved and exported in `raw_samples`.
- Timed runs execute strictly sequentially, with `runs.PRIVATE` pointed at `work/v351/private` and no other heavy process activity on the machine during timing.
- DeepSeek is primary model for delegated model tasks (`model: "[historical provider omitted]"`), at most **1** active model/subagent request at a time, no concurrent tool-executing subagents during benchmarks.
- `registry/progress.json` left uncommitted matching final `HEAD` at the end so `scripts/update_progress.py --check` passes.
- Test runner on Windows uses `. '.\env.ps1'`, `py -3.12 -B`, and for unittest `$env:PYTHONPATH="$PWD;$PWD\work\v31\lib"; $env:OMP_NUM_THREADS="1"; $env:OPENBLAS_NUM_THREADS="1"`.

## Review Focus

1. Statistical summary edge cases: empty sample list (`n=0`), single sample (`n=1`, CV/MAD null), all-zero samples (CV null, not division-by-zero), large floats (`1e308` MAD no overflow), P50 == median (type 7) — covered by `benchmarks/v351/test_v351.py` Task 3 tests.
2. Privacy leakage via probed tool banners or paths (drive letters `C:\...`, `/home/...`, `/mnt/d/...`, hostname, username) in `versions` or `environment.json` — `scrub_text`/`version_string` tests and `scripts/check_beta02.py` full-bundle scan.
3. Stale source/meta hashes in `registry/correctness-v35.json` after wrapper portability fixes — re-run `tests/verify_v35.py` for each modified slug and verify `current_evidence` True for all V3.5 entries.
4. `runs.execute` refusal or `validation35` cohort mismatch: matrix `variant` must be deterministic per slug across stages (identical `run`, `build` fields), and failed sessions must not be silently reused; test `validation35.grade` on mock/failed sessions and `campaign.session_selection`.
5. Missingness represented as `None`/null (never `0`) and `Unavailable`/`Unsupported` distinguished per `validation35` (`executable_bytes` with `build=None` -> `Unsupported`; WSL-only timing -> `Unavailable` with reason).

---

### Task 1: Complete legacy-60 V3.5 correctness unification (in progress in background)

**Files:**
- Run: `work/v351/run_legacy_v35.py` (writes `work/v351/legacy_v35_progress.jsonl` and evidence under `work/v35/evidence/<slug>/<ts>/`)
- Modify: `registry/correctness-v35.json` (append only passing legacy slugs)
- Modify (only for real provable bugs): `implementations/<slug>/...`
- Create: `work/v351/legacy_v35_summary.json` (also summarized in `RELEASE_HANDOFF.md`)

**Interfaces:**
- Consumes: `work/v351/legacy_slugs.json` (60 slugs), `tests/verify_v35.py` (`tests` = 1159 base).
- Produces: `work/v351/legacy_v35_summary.json` `{passed: [...], failed: [{slug, failures, evidence, verify_rc}], build_failed: [...]}`; V3.5 evidence in `correctness-v35.json` for every passing legacy slug.

- [ ] Wait for background batch `sh_2cb03fcb1001Xw7SqXsuO4ODrU` completion notification (do not poll or run heavy work alongside it).
- [ ] Inspect `legacy_v35_progress.jsonl`; summarize pass/fail/build-fail counts and exact failure vectors.
- [ ] Fix only provable implementation bugs for failing ones (TDD via reproducer), re-run `verify_v35.py <slug>`. Never modify `tests/verify_v35.py` or `random_cases.py`.
- [ ] Merge all passing legacy slugs into `registry/correctness-v35.json` using `merge_entry` pattern (preserve `build_passed` only when independently verified build passed); run `verify_v35.py --audit` and `update_progress.py`.
- [ ] Commit `registry/correctness-v35.json` (and reviewed source fixes if any) locally; keep `datasets/v0.1-beta` untouched.

### Task 2: Sandbox portability & non-timing eligibility screen

**Files:**
- Create: `benchmarks/v351/__init__.py`
- Create: `benchmarks/v351/screen.py` (sandbox copy of `inventory` files, `legacy.pick_command` build/run availability, build check + non-timing protocol smoke probe + persistent stdin probe; returns structured eligibility record)
- Modify (if needed for portability in temp dir): `implementations/{arturo,factor,red,octave,oberon,webassembly}/run.py` (fallback `shutil.which(...)` after bundled relative path; no calculator logic change) and `beanshell`/`angelscript` only if clean portable command achievable
- Test: `benchmarks/v351/test_v351.py` (unit tests for command resolution and screen record schema on synthetic temp dirs)
- Outputs: `work/v351/screen_results.json`

**Interfaces:**
- Produces: `screen.check_candidate(slug: str, timeout: int = 20) -> dict` with keys `slug`, `eligible` (`bool`), `reason` (`str`), `build_ok` (`bool|None`), `run_cmd` (`list|None`), `build_cmd` (`list|None`), `persistent_supported` (`bool`), `native_platform` (`str`), `meta_sha256` (`str`), `core_sha256` (`str`).
- Consumes: `benchmarks.runner.bench.pick_command`, `benchmarks.v2.adapters.inventory`, `meta.json`.

- [ ] Write unit tests for `screen` command resolution & error-reason classification on synthetic manifests (mock run script that reads stdin vs fails).
- [ ] Run unit tests -> fail -> implement `screen.py` -> pass.
- [ ] Apply minimal `PATH` fallback to `run.py` wrappers that otherwise fail outside repo dir; re-run `tests/verify_v35.py <slug>` for each modified wrapper and update its `correctness-v35.json` entry.
- [ ] Run `screen.check_candidate` sequentially on all 102 slugs (non-timing, no benchmark) and save `work/v351/screen_results.json`; commit portability changes & updated evidence hashes.

### Task 3: V3.5.1 descriptive statistics and per-metric summary layer

**Files:**
- Create: `benchmarks/v351/stats35.py`
- Test: `benchmarks/v351/test_v351.py`

**Interfaces:**
- Produces:
  - `quantile_type7(values: Sequence[float], p: float) -> float | None`
  - `describe_samples(values: Sequence[float], metric: str = "", unit: str = "") -> dict` with keys `n`, `mean`, `minimum`, `maximum`, `median`, `p50`, `p95`, `p99`, `iqr`, `mad`, `mad_scaled`, `cv`, `ci_low`, `ci_high` (both `None` = CI unavailable per policy), `ci_status` (`"unavailable"`), `uncertainty_method` (`"empirical range + IQR + MAD; no inferential CI"`), `unit`, `assumptions`.
  - `USER_METRICS: list[dict]` mapping user 11 metric groups to dataset metric IDs (`cold_e2e_ms`, `warm_e2e_ms`, `persistent_ms`, `throughput`, `numeric`, `accuracy`, `peak_rss`, `average_rss`, `cpu_ms`, `clean_ms`, `core_bytes`, `executable_bytes`, `complexity`) and units (`ms`, `expressions/s`, `fraction`/`flag`, `bytes`, `count`).

- [ ] Write failing unit tests in `benchmarks/v351/test_v351.py` for exact quantile values (`[1,2,3,4,5]` -> median/p50=3, p95=4.8, p99=4.96), `n=0` all stats None (except `n=0`), `n=1` CV/MAD/IQR None, all-zero CV None, outliers included (not removed).
- [ ] Run tests (`py -3.12 -B -m unittest benchmarks.v351.test_v351`) -> FAIL.
- [ ] Implement `stats35.py` (stdlib `statistics` + `math` only) -> run tests -> PASS.
- [ ] Commit.

### Task 4: Sequential Standard campaign orchestrator + pre-registered panel freeze

**Files:**
- Create: `benchmarks/v351/campaign.py`
- Test: add campaign logic unit tests (roster rotation, session selection, shared-environment stop decision) to `benchmarks/v351/test_v351.py`
- Create: `work/v351/run_stage.py` (thin CLI entry run by shell with `env.ps1` + PATH extended with new `.tools` dirs, executing one stage's missing Standard sessions sequentially with pre-session guard and checkpoints in `work/v351/campaign_state.json`)

**Interfaces:**
- Produces:
  - `campaign.variant_for(slug: str) -> dict` (deterministic `id=slug`, `language=slug`, `kind="reference"`, `run=meta["run"][0]`, `build=meta["build"][0]` only if `meta["build"]`; `compiler`/`runtime` labels only when consistent with `runs.prepare` rules — safest: omit `compiler`/`runtime` keys unless they pass `runs.prepare` lines 172-176 check; keep `pins={}` or matching verified pins from probe)
  - `campaign.recipe_for(variant: dict, offset: int) -> dict` (`validation35=validation35.POLICY`, `environment="native"`, `resource_interval_ms=20`, `calibration_ref` from `work/v34/calibration.json`, `matrix=[variant]`, `config={"mode":"standard","seed":1500}`)
  - `campaign.rotate(roster: list[str], offset: int) -> list[str]`
  - `campaign.env_guard() -> tuple[bool, str]` (psutil load <= 20%, RAM >= 512 MiB, no competing benchmark processes)
  - `campaign.collect_sessions(private_dir: Path, slugs: list[str]) -> dict[str, dict[int, dict]]` via `validation35.extract` keyed by slug and rotation offset recorded in a sidecar index `work/v351/session_index.json` (maps `(slug, offset, stage)` -> `folder.name`, `cohort`, `valid`, `clock`, `finished` timestamp).
- Note on offset in `extract`: `extract` yields sessions from all folders; `session_index` records explicit rotation mapping so `grade` receives exactly the 3 sessions with offsets `(0, 2, 4)` for a given stage's campaign run of that language.

- [ ] Unit tests for `rotate`, `variant_for` (mock meta), `session selection` uniqueness by rotation and distinct evidence, `cohort` equality across offsets for same variant.
- [ ] Run tests -> fail -> implement -> pass.
- [ ] Freeze exact `P5`, `P15`, `P30`, `F` from `screen_results.json` into `docs/v351/PRE_REGISTRATION_V351.md` section 12 + SHA-256 of frozen document recorded in `work/v351/prereg_sha256.txt`, commit pre-registration before running any Standard session.
- [ ] Run Stage 5 Standard sessions (5 languages x 3 offsets = 15 sessions), sequentially, with strict no-other-activity discipline; verify hard gates (`measurement.validate`, `release.quality` on SQLite or record-level validation, clock/numeric/required outputs). Report real duration & admission snapshot.

### Task 5: Execute Stages 15, 30 and Full F sequentially per gate rules

**Files:**
- Run via `work/v351/run_stage.py` with `runs.PRIVATE = Path("work/v351/private")`
- Update: `work/v351/session_index.json` after each session

- [ ] Stage 15: run Standard sessions for `P15` languages (skip/reuse only predeclared rule from PRE_REGISTRATION; simplest reproducible: for each panel stage run its roster's missing `(slug, offset)` sessions and use that stage's 3 sessions per language for `stage_validation` — ensure final `validation` uses exactly one session per rotation `(0,2,4)` from a single designated final batch series per language; predeclare final series choice before Full). Implement by recording `series_id` per panel stage and `validation` for each language uses the **Full-qualifying designated series** (the language's last completed 3 sessions at offsets 0,2,4 in the latest stage it participated in — deterministic rule in code).
- [ ] Monitor shared environment stop rules (`env_guard` failures 3x, calibration failures across >1 languages): if triggered, halt new Standard runs, record halted status honestly, do NOT blind-retry.
- [ ] Stage 30 and Stage Full (all remaining qualifying native-sandbox languages): run sequentially, one language at a time, with checkpointing and completion manifest checks.
- [ ] Verify untimed static correctness/inventory (`accuracy`, `numeric`, `core_bytes`) availability for languages not eligible for native timing from V3.5 evidence or explicit non-timing static runs (kept separate series, never mixed into timed `cohort`).

### Task 6: Dataset `datasets/v0.2-beta/` builder and verifier

**Files:**
- Create: `benchmarks/v351/dataset02.py`
- Create: `scripts/check_beta02.py`
- Test: tests in `benchmarks/v351/test_v351.py` for schema rows, CSV/JSONL/Parquet round-trip equality, checksum coverage, privacy rejection of injected `C:\Users\...` / username / token strings, and `v0.1-beta` untouched check.
- Outputs: `datasets/v0.2-beta/` with:
  - `metadata/manifest.json`, `metadata/source_commit.json`, `checksums/sha256.json`
  - `csv/`, `jsonl/`, `parquet/`, `schemas/` for tables: `languages` (registry view), `implementations`, `correctness_results`, `validation`, `stage_validation`, `measurements`, `raw_samples`, `sessions`, `runtimes`, `compilers`, `environments`
  - `registry/languages.json` copy + `registry/progress.json` summary copy (curated language registry snapshot files inside bundle)
  - Markdown docs: `README.md`, `DATASET_CARD.md`, `DATA_DICTIONARY.md`, `METHODOLOGY.md`, `LIMITATIONS.md`, `REPRODUCIBILITY.md` (all privacy-checked, linked to commit SHA, policy SHA, pre-registration SHA)

**Interfaces:**
- Produces: `dataset02.build(out: Path, repo_root: Path) -> dict` (writes to a fresh directory or temp staging renamed atomically; refuses to overwrite `v0.1-beta`); `verify_bundle(path: Path) -> dict` used by `scripts/check_beta02.py`.

- [ ] Write failing unit tests for privacy scanner (detects drive letters, `/mnt/`, `/home/`, `sk-...`, hostname/username; passes clean rows), quantile/CV consistency, manifest row counts, Parquet==JSONL==CSV and sha256 checksums on a tiny synthetic staging bundle.
- [ ] Implement `stats35` integration in `dataset02.py` using `validation35.extract` + `validation35.grade` per metric (never mutating `validation35.py`), `describe_samples` for `measurements`/`raw_samples` summaries, `raw_samples` long table containing every sample value from `s["samples"]` for each metric key per session (no removal), sanitized `versions` strings reduced to version numbers or scrubbed clean banners, hardware metadata from `plan["host"]` and power state recorded before campaign in `work/v351/hardware.json`.
- [ ] Run unit tests -> pass.
- [ ] Build `datasets/v0.2-beta` and run `py -3.12 -B scripts/check_beta02.py datasets/v0.2-beta` -> all assertions pass; verify `git diff --exit-code datasets/v0.1-beta` and frozen zip/explorer-data untouched.

### Task 7: Full validation, DeepSeek independent review (1 at a time), `RELEASE_HANDOFF.md` and local commits

**Files:**
- Create: `RELEASE_HANDOFF.md` at repo root (Persian/English clear structured report for GPT 6.2 Astra)
- Modify: `docs/v3/REVIEW_LEDGER_V35.md` (or link new V3.5.1 review note), `registry/progress.json` (regenerated last, uncommitted matching HEAD)
- Update: `docs/v351/PRE_REGISTRATION_V351.md` results appendix or separate `docs/v351/RESULTS_V351.md`

- [ ] Run full offline suite: `validate_manifests.py`, `verify_v35.py --audit`, `update_progress.py` (write) + `--check`, 81 unit tests + new `benchmarks.v351.test_v351` tests, dashboard test, `check_beta02.py`.
- [ ] Dispatch exactly **one** DeepSeek subagent at a time (`model: "[historical provider omitted]"`) with explicit no-benchmark/no-heavy-load constraint to review `datasets/v0.2-beta` integrity/privacy, metric validation statuses (no `Verified`/`Independently Reproduced`, Experimental not called Verified), and `RELEASE_HANDOFF.md` accuracy against registry/progress. Address findings honestly (never alter raw data to silence review; correct documentation or export code bugs and re-verify).
- [ ] Write `RELEASE_HANDOFF.md` containing: final status, exact stats (from progress/correctness/validation files), dataset path `datasets/v0.2-beta`, per-metric validity breakdown (counts per status across metrics and key metric summaries), notable findings (MHz drift/host load environment findings, persistent convergence, tree RSS/CPU calibration caveats, sandbox limitations for WSL-only tools), limitations, exact run commands, publishable vs private-only file list, and specific facts needed to build README and website (recommended copy/claims allowed vs forbidden, table schemas/fields available in v0.2-beta, how to filter Stable vs Experimental, explicit No-Go caveats unless user authorizes release).
- [ ] Final commit of all reviewed source/docs/dataset changes locally (never `datasets/v0.1-beta` edits, never private logs, no push); regenerate `progress.json` last so `--check` is green; verify `git status` shows only `registry/progress.json` (or clean with documented progress state) and frozen files unchanged.
