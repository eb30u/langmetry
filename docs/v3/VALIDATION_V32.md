# Polycalc V3.2 experimental validation

**Dataset 1.0 decision — No-Go. Evidence score 64/100, previously 58/100.**

Five implementations completed Smoke and three Standard sessions. Every required correctness and numerical check passed in those four batches. Session stability and frequency controls failed. Of 20 complete variant records, 19 were Development and one Experimental. None is Verified. No benchmark results were published. V3.2 names this validation campaign. Measurements retain the 3.1.0 engine, language/3.1 protocol and SQLite schema 310. A version bump would mislabel the observations.

## Protocol and exclusions

The local preregistration is work/v32/plan.md, SHA-256 0cd6a470569b42d7f69f8029d3ccb58f3ee214d28be547b21eeaa6a5fbce6b85. The evidence rubric is unchanged from [the original audit](AUDIT_V31.md). Calibration preceded the language runs. The existing offline checks had run in V3.1. Expanded offline regressions and the full rerun followed collection in this campaign. The independent oracle sample was evaluated after the pilot, with error thresholds fixed beforehand.

- Windows 11 AMD64, 24 logical CPUs, 16,961,626,112 bytes physical RAM. CPython 3.12.10, rustc 1.98.0 with -O, Java and javac 17.0.20.1, Node 24.13.0, GHC 9.10.1 with -O0. NumPy 2.2.6, SciPy 1.17.0, psutil 7.2.2, PyArrow 20.0.0. No change to OS policy, process priority, power plan or implementation source. No AI benchmark. The working tree included local changes, so Git revision alone cannot identify the build.
- Process checks found no ongoing benchmark at entry. New performance jobs ran serially with process checks and per-batch checkpoints. One Standard attempt stopped at the process guard after Rust. Its lone record remains private and excluded. The candidate was gone on recheck. Its purpose could not be established. A fresh complete session replaced the incomplete attempt. No user jobs were terminated.
- Smoke used the default L1 plus auxiliary suites, one warm process and one repeat. Standard used levels 1–8, 30 fixed warm launches after three warm-ups, five repeats, 10,000 expressions each for L7/L8 and seed 1500. Every Standard variant recorded 79 process calls in the ordinary phase groups, plus separate persistent attempts and untimed diagnostics. The three new session processes used cyclic starting offsets 0, 2 and 4, with a pause between sessions. Base order was Rust, Python, Java, JavaScript, Haskell. Rotation was deterministic and incomplete. Same host, caches, user activity and close spacing limit independence.
- Hard failures included execution, protocol, mandatory numeric, clock floor and missing required workload failures. Optional interactive latency could be unavailable. Before expansion the prespecified caps were 20% within-arm CV for warm latency and throughput, 15% CV across session means, 20% endpoint load and 1.15 frequency ratio, with no observed throttle. No samples were trimmed. Expansion stopped after Stage A. Stages B (15), C (30) and D (all verified languages) remain blocked.
- Nine parallel advisory assessments and one separate final assessment considered sanitized design summaries. Nine replies came from DeepSeek and the coverage task fell back to Kimi. The final reviewer also recommended No-Go. These were model critiques, without access to the private measurements. The session coordinator could not be switched to or verified as GPT 6.3 Astra.

## Measurement calibration

The Windows QueryPerformanceCounter clock was monotone over 257 observations. Reported resolution, minimum positive step and median adjacent-read spacing were each 100 ns. The spacing includes Python overhead. A later two-second sleep comparison gave 2,000.615 ms versus 2,000 ms from GetTickCount64, then 2,000.112 versus 2,000. The coarse OS counter shares the machine and cannot establish absolute accuracy. No costs were subtracted.

Twelve alternating pairs of isolated empty CPython launches gave medians of 22.99 ms without the observer and 30.20 ms with it. The 7.21 ms difference includes pipe setup, startup variability, monitoring and scheduling. It is unsuitable as a universal correction. A 250 ms watchdog signaled timeout on the two-second sleep fixture.

The nominal 10 ms wait produced median poll gaps of 30.72 ms for one process and 30.71 ms for a parent and child. Maxima were 31.90 and 31.40 ms. The lone busy fixture reported 359.375 ms CPU and the sampled tree matched. The child fixture reported 343.75 ms against 406.25 ms for its full tree. The latter includes its launcher and other descendants.

