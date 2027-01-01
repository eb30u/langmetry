# Langmetry (Polycalc) Active Architecture

Langmetry — formerly **Polycalc** — is an engineering/scientific calculator implemented independently in many programming languages, governed by one shared specification, an independent reference evaluator and explicit evidence/provenance policies. The long-term research ambition (BRIEF §4) is 1,500 languages; **V3.6 deliberately does not expand the implementation count toward 200** (BRIEF §5).

Current scale and identity facts (verified against tracked files and frozen manifests):
- **102 implementation manifests** pass `scripts/validate_manifests.py` (`implementations/*/meta.json` schema `1.0.0`): frozen `datasets/v0.2-beta` `implementations` table classifies them as **100 `language` + 2 `dialect`** rows (`jscript` / `JScript` and `vbscript` / `VBScript` carry `classification="dialect"` in that table).
- `registry/languages.json` has 147 registry entries in the current workspace (`102` implemented + `42` awaiting a runtime + `3` in planning per README — registry catalog size is distinct from implemented calculator count).
- `registry/correctness-v35.json` records **102** historical V3.5 passing entries and **118,223** checks (`97 × 1,159 + 5 × 1,160`).
- Historical baseline for V3.5.1 measurements is **one Windows host** (frozen `datasets/v0.2-beta`, 1,326 metric decisions, zero `Verified` or `Independently Reproduced`). No cross-platform metric cohort is verified today (`docs/v36/PORTABILITY.md`).
- Frozen baselines that never change: collector `3.4.0` (`benchmarks/v3` `VERSION`, protocol `polycalc.language/3.1`) and metric admission policy `3.5.0` (`docs/v3/METRIC_VALIDATION.md`, `benchmarks/v3/validation35.py`).

> **Working-tree vs clean-clone caveat:** several V3.6 components listed below (`tools/v36/`, `tests/v36/`, `runtimes/toolchains.lock.json`, `docs/v36/`) are untracked local files at pre-freeze HEAD, and some `implementations/` files have uncommitted V3.6 integrations. Only the owner's future freeze commit makes them part of a clean checkout. Dirty files (`README.md`, `CITATION.cff`, `tests/engine.py`, `benchmarks/runner/bench.py`, `registry/*`, implementation wrappers) are left untouched by this document.

## 1. Principles

- **One contract, independent implementations.** `spec/SPEC.md` and `tests/vectors/*.json` define the language. Each implementation runs as its own subprocess in its own language; none delegates semantics to another implementation or a shared evaluator.
- **Independent reference oracle.** `benchmarks/runner/reference.py` evaluates expressions with Python's high-precision `decimal` arithmetic and shares no calculator code with target implementations. `tests/random_cases.py` imports it directly (`RefError`, `evaluate`).
- **Frozen collector and grader stay frozen.** `benchmarks/v3/runs.py`, `measurement.py`, `science.py` and `validation35.py` and `benchmarks/v2/engine.py` implement frozen collector/grader logic. V3.6 adds *outer* orchestration guards rather than editing or monkeypatching them, and never enables `allow_platform_change=True`.
- **Measurements are evidence, not claims.** Every metric has an explicit policy status (`Unavailable`, `Unsupported`, `Invalid`, `Insufficient Evidence`, `Experimental`, `Stable` in `validation35.STATUSES`, plus human-review-only `Verified` and `Independently Reproduced`). Missing metrics are never reported as zero; `validation35.grade` always sets `publish=False`.
- **Static public website, separate execution.** `website/` is static HTML/CSS/JS. It never executes benchmarks on repository infrastructure, and public execution adapters never expose a local benchmark engine.

## 2. Directory layout and ownership

