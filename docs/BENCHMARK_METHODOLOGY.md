# Benchmark Methodology

This document describes how Polycalc measures implementations and how to read
the results. The implementation lives in `benchmarks/runner/bench.py`, with
reporting in `benchmarks/runner/report.py` and reference values in
`benchmarks/runner/reference.py`.

## Goals

- Comparable, reproducible measurements across languages.
- Raw samples preserved alongside aggregates so results can be audited.
- Explicit statuses instead of invented numbers.
- Clear separation between developer measurements and official records.

## Workloads

- Versioned under `benchmarks/workloads/v1/`; the version is recorded with
  every result. Changing a workload requires a new version.
- Workloads are deterministic: expressions are generated from fixed definitions
  and a fixed seed, so every language receives the same inputs in the same
  order.
- Workloads are derived from the v1 spec subset (arithmetic, functions, trig,
  etc.) and avoid undefined edge cases such as `tan(90°)`.

## Correctness verification during benchmarks

Before timing, the engine verifies outputs against expected values from the
independent high-precision reference (`benchmarks/runner/reference.py`) with
the spec tolerance (`1e-9`, relative/absolute as defined in `spec/SPEC.md`).
A language that returns wrong answers is marked `failed` for accuracy rather
than having fast-but-wrong numbers ranked as valid. Accuracy and coverage are
recorded alongside timings.

## Metrics

- **Cold startup**: first invocation of a fresh process after the build step
  (`2 + 3 * 4`), including interpreter or runtime startup. Reported per-sample
  and aggregated; OS caches are not forcibly flushed.
- **Warm single-expression end-to-end**: spawning the implementation with a
  single expression in a fresh process after the cold launch, measuring
  wall-clock time from spawn to exit. `warm_e2e_ms` is over the `--samples`
  warm samples of `2 + 3 * 4`.
- **Single-expression workloads** (`single_expression_workloads`): the same
  separate-process measurement for a small representative set:
  `simple` (`2 + 3 * 4` = 14), `trig` (`sin(pi/2) + log(100)` = 3),
  `nested` (`((2 + 3) * (4 - 1)) ^ 2 / 3` = 75) as the core set, plus
  `precision` (`sqrt(2) + 0.1 + 0.2`) and `error` (`1 / 0`, expecting exit
  code 1 and `Error: division by zero` on stderr) with
  `--single-expressions all` (default in official mode). Expected values are
  cross-checked against the reference at engine import time.
- **Startup sequence** (`startup_sequence_ms`): wall durations of the first up
  to 5 process launches after build, including the cold launch, so warm-up is
  visible.
- **CPU time** (`cpu_time_ms`, `cpu_user_ms`, `cpu_system_ms`): process-tree
  user+system CPU time sampled with `psutil` during execution (~5 ms polling).
  It is a lower bound when the process exits between polls; utilization
  (`cpu_utilization_percent`) is CPU time / wall time * 100 and may exceed
  100% on multi-core/multi-thread runs. `peak_threads` and (where the platform
  supports it) `peak_open_files` are also recorded per process run.
- **Batch throughput**: each workload is evaluated through the stdin protocol
  in a separate process, repeated sequentially `--repeats` times (default:
  quick 1, dev 2, official 5). Every repeat's outputs are verified. Throughput
  is `count / wall_seconds`, amortizing startup; per-workload aggregates carry
  full statistics over repeat samples and per-repeat summaries (duration,
  throughput, verified outputs, peak RSS, CPU time, exit code, status).
- **Build time**: wall-clock time around the manifest `build` command, when
  present. `null`/not applicable for interpreted languages.
- **Memory**: peak RSS sampled with `psutil` while the process runs. Polling
  cannot catch peaks between samples, so values are lower bounds; metrics are
  `unavailable` when they cannot be sampled reliably (see
  `docs/LIMITATIONS.md`). Workload peak memory is the max across repeats and
  repeat-level stats are stored.
- **Artifact and source metrics**: built artifact size (where applicable),
  source file bytes, per-file LOC/comments/blanks/total lines and SHA-256, plus
  aggregate totals.
- **Accuracy/coverage**: pass rate over verified cases and supported category
  coverage from correctness data. Each workload verification also records
  numeric/error case counts, max/mean absolute and relative error (relative excludes zero references in 1.1.1), and RMSE
  against the reference; language summaries report the max across workloads.
  Shared-test results from `correctness.json` are included as a summary.
- **Runtime/toolchain versions**: best-effort version probes (`--version`,
  `-version`, `version`; special cases for `py`, `dotnet`, `java`,
  `pwsh`/`powershell`) with a 5 s timeout in the sanitized run environment,
  recorded per executable with command, status and failure reason.
- **Measurement context**: each language records mode, sample/repeat counts,
  timeout, output cap, env policy, working directory, concurrency, clock and
  sampling notes.

In-process parsing and computation latency, startup-only latency and IPC
overhead cannot be isolated for CLI implementations and are reported as
explicit `unavailable` metrics with reasons.

