# Polycalc Benchmark V3.3 · operating guide

[V3.5 campaign report](VALIDATION_V35.md) � [Classification audit](CLASSIFICATION_V35.md) � [Metric gates](METRIC_VALIDATION.md) � [Local beta](../../datasets/v0.1-beta/README.md) � [Offline explorer](../../website/explorer.html)

This is an opt-in language research platform. The private collector, public projection and read-only service are separate processes. No automatic benchmark, CI trigger, public deployment or model evaluation is part of this change.

[V3.3 measurement validation](VALIDATION_V33.md) · [V3.2 experimental validation](VALIDATION_V32.md) · [V3.1 audit](AUDIT_V31.md) · [Data dictionary](DATA_DICTIONARY.md) · [Column schema](../../benchmarks/v3/schema.json) · [Methods and limitations](METHODS.md) · [Reproduction and evidence](REPRODUCTION.md) · [Dataset card](DATASET_CARD.md) · [Citation](../../CITATION.cff)

Engine 3.3.0 retains protocol 3.1 and store 310. It uses a deadline-based monitor and descriptive reporting for new observations. Keep legacy 3.1.0 batches in their own cohorts. Their checkpoints can still be imported. Use the matching original engine for resume, reproduction or manual promotion. Run new experiments in separate private directories. The five-language pilot failed its stability gate.

## Architecture and files

All paths in the first column are relative to benchmarks/v3 unless prefixed with a slash.

Component | Responsibility
---|---
__init__.py, __main__.py | Protocol identity and explicit commands
runs.py, matrix.example.json, requirements.lock | Trusted matrix, tool pins, environment and OCI capture, private atomic checkpoints and replay
science.py | Separate decimal cases, binary64 distance, thermal counter and timer diagnostics
analysis.py | Bootstrap, rank-based comparison, effect, Holm, power, distribution and change diagnostics
store.py, schema.json | SQLite migration, strict tables, relationships, transactions, typed block streaming
project.py | Validated v2/v3 evidence to public rows, run-scoped identifiers, field allowlist, cohorts and validation
evidence.py | Compatible comparison families and controlled review receipts
release.py | Snapshot quality, immutable version directories and six export formats
api.py, /website/research.html | Local GET service and research dashboard
test_unit.py, test_audit.py, test_dashboard.cjs | Isolated fixtures, HTTP/DOM doubles and statistical checks
/docs/v3/ | This guide, METHODS.md, DATA_DICTIONARY.md, REPRODUCTION.md, DATASET_CARD.md and zenodo.json
/CITATION.cff | Software citation template with repository URL

V3.1 also updates the V1 runner, oracle and reporting helpers and V2 collection, statistics and validation. See the audit for migration boundaries.

## Test boundary

Only run these lightweight infrastructure checks while other measurement work is active. The tests never dispatch a calculator command. The Python suite uses temporary directories, fake runtime calls, controlled clocks, synthetic data and a guard on subprocess spawning. The JS test runs with an in-memory DOM and fetch double. No browser or service startup is required.

~~~powershell
py -3.12 -B -m unittest benchmarks.v2.test_unit benchmarks.v3.test_unit benchmarks.v3.test_audit benchmarks.v3.test_validation
node benchmarks/v3/test_dashboard.cjs
~~~

The acceptance checks cover formulas, scope separation, calibration, synthetic post-collection hooks, ingestion, V1 inspection, V2 normalization, digest rejection, transaction rollback, schema mismatch, duplicate conflicts, eligibility, read-only SQL, filters, historical change, cross-cohort exclusion, redaction, checksummed fixtures and reading six formats. A temporary SQLite test exports 100,000 synthetic raw observations in 1,024-row blocks. The lazy cursor advertises 100,000,003 records and consumes only two 64-row blocks. It establishes incremental consumption only. The separate V3.2 campaign covered a five-language Windows pilot, live loopback service, headless browser and up to ten million isolated raw rows. No identity certification, repository upload or DOI issuance has occurred.

## Future execution and migration

