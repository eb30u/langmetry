# Polycalc V3.4 · Low-overhead measurement and validation

**No-Go for dataset publication and expansion to 15 languages. Readiness stays at 64/100.** Six of 15 Standard warm-start cells failed the 20% within-session CV limit. Five endpoint frequency ratios and one load reading failed environmental limits. The 15 throughput cells passed their CV limits. Independent reproduction remains pending.

The controlled calibration shows that polling can perturb short jobs. Removing it from the timed pass did not stabilize all implementations. The shortfall matters even if the mean time looks better. For example, Rust had a lower mean than in V3.3 but still failed all three warm CV checks.

## Protocol, provenance and review

The [V3.1 audit](AUDIT_V31.md), [V3.2 study](VALIDATION_V32.md) and [V3.3 study](VALIDATION_V33.md) govern eligibility. Historical inspection included eight completed five-variant batches, the incomplete earlier attempt and local calibration and analysis artifacts. Afterward SHA-256 matched the pre-study inventory of 2, 89 and 45 files respectively. These checks cover the inventoried local evidence. They cannot authenticate missing artifacts or establish external provenance.

The local protocol was written before calibration in work/v34/protocol.md, SHA-256 `bef1d78b3984532710eb67e06191ff8953f4c679e89f1b3c51bb1c0a79d31271`. The same fixed gates apply. Stop on execution, protocol, required numerical, integrity or clock failure. Unflushed interactive output may be unavailable. For expansion require all sessions, within-session sample SD/mean ≤20% on warm and L7, CV across the three session means ≤15%, endpoint load ≤20%, maximum/minimum endpoint MHz ≤1.15 and no observed throttle. Absent sensors leave thermal validity open. No outlier removal, retry for better results, priority, affinity, power-plan or OS changes. No calculator source or official results were modified.

Twenty independent DeepSeek V4.1 Flash responses covered timing (4), resources (4), statistical methods (4), platforms (3), tests (3) and final decision review (2). These were bounded methodology reviews using sanitized descriptions. Two launcher fallbacks also returned Kimi advice, with separate DeepSeek checks on those topics. All heavy review ended before calibration or started after measurement. One final reviewer interpreted a two-poll minimum as two failures. An independent Codex recount and the offline verifier found 75/75 adequate by count. The reviewers' concerns about selective reporting are addressed by retaining failed observations. Publication remains blocked.

## What changed

