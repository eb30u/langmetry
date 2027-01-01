# V3.6 Static Implementation Characteristics (D04 / D04P)

- **Mission:** D04 + D04P packaging (BRIEF section 14).
- **Status:** PASS — portable offline collector, synthetic-fixture tests, and sanitized local output verified.
- **Owned files:** `tools/v36/static_metrics.py`, `tests/v36/test_static_metrics.py`, `docs/v36/STATIC_METRICS.md`, plus local evidence under `work/v36/D04P/`. No frozen dataset, registry, implementation or other worker file was modified.
- **Data boundary:** Baseline-only descriptive characteristics of particular implementations; **not** benchmark observations, correctness evidence, or intrinsic language rankings. The tool never assigns or changes dataset `validation_status`.

## 1. Public-release / rights gate (why no derived JSON is checked into `docs/`)

The repository has **no project-wide license grant**, and both frozen dataset cards describe the data as `LOCAL ONLY - PENDING RIGHTS AND USER RELEASE AUTHORIZATION` (see `docs/v36/LICENSING.md`). Rights to redistribute derived per-implementation metrics are therefore **not clear**. In accordance with the packaging constraint:

- `docs/v36/data/static_metrics.json` is **intentionally not populated** with derived metrics.
- The generated sanitized derived JSON remains local at `work/v36/D04P/static_metrics.sanitized.local.json` (and the stricter manifest-validated copy `work/v36/D04P/static_metrics.sanitized.manifest.local.json`).
- The generator (`tools/v36/static_metrics.py`) is supplied so the owner can regenerate the sanitized JSON after an explicit rights/release decision. No source files or restricted datasets are copied into `docs/`.

## 2. Portable collector

`tools/v36/static_metrics.py` is standard-library-only at import; **optional** Pygments is used only if already installed. It accepts an explicit source root and explicit baseline input; no default local checkout path is assumed.

```text
python tools/v36/static_metrics.py \
  --source-root <dir containing implementations/<language>/> \
  --baseline <implementations.jsonl or baseline_manifest.json> \
  --output <sanitized-output.json> \
  [--baseline-label <non-sensitive label>] \
  [--disable-pygments]
```

The source root must contain `implementations/<language>/meta.json` and the declared files. The baseline is one of:

1. **`implementations_jsonl`** — frozen `v0.2-beta`-style `implementations.jsonl`. For each record the collector validates `meta.json` SHA-256, primary source SHA-256, declared `source_files` list equality, primary byte length (`main_source_bytes` / `core_bytes`), every declared file exists, and total declared bytes equal `source_total_bytes`. Per-support-file hashes are not present in this baseline format (only total bytes can be checked).
2. **`baseline_manifest_json`** — manifest with per-implementation `meta`, `primary` and `support_files` entries carrying relative `path`, `bytes`, `sha256`, plus `support_bytes` / `total_bytes`. Every declared file (including support/wrapper files) is hash-validated. The D04 frozen baseline manifest is a compatible input.

**Fail-closed behavior:** any missing file, hash mismatch, manifest/total mismatch, unsafe relative path or malformed meta makes that record `validation_failed`; all its metric values are `null` with explicit reasons, and the CLI exits nonzero (`1`). A valid full run exits `0`. Fatal baseline/source-root/IO errors exit `2`. On validation failure the sanitized diagnostic JSON is still written with nulls (never partial/unvalidated metrics).

## 3. Metrics and exact analyzer versions

| Metric | Analyzer / method | Version recording |
|---|---|---|
| Source bytes | Exact byte length of declared primary source | Universal stdlib, no external analyzer |
| Physical source lines | `bytes.splitlines()` split on CRLF/LF/CR; trailing EOL adds no line | Universal stdlib |
| Nonblank source lines | Physical lines where `bytes.strip()` nonempty | Universal stdlib |
| Non-comment source lines | Python: CPython stdlib `tokenize` code-token lines; other languages: verified per-language Pygments lexer lines containing a non-whitespace, non-comment token | `CPython <exact platform.python_version()> stdlib tokenize` / `Pygments <exact __version__> (<lexer name>, alias=<alias>)` |
| Token counts | Python: CPython `tokenize` non-layout/non-comment tokens; other languages: Pygments lexical tokens excluding whitespace/text and comments. Lexical only, not grammar tokens | Same exact analyzer version strings per row |
| Dependency counts | Unique manifest-declared `meta.json` `dependencies[]`; no source import scan | Manifest-declared |
| Wrapper/support overhead | Declared `meta.json` `source_files` excluding primary: count, bytes, support/core ratio (manifest upper bound) | Manifest-declared |
| Parser structure | Python only: CPython `ast` node/statement/function/class/top-level/max-depth summary | `CPython <exact version> stdlib ast` |
| Cyclomatic complexity | Python only: local documented AST decision-point analyzer v1 (`experimental_local_analyzer`; not Radon-equivalent, not cross-language comparable) | Local analyzer name; no third-party formula |

The Pygments lexer map is an explicit slug-to-`(alias, expected lexer name)` table in `tools/v36/static_metrics.py`; ambiguous extensions are never guessed, and lexer identity is checked against the expected name. Pygments is **not bundled, installed or downloaded**. If Pygments is absent, disabled (`--disable-pygments`), lacks a determinable version, or has no verified lexer entry for a language, lexical values are `null` with status `unavailable` and an explicit reason. If a lexer emits any `Error` token, counts are `null` with status `unavailable_lexer_errors` (provisional diagnostic counts are labelled diagnostic and not published as valid values).

Radon, cloc and lizard are not used/bundled. No universal regex comment stripper or cross-language complexity formula is applied.

### Exact versions recorded in the local reference run

