# Polycalc Architecture

Polycalc is an engineering calculator implemented independently in many
programming languages, backed by one shared specification, one shared test
suite, and a reproducible benchmark platform. The long-term target is 1,500
languages; today 60 are implemented (`ada`, `autohotkey`, `autoit`, `awk`,
`c`, `civet`, `clojure`, `cobol`, `coffeescript`, `cpp`, `crystal`, `csharp`,
`d`, `dart`, `elixir`, `elm`, `erlang`, `fennel`, `fortran`, `freebasic`,
`fsharp`, `gleam`, `go`, `groovy`, `haskell`, `haxe`, `hy`, `j`, `janet`,
`java`, `javascript`, `jscript`, `julia`, `kotlin`, `livescript`, `lua`,
`neko`, `nim`, `odin`, `pascal`, `perl`, `php`, `powershell`, `prolog`,
`purescript`, `python`, `r`, `racket`, `raku`, `rescript`, `ruby`, `rust`,
`scala`, `tcl`, `typescript`, `v`, `vbnet`, `vbscript`, `wren`, `zig`).

## Principles

- **One contract, many implementations.** `spec/SPEC.md` plus
  `tests/vectors/*.json` define correctness. Every language is a standalone
  program; no implementation calls another.
- **Independent verification.** Expected values for randomized cases come from
  `benchmarks/runner/reference.py`, a high-precision `decimal`-based evaluator
  that shares no code with any implementation.
- **Measurements are evidence, not claims.** Every metric has an explicit
  status; missing metrics are reported as `unavailable`/`unsupported`, never
  invented.
- **Static site, separate execution.** The public playground is plain static
  files. It never executes code on the repository's own infrastructure.

## Directory layout

```
spec/SPEC.md                     Normative calculator + CLI + stdin protocol
implementations/<slug>/          Independent implementation + meta.json manifest
tests/vectors/*.json             135 static correctness vectors (9 categories)
tests/engine.py                  Correctness engine (static + randomized)
tests/random_cases.py            Deterministic randomized case generator
benchmarks/workloads/v1/         Versioned deterministic benchmark workloads
benchmarks/runner/reference.py   High-precision reference evaluator
benchmarks/runner/bench.py       Benchmark engine (JSON/CSV results)
benchmarks/runner/report.py      Report/ranking generator
benchmarks/results/              Generated results (correctness, latest, CSV)
registry/languages.json          Generated language registry
registry/POLICY.md               Classification policy for the registry
registry/progress.json           Generated progress snapshot
runtimes/policy.json             Versioned runtime isolation configuration
runtimes/README.md               What isolation is and is not enforced
runtimes/docker/Dockerfile       Optional container image for untrusted code
scripts/validate_manifests.py    Manifest schema validator
scripts/update_progress.py       Registry/progress generator
scripts/changed_languages.py     Detects languages touched by a change set
website/                         Static playground (calculator + source/output)
.github/workflows/               CI: validation, tests, correctness, bench, reports
docs/                            Architecture, decisions, limitations, methodology
```

## Components and data flow

```
                 +------------------------------+
                 |  spec/SPEC.md + tests/vectors|
                 +--------------+---------------+
                                | normative
     implementations/<slug>/    v
     (source + meta.json) --> validate_manifests.py
              |                         |
              | discovered              | schema valid
              v                         v
     +---------------------+   +----------------------+
     | tests/engine.py     |-->| benchmarks/results/  |
     | static + randomized |   | correctness.json     |
     | cases               |   +----------+-----------+
     +----------+----------+              |
                |                         | gallery data
                | compares against        v
                | reference.py     website/languages.js
                v                  website/languages.json
     +---------------------+
     | benchmarks/runner/  |<-- benchmarks/workloads/v1/
     | bench.py            |--> benchmarks/results/latest.json (+ CSV)
     +----------+----------+
                |
                v
     +---------------------+     +----------------------+
     | report.py           |---->| benchmarks/README.md |
     | rankings + reports  |     | rankings, per-lang   |
     +---------------------+     +----------------------+
                |
                v
     +---------------------+     +----------------------+
     | update_progress.py  |---->| registry/languages   |
     | (correctness +      |     | registry/progress    |
     |  results)           |     +----------------------+
     +---------------------+
```