In ten additional controlled launches the sampled CPU minus final root GetProcessTimes ranged from −15.625 to +31.25 ms. A 32 MiB held allocation produced an observed tree peak near 54.3 MB versus a root high-water reading near 46.3 MB taken during the allocation. In all five instrumented follow-ups the child inventory contained conhost.exe at 8.03–8.06 MB. The two scopes differ. Polling can miss short peaks, sum shared pages and lose exited children. The 50 ms gap and 25% CPU underestimate alerts did not trigger on the calibration fixtures. This does not certify short workloads. Rust session 3 had insufficient L8 polling for both growth fields, correctly left unavailable.

Preflight endpoint load was 7.0% and 9.5% at 2,200 MHz. Standard endpoint load never exceeded 15.8%. Six of 15 Standard records had endpoint frequency ratio 1.50. Temperature and a Windows thermal event counter were unavailable. Throttling remains unknown.

## Pilot observations

All numbers here describe the selected implementations and settings. No ordering by merit is warranted. Smoke timings are single observations. Standard entries average three session means. Cold denotes the first fresh invocation after preparation with no forced cache flush. Persistent includes request, flush and reply. RSS is the mean of L7 sampled per-repeat tree peaks in MiB. Build entries are clean / incremental mean milliseconds. Throughput is expressions per second.

Language | Smoke cold / warm ms | Standard cold ms | Warm ms | Persistent ms | Throughput | RSS MiB | Build ms
---|---:|---:|---:|---:|---:|---:|---:
Rust | 51.52 / 12.37 | 67.99 | 14.09 | 0.08 | 222089 | 11.47 | 474.51 / 495.12
Python | 37.13 / 35.86 | 43.28 | 35.84 | 0.03 | 77042 | 19.65 | —
Java | 66.64 / 74.86 | 79.28 | 71.64 | 0.14 | 57145 | 126.92 | 485.12 / 489.04
JavaScript | 42.95 / 48.41 | 47.16 | 44.62 | unavailable | 176998 | 56.00 | —
Haskell | 436.90 / 313.85 | 479.53 | 21.17 | 0.04 | 44013 | 21.88 | 919.36 / 162.98

Node returned no flushed interactive line within the two-second limit in all four sessions. Its batch protocol succeeded. The Haskell cold value and Rust cold value include post-build startup. Their large dispersion requires investigation before attribution. Persistent session-mean CV reached 118.41% for Rust and 78.78% for Java. Tiny denominators and single-process dependence preclude stable claims.

### Repeatability

The entries below give within-session CVs in chronological order, between-session CV of the three means, a nominal 95% Student interval on those means (df 2), first-to-last rank-biserial effect and two-sample KS distance. Positive rank effect means larger later observations. All comparisons are descriptive. The three-session intervals assume independent session means, which was not established. The KS distance is descriptive even for the five-repeat throughput arms.

Language | Warm means ms | Within CV % | Between % | Interval ms | Effect / KS
---|---|---|---:|---|---
Rust | 14.66, 13.86, 13.75 | 32.1, 15.6, 13.6 | 3.54 | 12.85–15.33 | +0.08 / 0.20
Python | 35.94, 35.12, 36.47 | 7.1, 6.8, 8.9 | 1.90 | 34.15–37.54 | +0.08 / 0.13
Java | 70.29, 69.21, 75.43 | 7.5, 7.7, 9.8 | 4.63 | 63.40–79.89 | +0.42 / 0.37
JavaScript | 46.78, 42.05, 45.02 | 10.9, 6.9, 12.6 | 5.36 | 38.68–50.56 | −0.27 / 0.27
Haskell | 23.19, 19.57, 20.75 | 21.1, 13.0, 19.1 | 8.71 | 16.59–25.75 | −0.38 / 0.33