- CPython `3.10.6` (`python_implementation: CPython`)
- Optional Pygments `2.20.0` (status `available`)

If the optional Pygments version differs or is absent on another host, `environment.pygments_version` / `analyzers.pygments.version` record that exact state (or `null`) and lexical availability follows it; core byte/line/dependency/wrapper metrics remain portable and stdlib-only.

## 4. Output data contract (sanitized, baseline-only, null-aware)

The output is byte-deterministic for the same source snapshot, baseline, Python and optional Pygments version: no timestamp, no randomness. Top-level fields:

- `schema_version`, `tool`, `tool_version`, `analyzer_id`
- `baseline_only: true`, `assigns_benchmark_validation_status: false`, `offline: true`, `no_timing: true`, `no_toolchain_execution: true`
- `data_class: "baseline_only_static_characteristics_not_benchmark_observations"`
- `baseline`: `label` (basename/sanitized), `format`, `sha256` of baseline bytes, `records`, `validated_records`, `failed_records`, `per_file_support_hashes_validated`, optional safe `upstream_baseline_ref`
- `environment`: exact `python_version`, `python_implementation`, `pygments_version` (or `null`), `pygments_status`
- `analyzers`: exact analyzer availability/versions and intended use
- `methodology`, `limitations`, `summary`, `implementations[]`

Each implementation row contains `language`, `validation` (`status`, relative-path-only `errors`), `baseline_provenance` (expected meta/source SHA-256, validation booleans, whether per-file support hashes were validated), `source` (primary relative path and byte/line counts), `non_comment_source_lines`, `token_count`, `dependency_count`, `wrapper_overhead`, `parser_structure`, and `cyclomatic_complexity`. Every metric entry has `value`, `status`, `analyzer` where applicable, and `reason`; unavailable values are JSON `null`, never invented.

**Sanitization:** output includes only repository/implementation-relative paths; it never includes the source-root or baseline input path, Python executable path, username, hostname, OS build, local checkout path, or timestamps. `--baseline-label` is reduced to a safe basename/string, and manifest `baseline_ref` is retained only if it is a short safe identifier/hash. Tests assert that temporary/local paths do not appear in output.

## 5. Limitations

- Metrics describe the particular baseline implementations, not language quality/superiority, and are not benchmark observations or validation-status changes.
- Non-comment-line and token metrics are available only for Python plus languages with a verified available lexer (local reference baseline: 70/102 available; 22 without a verified lexer entry and 10 with Pygments `Error` tokens remain `null`).
- Pygments token counts are lexical-only, version-dependent, and not exact grammar-token counts across languages.
- Parser structure and cyclomatic complexity are Python-only; the local cyclomatic analyzer is experimental and not Radon-equivalent.
- Dependency count is manifest-declared only; no transitive/import/OS dependency resolution. Wrapper overhead is a manifest-declared upper bound including launchers/build config/generated/vendored support, not semantic wrapper code.
- Baseline JSONL validation can hash meta/primary files and validate support totals only; use a baseline manifest for per-support-file hash validation.
- No builds, execution, timing, toolchain probes, calculators, REBOL, WSL, Bash, downloads, installs or network access are performed by the collector or tests.

## 6. Local reference baseline run (D04P evidence, not published data)

Command used from the repository root (explicit paths, output sanitized):

```text
python tools/v36/static_metrics.py --source-root work/v36/D04/frozen_baseline --baseline datasets/v0.2-beta/jsonl/implementations.jsonl --baseline-label v0.2-beta-frozen-baseline --output work/v36/D04P/static_metrics.sanitized.local.json
```

Result: `102/102` records valid, `0` failed, exit `0`; baseline SHA-256 `68d283576e54130ce55b3bc780ae3635623a5a0afb1bf4e7626ad3b749356c45`. Local sanitized output SHA-256 `c65ba79ed2f373da19cfff097b1331361ed02c39a3f34a00fbbe35c1065e69c6`. Summary: 102 valid; 1,914,833 source bytes; 69,731 physical lines (63,963 nonblank); 70/102 non-comment-line and token counts; 102/102 manifest dependency counts (nonzero for `elm`, `gleam`, `purescript`); 37 implementations with declared wrapper/support overhead (406,650 support bytes); 1/102 Python parser structure and cyclomatic complexity. Manifest-baseline run against `work/v36/D04/frozen_baseline/baseline_manifest.json` also validated `102/102` with per-file support hash validation enabled and no private/local path tokens in output.

Evidence/logs (repo-relative, local): `work/v36/D04P/static_metrics.sanitized.local.json`, `work/v36/D04P/static_metrics.sanitized.manifest.local.json`, `work/v36/D04P/collect_sanitized.log`, `work/v36/D04P/collect_sanitized_manifest.log`, `work/v36/D04P/tdd_red.log`, `work/v36/D04P/tdd_green.log`, `work/v36/D04P/parity_check.json`.

## 7. Tests

`tests/v36/test_static_metrics.py` uses only synthetic temporary fixtures and a deterministic fake lexer backend (no real sources/toolchains/network/subprocess). Run:

```text
python -m unittest tests.v36.test_static_metrics -v
```

The 10 tests cover: clean Python fixture metrics/provenance/sanitization; supported non-Python lexer with exact optional version; unsupported lexer returning null without invoking backend; missing optional Pygments preserving core metrics with null lexical values; lexer `Error` tokens yielding null counts with diagnostics; missing meta/source fail-closed; mismatched source hash and declared support total fail-closed; baseline manifest per-file support hash validation; byte-reproducible CLI output/exit codes and nonzero invalid exit; `--disable-pygments` exact unavailable-version recording. TDD red (missing module) and green (10/10 OK) logs are saved under `work/v36/D04P/`.