```text
spec/SPEC.md                      Normative expression, CLI, stdin and error contract
spec/manifest.schema.json         JSON schema 1.0.0 for implementation manifests
implementations/<slug>/           Independent calculator sources, wrappers + meta.json
tests/vectors/*.json              9 vector files, 136 raw entries (135 non-blank streamed)
tests/random_cases.py             Deterministic case generator using reference.py
tests/verify_v35.py               V3.5 acceptance script (1,159 / 1,160 checks per slug)
tests/engine.py                   Legacy V1/V2 correctness engine (worktree has local path-redaction edits)
benchmarks/runner/                Legacy V1/V2 engine, reference.py, bench.py policy/env helpers
benchmarks/v2/                    Frozen v2 workloads (stdin/2.0), engine, adapters, archive, stats
benchmarks/v3/                    Frozen collector 3.4.0 (runs/measurement/science/analysis) + policy 3.5.0 grader
benchmarks/v351/                  V3.5.1 screen, campaign (variant_for narrowing), datasets, stats helpers
benchmarks/workloads/             Versioned workload material (legacy paths preserved)
registry/                         Language catalog, progress.json, correctness-v35.json, README/POLICY docs
runtimes/policy.json              Runtime subprocess policy defaults (env allow/deny, timeouts, notes)
runtimes/toolchains.lock.json     V3.6 default system-only lock (untracked until owner commits)
runtimes/docker/Dockerfile        Optional unpinned Linux toolchain image (not built by engines)
tools/v36/measurement_guard.py    V3.6 outer guard helpers (1.0.0, pure/module functions — not live-wired)
tools/v36/toolchain/              V3.6 runtime resolution, pins, version probes, offline cache, CLI helpers
tools/v36/windows_profile.ps1     Windows per-process PATH helper (does not mutate caller/OS PATH)
tools/v36/static_metrics.py       Static source characteristic analyzer (optional Pygments backend)
scripts/validate_manifests.py     Stdlib-only manifest validator used by CI
scripts/changed_languages.py      Changed-slug selection helper for legacy CI
scripts/update_progress.py        Progress snapshot generator (legacy check in existing CI)
scripts/generate_v36_sidecar.py   Local-only V3.6 website compatibility projection (untracked; not public UI data)
runtimes/                         Runtime policy and documentation (runtimes/README.md)
website/                          Static site; website/langmetry/ holds the newer Atlas front-end source
.github/workflows/                CI workflows (existing historical + narrow offline-validation.yml)
docs/                             Active, methodology, limitations, security and v3/v351/v36 docs
work/                             LOCAL untracked evidence/staging trees — never public prerequisites
.tools/, .env/                    LOCAL gitignored toolchain/package caches — never public prerequisites
```

## 3. Layered data flow (legacy vs active measurement generations)

```text
                         spec/SPEC.md + tests/vectors + meta.json
                                          |
                       scripts/validate_manifests.py (stdlib)
                                          |
        +---------------------------------+----------------------------------+
        |                                 |                                  |
  Legacy V1/V2 path                 Frozen V3.5 / V3.5.1 path          V3.6 outer campaign (proposed)
        |                                 |                                  |
 tests/engine.py                 tests/verify_v35.py +              1. Untimed screen + determinism screen
 (vectors + random,               random_cases.py +                   (screen.py behavior + proposed guards)
  legacy gallery files)           registry/correctness-v35.json      2. Outer measurement_guard.py:
        |                         (frozen record)                        compute_environment_digest,
        v                                 |                               StageGuard, run_custodied_attempt,
 benchmarks/runner/                       v                               collect_under_gate3 ticket check
 bench.py (workloads v1 /                 benchmarks/v351/screen.py        (currently NOT called by any live runner)
 dev/official modes)              + campaign.py + runs.py                3. Runs v3 runs.py (1 slug/plan) through
        |                                 |                              wrapper -> exclusive raw JSON + receipt
        v                                 v                               (run_custodied_attempt)
 benchmarks/results/             benchmarks/v3/runs.py collect          4. Frozen validate_record + outer session
 (correctness.json,               + measurement.py + science.py          gate -> AttemptLedger (unkeyed SHA-256)
  latest.json)                    (collector VERSION 3.4.0,              5. Cohort check -> frozen validation35.grade
        |                                 protocol polycalc.language/3.1)  (policy 3.5.0, publish=False)
        v                                 v                                  |
 report.py + update_progress.py    validation35.py (policy 3.5.0)           v
 (legacy reports/registry)         (grade -> status, publish=False)    private V3.6 ledger/cohort stores
                                          |                              (publication only via Gate 5 review)
                                          v
                            datasets/v0.2-beta (frozen, LOCAL ONLY,
                            11 tables / 20,256 rows) + status projections
```