- [Timing and replay](../../benchmarks/v3/measurement.py) and [orchestration](../../benchmarks/v3/runs.py) use engine 3.4.0 with protocol 3.1. V2 still defaults to its own observer. The timed path starts perf_counter_ns before Popen and stops after exit and bounded pipe draining. Watchdog and I/O threads remain. No psutil root construction, tree walk, idle memory probe or monitor thread runs on the successful timing path. Emergency timeout cleanup may discover descendants. Correctness checks run after the relevant timed interval. Cold means the first post-build invocation. Warm means a new process after warm-ups. Neither isolates runtime initialization from output, pipe, filesystem cache or OS costs. Persistent latency times one flushed request/response. Throughput uses verified batch count divided by full CLI elapsed seconds.
- The separate resource pass reuses the staged artifact and input suites after timing. It matches warm count even for adaptive configurations. Each pass has its own environment endpoints. Replay does not restore caches or reset mutable files. Output digests, protocol validity, phase counts and component sums are checked. Failure of either pass prevents a successful pair. Only timings from the first pass and resource metrics from replay enter the corresponding estimates. The numerical pass follows separately.
- Replay targets absolute deadlines, skips missed ticks and records completion times. psutil sums root, named conhost.exe descendants and remaining children separately. A zero console component means none observed. Simultaneity, missed children and shared pages limit interpretation. Peak is a sampled maximum, average RSS is a mean of successful polls, CPU is a maximum sampled cumulative tree reading, private memory depends on availability, and growth is last minus first L8 RSS per call, also divided by expression count. These are neither allocation counts nor leak diagnoses. Observer RSS is a separate parent snapshot after completion. Observer CPU includes parent I/O, launch and monitoring. There is no fixed console deduction or overhead subtraction.
- Optional counters=true requests separate L7 profiling. Root snapshots include available context switches, CPU number and page faults. CPU changes are a lower bound on migrations where observable. A distinct [Linux perf stat](https://man7.org/linux/man-pages/man1/perf-stat.1.html) attempt may yield instructions and cycles. Raw diagnostics stay private and do not feed timing aggregates. [Windows ETW](https://learn.microsoft.com/en-us/windows/win32/etw/about-event-tracing) would require a tracing session and providers. None was enabled. Full scheduler traces, GC, JIT and reliable migration counts remain unavailable. Profiling was disabled in the unchanged pilot.
- [SQLite 340](../../benchmarks/v3/store.py) adds measurement_passes, observer_cost and resource_components. The experiment key is benchmark_runs.run_id. Pass IDs are deterministic digests of [run_id, "measurement_passes", ordinal] for performance, resource and optional profile in order. Methods, observer, interval, adapter, calibration digest, statistical assumption and uncertainty attach to that key. The method on aggregated_metrics identifies the source of available measurements. Tree-poll uses replay, process and pipe roundtrip use timing, inventory and oracle are separate. Unavailable overhead is null. The calibration reference describes this campaign and cannot establish a per-call overhead for every language. Cohorts include engine and measurement settings. V1 remains inspect-only, V2 and historical V3 plans retain their readers. SQLite 310 opens read-only. Re-ingest private envelopes into a fresh store for new exports.

## Controlled calibration

Windows, same tool pins and flags as the pilot. Four warm-ups per built artifact. For each language and phase rotate [off,10,20,50,100] and reverse each rotation to balance position in ten blocks. Three cycles for warm and one for L7, giving 400 calls. One build per language. Rust preceded Haskell. The deterministic schedule cannot eliminate time trends or carryover. Counter frequency and watchdog checks passed. Reported resolution and minimum positive step were 100 ns, median adjacent difference 0 ns, external clock accuracy unavailable. Zero adjacent difference reflects quantization.

The root reference was [PeakWorkingSetSize](https://learn.microsoft.com/en-us/windows/win32/api/psapi/ns-psapi-process_memory_counters) from the retained Windows handle after exit. GetProcessTimes also supplied root CPU. Neither reference measures the whole tree. No independent wall-time standard was available. The calibration file SHA-256 is `5feaa9b8cb3a412274cbdd6653759f2e92dee143d1d76d7517d8e715adc10640`.

Each row reports mean / median / interpolated p95 elapsed ms, sample CV %, mean parent CPU ms, median within-block elapsed difference from off in ms, minimum successful polls, median absolute inter-poll deviation from target in ms and median absolute relative root peak error %. A dash denotes no applicable observation. Short jobs can have no gaps even with valid polls.

Language and phase | Target ms | Elapsed | CV | CPU | Δ | Min | Jitter | Peak error
---|---:|---:|---:|---:|---:|---:|---:|---:
Rust warm | off | 17.36 / 15.58 / 26.63 | 34.80 | 3.65 | 0.00 | 0 | — | —
Rust warm | 10 | 19.97 / 19.35 / 29.71 | 24.40 | 15.62 | 3.47 | 1 | 0.72 | 33.82
Rust warm | 20 | 19.63 / 18.32 / 31.29 | 29.22 | 10.42 | 2.65 | 1 | 0.35 | 33.87
Rust warm | 50 | 16.85 / 14.61 / 25.19 | 24.62 | 9.38 | 0.86 | 1 | — | 33.85
Rust warm | 100 | 19.69 / 18.40 / 35.56 | 36.12 | 10.42 | 1.86 | 1 | — | 33.85
Rust L7 | off | 41.42 / 39.69 / 48.80 | 10.80 | 17.19 | 0.00 | 0 | — | —
Rust L7 | 10 | 64.51 / 62.20 / 72.63 | 7.05 | 53.12 | 21.72 | 5 | 0.28 | 1.86
Rust L7 | 20 | 49.07 / 49.80 / 54.98 | 9.70 | 39.06 | 6.08 | 2 | 0.45 | 1.85
Rust L7 | 50 | 42.83 / 40.45 / 52.25 | 12.11 | 28.12 | 1.77 | 1 | — | 35.74
Rust L7 | 100 | 39.92 / 38.49 / 45.25 | 7.30 | 34.38 | -1.38 | 1 | — | 35.91
Haskell warm | off | 21.75 / 19.94 / 29.69 | 21.13 | 4.17 | 0.00 | 0 | — | —
Haskell warm | 10 | 23.29 / 20.56 / 35.28 | 25.16 | 20.83 | 0.99 | 1 | 0.65 | 63.83
Haskell warm | 20 | 21.40 / 20.33 / 30.65 | 17.41 | 11.46 | -0.39 | 1 | 0.60 | 76.70
Haskell warm | 50 | 21.93 / 20.30 / 27.97 | 27.99 | 8.85 | 0.56 | 1 | — | 76.70
Haskell warm | 100 | 23.08 / 21.71 / 38.60 | 27.38 | 8.33 | 0.00 | 1 | — | 76.72
Haskell L7 | off | 225.75 / 223.90 / 251.43 | 9.79 | 60.94 | 0.00 | 0 | — | —
Haskell L7 | 10 | 232.57 / 229.19 / 269.84 | 10.76 | 156.25 | -0.89 | 19 | 0.27 | 6.63
Haskell L7 | 20 | 228.54 / 231.23 / 250.85 | 8.80 | 107.81 | -0.32 | 10 | 0.26 | 6.63
Haskell L7 | 50 | 232.87 / 237.08 / 251.40 | 6.80 | 81.25 | 4.95 | 5 | 0.36 | 6.62
Haskell L7 | 100 | 239.86 / 246.94 / 253.68 | 6.75 | 68.75 | 7.51 | 2 | 0.45 | 6.63


**Selection.** Require ≥2 valid polls on every L7 and median root peak error ≤10% in each language, then minimize total parent CPU, breaking ties toward shorter intervals. Only 10 and 20 passed. **20 ms** used less parent CPU on both. Peak errors on warm calls remain unacceptable. This choice has no established accuracy for other languages. L7 Rust was slower in 10/10 paired blocks at 10 ms and 9/10 at 20 ms. Haskell was slower in 5/10 for each. These differences measure the combined monitoring path, including setup and scheduling. There is no universal correction. Mean kernel root CPU for off / 10 / 20 was 29.69 / 25.00 / 26.56 ms for Rust L7 and 187.50 / 179.69 / 201.56 for Haskell. Parent time is coarsely quantized. Overall campaign work increased because there are two passes.

**Evidence about causes.** V3.3 isolated a 6.134 ms median recursive enumeration and parent CPU rising from 125.00 to 304.69 ms on its synthetic fixture. Its wait-after-scan policy predecessor necessarily added scan duration to the wait. V3.4 removes that contention from successful timed calls. It does not eliminate Windows startup variability. Unmonitored calibration warm CV was 34.80% and 21.13%. Rust failed twice even with equal endpoint MHz. Haskell's third session retained a 168.7271 ms launch. Java retained a 229.9219 ms launch. Endpoint readings cannot identify instantaneous clock changes, CPU migration, thermal effects, JIT, antivirus or other scheduling events as causes.

## Statistical validation

[Analysis code](../../benchmarks/v3/analysis.py) centers observations and divides each lagged cross-product by total centered sum of squares. Constant series have unavailable ACF and ESS. Pair consecutive autocorrelations starting with lags 0 and 1, stop before the first nonpositive pair, and use n divided by max(1, twice the retained sum minus one), bounded to [1,n]. Default lag cap is min(100,n−1). This diagnostic can miss dependence at short n and does not license a t interval. Warm lag-one ACF ranged from −0.435 to 0.019 and diagnostic ESS from 17.5 to 30 of 30. Only 1/12 available persistent sessions met the existing three-window convergence check (last three groups of five medians, spread ≤5% of the robust scale). This check cannot establish stationarity.

Reproducible study in serial.py, NumPy default_rng seed 1500. Each cell used 2,000 independent synthetic studies, three sessions, 150 burn-in innovations, AR(1) scaled by √(1−ρ²), Gaussian or t with 3 df scaled to unit innovation variance. Compare nominal 95% coverage of zero. The first four procedures use session one. Student targets the mean. Moving and stationary percentile bootstrap use 399 draws and rounded n^(1/3) lengths 2 or 3. Moving uses overlapping fixed blocks with no wrap, stationary uses circular continuation and geometric restart probability 1/length. See [time-series resampling definitions and edge effects](https://arch.readthedocs.io/en/latest/bootstrap/timeseries-bootstraps.html). Blocks are diagnostic under weak stationary dependence. The robust sign interval targets the median using the largest symmetric binomial tail ≤2.5% under continuous independent draws. Five observations cannot support a finite two-sided 95% sign interval. Session t weights the three means equally with 2 df. Shock adds one shared N(0,0.5²) offset per study. Monte Carlo SE is about 0.49 percentage points at 95% and at most 1.12 points.

Innovations | n | ρ | Student | Moving | Stationary | Sign | Session t | Shock
---|---:|---:|---:|---:|---:|---:|---:|---:
gaussian | 5 | 0 | 95.20 | 73.90 | 77.00 | — | 95.05 | 81.95
gaussian | 5 | 0.6 | 73.45 | 48.30 | 48.95 | — | 95.15 | 88.55
gaussian | 5 | 0.9 | 39.35 | 23.85 | 23.50 | — | 95.35 | 91.30
gaussian | 30 | 0 | 95.35 | 90.95 | 90.60 | 95.80 | 94.35 | 52.95
gaussian | 30 | 0.6 | 66.20 | 73.20 | 73.45 | 74.45 | 95.60 | 76.70
gaussian | 30 | 0.9 | 30.75 | 41.50 | 43.85 | 40.20 | 94.60 | 87.15
t3 | 5 | 0 | 96.75 | 72.80 | 75.45 | — | 95.35 | 75.50
t3 | 5 | 0.6 | 73.30 | 45.35 | 46.00 | — | 96.40 | 86.50
t3 | 5 | 0.9 | 38.30 | 22.30 | 21.60 | — | 95.80 | 90.45
t3 | 30 | 0 | 96.20 | 90.55 | 90.15 | 95.15 | 95.45 | 51.05
t3 | 30 | 0.6 | 67.00 | 74.05 | 74.00 | 73.40 | 94.80 | 72.75
t3 | 30 | 0.9 | 30.05 | 40.65 | 43.10 | 40.25 | 95.80 | 86.30

The prespecified coverage band was 93–97% across cells. Session t passed under simulated independent sessions and fell to 51.05–91.30% with shared shocks. Real session independence is unproved. Other procedures also failed stress cells. **All pilot CIs remain unavailable.** Holm adjustment remains available for a declared family of valid p-values. No confirmatory comparisons or rankings were made. Multiplicity adjustment cannot fix serial dependence.

## Five-language study

Same Windows 11 AMD64 host. Rust 1.98.0 -O, CPython 3.12.10, Java and javac 17.0.20.1, Node 24.13.0, GHC 9.10.1 -O0. Process screening, a one-second load preflight and memory check preceded each variant. No other campaign workloads ran concurrently. This cannot guarantee an exclusive device. Smoke 2fee3753 preceded Standard f38fe5ce, 5c4c202b and 98c63952. Three fresh harness processes used cyclic starting offsets 0, 2 and 4 in table order. They shared the same machine, caches and day. End-of-last-record to next plan gaps were 2.69 and 3.27 seconds. Unlike V3.3, there was no explicit three-second pause. These are separate sessions with possible carryover.

The canonical digest of [config, workloads, numeric_hash, inputs] matched in all three campaigns, Smoke `2c4c35a3b1fa5f58d4c97479419067459bfc0e0b719b35523186332fa842322b` and Standard `c9634c17d09fe65fd3812edc2b74d9ba8869393f7a93b9cd505dd923fdd7eba8`. L1–L8, seed 1500, three warm-ups, 30 fixed launches, five repeats, 10,000 expressions per L7/L8. All 20 records passed required correctness and local reproduction checks. Of 200 numerical rows, 100 were required passes and 100 descriptive. There were 1,225 noninteractive calls per pass and 16 successful interactive series per pass. Node failed to flush an interactive line within two seconds in each session. Its batch checks passed.

Smoke had five Development records. JavaScript exceeded the frequency limit and Haskell exceeded the load limit. Each Standard session had four Development and one Experimental. Zero Verified or independently reproduced. V3.2 used a wait after scanning, V3.3 used a 10 ms deadline monitor, and V3.4 separated timing and resource collection. Read across versions descriptively. Version, host state and order effects cannot be separated by these campaign averages.

Language | Cold ms V3.4 | Warm ms V3.2 / 3.3 / 3.4 | L7 expressions/s V3.2 / 3.3 / 3.4 | Persistent ms V3.4 | Replay tree peak MiB
---|---:|---:|---:|---:|---:
Rust | 82.71 | 14.09 / 17.74 / 15.49 | 222089 / 155302 / 241188 | 0.03 | 11.45
Python | 45.50 | 35.84 / 40.46 / 37.57 | 77042 / 70556 / 75985 | 0.04 | 19.65
Java | 72.77 | 71.64 / 72.85 / 74.95 | 57145 / 43109 / 63632 | 0.08 | 129.56
JavaScript | 51.47 | 44.62 / 50.26 / 48.25 | 176998 / 153068 / 163234 | unavailable | 51.50
Haskell | 597.37 | 21.17 / 21.99 / 22.86 | 44013 / 43988 / 43123 | 0.06 | 21.88

Means weight sessions equally. Below, triples retain chronological order. Between-session CV uses the three session means. All CVs are percentages.

Language | Warm means ms | Warm CV | Between | L7 CV | Between
---|---|---|---:|---|---:
Rust | 14.77 / 16.39 / 15.32 | 24.84 / 24.69 / 26.03 | 5.33 | 9.96 / 9.01 / 4.28 | 2.08
Python | 35.90 / 37.43 / 39.36 | 11.50 / 10.75 / 15.97 | 4.61 | 2.47 / 3.10 / 2.49 | 0.56
Java | 73.03 / 71.96 / 79.85 | 13.36 / 12.67 / 36.66 | 5.71 | 4.12 / 4.35 / 12.90 | 7.30
JavaScript | 48.14 / 47.54 / 49.07 | 12.85 / 11.46 / 8.63 | 1.60 | 4.96 / 2.98 / 10.85 | 2.24
Haskell | 21.15 / 21.72 / 25.71 | 17.88 / 22.30 / 105.88 | 10.87 | 10.23 / 10.30 / 3.03 | 8.61

Warm failures increased from 4/15 in V3.3 to 6/15. Standard frequency violations occurred for JavaScript and Python in session 2 and Haskell, Rust and Python in session 3 (1466 vs 2200 MHz). Java session 3 had 23.5% endpoint load. Replay endpoints separately exceeded frequency limits in four cells and load limits in none. All Standard throttle readings were unknown. No thermal clearance is claimed.

All 75 L7 replays had 2–14 polls. Across 518 observations, 443 completion gaps had median / p95 / maximum 20.08 / 23.84 / 32.16 ms, compared with 24.23 / 31.25 / 46.50 in V3.2 and 10.04 / 14.53 / 29.41 in V3.3 under different targets. Median scan took 6.61 ms, p95 11.40 ms. Median console RSS was 7.65 MiB, range 0–8.08 MiB. Median parent CPU per replay was 78.125 ms across these mixed jobs. Missing short-lived peaks and timer jitter remain material.

## Platform and independent development

Native Windows is the only measured environment. The native label is an operator declaration. VM detection is not guaranteed. Linux native, WSL2 and virtualized environments are **pending**. WSL-marked kernels are separated from native Linux, with ambiguous releases labeled wsl-unknown. Use explicit vm metadata for guests. Different adapters remain different cohorts. No OS installation was attempted.

The local evidence package contains linux.py. Extract to a fresh work directory, use the repository root, install pinned dependencies in an isolated Linux Python 3.12 environment and verify tool versions and source hashes. The dry preparation command below passed with a simulated Linux host descriptor on Windows. The second command is for a future idle native Linux machine. Replace native with vm for a guest or unknown for WSL. Use a fresh directory per campaign. Check Smoke records before any Standard run. Calibrate locally before extrapolating resource accuracy. Use standard 0, standard 2 and standard 4 sequentially only after preflight. No Windows calibration digest is inherited.

```sh
PYTHONPATH=. python3.12 work/audit34/linux.py smoke 0 native
PYTHONPATH=. python3.12 work/audit34/linux.py smoke 0 native --run
```

[Registry milestones](../../registry/milestones.json) are generated independently by `py -3.12 scripts/update_progress.py --milestones`. Among 126 entries, 67 are implemented, 60 have positive executable evidence, 60 have passed correctness and 60 have passed development benchmark status. Neither scientific nor independent credit is granted by this generator. Missing execution evidence may be null. Development can continue on correctness alone outside active performance sessions.

## Engineering checks and release decision

72 synthetic tests passed. Combined statement and branch coverage excluded tests and package initializers, using the same scope as V3.3.

Scope | V3.3 | V3.4 | Statements | Branches
---|---:|---:|---:|---:
Runner and workloads | 64.32% | 64.32% | 2619/3861 | 864/1554
V2 | 86.77% | 86.89% | 1058/1176 | 360/456
V3 | 90.37% | 90.94% | 1260/1354 | 366/434
Total | 73.18% | 73.88% | 4937/6391 | 1590/2444

Regression checks exercise absence of a timed observer, missed deadlines, separate profile data, console partitioning, missing pass records, tampered digests and telemetry, time-series indices, old read-only schema and registry isolation. Temporary re-ingestion reproduced each of the four databases row for row. An initial foreign-key failure in temporary export was corrected by copying benchmark_runs first. The rechecked 125-file local export, projection scans, API filters and muted headless Chromium checks at 1280 and 390 px passed. These checks do not certify absence of identifying combinations or permission to distribute.

The [existing rubric](AUDIT_V31.md) remains design 6, statistical correctness 8, numerics 10, measurement 4, storage 8, privacy 6, scale 5, API/dashboard 10, reproducibility 4, integration 3. **64/100, unchanged.** The split resolves direct concurrent polling in timing. It does not close external calibration, short-job memory accuracy, serial dependence, observer effects on resource calls or stable-host requirements. Rotation is deterministic. Cross-platform validation, independent hosts, rights review, full-scale evidence and authenticated release remain open. The next controlled investigation should randomize launch-order blocks and capture scheduler evidence in separate diagnostic runs before reconsidering expansion. No 15-language trial or official release was started.

Private evidence remains under work/v34. Local validation-evidence.zip SHA-256 `13b403caacfaaac524198238ecb14227d007d55d83bb6fc1cd7690233777977d` contains the protocol, calibration blocks, series, replay timestamps, simulation and audit scripts. On a fresh extraction run `python verify.py` with assertions enabled for offline member checks and gate reconstruction. For a simulation rerun copy only serial.py to another empty folder and set PYTHONPATH to the project root with the locked dependencies available. The package is unsigned, omits private checkpoint envelopes and is not a public dataset.

