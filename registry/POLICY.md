# Polycalc Registry Policy

This document defines how languages are classified, how registry statuses are
assigned, and how `registry/progress.json` is computed. It applies to
`registry/languages.json` (`schema_version` `1.0.0`).

## 1. Registry purpose

`registry/languages.json` is the single curated catalog of programming languages
tracked by Polycalc. It contains:

- **Implemented languages** — entries with `status: "implemented"` and an
  `implementation_path` pointing at `implementations/<slug>/`.
- **Catalog candidates** — entries with `status: "planned"` or
  `status: "awaiting_runtime"` and `implementation_path: null`. These are
  languages we intend to consider; they are not implemented and not verified.

The registry is curated by hand. The progress script merges implementations
found on disk, but it never invents registry entries from report data.

## 2. Classification

Every entry has a `classification` field. Allowed values:

| Value | Meaning | Counts as a distinct language toward the 1500 target? |
|---|---|---|
| `language` | A distinct programming language with its own syntax and semantics (or a widely recognized independent implementation language). | Yes |
| `esolang` | An esoteric programming language. Still a real, distinct language; tracked with this classification (and tag `esolang`) rather than hidden as a "toy". | Yes |
| `dialect` | A named variant of a parent language that shares its core semantics and usually its toolchain, e.g. Delphi (Object Pascal), QBasic (BASIC), VBA/VBScript (Visual Basic). Must carry `dialect_of` naming the parent entry/id. | No — tracked separately; see §2.1 |
| `runtime_variant` | An alternative runtime or restricted implementation of an existing language, e.g. MicroPython (Python), PyPy (Python). Must carry `dialect_of` naming the parent. | No |
| `transpiled_wrapper` | A thin adapter that claims a language but delegates evaluation to another language's implementation or runtime (for example a shell script that pipes input into `calc.py`, or a `.ts` file that is only a re-export of a JS implementation). | No |

### 2.1 Dialect policy

- A dialect is recorded only when it is deliberately tracked (for example a
  language family with distinct toolchains or historical importance). It must
  set `dialect_of` to the parent language.
- Dialects, runtime variants, and transpiled wrappers **do not advance the
  1500-language target** and are not counted as separate languages. In
  `progress.json` they still appear in the per-language list and in the raw
  entry counts (`discovered`, etc.), but the 1500-language goal is measured on
  distinct languages.
- A dialect may be promoted to `classification: "language"` only with a note
  explaining why it is independent (separate specification, incompatible
  semantics, or no shared parent implementation).

### 2.2 Transpiled languages vs transpiled wrappers

- A language that has its own source syntax and semantics and *compiles or
  transpiles* to another target is still a distinct `language` (for example
  TypeScript, CoffeeScript, Elm, PureScript, Haxe, Gleam). Document the target
  in `tags` (e.g. `transpiles-to-js`) and `notes`.
- A `transpiled_wrapper` is **not** a new language: it is an implementation that
  merely wraps, shells out to, embeds, or re-exports another implementation
  without writing the calculator logic in that language. Wrappers must be
  documented and never counted as a separate language or as a verified
  implementation of a new language.
- An implementation must contain real calculator logic written in the claimed
  language (or its standard prelude) to be `status: "implemented"`.

### 2.3 Exclusions

The following are not counted as programming languages in the registry:
build DSLs and task files (e.g. Makefile), markup and style languages (HTML,
CSS, Markdown), data formats (JSON, YAML, XML), configuration formats, and
library/framework names. Shell dialects that share one implementation family
are represented once (e.g. Bash, PowerShell, Windows Batch are separate
entries; `sh`/`dash` are not separate from Bash unless tracked as a dialect).

## 3. Status assignment

Registry `status` is independent from test/benchmark results. Allowed values:

- `implemented` — an implementation directory exists under
  `implementations/<slug>/` with a valid `meta.json`. Being implemented means
  code exists; it does **not** mean tests pass or benchmarks ran. Verification
  comes only from `benchmarks/results/correctness.json`.
- `awaiting_runtime` — a catalog candidate whose runtime/toolchain was not
  available (or not verified) on the Windows 11 reference host at curation
  time, or an implemented language whose correctness report says it is
  unavailable due to a missing toolchain. The language is blocked on
  environment setup, not on design.
- `planned` — a catalog candidate whose runtime is available on the reference
  host (or needs no separate install) but whose implementation has not been
  started.

Seed catalog statuses were assigned honestly from a one-time toolchain check on
the reference host; they are not claims that the language works. None of the
catalog candidates are marked `implemented` or verified. The progress script
never promotes a language to verified based on registry status.