**Key rule:** the top legacy track and bottom V3/V3.5.1 tracks coexist in one repository. Running `tests/engine.py` or `bench.py` is **not** running the V3.5 acceptance or V3.5.1 Standard methodology, and running V3.5.1 `screen.py`/`campaign.py` directly is **not** V3.6 guard-gated timing.

## 4. Component responsibilities

### 4.1 Specification, manifests and sandboxes

- **`meta.json` fields** (`docs/MANIFEST.md`): `schema_version` (`1.0.0`), `slug` (must equal directory name), `source` and `source_files`, `run` (non-empty list of command alternatives) and optional `build` (list of alternatives or `null`), `toolchain`, `compiler` (`name`, `version`, `kind`), `supported` categories, `features`/`feature_tiers`, `dependencies`, `license`, `status` (`done`/`partial`/`todo`).
- **First-alternative semantics differ by caller:**
  - `screen.py` / legacy helpers use first *available* alternative (`pick_command` / `is_available` checks).
  - V3 campaign `benchmarks/v351/campaign.py` `variant_for` narrows to `meta["build"][0]` and `meta["run"][0]` only (and `runs.py` checks `meta[field] == [v[field]]` in collected rows). Later fallback alternatives are **dropped** for V3 jobs — proven by C04I's Sibilant comparison (B03 `build[1]` fallback ignored; C04I single `build[0] = ["node", "build.js"]` survives on both Windows and POSIX).
- **Sandbox materialization is `source_files`-only:** clean sandbox builders copy declared source/wrapper files, not untracked build outputs or extra `.exe` files. Wrappers that rely on `../../.tools` or prebuilt binaries outside `source_files` fail or silently change behavior in clean sandboxes (`squirrel` C04H evidence; `docs/v36/PORTABILITY.md` §3.2).
- **Environment policy (`runtimes/policy.json` + `benchmarks/runner/bench.py` `load_policy`/`build_env`):**
  - `build_env(policy, "run")` filters `os.environ` through `env_allowlist`; `"build"` additionally allows `ESSENTIAL_BUILD_ENV`; `env_denylist` glob patterns (case-insensitive) always win. Custom language variables (`FAN_HOME`, `LD_LIBRARY_PATH`, module paths) and thread-count variables set outside are stripped unless handled explicitly by reviewed code/policy.
  - Policy values `network_access=false` and timeouts are **policy intent, not an OS security sandbox**: network access is not kernel-blocked on Windows and `memory_limit_mb` is `null` (monitored, not hard-capped). Untrusted code requires an external VM/container boundary with verified image digest when security isolation is needed.
  - `tests/verify_v35.py` does **not** use `build_env` — it spawns `run[0]` with inherited parent environment, `cwd` set to `implementations/<slug>` and a 100 s timeout, writing evidence under `<cwd>/work/v35/evidence/`. `benchmarks/runner/bench.py` in the current dirty worktree has an uncommitted guard suppressing Windows REBOL *version probes*; it does not wrap `verify_v35.py` execution.

### 4.2 Correctness layers

