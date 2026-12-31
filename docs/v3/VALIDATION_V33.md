# Polycalc V3.3 · Measurement stabilization and expanded validation

**Dataset 1.0 — No-Go. Stage A failed. Stage B (15 languages) was not started. Readiness remains 64/100.**

The deadline sampler brought the median interval between L7 observations from 24.23 to 10.04 ms. It also consumed considerably more observer CPU. Four of 15 warm-latency arms exceeded the prespecified 20% CV cap. Four records exceeded the frequency ratio cap and three exceeded the background-load cap. The project has evidence of a timing perturbation and lacks evidence of a stable, unbiased measurement environment.

## Study boundary and controls

The prior [V3.2 design](VALIDATION_V32.md) and [V3.1 rubric](AUDIT_V31.md) govern this study. The local protocol was frozen before measurement in work/v33/protocol.md, SHA-256 7b216235267915c7bd932a497be577434db9f8a4b939be79e66933e3f6bbb991. No post hoc outlier deletion, rescue session, cache clearing, priority change, affinity change or power-plan adjustment was made. The existing archive and calculator implementations were left intact.

Twenty separate DeepSeek V4.1 Flash assignments returned successfully. Assignments 01–04 concerned CPU, frequency, thermal evidence and scheduling, 05–08 time and process resources, 09–12 serial dependence and inference, 13–15 runtime and compiler behavior, 16–18 regression design and 19–20 independent final review. The first 18 finished before calibration. The final two received anonymized findings after measurement. These are independent advisory prompts within one model family. The coordinator implemented and tested the changes locally. The final reviews identified no basis to advance. Suggested subtraction of a fixed console baseline and deployment of a known-correlation estimator were rejected because neither quantity was established for individual trials.

Performance jobs ran serially. Other heavy work from this campaign was kept outside measurement. A process check and a one-second CPU preflight preceded each language. The harness waited for a reading at or below 20%, up to 60 attempts, before starting. This was a scheduling precaution. The original before/after load gate remained in force and caught later spikes. No other user's workload was terminated. Neither these checks nor the observed endpoint values establish exclusive host access.

The host was the same Windows 11 AMD64 workstation. Rust 1.98.0 with -O, CPython 3.12.10, Java and javac 17.0.20.1, Node 24.13.0 and GHC 9.10.1 with -O0 matched the prior pins. All 20 local reproducibility layers passed. Tool banners do not establish binary or dependency provenance. Comparison of the canonical digest of config, workload manifests, numeric hash and input definitions reproduced the earlier Standard digest c9634c17d09fe65fd3812edc2b74d9ba8869393f7a93b9cd505dd923fdd7eba8 and Smoke digest 2c4c35a3b1fa5f58d4c97479419067459bfc0e0b719b35523186332fa842322b. Engine version and session order are separate fields.

The default Smoke run preceded three fresh Standard processes. Each session had five languages, L1–L8, seed 1500, three warm-ups, 30 fixed warm launches, five batch repeats and 10,000 expressions for each L7/L8 invocation. Orders were Rust–Python–Java–JavaScript–Haskell, Java–JavaScript–Haskell–Rust–Python and Haskell–Rust–Python–Java–JavaScript. The processes were separated by at least three seconds. This reproduces the earlier rotation. It does not randomize every position or provide independent machines. All attempts in this campaign are retained.

## Measurement changes and cause isolation