When an implementation exists on disk but is missing from the registry, the
progress script merges it as `implemented` with a note (`registry_origin:
"discovered"`). Such entries should be added to `languages.json` by hand.

## 4. How `progress.json` counts are computed

`scripts/update_progress.py` is stdlib-only and deterministic apart from
`generated_at`. It reads:

1. `registry/languages.json`
2. `implementations/*/meta.json` (merged as implemented)
3. `benchmarks/results/correctness.json` if present
4. `benchmarks/results/latest.json` if present

If a report is missing, the corresponding fields are `null` (or `"unavailable"`
is not invented); nothing is fabricated. Report parsers are tolerant of list
or keyed-map layouts under `languages`, `results`, `entries`, etc., and match
languages by slug/id/name/alias.

Counts (all over the merged registry entries):

- `discovered` — total entries in the merged registry.
- `implemented` — entries with `registry_status == "implemented"`.
- `executable` — entries where correctness report has `runnable: true`, or
  benchmark report has a status other than `unavailable` (i.e. the language
  actually ran). `null` when no report speaks to it.
- `test_verified` — entries whose correctness status is `passed`. This is the
  only source of "verified".
- `benchmarked` — entries with a benchmark entry that has status `passed` or
  `partial`, or has partial metrics present without a failure/unavailable
  status.
- `failed` — entries with correctness status `failed` or benchmark status
  `failed`.
- `awaiting_runtime` — entries with registry status `awaiting_runtime`, or a
  correctness entry that is `unavailable` due to a toolchain/runtime problem
  (runnable false or toolchain/missing reason).
- `not_implemented` — entries with registry status other than `implemented`.
- `planned` — entries with registry status `planned`.
- `target_languages` — fixed goal, `1500`.
- `distinct_verified` counts unique implemented IDs passing tests with classification language or esolang. Discoveries missing a registry classification remain unclassified until reviewed.
- `coverage_percent` uses `distinct_verified / 1500 * 100`, rounded to 4 decimals. Entry totals still include variants.
- `coverage_percent_of_discovered` — `test_verified / discovered * 100`,
  rounded to 4 decimals (0 when `discovered` is 0).

Per-language fields: `id`, `name`, `classification`, `registry_status`,
`implementation_status` (from `meta.json` status, e.g. `done`; null if not
implemented), `executable` (true/false/null), `test_status`,
`tests_passed`, `tests_total`, `benchmark_status`, `notes`.

`--check` compares the stored `progress.json` with freshly computed output
while ignoring only `generated_at` (so a timestamp refresh alone is not
"stale", but any count, status, commit, or report change is). It exits `1` when
the file is missing, unreadable, or differs; `0` when up to date.

## Independent development milestones

Run `py -3.12 scripts/update_progress.py --milestones` to refresh milestones.json from the registry, metadata and existing local reports without running calculators. Implementation, execution evidence (null when unknown), correctness and a passed development benchmark are separate. Correctness may count toward development before benchmarking. Scientific validation and independent reproduction remain false because development reports cannot confer those approvals. Keep CPU-intensive development off an active benchmark host.


## V3.5 evidence

The historical reports stay untouched. A local pass from correctness-v35.json supersedes the matching development status only while the source list, hashes, manifest digest and suite minima match. The private transcripts remain in work/v35/evidence. Re-run the independent suite with `python tests/verify_v35.py SLUG` in a prepared environment. A failed process or assertion returns a nonzero exit code. The command creates a new local record without editing the registry.

The separate metrics-v35.json index lists Stable Stage A decisions and three evidence identifiers for each. The script checks source and metadata hashes before exposing them in metric_validated. This is a development milestone. Scientific approval and independent reproduction need separate review. Corrected diagnostic series remain visible in the beta without silently changing these flags.

[candidates.json](candidates.json) is a discovery queue. Candidate names, historical dates, group labels, links and documentation clues derive from [PLDB](https://pldb.io/readme.html). Summaries supply unverified word matches for paradigms, platforms and license names. These are research leads only. A PLDB appearance year may precede a public release. Blank fields and unassessed difficulty mark unfinished research. Local toolchains and tested platforms take precedence for the current correctness cohort. A matching slug alone is insufficient for admission. For example, the Algorand TEAL record cannot describe [Teal for Lua](https://teal-language.org/). Three assembly architectures are recorded separately. Objective-C++ and Reason require parent-language assessment, and the ambiguous request for Haml-independent languages creates no synthetic entry.