- **Legacy engine (`tests/engine.py`):** discovers manifests, runs static vectors plus randomized cases against `reference.py`, and can write `benchmarks/results/correctness.json` and gallery files (`website/languages.js`, `website/languages.json`) unless gallery writing is disabled. Current dirty worktree adds display-string local-path redaction helpers (`redact_local_paths`); execution argv and source text are untouched by that helper.
- **V3.5 acceptance (`tests/verify_v35.py` + `tests/random_cases.py`):**
  - Vector stream: 136 raw vector entries, **135** non-blank (`static` in registry records `len(vectors) = 136`).
  - Fixed extras: **13**; randomized: **1,000** unique `"expected"` expressions from `generate_cases(4000, 1500)`; single-shot CLI: **10**; stdin `ans` session: **1** → `1,159` checks over **14** subprocess calls.
  - Named extra regressions: `fantom`, `fish`, `nickle`, `pike`, `ring` add 1 check each → `1,160` (`fish` spawns 16 calls total, other four 15).
  - Writes `results.json` (`language, passed, tests, static, randomized, seed, sources, failures`) and `calls.json` into a fresh `<timestamp>` evidence directory. `--audit` mode rescoring archived transcripts requires **private local** `work/v35/evidence/` transcripts — not a clean-clone check.

### 4.3 Frozen V3 collector (`benchmarks/v2` + `benchmarks/v3`) and grader

- **Workloads:** `benchmarks/v2/workloads.py` (`VERSION = "stdin/2.0"`). Standard config (`config(mode="standard", seed=1500)`): levels L1–L8, `size=10000`, `precision=0.0`, `timeout=60`, `warmup=3`, `samples=30`, `maximum=30` (defaults to `samples`), `repeats=5`, `counters=False`.
- **Collector (`benchmarks/v3/runs.py`):** `prepare` binds sandbox/variants; `collect(job, plan, sandbox)` executes Standard timing plus paired replay for resource metrics (recording thermal counter and 257-read `science.calibration()`); `validate_record(p, key, row)` checks protocol pins, command, sandbox, pair/replay and measurement validity; `execute(recipe, ...)` drives historical session plans and exposes `allow_platform_change` (must remain `False` for V3.6).
- **Measurement and analysis helpers:** `benchmarks/v3/measurement.py` (process-tree resource sampling and validation), `science.py` (clock calibration and checks), `analysis.py` (NumPy/SciPy statistics — why collector/grader imports require `numpy` and `scipy` even when no timing runs).
- **Metric grader (`benchmarks/v3/validation35.py`, `VERSION="3.5.0"`):** computes `POLICY` as SHA-256 of **raw worktree bytes** of `docs/v3/METRIC_VALIDATION.md` (so `POLICY` varies with checkout CRLF/LF materialization — see `docs/v36/REPRODUCTION.md` §4.1 and pin uniform EOL before Gate 3); `grade(metric, sessions, replay=False)` applies frozen session/metric rules (`valid`, `clock` for timed metrics, ≥3 sessions, CV/replay/resource/thermal warning rules, no inferential CIs) and returns statuses from `STATUSES` with `publish=False`. Never monkeypatched by V3.6.

### 4.4 V3.5.1 campaign and frozen datasets (`benchmarks/v351/`)

- `screen.py` (`check_candidate`, `screen_in_dir`): non-timing screen on clean fixture copies — build/run availability, one build if declared, CLI smoke checks and persistent probe; records `eligible`, `persistent_supported` and `screen_reason`.
- `campaign.py` (`variant_for`, campaign runner): historical V3.5.1 panel execution and selection logic. Historical Amendment-01 behavior and A/B/C/F labels are preserved in V3.5.1 outputs and **never** reused for V3.6 selection (`docs/v36/PREREGISTRATION.md` §9).
- `dataset02.py` (`verify_bundle`): verifies frozen `v0.2-beta` checksums, CSV/JSONL/Parquet equality, per-field schemas, row counts and its privacy regexes (`scripts/check_beta02.py` wrapper, no website mode). `datasets/v0.1-beta` uses legacy `scripts/check_beta35.py` (`verify` logic inline in that script) whose raw-byte line-20/line-47 checks are checkout-EOL/local-source dependent — use the separate portable validator in `docs/v36/REPRODUCTION.md` §5.4.