[Engine 3.3.0](../../benchmarks/v3/__init__.py) retains language protocol 3.1 and SQLite schema 310. The [V2 adapter](../../benchmarks/v2/adapters.py) retains its original Process default. The local V3 adapter selects [GridProcess](../../benchmarks/v3/runs.py#L251) for build, CLI and persistent calls. Starting at the monitor's first timestamp, it targets the first future 10 ms grid point after each scan. It skips missed deadlines without filling values or spinning. Samples describe completed scans. The timed interval ends before the monitor join, so the remaining sleep can affect spacing between launches. Optional external analyzers retain their old paths. Engine identity enters the comparison cohort. Historical 3.1.0 plans remain readable but cannot resume as 3.3.0. V3.2 was a campaign label for engine 3.1.0.

### Why a 10 ms wait gave gaps near 31 ms

- The old loop waited after finishing the tree scan. In 24 isolated calls per primitive the median Event.wait(0.010) was 15.34 ms (12.95–24.27), while sleep(0.010) took 10.44 ms (10.11–11.18). These are observations on this host, without an OS timer-resolution change.
- In 80 probes of a sleeping Python child and its console host, obtaining the recursive process list took a median 6.134 ms (5.665–7.230). Fetching memory and CPU records took 0.020 and 0.0075 ms respectively. Enumeration dominated this fixture. The original completion gap includes an actual wait and the next scan, plus scheduling delay. This explains why a fixed wait cannot specify the observed sampling interval. No exact reconstruction of each historical delay is possible.
- Twelve synthetic launches used the same CPU loop and held 32 MiB buffer, ordered old–grid–grid–old three times. Each arm has six launches. The table reports medians across launches. Parent CPU is process CPU around the invocation, including observer, harness and snapshot work. CPU accounting is coarse on this host.

Quantity | Previous sampler | Grid sampler
---|---:|---:
Median per-launch scan cost, ms | 6.088 | 5.686
Median per-launch gap, ms | 22.236 | 10.029
Worst observed gap, ms | 39.75 | 19.63
Samples per launch, median | 21 | 49
Parent CPU per launch, ms | 125.00 | 304.69
Wall time, ms | 502.25 | 501.46
Root high-water snapshot, bytes | 43,720,704 | 43,718,656
Console snapshot, bytes | 8,032,256 | 8,030,208
Tree sampled peak, bytes | 51,750,912 | 51,750,912
Root lifetime CPU from GetProcessTimes, ms | 265.625 | 265.625
Tree sampled CPU, ms | 265.625 | 273.438

The console measurement used the observed conhost.exe child at approximately 180 ms. A root high-water mark, point-in-time console observation and tree maximum need not coincide. Tree CPU includes descendants, whereas the Windows lifetime check covers only the root. Individual tree-minus-root CPU differences were 0 to +5.9% in these fixtures. No offsets were subtracted. The sampler can miss vanished children, double count shared pages and overstate the calculator's own working set. No claim of exact lifetime CPU or allocation volume is made.

The independent empty-launch calibration used 12 alternating pairs. Median unmonitored and monitored wall times were 25.62 and 28.73 ms versus 22.99 and 30.20 ms in V3.2. These cross-session differences cannot isolate timer overhead. QueryPerformanceCounter was monotone across 257 reads. Advertised resolution, smallest positive increment and median adjacent-read spacing were all 100 ns. The new single and nested fixtures had median gaps of 10.01 and 9.93 ms versus 30.72 and 30.71 previously. A 250 ms watchdog timed out the disposable two-second sleeper. Absolute timing accuracy remains uncalibrated externally.

### Direct crossover on identical artifacts

After completing the fixed pilot, a separate diagnostic used one staged artifact per language, four preparation launches, 30 paired invocations of 2+3*4 and five paired L7 invocations. The first method alternated by pair. All calls verified. This trial reuses the exact same CLI object and changes its process observer. It does not replace any pilot values.

Language and task | Old mean ms | Grid mean ms | Paired median grid minus old ms | Old / grid CV % | Old / grid parent CPU ms
---|---:|---:|---:|---:|---:
Rust warm | 14.868 | 17.185 | +3.718 | 19.8 / 18.8 | 8.33 / 10.42
Rust L7 | 45.099 | 63.125 | +18.113 | 6.4 / 5.7 | 37.50 / 53.12
Haskell warm | 19.432 | 21.697 | +1.786 | 15.1 / 18.4 | 8.85 / 17.19
Haskell L7 | 241.131 | 226.262 | −16.284 | 2.3 / 2.5 | 93.75 / 162.50

The observer has a material workload-dependent cost. Rust batch wall time increased while Haskell's decreased despite higher parent CPU. Five batch pairs, scheduling and cache effects preclude a universal correction. Keep 3.3.0 experimental. A future independently versioned comparison should separate minimally observed wall-time trials from resource profiling and validate both against kernel accounting before adoption.

## Five-language results

The Smoke run and all 15 Standard variants passed required output checks. Across all 20 records, 200 numeric diagnostic rows contained zero required failures. Exploratory cases remain outside the pass denominator. Each Standard variant has 79 ordinary process calls, separate untimed diagnostics and an attempted persistent session. Each Standard store contains 1,145 raw sample rows, compared with 1,145, 1,145 and 1,135 previously. Rust L8 growth data are present in all three new sessions. Node still produced no flushed line in the two-second interactive window. This is an unsupported measurement, never a zero-latency result.

All times below are milliseconds. Throughput is expressions per second. RSS is the observed L7 tree peak averaged across repeats and sessions in MiB. Warm and throughput pairs show V3.2 then V3.3. No performance ranking or speedup claim is justified across methods.

Language | Cold | Warm old → new | Throughput old → new | Persistent | Tree RSS | Clean / incremental build
---|---:|---:|---:|---:|---:|---:
Rust | 73.04 | 14.09 → 17.74 | 222089 → 155302 | 0.02 | 11.47 | 505.52 / 485.67
Python | 46.16 | 35.84 → 40.46 | 77042 → 70556 | 0.03 | 19.65 | —
Java | 70.69 | 71.64 → 72.85 | 57145 → 43109 | 0.19 | 128.25 | 513.61 / 477.24
JavaScript | 51.62 | 44.62 → 50.26 | 176998 → 153068 | unavailable | 53.41 | —
Haskell | 566.14 | 21.17 → 21.99 | 44013 → 43988 | 0.12 | 21.95 | 957.62 / 141.39

Across all L7 traces the inter-completion gap median / p95 / maximum moved from 24.23 / 31.25 / 46.50 ms (329 gaps) to 10.04 / 14.53 / 29.41 ms (930 gaps). The p95 uses linear interpolation. Longer jobs contribute more gaps. These figures exclude time before first and after last observations.

### Stability gates

Language | Warm session means | Within warm CV % | Between warm CV % | Within throughput CV % | Between throughput CV %
---|---|---|---:|---|---:
Rust | 16.90, 19.60, 16.73 | 21.7, 25.7, 23.4 | 9.09 | 7.6, 12.3, 1.9 | 7.54
Python | 40.69, 40.46, 40.22 | 9.7, 10.9, 9.0 | 0.58 | 6.3, 3.7, 0.5 | 6.44
Java | 72.72, 74.06, 71.76 | 10.3, 7.2, 9.4 | 1.59 | 16.0, 10.9, 8.2 | 10.94
JavaScript | 50.78, 51.19, 48.81 | 14.0, 3.6, 10.2 | 2.53 | 4.9, 5.8, 9.4 | 4.26
Haskell | 22.53, 22.61, 20.84 | 17.9, 22.5, 17.6 | 4.55 | 9.0, 2.2, 0.6 | 7.26

- Warm CV exceeded 20% in all Rust sessions and Haskell session 2. V3.2 had two warm violations. No new throughput arm exceeded 20%. Every between-session CV stayed below 15%. Warm stability therefore worsened by failed-arm count despite better sampling cadence.
- Java and JavaScript sessions 2 and 3 exceeded the 1.15 frequency ratio cap. The two endpoint values were 1,466 and 2,200 MHz. In V3.2 six records failed this test. The installed Windows psutil backend supplies a single machine frequency value. During the sleeping-child experiment, 12/80 readings were 1,466 and 68/80 were 2,200. Endpoint transitions occur even without a compute-intensive child. They cannot establish heat or identify the actual core executing a request.
- All four excessive warm CVs occurred with matching frequency endpoints. Rust session 3, Python session 3 and JavaScript session 3 exceeded the 20% load ceiling at 22.9%, 21.5% and 30.4% respectively. Background contention is plausible, but Rust also failed at 13.7% and 9.2%. Temperature and thermal-throttling telemetry remained unavailable. No scheduler event trace or per-core residency evidence was obtained.
- First-to-last L7 rank-biserial effect / KS distance was +0.68 / 0.80 for Rust, −0.60 / 0.80 for Python, −0.68 / 0.60 for Java, −0.44 / 0.60 for JavaScript and +1.00 / 1.00 for Haskell. Positive means larger later values. Five repeats per arm limit interpretation. Java uses fresh JVMs, so a prior process cannot establish that the next JVM has warmed up. There are no compilation-event logs to separate JIT, caching and scheduling. Haskell's completely separated throughput arms illustrate why CV alone is insufficient.

## Dependence and uncertainty

For a time-ordered series with centered values d, the diagnostic lag-one autocorrelation is the sum of adjacent products divided by the sum of squared deviations. Warm lag-one values for sessions 1, 2 and 3 were Rust (0.078, −0.001, 0.421), Python (−0.190, −0.048, −0.090), Java (−0.223, 0.208, 0.193), JavaScript (0.137, −0.074, 0.381) and Haskell (−0.141, −0.235, 0.081). Rust session 3 had first-five / last-five mean ratio 0.661. Thirty observations cannot exclude trend, outliers or other serial structure. No records were relabeled independent from an autocorrelation screen.

A fixed-seed sensitivity experiment used 10,000 Gaussian studies per cell, three stationary AR(1) series per study and seed 1500. Innovation SD was √(1−ρ²). The ordinary and known-ρ procedures use the first series. The latter transforms the first observation and intercept by √(1−ρ²), then each remaining observation and intercept by subtracting ρ times the previous value. Regression on the transformed intercept uses residual df n−1. At ρ=0 the estimate and standard error were checked against ordinary sample formulas. The session procedure computes a Student interval over three group means with df 2. The stress column adds one shared Gaussian offset of SD 0.5 to all three session means in each study. The target is the unconditional mean zero.

n | ρ | Ordinary coverage % | Known-ρ coverage % | Three independent sessions % | Sessions with shared offset %
---:|---:|---:|---:|---:|---:
5 | 0 | 95.17 | 95.17 | 95.10 | 81.10
5 | 0.3 | 88.19 | 94.88 | 95.17 | 85.35
5 | 0.6 | 73.27 | 95.28 | 95.11 | 88.89
5 | 0.9 | 38.80 | 95.18 | 94.93 | 91.13
30 | 0 | 94.96 | 94.96 | 95.36 | 52.80
30 | 0.3 | 84.88 | 95.23 | 95.51 | 64.28
30 | 0.6 | 66.47 | 94.99 | 95.32 | 75.06
30 | 0.9 | 31.05 | 95.00 | 94.96 | 88.42

Monte Carlo standard error near 95% is about 0.22 percentage points. The simulation validates a correction under known covariance. The pilot has unknown covariance and shared host risk. Applying the fitted lag-one value as a known parameter would overstate certainty. No block length is defensible for five observation arms from these data alone.

The [new projection policy](../../benchmarks/v3/project.py) keeps ordered samples, summary statistics, convergence and outlier counts while withholding ordinary Student and independent bootstrap intervals for engine 3.3.0. The [analysis helper](../../benchmarks/v3/analysis.py) skips independent resampling when requested. The [comparison endpoint](../../benchmarks/v3/evidence.py) and dashboard block Experimental 3.3.0 significance comparisons. Manual verification still requires a substantive out-of-band assessment of independence. Legacy intervals retain their original assumptions. Across the three new Standard stores all 1,611 uncertainty rows have null interval bounds. The V3.2 stores had 373 populated pairs. These are deliberately missing estimates. The private exploratory analysis script can print nominal sensitivity calculations and must not be used to restore those fields.

## Regression evidence and remaining audit items

[The V3.2 ledger](VALIDATION_V32.md#issue-disposition) lists the 19 previously revalidated findings. The full offline suite ran again, including the existing guards for those items. New [regressions](../../benchmarks/v3/test_validation.py) exercise a simulated 31 ms scan overrun, exact grid boundaries, skipped periods, old/new cohort separation, bootstrap suppression, experimental eligibility and shared-offset undercoverage. Dashboard doubles check the new eligibility behavior. The V2 adapter still defaults to its legacy observer.

Combined statement and branch coverage uses the same source roots, omissions and 7.18.1 coverage tool as before. Timed jobs ran without instrumentation. All 64 Python tests, Node DOM checks and Ruff passed. The headless dashboard loaded all five views at 1280 and 390 px, with no page errors or document overflow. The local HTTP checks, four public projection scans and one 110-file temporary export verification passed. The listener was closed.

Scope | V3.2 | V3.3 | Statements | Branches
---|---:|---:|---:|---:
V1 | 64.32% | 64.32% | 2619/3861 | 864/1554
V2 | 86.74% | 86.77% | 1055/1173 | 355/452
V3 | 90.31% | 90.37% | 1060/1146 | 301/360
Total | 73.10% | 73.18% | 4734/6180 | 1520/2366

Fresh re-ingestion into temporary stores matched all original campaign tables row for row, including the 159-row Smoke sample table. There were 19 Development and one Experimental record. **No record was promoted to Verified or Independently reproduced.** No earlier raw record or official dataset was rewritten.

ID | Severity | Status | Evidence and required next check
---|---|---|---
M03 | Medium | Partial | Corrected cadence, isolated enumeration and console cost. Require lifetime accounting of the entire job and independently sampled CPU and memory.
M04 | High | Partial | Live watchdog and buffered-response handling checked. Descendant pipe races and Linux perf validation remain.
D03 | High | Partial | Four exact replays and prior crash tests passed. Multi-file V1 cutover and physical power-loss recovery remain untested.
P01 | High | Partial | Targeted scans found no configured secret markers. Consent and external linkage review remain.
P04 | Medium | Partial | Bound descriptor and size checks retained. Trusted archive ownership and hostile directory replacement remain outside coverage.
R02 | High | Partial | Matched pins and input digests. Compiler, linker and transitive binary identity still require independent verification.
R03 | High | Partial | Incomplete identity and duplicate reviewer checks pass. No independent operator, machine or receipt authentication.
R04 | High | Partial | Local checksum tests pass. No separately authenticated distribution channel.
L01 | Medium | Partial | Prior 10M raw-row experiment retained. No claim of full matrix or concurrent-load certification.
I02 | High | Open | Release governance, independent replication, stable measurements and rights remain mandatory.
V33-01 | High | Open | Observer CPU increased and the paired perturbation changed with workload. Require external accounting and a separate minimal-observer crossover.
V33-02 | High | Partial | Dependent-series interval publication blocked for new projections. Actual covariance and suitable inference remain unresolved.

## Readiness and decision

The unchanged ten V3.1 score components are study design 6, statistical correctness 8, numerics 10, measurement 4, storage 8, privacy 6, scale 5, API and dashboard 10, reproduction 4 and integration 3. **64 → 64 / 100.** The earlier numerical and browser increments are retained. Deterministic cyclic order does not earn randomized-design credit. Model-based interval calibration does not establish validity for this machine. Better cadence does not complete external timing calibration or remove observer bias. No additional storage, consent, scaling, second-host or release evidence satisfies a complete outstanding increment.

**Stage A failed. Stage B was not attempted. Dataset 1.0 stays on hold.** Resolve the observer-cost tradeoff first, then preregister a new controlled comparison on dedicated hardware with independent instrumentation, per-core frequency and thermal telemetry. Preserve all attempts. Obtain a separate operator and second machine, resolve disclosure and distribution rights and authenticate the release before revisiting publication.

## Evidence custody

Private evidence is retained under work/v33, excluded from Git. The local validation-evidence.zip contains the sanitized series, L7 timestamps, calibration comparison, workload and source manifests, synthetic interval results and diagnostic scripts. SHA-256 is 209368d5ae58d7740f59d57ba8cce0a33db81d735bbd2f0659de888bd02d1638. The offline verify.py checks member hashes and recomputes CV and gap summaries using the standard library. It passed after fresh extraction. The study scripts require the matching project and installed tools. They must not run concurrently or overwrite existing trials. This package is a local audit aid, without signed provenance, private envelopes or independent certification.