Use a dedicated clean host when authorized to benchmark. Prepare an isolated Python 3.12 environment with the direct pins in requirements.lock, optional V2 analyzers and the requested toolchains. Use trusted manifests only. Review [V2 defaults](../BENCHMARK_V2.md) and the [matrix example](../../benchmarks/v3/matrix.example.json) first. The example targets Unix-style tool names. Select only installed variants, supply pins and adapt native artifact paths to the host (e.g. calc.exe on Windows). A matrix entry has a unique stable id, implementation directory slug in language, a kind of reference, idiomatic, optimized or experimental, optional compiler and runtime tokens, exact build/run argv arrays, optional pins and V2 profile. Use a new variant ID when the execution strategy changes. The V2 defaults apply to omitted commands. A compiler or runtime label must match the actual argv token. Do not put secrets in recipes.

The following are instructions for **future use**. Run from the project root in PowerShell. Set the variables to the intended local paths and private ID. A fresh V3 run does not write to V2. The CLI prints a private batch ID before measurement. Each variant checkpoint has one run ID in the public projection.

~~~powershell
$DB = 'benchmarks/data-v3/public.sqlite'
py -3.12 -m benchmarks.v3 init $DB
py -3.12 -m benchmarks.v3 run $TrustedRecipe
py -3.12 -m benchmarks.v3 manifest $PrivateRunId
py -3.12 -m benchmarks.v3 ingest $DB "benchmarks/archive-v3/$PrivateRunId"
py -3.12 -m benchmarks.v3 quality $DB
py -3.12 -m benchmarks.v3 serve $DB --port 8765
~~~

Open http://127.0.0.1:8765/ for the local dashboard. An initialized empty database yields an empty state. The static website also shows the offline state without a service. No sample dataset is bundled.

For migration, point ingest at an intact V2 **archive directory** containing plan.json and records, never at a generated HTML or flattened table. Use the matching V2 version and vectors. No source archive is rewritten. V2 rows retain their original engine 2.0.0 or 2.0.1, are marked unclassified for code style and cannot be upgraded to Verified by import. Unsupported arbitrary plugin fields are rejected to avoid public leakage. V1's unbound legacy summary has its own reader and remains separate. inspect-v1 reports schema, record count and checksum only. Keep using the V1 reporting tools for V1 comparisons.

~~~powershell
py -3.12 -m benchmarks.v3 inspect-v1 $LegacyJson
py -3.12 -m benchmarks.v3 ingest $DB $V2ArchiveDirectory
~~~

V3 has no in-place migration of previous experimental stores. The SQLite schema is initialized transactionally from an empty user_version 0 database to 310. For schema 300, preserve the old store and re-ingest original V2 or V3.0 checkpoints into a separate empty database. Legacy rows remain at most Development. Manual receipts require separate review. Unknown versions and conflicting columns fail closed. For future upgrades freeze the original database, implement a new numbered migration and validate a separate replay against the old archive before cutover.

### Scale and recovery

Keep private checkpoints in benchmarks/archive-v3 on a local volume supporting OS locks and same-volume atomic rename. The plan and each individual envelope must fit the 128 MiB reader cap. Collection processes one variant at a time. Ingestion validates the plan, then one record, computes per-metric arrays for that variant and commits with BEGIN IMMEDIATE. A later interruption preserves earlier commits. Re-ingest to resume. Identical checkpoints are skipped and conflicting digests fail. Do not merge measured and synthetic origins. Run-level completion is distinct from batch completion. Confirm all expected matrix entries before releasing.

The working set includes the batch plan and the largest individual checkpoint. Full JSON archives are not loaded as a collection. Public exports use fixed-size fetchmany blocks (default 4096) and write one columnar row group per block. The immutable release is assembled in a temporary sibling directory under a writer lock and exposed by rename. An interrupted export restarts from the transactional database. Allow space for all six representations and temporary indices. Long read transactions can delay writers. Quality scans and deep OFFSET pages may be expensive. The release service assumes the database is locally created by this software. Do not point the API or publisher at externally supplied SQLite files.

For multi-machine ingestion, assign each host a unique private batch, preserve its plan and transfer completed directories to a trusted coordinator. Use the same recipe on each host for independent runs and register parentage for replication. A coordinator ingests batches sequentially. The current implementation does not schedule workers, authenticate nodes or implement distributed locking. Future workers can partition the matrix into immutable batches and return validated envelopes. Keep SQLite and its lock on one machine. Native collectors rely on Python, platform probes and optional psutil. Windows, Linux, Darwin and FreeBSD have distinct system labels. AMD64, ARM64 and RISC-V are normalized. Missing platform support is explicit. Additional architecture labels require mapping in project.py and adapters for new sensors.

## Local API

