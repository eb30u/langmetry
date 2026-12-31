# Pre-Registration: Polycalc V3.5.1 Milestone-100 Final Benchmark

Status: pre-registered before running any V3.5.1 Standard timing session.
This document fixes sampling, environment gates, metric definitions, stage
rules and reporting rules ahead of measurement. It does not modify the frozen
V3.5 policy (`docs/v3/METRIC_VALIDATION.md`, SHA-256
`35f370bfc0e563bfee61dc4a38ac70237a58e99c3cfbe1285d85b504fe6e0879`) or its grader
(`benchmarks/v3/validation35.py`).

## 1. Scope and separation of concerns

- Correctness, untimed static inventory/correctness, and timed/resource measurement
  are separate series. Their cohorts, plans and transcripts are never pooled.
- Collector (`benchmarks/v3/runs.py`, `benchmarks/v2/engine.py`, collector 3.4.0)
  and per-metric admission grader (`benchmarks/v3/validation35.py`, policy 3.5.0)
  are reused unchanged.
- V3.5.1 adds an additive reporting/export layer (`benchmarks/v351/`) and
  campaign orchestration over `runs.execute` (with `runs.PRIVATE` redirected to
  `work/v351/private`).

## 2. Unification of correctness (Section 2 of user brief)

- Every legacy implementation not yet covered by V3.5 evidence is run through
  `tests/verify_v35.py` under the unchanged current protocol.
- Base assertion count extracted from `tests/verify_v35.py` and `VALIDATION_V35.md`:
  135 nonempty fixed vectors in stdin stream + 13 boundary extras in stream +
  1,000 distinct randomized valid expressions (seed 1500) + 10 single-shot CLI
  cases (including empty `""`) + 1 stateful stdin `ans` session = **1,159 checks**.
  Language-specific regression checks only run for their named slugs.
- Legacy entries passing V3.5 are merged into `registry/correctness-v35.json`
  (and `legacy` records remain untouched in `benchmarks/results/correctness.json`).
- Legacy entries failing V3.5 keep legacy status truthfully and are listed by
  exact failing cases. Source fixes are allowed only for provable bugs (never
  test or tolerance weakening), and require re-verification.
- Any wrapper portability fix (e.g. `run.py` fallback to `PATH` toolchain lookup
  so execution works inside isolated sandbox temp folders) changes only process
  plumbing, never calculator logic, and triggers re-verification and registry
  evidence-hash update.

## 3. Benchmark configuration (unchanged Standard)

`config(mode="standard", seed=1500)` with canonical values:
- levels L1–L8 plus protocol suites, `size = 10000` (L7/L8 items), `precision = 0.0`
  (so warm launches never early-stop before `maximum`), `timeout = 60` s.
- Warm-up: `3` warm launches per session before `warm` (plus `1` cold launch and
  `1 + 3` warm-up lines in persistent process, skipping the first `4` persistent
  lines as in V3.5; JIT in-process warming is further observed via convergence
  check on `persistent_ms`).
- Sample sizes: `samples = 30` and `maximum = 30` warm launches per session;
  `repeats = 5` timed repeats for L1–L8 (batch throughput uses L7 = 10,000
  expressions, 5 repeats per session); persistent series `1 + 3 + 30 = 34`
  responses of which 30 post-warmup latencies are analyzed.
- Resource/CPU sampling: **only** the paired `replay` pass (process-tree polling at
  `resource_interval_ms = 20` ms), never during timed passes (`Timing.observe = False`).
  Minimum 2 polls per replay L7 call; 5 replay L7 calls per session.

Justification: reducing below these minima would force `Insufficient Evidence`
under policy 3.5.0; increasing them after seeing V3.5 results would be
post-hoc tuning. Collector 3.4.0 + policy 3.5.0 is therefore retained as-is.

## 4. Sessions, rotation and checkpoints