### 4.5 V3.6 outer orchestration and toolchain layer (not live-wired)

- **`tools/v36/measurement_guard.py` (`GUARD_VERSION = "1.0.0"`):** stdlib-only module performing zero process launches, sleeps or probes. Provides pure `compute_environment_digest` (validates required host fields, positive int CPU counts, `EXEC_METHOD_ADAPTERS` mapping, `PURE_VERSION_RE` versions and 64-hex hashes), `bind_cohort_to_variant`, `validate_cohort_consistency`, `evaluate_env_snapshot` (finite competing-process regex + RAM/load gates), `evaluate_session_gate` (includes `calibration_failed` fail-closed rule), `evaluate_untimed_determinism` and `evaluate_persistent_capability` adjudicators, `AttemptLedger` (append-only, unkeyed SHA-256 integrity, deep-copies inputs), `StageGuard` (immutable assigned stages, `failed_slugs`, halt persistence and hash-verified operator releases), `run_custodied_attempt` (caller-injected zero-arg `collect_fn` and one-arg `validate_fn`; exclusive `"xb"` raw write before validation), and Gate-3 ticket predicate/`collect_under_gate3` (requires externally pre-pinned 64-hex `ticket_sha256`). Covered by `tests/v36/test_measurement_guard.py` (22 synthetic/mocked tests).
  - **Trust boundary:** pure helpers trust caller-supplied inputs, and unkeyed SHA-256 hashes do not authenticate writers against a local actor who recomputes all hashes. State directory write access must be single-writer restricted and ledger heads anchored externally if stronger tamper resistance is needed (`docs/v36/PREREGISTRATION.md` §11).
- **`tools/v36/toolchain/` and lock files:** runtime/compiler discovery, strict command resolution (skipping broken `WindowsApps` stubs where applicable), `catalog.json` tool specs, version banner normalization, pin-lock checking (`pins.lock.json` currently has empty `targets`), dry-run-only offline cache/install planner, and CLI (`cli.py`). The package never dot-sources `env.ps1` or mutates global PATH; default `runtimes/toolchains.lock.json` authorizes `system-only` resolution only (0 archive installs; 44 disabled `candidate_archives` records). Details: `docs/v36/TOOLCHAINS.md`.
- **Static characteristics:** `tools/v36/static_metrics.py` computes source/dependency/token and analyzer-backed characteristics where valid (optional `pygments` backend can be disabled via `--disable-pygments`; static complexity analyzers do not use universal cross-language complexity formulas). Covered offline by `tests/v36/test_static_metrics.py` (10 tests).
- **Windows PATH profile helper:** `tools/v36/windows_profile.ps1` builds a per-child `PATH` only (Nushell/Ring/Umka local directories, or Git `usr/bin`+`bin` only for the `bash` profile), verifies PE files and exact resolved paths fail-closed, and launches `run[0]` with inherited stdio. Its acceptance runner scripts and test harness fixes are local campaign files, not public clean-clone dependencies.

### 4.6 Status projections and website

