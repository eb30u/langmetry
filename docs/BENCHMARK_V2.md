# Polycalc implementation benchmarks v2

This opt-in engine compares **specific implementations, builds and runtime choices**. A comparison cannot establish an inherent speed of a language. The existing [v1 methodology](BENCHMARK_METHODOLOGY.md), runner, workloads, correctness snapshots, reports and scheduled jobs remain independent. Nothing runs on import. There is no model evaluation, shared score or AI data ingestion.

## Operations

Run from the repository root using the project environment and Python 3.12. Optional psutil enables process sampling and host controls. Optional Radon (Python) and cloc (other languages) provide static analysis. Use pinned versions and a dedicated, idle host for publication. Review manifests, toolchain wrappers and dependencies before running. Do not overlap runs, builds, updates or other benchmarks. No step changes OS power, affinity, priority or user processes.

The only infrastructure check needed during another benchmark is a synthetic unit test. It uses temporary fixtures, mocked processes and an explicit synthetic origin. With jsonschema installed it also validates an exported fixture.

~~~powershell
py -3.12 -B -m unittest benchmarks.v2.test_unit
~~~

**Future real runs only**. Each run prints an archive directory before the first job. Replace the example ID variables with directory basenames. Reports are a separate, read-only analysis of the checkpoints.

~~~powershell
py -3.12 -m benchmarks.v2 run --mode standard --languages python rust
py -3.12 -m benchmarks.v2 run --mode standard --languages python rust --resume $RunId
py -3.12 -m benchmarks.v2 report $RunId
py -3.12 -m benchmarks.v2 report $RunId --languages python rust --history $PreviousId --weights '{"warm_e2e_ms":1,"throughput":2}'
py -3.12 -m benchmarks.v2 run --mode custom --languages python rust --levels 1 5 6 7 8 --size 10000 --samples 30 --maximum 120 --precision 0.03 --warmup 4 --repeats 10 --timeout 90 --seed 1500
~~~

Use --all in place of --languages for sorted manifest discovery. --levels preserves the requested order. All modes allow the same overrides. --counters requests a separate Linux perf pass on L7. --profiles accepts a local JSON map as described below. A failed implementation remains in the archive. A completed command alone says nothing about eligibility. Review status in the report.

Mode | Warm launches | Batch repeats per level | Excluded warm-ups | Seconds per process | Levels | L7/L8 expressions
---|---:|---:|---:|---:|---|---:
smoke | 1 | 1 | 0 | 10 | 1 | 100
dev | 5 | 2 | 1 | 20 | 1,2,3,6,7 | 1,000
standard | 30 | 5 | 3 | 60 | 1–8 | 10,000
official | 60 | 10 | 5 | 120 | 1–8 | 100,000
stress | 50 | 10 | 5 | 600 | 7,8 | 1,000,000
custom | 10 | 3 | 2 | 30 | 1,7 | 1,000

## Design and preservation

- [CLI](../benchmarks/v2/__main__.py) freezes a plan with ordered slugs, manifests, file digests, profiles, policy, host, UTC time, Git revision, engine, plugins and workload metadata. Each implementation receives the same requested settings. Jobs run sequentially. A fixed order can confound drift with implementation differences. Repeat independently with reversed or randomized language order before drawing conclusions.
- [Workloads](../benchmarks/v2/workloads.py) supplies deterministic stdin/2.0 cases. [Adapters](../benchmarks/v2/adapters.py) reuse v1 command selection, sanitized environment rules, version probes and host inspection. [Collection](../benchmarks/v2/engine.py) separates verification, evidence and reduction. [Statistics](../benchmarks/v2/stats.py) needs only the standard library.
- [Storage](../benchmarks/v2/archive.py) writes under benchmarks/archive-v2/RUN_ID. plan.json and records/SLUG.json contain a payload and SHA-256 over sorted compact UTF-8 JSON. Each record binds to a plan digest. Checksums detect accidental changes and are not signatures. Treat archives as trusted local inputs. A writer holds an OS file lock on .writer. Updates use unique same-directory files, flush, fsync and atomic replacement. Use a local filesystem with lock and rename support. Different run IDs do not coordinate hardware access.
- Resume with the same selection, order, profile, switches, source files, policy, engine, workload and commit on the same host. Dynamic memory availability and current clock speed are re-observed. Complete records including failures are checked and skipped. Interrupted work restarts at the unfinished implementation. Corruption or incompatible identity stops resume. Recheck installed tools and caches manually between sessions. Start a fresh run to retry completed failures.
- [Reporting](../benchmarks/v2/report.py) requires all planned records. Each invocation gets exports/EXPORT_ID with report.json, report.csv, README.md, languages/SLUG.md and index.html written last. The [export schema](../benchmarks/v2/report.schema.json) describes the public JSON. The Python reader additionally checks workload digests, record binding, classifications, counts, timing and telemetry, verifies status consistency and recomputes aggregates from raw evidence. Never append to latest.json, legacy CSVs or registry snapshots. V1 continues to use its original reader. There is no automatic conversion of old measurements into v2 rankings.
- Preserve the full archive, source revision including uncommitted changes, matching vectors, Python environment and tool versions for audit. Source hashes alone cannot restore files. Use the matching checkout to read older archives. The archive is ignored by Git. Review paths, command arguments, host information and diagnostic text before publication. Publish only a completed export. The [site viewer](../website/benchmarks.html) opens report.json locally using browser APIs. It displays precomputed boards and does not authenticate a file. Never trust a submitted HTML report as validation.
- Execution keeps one implementation active. Batch input and bounded output scale with expression count. Collection persists each implementation separately. Report generation holds selected archives in memory including traces. For a large history, use a suitable host and limit the number of runs loaded together. No 1,500-language load test has been performed.