- Each language in a stage gets **3 independent Standard sessions** (fresh
  processes, fresh temporary build directory, fresh Python driver call) at
  rotations `0`, `2`, `4` (policy 3.5.0).
- One language per `runs.execute` plan (`matrix` of one variant with
  `id = slug`, `language = slug`, `kind = "reference"`, exact `meta["run"][0]`,
  exact `meta["build"][0]` when `meta["build"]` exists) so:
  - checkpoints (`records/<slug>.json`) isolate one language and support resume;
  - cross-language tool-version banner collisions inside a shared plan never occur;
  - per-language `cohort` is independent of batch grouping and identical across
    stages as long as variant and `meta` fields are unchanged.
- Order within each session follows the predeclared ordered roster rotated by
  offset `0`, `2`, `4` (`roster[o:] + roster[:o]`), executed strictly sequentially.
- After each Standard session completes, hard integrity checks are run before
  accepting it into the session index (independent review of `runs.validate_record`
  plus `measurement.validate`, SQLite ingestion quality gates via `project.ingest`
  and `release.quality`, and completion manifest `complete.json`).
- Every session's raw records, traces, hashes and SQLite database stay preserved
  under `work/v351/private/` (local only, never exported with raw paths).

## 5. Panels and staged progression (5 -> 15 -> 30 -> all qualifying)

Before the first Standard run, freeze in this file (Section 12 below) the exact
ordered panel lists `P5`, `P15` (superset of `P5`), `P30` (superset of `P15`),
and `F` (all qualifying native-sandbox-eligible implementations). Selection of
panels 5/15/30 uses a frozen priority roster filtered by non-timing pre-screen
eligibility — no selection after viewing Standard timing results.

Non-timing pre-screen (before Standard runs, sequential, one pass):
- Copy manifest files into an isolated temp folder like `engine.measure`, check
  `build` and `run` command availability via `legacy.pick_command`, and execute a
  small fixed protocol check (few representative expressions, persistent stdin
  lines, numerical required cases). Smoke timings are discarded and never
  admitted.

Stage rules and per-metric independent admission:
- At each stage `S ∈ {5, 15, 30, F}`, run the 3 Standard rotations for panel `S`
  (for `F`, languages already having 3 matching-cohort Standard sessions from
  prior stages are **not** redundantly re-run with the same offset unless their
  `cohort` or source changed — for fairness/balance across the final full cohort,
  `validation` for a language uses its 3 Standard sessions from the **Final Full
  campaign set** where every language has 3 sessions at rotations 0/2/4; if prior
  stage sessions have identical cohort, they are still valid Standard sessions
  and final per-language sessions are the 3 sessions of rotations 0/2/4 chosen
  deterministically as the latest 3 non-failed Standard sessions for that
  language, with exact session IDs recorded in `sessions` and `validation`).
  Simplification to keep final sessions homogeneous: every language gets its
  3 Standard sessions **at its own stage schedule**, and final `validation`
  selects exactly those 3 sessions (one per rotation `0`, `2`, `4`) per language.
- Per-metric stage admission (`stage_validation` table) records `validation35.grade`
  over each metric's eligible sessions at stages 5, 15, 30 and Full.
- `collect_next` from `validation35.grade` is recorded per metric (Throughput is
  evaluated independently of Warm Latency — Throughput can pass/continue when
  Warm fails). Final full-roster measurement also collects exploratory data for
  non-expanding metrics as explicitly descriptive evidence; metric statuses are
  never overridden by this continuation.

## 6. Environment gates and stop rules (predeclared)

Before every language session:
1. `guard()` equivalent: no competing benchmark processes (`calc.exe` outside
   current child, other `bench.py`/`pilot` runners, hyperfine, criterion), system
   CPU load over a 1-second sample `<= 20%` (up to 30 s settling, checked before
   start), available RAM `>= 512 MiB`.