## Timing and statistics

- Wall-clock timing uses a monotonic high-resolution clock
  (`time.perf_counter`); its resolution is recorded in hardware metadata.
- Each metric records raw samples and a `stats` block with: `n`, `mean`,
  `median`, `min`, `max`, `stdev`, `variance`, `sem`, `ci95_low`,
  `ci95_high`, `p25`, `p50`, `p75`, `p90`, `p95`, `p99`, `iqr` and
  `cv_percent`. Percentiles use linear interpolation between closest ranks.
  For `n=1`, dispersion fields (stdev, variance, sem, CI95, CV%) are `null`.
  The 95% confidence interval is `mean ± t(0.975, n-1) * sem` for
  `n >= 2` in engine 1.1.1 (1.1.0 used 1.96 above n=31). Small-sample intervals
  are wide and should be read as indicative.
- Warm-up runs are discarded before timed samples.
- Timed execution includes process spawn and I/O; that is the point of
  end-to-end measurement, and it means interpreter startup dominates
  single-expression numbers for slow-starting runtimes.
- Benchmarks run sequentially: one benchmark subprocess at a time (batch
  repeats are never concurrent).

## Execution environment and hygiene

- Each subprocess runs with a timeout from `runtimes/policy.json`
  (build 120 s, test 20 s, benchmark 20 s) and an output cap
  (`max_output_bytes`, 1 MiB).
- Environment variables are sanitized using the allowlist/denylist in
  `runtimes/policy.json`: only allowlisted variables are passed through, and
  anything matching secret patterns (`*TOKEN*`, `*KEY*`, `*SECRET*`,
  `*PASSWORD*`, `GITHUB_TOKEN`, `AWS_*`, etc.) is dropped.
- Working directory is the language's implementation directory (or a
  temporary directory where the engine requires isolation); no network access
  is intended by policy, but OS-level network isolation is not enforced on
  Windows by default (see `docs/SECURITY.md`).
- Results record environment metadata (OS/build, CPU model and frequency,
  logical/physical cores, RAM/swap/disk, locale/timezone, Python/psutil
  versions, perf_counter resolution, timestamp, workload version, workload
  file SHA-256 checksums and manifest SHA-256, mode, sample/repeat counts,
  git branch/commit read from `.git` without invoking git, and runtime
  version probes). Hardware identification is limited to what the machine
  reports; shared runners may hide or vary hardware. Measurement uncertainty
  notes are recorded alongside the results.
- Timeouts produce status `timed_out` with no fabricated timing value.
- Failed runs produce `failed`; missing implementations produce
  `not_implemented`; inapplicable metrics produce `unsupported` or
  `unavailable`. Per-language `metric_status_summary` counts each status.
- Result schema is backward compatible: engine 1.1.0 adds fields/metrics and
  appends CSV columns to schema 1.0.0 without removing existing keys or CLI
  flags (`--lang`, `--all`, `--mode`, `--quick`, `--workloads`, `--samples`,
  `--output`, `--latest/--no-latest`, `--no-report`, `--timeout`, plus new
  `--repeats` and `--single-expressions core|all`).

## Statuses

Every metric/result uses one of: `passed`, `failed`, `unsupported`,
`unavailable`, `timed_out`, `not_implemented`. Aggregates must never silently
drop non-passed statuses; reports show them explicitly.

## Modes and sample counts

- **dev** (default for local work and CI smoke): small sample counts, intended
  for correctness/regression feedback. Defaults: 5 warm samples per
  single-expression workload, 2 sequential batch repeats per workload, core
  single-expression set (simple, trig, nested). Clearly labeled dev and
  excluded from official rankings.
- **official**: larger, fixed sample counts on a dedicated, quiet machine with
  documented environment metadata. Defaults: 7 samples, 5 repeats, all five
  single-expression workloads. Only official-mode runs on approved
  environments may be called official records.
- `--quick` reduces samples/repeats further for fast smoke checks (3 samples,
  1 repeat, core expressions).
- `--samples`, `--repeats` and `--single-expressions core|all` override the
  defaults explicitly.

## CI numbers

GitHub Actions shared runners vary in CPU, load, and virtualization. CI
benchmarks are smoke tests that answer "did it run and pass?"; their timings
are indicative only and must not be compared as official rankings.

## Reproducing

```powershell
# Validate manifests
py scripts/validate_manifests.py

# Correctness for one language / all languages
py tests/engine.py --lang python
py tests/engine.py --all

# Dev benchmark for one language / all languages
py benchmarks/runner/bench.py --lang python --mode dev
py benchmarks/runner/bench.py --all --mode dev

# Quick smoke
py benchmarks/runner/bench.py --lang python --mode dev --quick

# Regenerate reports and registry
py benchmarks/runner/report.py
py scripts/update_progress.py
```

Results are written under `benchmarks/results/` (JSON and CSV), with the
latest summary at `benchmarks/results/latest.json` and correctness at
`benchmarks/results/correctness.json`. Do not edit generated files by hand.