## Inputs and verification

Level | Contract
---|---
1 | Signed outcomes from basic arithmetic
2 | Precedence, explicit grouping and right-associative powers
3 | Roots, logs and trigonometry in radians
4 | Depth 32 and mixed nested evaluation
5 | Cancellation, exponent scaling, square root round trip, near-one reciprocal
6 | Division by zero, domain, malformed adjacency and unmatched deep input
7 | Seeded integer arithmetic mixed with L1–5 in a fixed repeated cycle
8 | Repeated precision, science and basic cases in a single process per repeat

L7 and L8 accept 100, 1,000, 10,000, 100,000 or 1,000,000 expressions. These are repeated pools and can benefit from caching. L8 controls length by work count, not by minimum elapsed hours. Use repeated independent runs for longer investigations. Input bytes and oracle pools have separate SHA-256 values. Changes to cases, order, generators or semantics require a new version. The default seed is 1500.

Every mode adds one pass each of seeded integer oracles, algebraic properties (x−x and x×1), malformed token fuzzing and the project's static vectors. Each nonempty spec case resets angle mode and ans via stdin directives. The empty expression uses a distinct CLI call expecting exit 1, empty stdout and the exact syntax error on stderr. Stdin expects exit 0, one line per expression, errors on stdout and empty stderr. These tests cover the selected protocol paths. They do not certify all CLI flag combinations, security or unbounded input safety.

The timer stops before decoding, hashing, matching or reducing outputs. Finite decimal results must satisfy |x−y| ≤ 10⁻⁹ max(1,|y|). Numeric oracles use declared vector values and predetermined or analytically generated expectations represented in Python numeric precision. Error labels match exactly. Missing or extra lines fail verification. Keep the output hash, counts and up to five mismatches per call. Raw timings, warm-ups, resource traces and per-repeat checks remain in JSON. Full stdout is not archived.

- Per-suite pass rate is passed / expected. Accuracy pools first passes across selected levels and auxiliary suites including the empty case, without repeating weights for timing repetitions. Large batches dominate this fraction. Read individual category results too. Spec compliance pools static cases and empty. Error handling is correct error labels / expected errors. Edge rate uses L6. Random, property and fuzz have separate pass rates.
- max_abs is max |x−y|. max_rel is max |x−y|/|y| excluding y=0. RMSE is √(Σ(x−y)²/n) over comparable finite numeric pairs. Missing numeric values still fail accuracy. Per-suite summaries use the first pass. All passes must verify for performance eligibility. Numeric stability is L5 maximum absolute deviation, a narrow sensitivity diagnostic.

## Measurement boundaries