- **Frozen vs local status data:** `datasets/v0.1-beta` and `datasets/v0.2-beta` are frozen `LOCAL ONLY` bundles (pending rights and user release authorization). `registry/correctness-v35.json` and `registry/progress.json` are tracked registry files; `registry/project-status.json` in the current tree is an untracked local status summary referenced by the owner's rewritten README.
- **Website (`website/`):** static files with no build step. Legacy gallery pages use generated `languages.js`/`languages.json` and benchmark reports. Newer Atlas source lives under `website/langmetry/` (referenced by the owner's dirty `README.md`), and `scripts/generate_v36_sidecar.py` (untracked) produces a **local-only** compatibility sidecar projection (`--output` required) that explicitly must stay out of public website paths without owner/D06 release and rights approval.
- **Execution adapters (`website/runner.js` and related scripts):** remote Piston/TIO endpoints or operator-configured `local` API; no shared JS evaluator pretends to execute another language. Playground execution and benchmark execution are architecturally separate (`docs/SECURITY.md`).

## 5. CI architecture

| Workflow | Purpose | Relationship to V3.6 offline/reproducible rules |
|---|---|---|
| `.github/workflows/offline-validation.yml` (**new, narrow**) | Read-only (`permissions: contents: read`), Python 3.12, manifest validation + 65 stdlib-only unit tests + frozen policy/lock/registry invariants | **Zero `pip install`, zero network steps in `run` blocks, zero calculator/benchmark/build runs, zero artifact uploads, zero `work/` or `.tools/` dependencies.** Does not touch `LOCAL ONLY` datasets. Guard tests needing `psutil`/`numpy`/`scipy` are documented as run in a separately provisioned offline environment (`docs/v36/REPRODUCTION.md` §5.3), never silently claimed. |
| `.github/workflows/validate.yml` | Manifests, `update_progress.py --check`, Python byte-compile, JSON/YAML syntax (installs `pyyaml` inline), JS syntax | Existing historical workflow — unchanged by E04. Uses network package install and legacy progress checks. |
| `.github/workflows/correctness.yml` | Cross-language `tests/engine.py` across toolchains via composite setup action; **uploads report artifact** | Historical engine, toolchain provisioning and artifact upload — not a clean zero-install offline test and not V3.6 V3.5 acceptance. |
| `.github/workflows/test-changed.yml` | Correctness for languages touched by a change set | Launches language toolchains/calculators; not for shared benchmark windows. |
| `.github/workflows/benchmark-smoke.yml`, `reports.yml`, `scheduled.yml` | Dev benchmark smoke, report regeneration, scheduled jobs | Indicative CI numbers only — never official or Gate-3 V3.6 measurements; CI runner noise and shared resources invalidate official comparability. |

## 6. Adding or repairing an implementation (architecture-aware checklist)

1. Write the calculator in the target language implementing `spec/SPEC.md` (expression grammar, `rad`/`deg`, `ans` and `#` directives, exact error strings on stderr with exit 1 in single-shot mode). No delegation to another calculator.
2. Author `meta.json` listing every source and wrapper file required in a clean sandbox in `source_files`, with a portable `build[0]`/`run[0]` that works without local-only relative `../..` assumptions or unspawnable `.cmd` shims.
3. Validate offline (`scripts/validate_manifests.py` plus the 65-test offline unit suite in `CONTRIBUTING.md` §5).
4. Independently provision the toolchain, build from declared source in a clean isolated fixture, and run untimed `tests/verify_v35.py` for non-quarantined slugs (`docs/v36/REPRODUCTION.md` §6) — never during a timing window and never via bare `bash` or Windows live REBOL.
5. Leave registry/dataset updates to owner-gated reconciliation after review. Performance measurement belongs solely to a future Gate-3-approved, guard-wired sequential campaign (`ROADMAP.md`, `docs/v36/REPRODUCTION.md` §7).

## 7. Scaling principles and open boundaries

- Flat `implementations/<slug>/` discovery avoids central hardcoded calculator registries; `spec/manifest.schema.json` and `validate_manifests.py` provide schema and cross-field checks.
- Benchmark and correctness orchestration is centralized in Python engines while calculators remain standalone native/interpreter processes. Isolation remains partial on bare metal (`runtimes/policy.json` policy-only network limits, working-directory sandboxes) — future cross-platform expansion must use verified VM/container boundaries for untrusted toolchains and explicit per-platform cohorts.
- Static datasets and website payloads are separated from execution; any future website integration of new status projections requires schema compatibility, local-path/privacy scrubbing and owner rights approval (`docs/v36/LICENSING.md`).
- Long-term scaling toward 1,500 languages remains future work outside V3.6. V3.6 focuses on portability, coverage recovery, reproducibility and clean provenance for the existing 102 implementations.
