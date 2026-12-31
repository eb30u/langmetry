# V3 data dictionary

SQLite schema 340 and the read-only 310 predecessor use STRICT tables. All tables are run-scoped. A run means one implementation variant in a batch. Each row has a deterministic SHA-256 measurement_id primary key and a run_id pointing to benchmark_runs.run_id (unique). For dimensions shared across observations, deduplicate by language, variant, tool and version, or fingerprint as appropriate. Never sum dimension rows to count languages. Join raw_samples and measurement_uncertainty to aggregated_metrics by aggregate_id = measurement_id with matching run_id and metric. The schema enforces this composite link. Match workloads and correctness_results on (run_id, workload). Warm, cold, empty and persistent are protocol phases with fixed expressions described in the methodology. The same raw observation can contribute to multiple metrics. Do not pool aliases.

Each release supplies schema.json with every column and storage type. INTEGER maps to signed int64, REAL to binary64 and TEXT to UTF-8. CSV has a header and blank nulls. Other formats use native null. Zero is observed. Unavailable metrics have n=0, status=unavailable and null estimates. UTC dates are ISO 8601. Hashes are SHA-256 over sorted compact UTF-8 JSON unless a file or byte hash is specified. Opaque IDs support linkage, not authentication. Ordinals start at zero.

Table | Grain and interpretation
---|---
benchmark_runs | One per variant observation. batch hashes protocol and private run ID. run_id hashes batch and variant key. started is the batch start and finished the variant checkpoint. parent is the originating public batch for reproduction. evidence_hash binds the private plan digest, key, raw record and finish time. cohort defines compatibility.
languages | Registry slug or hashed alias for unlisted implementations, with classification. Only language and esolang classifications advance the curated target.
implementations | Hashed variant ID, implementation style and execution group, implementation version, core source inventory digest and variant recipe digest.
runtimes, compilers | Observed version parsed from the probe, tool ID, integer pin-match indicator. No executable path. flags contains selected optimization switches as JSON. flags_hash covers all build arguments.
hardware | Fingerprint of CPU model and hardware characteristics excluding host name. Physical cores, logical threads and total bytes. Identical hardware is not proof of a distinct machine.
environments | System and OS release, benchmark config and dependency versions as JSON, policy, power and affinity digests, optional declared image digest. Before/after CPU load in percent, frequency in MHz, supported temperature in Celsius. Clock diagnostics in ns. Throttled is a counter-increase indicator.
workloads | Ordered payload byte checksum, oracle-pool digest, expression count and version per suite.
raw_samples | One reduced input value per metric and ordinal with explicit unit. Includes scalar measurements.
process_samples | Per-phase elapsed milliseconds, including excluded warm-up and interactive response observations. Included indicates a scheduled measurement phase, not correctness. Check verified and run validity separately.
aggregated_metrics | One metric summary per run with observed n, mean, median, min/max, interpolated P95/P99, raw MAD, dimensionless CV, skew and stability. split_index is the first index in the candidate second segment. converged is a heuristic integer flag for persistent samples.
measurement_uncertainty | Legacy Student and bootstrap mean intervals in the corresponding unit (both null for engine 3.3.0), Tukey outlier count and optional polling completeness. max_poll_gap_ms excludes launch and tail gaps and cannot bound missed memory.
correctness_results | Per workload and repeat counts, protocol flag and stdout byte hash. max_abs and RMSE are in calculator units. max_rel is dimensionless. Error cases compare labels. Full stderr and example failures remain private.
resource_trace | Per workload, repeat and poll. Elapsed and cumulative tree CPU times in ms, RSS and optional private memory in bytes.
source_metrics | Per declared or generated file with content digest, role, bytes and physical nonblank lines. No filenames. Analyzer summaries are in aggregated_metrics.
build_metrics | Clean or unchanged second build wall time in ms and binary success indicator.
failures | Coded collection, execution, output or numerical failures, without private text.
numerical_accuracy | One untimed diagnostic per case. Decimal strings preserve reference, observed value, absolute and relative errors. ULP integer string counts representable binary64 steps. Scope separates required and exploratory. Null passed indicates no contract verdict.
validation | Eight layer results per run, with pass, fail or pending and evidence reference.
reproductions | Manual review receipts. baseline is the reviewed replica run ID for an independent check. Reviewer and external assessment are referenced by digests.

A provenance lookup for one raw sample can use

~~~sql
SELECT s.*, a.method, b.*, h.fingerprint, e.config, r.version AS runtime_version,
       c.version AS compiler_version, c.flags
FROM raw_samples s JOIN aggregated_metrics a ON s.aggregate_id=a.measurement_id
JOIN benchmark_runs b ON s.run_id=b.run_id
JOIN hardware h ON h.run_id=b.run_id JOIN environments e ON e.run_id=b.run_id
JOIN runtimes r ON r.run_id=b.run_id JOIN compilers c ON c.run_id=b.run_id
WHERE s.measurement_id=?;
~~~


## Schema 340 additions

- measurement_passes gives distinct performance, resource and optional profile IDs under the shared run_id. Match successful tree-poll metrics to resource and process or pipe-roundtrip metrics to performance. Calibration references hash the local campaign file. Observer CPU is parent process time including I/O. Missing costs and unsupported confidence intervals stay null.
- resource_components divides each resource_trace poll into root, console and children by run_id, workload, ordinal and poll. The same scan_ms repeats on all components. Do not add it across components.
- observer_cost records parent CPU ms and post-call RSS bytes per resource invocation. It is excluded from target RSS.
- Historical rows have no split pass records. Open schema 310 read-only or re-ingest original envelopes into a new 340 database. Keep the original immutable.