Metric | Definition and limitations
---|---
cold_e2e_ms | First fresh single-expression process after preparation, from launch through exit and pipe drain. One observation. Tool probes may warm caches. No OS cache flush.
warm_e2e_ms | Same expression in fresh processes after first launch and configured warm-ups. Startup board uses this end-to-end measure.
first_response_ms | Launch through first flushed response in the separate interactive session, including initialization and I/O.
persistent_ms | Write, flush and wait for a complete response in that same process after first response and warm-ups. Raw ordered series exposes warm-up trends. A two-second line limit or shorter configured timeout detects buffering. Total session timeout also applies. Adjacent samples can be correlated. Do not attribute changes to JIT without runtime events.
Lk.e2e_ms and Lk.throughput | One fresh stdin process per repeat. Throughput = 1,000 × count / ms. Global throughput uses L7. perf_counter_ns includes process creation, thread setup, pipes, scheduling, monitoring and shutdown. No subtraction to infer pure computation.
user_ms and system_ms | Highest observed cumulative process-tree CPU times per L7 repeat. Short-lived children and final work may be missed.
cycles and instructions | Optional dedicated verified L7 invocation with perf stat, unscaled counts only when reported coverage is 100% for both events. No privileged changes. Missing permissions, unsupported hardware or ambiguous output leave these unavailable.
peak_rss, average_rss, private_peak | Maximum, arithmetic poll mean and maximum private bytes per L7 repeat. Sum across observed live tree at nominal 10 ms intervals with psutil. Shared pages may be double counted. Polls miss transient peaks. Private bytes require platform support. Missing repeats are not imputed.
idle_rss | One sample waiting for input after the initial response. This is a post-response snapshot.
growth_bytes and growth_per_expression | Last minus first sampled L8 RSS per repeat, also divided by requested expression count. Signed values include startup, GC and teardown effects. This does not measure allocation volume or prove a leak. Stability board orders smaller net change first.
clean_ms and incremental_ms | First manifest build in an input-only staging tree and unchanged second build in the same tree. External caches can persist. Commands and arguments include explicit optimization flags. Wrapper internals and compiler defaults require separate audit.
executable_bytes | On-disk length of a directly launched local build artifact. A system interpreter or VM is excluded.
core_bytes and core_nonblank | Total input bytes and nonblank physical lines for the declared core. Other source roles have separate file hashes, byte and line counts.
sloc and comment_ratio | Python tokenizer counts distinct physical token-bearing lines and full-line comments / nonblank lines. Docstrings count as code. Other languages require cloc recognition of every core file and use comment / (code + comment). Analyzer definitions differ. Compactness board uses core bytes.
complexity and maintainability | For a single Python source with Radon, maximum reported block cyclomatic complexity (straight-line baseline 1) and module maintainability index with multiline strings included. Keep analyzer version. Avoid cross-tool equivalence.
dependency_count, runtime_bytes, deployment_bytes | Unique explicitly enumerated dependency IDs, runtime file bytes and sum of disjoint application and runtime files in a complete declared bundle. No inference from system installations.

Missing data uses unavailable with a reason in metrics and null for absent metadata or undefined statistics. Standalone startup, parsing, evaluation, IPC, JIT compilation time, compiler-only overhead and allocated bytes per expression require dedicated instrumentation. Timing the entire CLI cannot identify those components.

## Profiles, isolation and extension

Example of the optional --profiles file format for a hypothetical bundled implementation. List only files that actually exist in the staged input or build. Omit incomplete inventories.

~~~json
{
  "example": {
    "group": "native",
    "roles": {"math.src": "core", "vendor.lib": "dependency", "tool.src": "compiler"},
    "generated_outputs": ["build/generated.src"],
    "dependencies": ["vendor-lib@1"],
    "deployment": {"application": ["calc.exe"], "runtime": ["vendor.lib"]}
  }
}
~~~

The primary manifest source, Gleam FFI and PureScript companion source are core by default. Fennel's bundled compiler is separate. Other declared files default to support. Override with core, compiler, dependency, generated or support roles. Roles add input files to staging. Generated outputs identify post-build files and must not overlap inputs. Check multi-file boundaries, compiled wrappers and completeness of bundles before publication. Empty dependency lists mean a reviewed absence of dependencies.

Groups are native, interpreted, jit, vm, transpiled and esoteric. Defaults describe selected execution strategies. They can overlap conceptually. Review the mapping in adapters.py or supply a profile. Unknowns remain separate. Registry esolangs use esoteric. The 1,500 goal counts unique, implemented, verified registry languages and esolangs. Raw entry counts retain dialects, runtime variants and wrappers. Unclassified discoveries await review.