### Correctness (`tests/engine.py`)

- Discovers `implementations/*/meta.json`.
- Runs the 135 static vectors, then deterministic randomized cases
  (`tests/random_cases.py`) checked against `reference.py`.
- Writes `benchmarks/results/correctness.json` and, unless `--no-gallery`, the
  playground data files `website/languages.js` and `website/languages.json`
  (including embedded source text so the site works from `file://`).

### Benchmarks (`benchmarks/runner/bench.py`)

- Uses versioned workloads in `benchmarks/workloads/v1/`.
- Measures cold startup, warm single-expression end-to-end time, batch
  throughput, build time, peak memory (psutil sampling), artifact/source
  size/LOC, and accuracy/coverage.
- Records raw samples plus aggregates, with explicit per-metric statuses:
  `passed`, `failed`, `unsupported`, `unavailable`, `timed_out`,
  `not_implemented`.
- Dev and official runs are separate modes; dev results are never labeled
  official.

### Reports and registry

- `report.py` combines benchmark results, correctness data, and registry state
  to produce `benchmarks/README.md`, rankings, and per-language reports.
- `scripts/update_progress.py` derives `registry/languages.json` and
  `registry/progress.json` from manifests and verified results, following
  `registry/POLICY.md`.

### CI (`.github/workflows/`)

- `validate` — manifest schema and repository checks.
- `test-changed` — correctness for languages touched by a PR.
- `correctness` — full correctness run.
- `benchmark-smoke` — short dev benchmark smoke test.
- `reports` — regenerates and checks reports/registry.
- `scheduled` — periodic full runs.

Shared CI runners are noisy; CI numbers are indicative only, not official
benchmark records.

## Adding a language

1. Create `implementations/<slug>/` with a source file implementing the CLI
   and stdin protocol in `spec/SPEC.md`.
2. Add `meta.json` (schema v1.0.0) declaring language, slug, version, status,
   source files, `run` alternatives, optional `build`, `toolchain`, supported
   categories, features, feature tiers, dependencies, compiler, license,
   description, notes, and optional web adapter identifiers.
3. Validate with `scripts/validate_manifests.py`.
4. Run `tests/engine.py --lang <slug>` and fix supported-category failures.
5. Run `bench.py --lang <slug> --mode dev` for local measurements.
6. Let reports/registry regenerate; do not hand-edit generated files.

Partial implementations are allowed: declare only the categories in
`supported` and set `status` accordingly. Unsupported categories are reported
as coverage gaps, not failures.

## Scaling toward 1,500 languages

- Flat `implementations/<slug>/` discovery with per-language manifests; no
  central hardcoded language list.
- Central Python engines (stdlib + psutil) instead of per-language scripts.
- Build/run commands live in manifests; Windows-specific `build.cmd` scripts
  are an implementation detail, not part of the engine.
- Workloads are versioned and generated deterministically, so adding languages
  does not change the workload definition.
- `scripts/changed_languages.py` limits PR test work to changed languages; full
  runs are scheduled.
- The registry and reports are generated from data files, so thousands of
  entries do not require manual upkeep. Website data is split into generated
  JS/JSON payloads; very large registries may later need pagination or
  per-language chunks (not implemented yet).

## Public playground vs benchmark execution

The website (`website/`) is static HTML/CSS/JS with no build step. Its
execution adapters (`website/runner.js`) send stdin-protocol sessions to
Piston, TIO, or an operator-supplied `local` API (`apiBase` in
`website/config.js`, `?api=` override, or localStorage). If no adapter is
configured or available, the page still shows source and coverage but does not
pretend to run the language. There is no shared JavaScript evaluator fallback.

Benchmark and correctness execution happens only in local/CI Python engines
that spawn each implementation as a subprocess with timeouts and a sanitized
environment (see `docs/SECURITY.md`). The website does not call the benchmark
engine, and the benchmark engine is not exposed as a public execution API.