All endpoints use GET under /api/v3/. The server binds to IPv4 loopback and opens SQLite with mode=ro and query_only. HTTP exposes no execution, review, write or upload path. The dashboard runs locally. Use trusted clients only. This service has no network authentication and must not be proxied onto a public network.

Route | Result
---|---
languages, implementations, runtimes, compilers, hardware, environments | Run-linked dimensions
benchmarks, metrics, reproducibility | Aliases of benchmark_runs, aggregated_metrics, validation
datasets, cohorts, catalog | Available batches, hardware/protocol conditions and metric names
history | Joined observations in one cohort. Specify cohort when more than one exists.
compare | Joined rows with required cohort filter, or a baseline family using baseline, others and metric
raw_samples, process_samples, resource_trace, numerical_accuracy | Raw values and diagnostic observations
Other declared table names | Direct table reads from the public column schema

Filter by exact returned column values. Use sort, direction (asc/desc), offset, limit (1–1000) and format (json, jsonl or csv). Page until an empty response for larger downloads. Comparisons against a baseline return Holm-adjusted family results in requested order. Sorting and column filters apply to ordinary table and joined endpoints.

~~~text
/api/v3/cohorts?direction=desc
/api/v3/history?cohort=COHORT&language=python&metric=warm_e2e_ms&sort=started
/api/v3/compare?cohort=COHORT&metric=throughput&limit=50
/api/v3/compare?baseline=RUN1&others=RUN2,RUN3&metric=warm_e2e_ms
/api/v3/raw_samples?run_id=RUN1&metric=warm_e2e_ms&sort=ordinal&format=csv
~~~

The dashboard selects among the latest 1,000 cohorts. Language, tool filters, history, Pareto and heatmap charts are scoped to the displayed page of up to 100 records. Histograms and the first L7 memory profile show blocks of 500 values. Use the API or SQLite for full-cohort inference. A Pareto point minimizes both warm latency and peak RSS among complete points shown. It is descriptive and can change with the selection.

## Publishing

~~~powershell
py -3.12 -m benchmarks.v3 review $DB $ProjectedRunId $PrivateReviewJson
py -3.12 -m benchmarks.v3 review $DB $ProjectedRunId $IndependentReviewJson --independent
py -3.12 -m benchmarks.v3 release $DB $ReleaseParent $NewVersionTag
py -3.12 -m benchmarks.v3 verify "$ReleaseParent/$NewVersionTag"
# Add --manifest-sha256 with an independently trusted digest of checksums.json for origin checking.
~~~

Choose an unused vMAJOR.MINOR.PATCH tag. Reviews require external evidence as specified in REPRODUCTION.md. Publication never implicitly promotes records. Invalid and developmental records remain visible for audit. Release refuses empty or synthetic-only databases. It generates the [card](DATASET_CARD.md) with a Hugging Face configuration per Parquet table, dictionary, research and reproduction guides, schema, quality report, release metadata, citation, closed-access Zenodo template and a file digest index. Before distribution require an independent privacy review, licensing and author confirmation, a clean machine reproduction, and retention of the manifest digest outside the release. Checksums detect changes relative to that trusted digest. They do not authenticate the depositor. Release writes local files only.

## Operational acceptance after the active benchmark

1. Verify that the current work is complete before starting another run. Use separate working trees, temporary profiles, a dedicated offline VM where required and an idle, documented host.
2. Recheck the synthetic suites and dependencies. Validate one known interpreted and one native variant in a private smoke batch. Manually examine flags, pins, payload hash, stderr handling, buffering and cleanup.
3. Verify clean/incremental builds, clock overhead against an independent timing reference, sampled memory against OS accounting, sensor permissions and process-tree behavior. Exercise timeout and recovery with disposable fixtures only.
4. Repeat fixed-size preregistered standard batches with counterbalanced ordering and independently chosen practical thresholds. Compare nightly history, examine distribution shifts and inspect numerical discrepancies against an independent oracle.
5. Test separate Windows, Linux, macOS and FreeBSD machines where available and x86-64, ARM64 and RISC-V. Reproduce independently and document platform differences. Confirm incompatible cohorts cannot be ranked together.
6. Increase matrix and dataset size progressively on isolated hardware. Measure peak collector and exporter memory, disk requirements, lock contention and interruption recovery before any hundred-million-row claim.
7. Start the read-only service privately, inspect the dashboard and downloaded selections, validate release formats with external readers, reconcile row counts and review publication metadata. Only then consider external deposit.