Language | Throughput means | Within CV % | Between % | Interval expr/s | Effect / KS
---|---|---|---:|---|---
Rust | 224076, 223460, 218732 | 5.7, 5.6, 7.8 | 1.32 | 214826–229353 | −0.12 / 0.40
Python | 77592, 77636, 75898 | 1.8, 2.3, 3.8 | 1.29 | 74580–79504 | −0.28 / 0.40
Java | 64400, 58482, 48552 | 8.9, 18.2, 14.8 | 14.01 | 37251–77038 | −1.00 / 1.00
JavaScript | 168059, 186029, 176905 | 8.6, 3.9, 9.9 | 5.08 | 154676–199320 | +0.44 / 0.60
Haskell | 43666, 43754, 44619 | 3.7, 3.4, 2.0 | 1.20 | 42705–45321 | +0.28 / 0.40

Java's first and last throughput arms were completely separated despite staying within the between-session CV limit. This is evidence of instability, without identification of a cause. The first-session warm intervals for Rust and Haskell were 12.90–16.42 and 21.36–25.02 ms. Their CVs exceeded the gate. Do not pool the sessions or select only favorable repeats.

An additional diagnostic used seed 1500 and 10,000 zero-mean Gaussian series per cell. At n=5 and 30 nominal t intervals covered zero in 95.21% and 95.14% for independent draws. With stationary AR(1) correlation 0.6, coverage fell to 73.05% and 66.96%. This deliberately adverse model does not estimate actual runtime correlation. Treat interval calibration for dependent data as failed. Future work needs independently randomized sessions or validated dependence-aware intervals.

## Cross-generation bridge

Three separate bridge sessions used the same staged artifact within each language/session, expression 2+3*4, six interleaved fresh launches per generation per session and rotating order. All 270 responses were 14 with successful exits. V1 used bench.run_process with memory sampling. V2 used CLI.call and V3 the pinned LocalSandbox wrapper of that same adapter. This compares the measurement paths, without asserting equivalence of the complete suites.

Language | Median ms V1 / V2 / V3 | Median observed peak MiB V1 / V2 / V3
---|---|---
Rust | 8.97 / 12.71 / 12.98 | unavailable / 9.12 / 9.18
Python | 26.86 / 35.69 / 34.54 | 9.36 / 17.97 / 17.78
Java | 58.37 / 66.39 / 66.52 | 37.22 / 45.57 / 45.58
JavaScript | 35.59 / 42.50 / 43.39 | 42.79 / 52.67 / 51.21
Haskell | 12.00 / 18.81 / 18.32 | 3.45 (1/18) / 9.03 / 9.14

V1 captured zero Rust peaks, one Haskell peak and 18 observations per other language. V2 and V3 recorded 18 per cell. Converting bytes to MiB does not harmonize sampling cadence, launch flags, console hosting, pipe shutdown and first-poll opportunities. V1 uses a nominal 5 ms loop. Later adapters request 10 ms after sampling. V2 and V3 share code and cannot serve as independent timing instruments. Do not interpret the differences as program regressions.

V1 schema 1.0.0 summaries lack a comparable bound plan. Keep them separate with inspect-v1. V2 archives 2.0.0 and 2.0.1 can be reprojected into a fresh 310 store with matching vectors. Legacy 3.0 input stays at most Development. V1 rounded summary fields and percent CV must not be merged directly with fractional CV or V3 uncertainty rows. No original archive was migrated or modified.

## Numerical reference

Every pilot returned the same numerical diagnostics after normalizing decimal trailing zeros. Each required case passed. The first-pass weighted accuracy was 1 for every complete record, and ordinary timed calls passed validation. This only covers the selected vectors.

Case | Absolute error | Relative error | Binary64 representable steps | Interpretation
---|---:|---:|---:|---
round(±2.5) | 0 | 0 | 0 | Required ±3
0.1+0.2 | 4e−17 | 1.3333e−16 | 1 | Required
sqrt(2) | 5.1198e−17 | 3.6203e−17 | 0 | Required, same rounded binary64
1e308 × 10 | — | — | — | Required overflow error
1e−300 × 1e−30 | 1e−330 | 1 | undefined | Exploratory below smallest subnormal
1.0000000000000002 − 1 | 2.20446e−17 | 0.110223 | 894235413280324 | Exploratory input rounding
(1e16+1) − 1e16 | 1 | 1 | 4607182418800017408 | Exploratory cancellation

Infinity and NaN literals returned errors and have no numeric oracle. They are outside the required finite-expression contract. ULP is the distance between converted rendered and reference values. The large step counts reflect rounding and cancellation near zero.