2. Clock calibration check (`work/v34/calibration.json` monotone/timeout flags)
   and V3.5 `science.calibration()` per session (`clock_ok` recorded per session).
3. Tool version banner stability within batch/session (`runs.execute` native
   check plus cross-session `versions` recorded per session).

Hard **stage halt** triggers (shared environment failure):
- Persistent background CPU load > 20% (3 consecutive pre-session checks after
  settling) or available RAM < 512 MiB;
- Clock calibration failure or non-monotone clock behavior on more than one
  independent language session in the same stage;
- External/competing benchmark process detected that cannot be cleared before
  starting the next session.

When a stage halt trigger fires: **stop launching new Standard sessions**, keep
all raw checkpoints on disk, mark the campaign run `halted_environment` in
metadata, and record affected unmeasured/mixed metrics honestly as
`Insufficient Evidence` / `Unavailable` / `Experimental` per `validation35.grade`
— never re-running repeatedly to chase a better grade.

Per-implementation failures (isolated, not shared environment):
- If `row["error"]` or required protocol/numeric/clock checks fail for one
  implementation: record its raw row, mark `valid=False` for that session (which
  `validation35` grades as `Invalid` for dependent timing), and stop further
  Standard timing for that implementation in that stage (no blind retries).
  Its uncollected metrics become `Unavailable`/`Insufficient Evidence`.

Thermal/throttling sensors: missing sensor readings are recorded as explicit
warnings (`thermal unknown`); policy 3.5.0 does not grant thermal clearance.

## 7. Metrics and units

| User metric | Dataset metric id | Source pass | Unit | Admission path |
|---|---|---|---|---|
| Cold startup | `cold_e2e_ms` | timed pass (1 launch/session) | ms | `validation35.grade` (`Insufficient Evidence` by policy min n=5/session) |
| Warm latency | `warm_e2e_ms` | timed pass (30 launches/session) | ms | `validation35.grade` |
| Persistent-process latency | `persistent_ms` | timed pass (30 post-warmup responses/session) | ms | `validation35.grade` (+ convergence) |
| Batch throughput | `throughput` | timed L7 (5 repeats of 10,000 expr/session) | expressions/s | `validation35.grade` (independent of warm) |
| Numerical accuracy | `numeric` | required numerical cases (`numeric` scope) | 1=pass fraction/flags | `validation35.grade` |
| General accuracy | `accuracy` | protocol suite pass fraction | fraction | `validation35.grade` |
| Peak memory | `peak_rss` | replay pass L7 tree RSS max | bytes | `validation35.grade` (replay-only → `Experimental` max per policy 3.5.0) |
| Average memory | `average_rss` | replay pass L7 tree mean RSS | bytes | `validation35.grade` |
| CPU usage | `cpu_ms` | replay L7 `user_ms + system_ms` | ms | `validation35.grade` (also `user_ms`/`system_ms` exported descriptively) |
| Build time (clean) | `clean_ms` | clean build command timed run in prepare | ms | `validation35.grade` (`Insufficient Evidence` by policy; raw times reported) |
| Build time (incremental run of build command) | `incremental_ms` | second build command timed run in prepare | ms | descriptive `measurements` row (`Unavailable` when no build) |
| Source size (core) | `core_bytes` | inventory core files bytes | bytes | `validation35.grade` |
| Source size (total declared) | `source_total_bytes` | sum of all declared source_files bytes | bytes | descriptive `measurements` row (Stable-equivalent exact count rule documented) |
| Artifact size | `executable_bytes` | built native executable bytes (only when inside sandbox folder) | bytes | `validation35.grade` (`Unsupported` if no build; `Unavailable` if interpreter or path non-absolute) |
| Complexity | `complexity` | analyzer support | count | `validation35.grade` (`Unavailable`/`Unsupported` — no validated instrument) |
| Runtime / compiler info | `runtimes` / `compilers` tables | meta + probed banners (sanitized) | text | metadata tables, never numeric status |

