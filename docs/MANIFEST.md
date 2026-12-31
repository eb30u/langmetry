# Implementation Manifests

Every language implementation under `implementations/<slug>/` ships a `meta.json`
manifest describing what it is, how to build and run it, and which features it
supports. Manifests are validated against `spec/manifest.schema.json`
(JSON Schema draft 2020-12, schema version **1.0.0**).

## Schema v1.0.0 fields

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `schema_version` | string | yes | Must be `"1.0.0"`. |
| `language` | string | yes | Human-readable language name, e.g. `"Python"`. |
| `slug` | string | yes | Lowercase id matching `^[a-z0-9][a-z0-9._-]*$`; must match the directory name and be unique. |
| `implementation_version` | string | yes | Semver-ish version of the implementation, e.g. `"1.0.0"`. |
| `status` | enum | yes | One of `done`, `partial`, `todo`. |
| `source` | string | yes | Primary entry-point source file relative to the implementation directory; must exist. |
| `source_files` | string[] | yes | All source/build files belonging to the implementation; each must exist and include `source`. |
| `run` | command[] | yes | Ordered alternative run commands. The first available one is used. |
| `build` | command[] \| null | no | Ordered alternative build commands, or `null` when no build is needed. |
| `toolchain` | string[] | yes | Executables expected for building/running. |
| `supported` | enum[] | yes | Test-vector categories supported: `arithmetic`, `precedence`, `implicit`, `postfix`, `functions`, `trigonometry`, `constants`, `errors`, `ans`. |
| `features` | object | yes | Map of feature id → boolean. Only mark features the implementation actually supports. |
| `feature_tiers` | object | yes | `{ "mandatory": [...], "optional": [...] }` feature ids. Every id must exist in `features`, and no id may appear in both tiers. |
| `dependencies` | string[] | yes | Third-party dependencies; `[]` means standard library only. |
| `compiler` | object | yes | `{ "name": string, "version": string\|null, "kind": "compiler"\|"interpreter"\|"runtime" }`. Use `null` version when not pinned. |
| `license` | string | yes | License identifier, or `"unspecified"`. |
| `description` | string | yes | Short accurate description of the implementation. |
| `notes` | string | yes | Free-form notes; `""` when none. |
| `web` | object | yes | Playground/gallery adapter metadata (`browser`, `piston`, `tio`, `local`; each string or null). |

A **command** is a non-empty array of strings, e.g. `["node", "calc.js"]`.
`run` and `build` are arrays of alternative commands ordered by preference. For
cross-platform support, list the Linux/macOS command and the Windows command as
alternatives (for example `[["./calc"], ["calc.exe"]]`).

## Feature tiers

Feature ids are grouped into two tiers in `feature_tiers`:

- **mandatory** — required of every `done` implementation: `arithmetic`,
  `precedence`, `parentheses`, `implicit_multiplication`, `postfix_factorial`,
  `postfix_percent`, `modulo`, `constants`, `sqrt`, `factorial`,
  `degrees_radians`, `ans`, `error_handling`, `division_by_zero`,
  `syntax_errors`, `domain_errors`, `overflow_errors`.
- **optional** — capabilities that may or may not be implemented: `cbrt`,
  `abs`, `ln`, `log10`, `log2`, `exp`, `trig`, `inverse_trig`, `hyperbolic`,
  `inverse_hyperbolic`, `floor`, `ceil`, `round`, `complex_numbers`,
  `matrix_operations`, `unit_conversion`, `symbolic_math`,
  `arbitrary_precision`.

Rules enforced by the validator:

1. Every key in `features` has a boolean value and must appear in exactly one
   tier (mandatory or optional).
2. Every id listed in `feature_tiers` must exist as a key in `features`.
3. A manifest with `status: "done"` must set every mandatory feature to `true`.
4. Features outside the declared scope (e.g. `complex_numbers`) must be `false`
   rather than omitted or falsely claimed.

## Adding a manifest

1. Create `implementations/<slug>/` with your source (and build files, if any).
2. Add `implementations/<slug>/meta.json` with `schema_version: "1.0.0"` and
   every required field above.
3. Copy the standard `feature_tiers` object and fill in `features` accurately
   for your implementation.
4. List every source/build file in `source_files`; `source` must be one of them.
5. Provide `run` (and `build` if needed) with platform alternatives, Windows
   alternatives included where relevant.
6. Run the validator and test runner:

```powershell
py scripts/validate_manifests.py
py tools/run_tests.py --lang <slug> --no-gallery
```

## Validation

```powershell
py scripts/validate_manifests.py
```

The validator (`scripts/validate_manifests.py`, standard library only) checks
the schema file itself, then every `implementations/*/meta.json`: required
fields, types, enums, slug pattern and uniqueness, supported categories,
referenced `source` and `source_files` existence, `build`/`run` command shapes,
boolean feature values, feature-tier consistency, and compiler metadata. It
prints `[PASS]`/`[FAIL]` per manifest and exits non-zero if any error is found.