The 90-digit Decimal reference was compared to mpmath 1.3.0 at 160 decimal digits on 19 independent evaluations covering trigonometric argument reduction through 1e80, near-quadrant angles, tiny negatives, roots from 1e−290 to 1e300, near-one logs and exponentials. All passed the mixed limit 1e−75 × max(1, |reference|), plus relative tolerance 1e−70 for nonzero magnitudes below 1e−70. The exact tiny cutoff was specified in the oracle script. The largest relative difference was about 1.72e−53 near a cosine zero. This is a finite corpus, without a universal 90-digit relative accuracy guarantee.

## Scale and recovery

Sequential temporary SQLite stores used a single synthetic run and aggregate per scale, 10,000-row input groups in one transaction and 1,024-row export blocks. These are raw table trials. Initial available RAM rose from about 1.5 GiB during setup to 4.61–4.63 GiB at scale entry. D had 77.11 GiB available. The 10M gate required over 4 GiB RAM and 30 GiB disk. Temporary files were removed by the isolated contexts.

Rows | Import s / rows per s | Query median / p95 ms | Export s / rows per s | Peak MiB | SQLite / all bytes | Recovery ms
---:|---:|---:|---:|---:|---:|---:
100,000 | 0.352 / 283749 | 0.168 / 0.199 | 1.142 / 87561 | 91.4 | 15949824 / 75988942 | 18.18
1,000,000 | 3.540 / 282493 | 0.161 / 0.194 | 8.015 / 124774 | 103.6 | 161800192 / 772199019 | 20.60
10,000,000 | 37.520 / 266527 | 0.169 / 0.234 | 81.099 / 123307 | 215.8 | 1659518976 / 7864931215 | 17.59

Import includes schema creation. Export writes JSON, JSONL, CSV, Parquet and Arrow together. Peak is parent process peak working set, excluding the separate fault injector and OS file cache. Query numbers describe 31 indexed 100-row range reads on the same connection after integrity restoration. The p95 is the 30th sorted value. These warm local reads do not bound HTTP latency or full scans.

Each disposable writer updated 15,000 values without committing and terminated with exit 27. A rollback journal was present. Recovery measured reopen to first restored value. Integrity check, FK check, exact row count, arithmetic sum and Parquet row count passed at all scales. A process crash does not test physical power loss or disk-controller write ordering. No 1,500-language projection or mixed-load throughput claim is supported.

## Integrity, privacy and API

All four complete stores were re-created in temporary folders from private envelopes. Every public table compared equal row for row by measurement ID. Raw sample totals were 159 in Smoke and 1,145, 1,145 and 1,135 in Standard. The last difference is two missing Rust L8 metrics with five repeats each. The source and tool pin layer passed on 20 records. Pin matching is separate from operator verification.

All four projections were scanned in JSON, JSONL and CSV encodings. One temporary Standard export passed verification for 110 indexed files. SQLite bytes, text files and decoded Arrow and Parquet records were scanned for private directory patterns, account and host names, credential markers, private keys and sensitive arguments. A first scanner pattern matched the scheme in an HTTPS citation as a drive prefix. Restricting the drive match to a letter boundary resolved that false alarm. No targeted secrets were found. This does not rule out unknown secrets, linkage via hashes, or disclosure in private V1 reports and checkpoint logs. Keep all private evidence local.

Loopback testing on an ephemeral port returned 200 for the allowed query, 400 for over-limit and duplicate filters, and 403 for a cross-origin request. The server now has eight worker slots, a ten-second socket timeout, a 16 KiB request-target limit, the existing 1,000-row cap and a five-second SQLite progress budget. This last limit is cooperative and does not bound Python computation, lock waits or total response time. Cancelling a request initially printed a connection traceback. Disconnect handling was narrowed to connection errors and timeouts, then retested. No external listener remains.

Headless Chromium ran all five views at 1280×900 and 390×900 with five records, no page errors or horizontal document overflow. Checks included one main heading, form labels, button names and keyboard focus from the language filter to the tool filter. This is limited accessibility evidence. No assistive-technology certification, hostile-load study or external penetration assessment was conducted.

## Regression coverage

The same coverage.py 7.18.1 scope and branch counting as V3.1 was used. Add benchmarks.v3.test_validation to the [original command](AUDIT_V31.md). Measurements and browser processes were outside coverage instrumentation. Synthetic checks used isolated folders, subprocess doubles and a separate in-memory SQL state machine for reviewer transitions. No test review was applied to pilot data.