Interpreted scripts without a native binary artifact get `executable_bytes` as
`Unavailable` (or `Unsupported` if `build` is null) with `value = null` — never 0.

## 8. Descriptive statistics, quantiles, MAD, CV and uncertainty (predeclared)

For every metric and each set of raw session values reported in `measurements`
(and mirrored in `validation` descriptive columns), computed **without removing
outliers**:
- `n` = number of finite non-negative observations retained (all raw valid
  observations per pass included; failed/timed-out calls are flagged invalid by
  engine verification and reported in session `invalid_calls` counts, never
  silently deleted from raw custody).
- `mean` (arithmetic mean), `min`, `max`.
- Quantile `Q(p)` on sorted values `x[0] <= ... <= x[n-1]` using **Hyndman–Fan type 7**
  (linear interpolation, `numpy.percentile(..., method="linear")` equivalent):
  `h = (n - 1) * p`, `i = floor(h)`, `j = ceil(h)`,
  `Q(p) = x[i] + (h - i) * (x[j] - x[i])` (for `i == j`, `x[i]`). Defined for `n >= 1`
  (`null` for `n == 0`).
  - `p50 = Q(0.5)` (identical to median for all `n >= 1`), `median = statistics.median(x)`
    (they agree identically under type 7); `p95 = Q(0.95)`, `p99 = Q(0.99)`.
- `iqr = Q(0.75) - Q(0.25)` for `n >= 2` (else `null`).
- `mad = median(|x_i - median(x)|)` (unscaled median absolute deviation, unit of
  metric) for `n >= 2` (else `null`); also `mad_scaled = 1.4826 * mad` (normal-consistent
  factor documented, not used for outlier removal).
- `cv = stdev(x, ddof=1) / mean(x)` for `n >= 2` and `mean != 0` (else `null`).
- `max_cv_within_sessions` (max per-session `cv`), `cv_between_session_means` (from
  `validation35.grade` where applicable).
- Uncertainty bounds reported: empirical `[min, max]` range, `[Q(0.25), Q(0.75)]`
  IQR, MAD, and between-session mean range. **Inferential confidence intervals
  are `null` (`ci_status = "unavailable"`)** under policy 3.5.0: serial dependence
  (autocorrelation), single-host shared caches/OS scheduling, uncalibrated
  sampling coverage, and one-machine-only evidence preclude valid coverage
  guarantees. Bootstrap intervals are not presented as coverage.

## 9. Privacy and custody

- Exported tables, CSV, JSONL, Parquet, schemas and markdown docs are scanned for:
  host name (`platform.node()`), user name (`USERNAME`), Windows drive-letter
  paths of any kind (zero drive-letter paths allowed), Unix absolute system path
  prefixes (such as home, mnt or users directories), UNC network-share prefixes, API-token prefixes (OpenAI-style,
  GitHub personal-token style, HTTP bearer tokens) and secret environment values.
  (These literal prefix examples are intentionally written in prose here so this
  pre-registration document itself passes the same privacy scanner it specifies.)
- Tool version banners that contain paths/build host strings are reduced to a clean
  version number regex match (`X.Y[.Z[.W]]`); raw banners stay only in private logs.
- Relative paths in dataset only (`implementations/<slug>/<source>`,
  `evidence/<slug>/<id>/`). Session run identifiers are hex digests, never temp paths.
- Raw full process records (which contain temporary Windows paths) remain private
  in `work/v351/private/` and are excluded from Git and from `datasets/v0.2-beta/`.

## 10. Claims boundary

- Metric statuses are only `Unavailable`, `Unsupported`, `Invalid`,
  `Insufficient Evidence`, `Experimental`, or `Stable` from `validation35.grade`.
- `Verified` and `Independently Reproduced` are **never** assigned by this
  pipeline (`publish = false` everywhere).
- Scientific publication and rankings remain **No-Go**; this milestone prepares
  local, checksummed data for a candidate first public release, whose actual
  push/publication requires explicit user authorization and rights review.