The trusted adapter copies declared files to a private working tree, runs argv under the runtime policy allowlist and denylist, bounds each output stream at max(policy cap, 64 × batch count) bytes, and uses a watchdog with best-effort child-tree cleanup. Build timeout comes from runtimes/policy.json. This is working-directory isolation. External caches, inherited locations, network and detached descendants need OS controls. Use a disposable offline VM or container for untrusted implementations. Preinstall dependencies and audit wrappers. Never run hostile code directly.

To extend, register a numbered LEVELS factory accepting the seed and returning ordered (input, expectation) pairs. Register a trusted PLUGINS key with a versioned name and a (folder, record) callable returning a finite nonnegative scalar. Use a new engine version when changing semantics. Inject a runtime factory into measure implementing prepare, call and persistent, and counters if available. A platform port supplies host, snapshot and sample functions. Keep separate schema namespaces, storage, validators and comparison policies for any future benchmark domain. Only polycalc.language/2.0 is accepted.

## Statistics and publication rules

Statistics retain every sample. Mean is Σx/n, variance is Σ(x−mean)²/(n−1), SD its square root, CV = SD/|mean| when defined. Sort values and interpolate at (n−1)q for median/P50, P90, P95, P99 and P99.9. IQR = Q3−Q1 and MAD = median |x−median|. Outliers are original zero-based indices outside [Q1−1.5 IQR, Q3+1.5 IQR]. Report n, minimum and maximum. With one sample dispersion and interval are undefined. Tail estimates from small n are descriptive.

Mean CI95 uses mean ± t(0.975,n−1) SD/√n. It assumes independent observations with a suitable mean sampling distribution. Autocorrelation, run order and adaptive stopping weaken nominal coverage. Adaptive mode checks relative CI half-width against --precision after the warm sample minimum and then at multiples of five up to --maximum. The maximum defaults to the minimum. Only warm process launches adapt. Adaptive comparisons are descriptive. Engine 2.0.1 withholds warm adaptive and persistent mean intervals. Keep 2.0.0 archives separate when comparing results. The reader accepts both versions and recomputes statistics with the installed code. Resume requires matching engine identity.

The observed order carries no definitive ranks. For fixed independent process samples, Welch t = (mean₂−mean₁)/√(a+b), a=s₁²/n₁ and b=s₂²/n₂. Degrees of freedom = (a+b)² / (a²/(n₁−1)+b²/(n₂−1)). Two-sided tail probabilities use the regularized incomplete beta function. Require p < 0.05 and at least 2% absolute relative change versus the baseline. Missing variance information, zero combined variance or zero baseline cannot give a directional finding. Board comparisons versus the observed first use α = 0.05 / C(entries,2) in engine 2.0.1 to cover all potential leaders. Selection of that first entry and comparisons across boards remain exploratory. History compares adjacent supplied runs by UTC with matching hardware context, workloads, engine, policy, configuration, profile, group, available versions and arguments. History tests have no family-wide correction. Replicate a regression independently before acting. Persistent, fixed file sizes and accuracy are descriptive.

Host information includes OS, architecture, CPU model, cores and threads, RAM, affinity, clock resolution, hashed host name, available power plan or governor, virtualization probe where available and Git commit. Before and after each job log available RAM, system CPU utilization over 200 ms, frequency and supported CPU sensors. Flag load above 20%, observed frequency ratio above 1.15, or end-to-end/throughput CV above 20%. Boundary readings can miss intermediate interference. Firmware and virtualization can obscure frequency. No thermal or power adjustments occur.

Only measured records enter boards. Invalid structure stops export. Execution failures are excluded. Wrong answers exclude performance, with nonofficial completed incorrect records visible on accuracy only. Nonofficial results remain indicative. Official eligibility requires a commit, frequency and load readings, group and versions, at least 30 fixed warm samples, three warm-ups and five repeats, and no flagged conditions. Uncontrolled official records remain visible outside boards. Controlled denotes these checks only. Confirm dedicated hardware, thermal state, runtime flags, source provenance and external isolation independently.

Optional preference scores use the intersection of implementations with all requested board values. For each metric f=(x−min)/(max−min), or 0.5 when constant. Use f for throughput and accuracy and 1−f for lower-is-preferred metrics. Combine by Σ(weight × preference)/Σweight with positive finite weights. This depends on cohort and user preferences, ignores inferential uncertainty and cannot establish a universally best language.