Scope | V3.1 | V3.2 | Statements | Branches | Target
---|---:|---:|---:|---:|---:
V1 including generator | 23.93% | 64.32% | 2619/3861 | 864/1554 | 60%
V2 | 76.26% | 86.74% | 1052/1170 | 355/452 | 85%
V3 | 81.71% | 90.31% | 1039/1125 | 293/350 | 90%
Total | 43.70% | 73.10% | 4710/6156 | 1512/2356 | —

All 61 Python checks passed. The separate Node DOM assertions and Ruff checks passed. Uncovered paths include real runtime discovery, exceptional process behavior and alternate operating systems. Tests cover deterministic generation for all six V1 families, bad answers, timeouts, build errors, buffered responses, malformed receipts, resume mismatches, overflow, incomplete evidence, privacy canaries and worker saturation.

## Issue disposition

The [29 original entries](AUDIT_V31.md#issue-register) remain the source for original evidence and code anchors. The following ledger preserves severity and gives current results. Revalidated applies to the original defect under the tested conditions. It is not blanket certification of the component.

ID | Severity | V3.2 status | Recheck or remaining action
---|---|---|---
S01 | Medium | Revalidated | Student quantiles including n=32, malformed inputs and V1 simulated reports
S02 | High | Revalidated | Welch reference agreement on scaled arms including extreme magnitudes
S03 | High | Revalidated | Selected leader uses all possible pairs in test_board_selection
S04 | High | Revalidated | No ordinary intervals on adaptive or persistent samples in test_measurement
S05 | Medium | Revalidated | Recent-window drift and malformed vectors rejected by numerical regressions
S06 | High | Revalidated | Synthetic, partial and mismatched cohorts excluded by eligibility checks
N01 | High | Revalidated | Tiny negative sine and range guard plus the independent oracle corpus
N02 | High | Revalidated | Scaled RMSE, huge finite residuals, zero-denominator exclusion
N03 | Medium | Revalidated | Ordered hash, legacy migration and malformed decimal limits
M01 | High | Revalidated | Single and batch protocol failures, NaN, failed build and timeout paths
M02 | High | Revalidated | Invalid call telemetry excluded, insufficient Rust L8 trace preserved as missing
D01 | High | Revalidated | Constraint, schema and FK tests plus three crash trials
D02 | High | Revalidated | Damaged summaries and missing dimensions rejected, four projections rebuilt exactly
P02 | High | Revalidated | Host and origin gates, duplicate parameters, worker-limit test and live loopback
P03 | Medium | Revalidated | Portable slug and duplicate checkpoint rejection plus V1 temporary reports
A01 | High | Revalidated | DOM selection assertions and five real browser views on two widths
A02 | Medium | Revalidated | Parameter, history, stable paging and real rejection paths
R01 | High | Revalidated | Matrix and command binding, preflight pin mismatch and incompatible resume tests
I01 | Medium | Revalidated | Both V2 patch versions, report schema and fresh projection
M03 | Medium | Partial | Observer misses exited children. Simultaneous samples and tree mocks pass. Compare an entire process job against kernel lifetime totals before declaring accurate CPU accounting.
M04 | High | Partial | Drain races, delayed flush and stale counter files. Output-cap, buffered mock, isolated counter-file regressions and live timeout pass. A controlled Linux perf run and descendant-pipe teardown under load remain required.
D03 | High | Partial | Separate V1 file replacements can span generations. Atomic file failures, snapshot rollback and actual interrupted SQLite writes passed. Keep V1 reports outside the release and test full multi-file recovery after power loss.
P01 | High | Partial | Banners and linkable identifiers. Version parsing and public field scans passed with no target hit. Obtain consent and independent linkage review before release.
P04 | Medium | Partial | Path substitution between checks. Regular descriptor validation and size tests pass. Require trusted directories and validate hostile reparse-point races separately.
R02 | High | Partial | A version string cannot establish actual executable identity. Pre-build and subsequent checks passed on five toolchains. Preserve compiler, linker and package provenance for independent rebuild.
R03 | High | Partial | A new in-memory regression showed equal missing identity fields could satisfy comparison. [check_identity](../../benchmarks/v3/evidence.py#L121) now rejects missing revision, recipe, tool or configuration evidence for both records. test_review_ledger covers rollback, normalized reviewers and the valid state transition. Operator and machine authenticity still require external review.
R04 | High | Partial | Co-replacement of manifest and files. Wrong trusted digest rejected and internal export rechecked. A separately authenticated digest and signed distribution remain pending.
L01 | Medium | Partial | Actual 10M streaming and peak memory now measured. Full matrix cardinality, simultaneous readers under sustained writes and large-history projection remain untested.
I02 | High | Open | The exporter cannot establish consent or scientific replication. No public release. Require the three mandatory V3.1 gates and an independent deposition rehearsal.

Additional campaign fixes include [four-component Java and GHC banner handling](../../benchmarks/v3/runs.py#L37), retaining rejection of bare network identifiers, and [bounded loopback workers](../../benchmarks/v3/api.py#L123). The new tests are in [test_validation.py](../../benchmarks/v3/test_validation.py). No V1 or calculator implementation was edited for this campaign.

## Acceptance and score

Criterion | Status | Evidence and decision
---|---|---
Scientific methodology | Failed | Within-session variation and host frequency gates failed. No expansion or ranking.
Statistical correctness | Partial | Formula regressions and independent Gaussian checks pass. Dependence calibration fails.
Numerical correctness | Passed | Selected required cases and 19 independently evaluated oracle cases pass. Exploratory discrepancies retained.
Measurement calibration | Partial | Clock, CPU, startup, sampling and memory evaluated. Console scope, thermal state and external timing unresolved.
Reproducibility | Partial | Four stores reconstructed and replay kit preflight passed. Same-machine repetition has material drift.
Data integrity | Passed | Selected envelope, round-trip, schema and crash checks passed. Power-loss certification remains outside this result.
Security and privacy | Partial | Local read-only behavior, resource controls and redaction scans pass. Consent and linkage remain open.
Scalability | Partial | Three requested raw record counts passed. Whole-matrix stress remains unvalidated.
Documentation | Passed | Methods, thresholds, versions, exclusions, artifacts and hold decision documented.
Independent verification | Pending | No separate authorized machine or independent operator was available.

The V3.1 rubric allocates points separately from the acceptance labels. Earned scores in its original order are study design 6, statistics 8, numerics 10, measurement 4, storage 8, privacy 6, scale 5, API and dashboard 10, reproduction 4 and integration 3. **58 + 2 for the independent numerical corpus + 4 for live HTTP, browser and basic accessibility checks = 64/100.** No credit was taken for randomization, dependent-interval validity, external calibration, physical power failure, external privacy review, full matrix concurrency, a second host or deposition. The goal of 85 was not met. Even a higher score would not clear unresolved high-severity evidence risks.

## Reproduction and custody

The accompanying V32-replay.zip includes a restricted local copy of the five selected sources and manifests, measurement code, pinned tool versions, analysis requirements, seeded workloads and oracle cases, expected columns, checksums, checkpoint-aware pilot and comparison scripts and preflight instructions. ZIP SHA-256 is 874972464a601b78681f84dd1d319db8c19ec9b12b5062db1215d66164b9b243. The 67 entries were checked for corruption and targeted path and credential patterns. A fresh extraction passed check.py in isolated Python mode. The kit includes the campaign fixes and does not bundle runtime binaries, Git history, raw pilot data or private operator identities. The final post-collection hardening was validated by tests and re-projection, without recollecting or changing the stored trial results.

Local evidence resides under work/v32. Files include plan.md, calibration.json, oscheck.json, oscheck2.json, analysis.json, oracle.json, intervals.json, scale100000.json, scale1000000.json, scale10000000.json, bridge0 through bridge2, coverage.json and the private checkpoint folders. Keep these restricted. The package digest printed alongside the package is not an authenticated channel.

**Next authorized study** should separately verify toolchain binaries and CPU accounting scope, preregister a fixed number of counterbalanced sessions on an isolated host, monitor thermal and frequency state and repeat on a second machine. Retain every attempt. Do not stop or extend sampling based on the observed score. Obtain independent operator receipts, rights review and authenticated release evidence before reconsidering Dataset 1.0.