## 11. Association with Git commit and source hashes

- Pre-registration doc, runner and exporter are committed to Git before the first
  Standard timing session begins; that commit SHA is recorded in
  `campaign_manifest.json` (`protocol_commit`).
- At export time of `datasets/v0.2-beta`, `metadata/manifest.json` records both
  `source_commit` (the HEAD commit whose working tree was measured — verified
  `git diff` clean on `implementations/` and `benchmarks/` at Standard run time)
  and `export_commit` (HEAD at export time), and each implementation row records
  `source_sha256` and `meta_sha256` computed at measurement time and cross-checked
  at export time.

## 12. Frozen panel lists (frozen before Standard timing sessions)

Frozen at UTC 2026-12-31T07:51:39Z after completing
non-timing V3.5 correctness unification and non-timing sandbox eligibility
screening (`work/v351/screen_results.json`). No Standard V3.5.1 timing session
has been run before this freeze.

- Native-sandbox eligible count (`F` size): **72** of 102 implementations
  (ineligible implementations and exact screen reasons are recorded in dataset
  `implementations` and `languages` tables; their native timed metrics are
  `Unavailable` — never pooled with Windows native timing).
- Prior-stage reuse in Stage `F`: languages already having a complete Standard
  session at a given rotation offset `(0, 2, 4)` in stages A/B/C (with unchanged
  source and identical cohort/policy) are **not** redundantly re-measured for
  that offset in `F`. Final per-language `validation` selects one complete
  session per offset from the latest stage containing it
  (`campaign.select_latest_per_offset`). Stage `F` `stage_validation` rows are
  recorded for languages that actually have Standard sessions labeled `F`;
  final per-language admission uses the uniform latest-per-offset selection.

Exact ordered panels:

- **P5 (stage `A`, 5 languages):** `["rust", "python", "java", "javascript", "haskell"]`
- **P15 (stage `B`, 15 languages):** `["rust", "python", "java", "javascript", "haskell", "c", "cpp", "csharp", "go", "lua", "ruby", "clojure", "kotlin", "php", "perl"]`
- **P30 (stage `C`, 30 languages):** `["rust", "python", "java", "javascript", "haskell", "c", "cpp", "csharp", "go", "lua", "ruby", "clojure", "kotlin", "php", "perl", "d", "nim", "zig", "pascal", "r", "julia", "racket", "tcl", "dart", "crystal", "fortran", "ada", "erlang", "prolog", "powershell"]`
- **F (stage `F`, 72 languages):** `["ada", "arturo", "autohotkey", "autoit", "awk", "c", "c3", "civet", "clojure", "coffeescript", "common-lisp", "cpp", "crystal", "csharp", "d", "dart", "elixir", "elm", "erlang", "factor", "fennel", "fortran", "freebasic", "fsharp", "gleam", "go", "groovy", "haskell", "haxe", "hy", "imba", "j", "janet", "java", "javascript", "jscript", "julia", "koka", "kotlin", "livescript", "lua", "neko", "nim", "odin", "pascal", "perl", "php", "pony", "powershell", "prolog", "purescript", "python", "r", "racket", "raku", "red", "rescript", "rhai", "ruby", "rust", "scala", "scheme", "squirrel", "standard-ml", "tcl", "typescript", "v", "vbnet", "vbscript", "webassembly", "wren", "zig"]`

### Non-eligible implementations (screen-ineligible, timed native metrics Unavailable)

`["algol", "angelscript", "bash", "beanshell", "cobol", "euphoria", "fantom", "fish", "forth", "gorillascript", "icon", "modula-2", "moonscript", "newlisp", "nickle", "nushell", "oberon", "objective-c", "ocaml", "octave", "pike", "rebol", "rexx", "ring", "sibilant", "smalltalk", "teal", "umka", "vala", "verilog"]`
