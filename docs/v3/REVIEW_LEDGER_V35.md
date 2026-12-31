# V3.5 Review Ledger (post-handoff reconciliation)

This ledger records the reconciliation of open review items at the V3.5 handoff.
It does not create a new protocol version and does not change the frozen
validation policy (3.5.0).

## 1. Forth independent review

- The automated review attempt in `work/v35/qa_forth.out` timed out for both
  configured models and failed during cleanup with a WinError 32 on the
  temporary job folder. It produced no review verdict; the folder is preserved.
- Independent manual review was performed by the coordinator against the
  accepted source (`implementations/forth/calc.fs`) in the WSL gforth 0.7.3
  overlay used by its evidence.
- Result: **pass, no code change required**. The existing V3.5 transcript was
  rescored by `tests/verify_v35.py --audit` (1159 checks, 0 failures).
  Additional adversarial checks passed:
  - CLI and stdin modes: LF and CRLF streams, blank-line termination, EOF
    without trailing newline, `#deg`/`#rad`/`#ans` directives, invalid
    directive state preservation (`#deg 1+`, `#ans 5 1+`, `#ans abc`).
  - Arithmetic edges: `--ans -00`, `0^0`, `0^-1`, `(-2)^0.5`,
    `(-1.0001)^10001`, `171!`/`170!`, `exp(1000)`, `sqrt(-1)`,
    `1/0`, `5 mod 0`, `5.5 mod -2`, `-5.5 mod 2`, and degree tangent poles
    (finite values matching the Python reference; the extra Pike pole-domain
    check is Pike-specific).
  - Token boundaries: `2epi` and `2esin(1)` return `Error: syntax`, matching
    the reference lexer's greedy identifier rule (open interpretation in the
    handoff, preserved as normative behavior).

## 2. Icon draft vs accepted source

- Draft: `work/v35/icon/calc.icn` (SHA-256 prefix `0f1df7af`).
- Accepted before reconciliation: `implementations/icon/calc.icn`
  (SHA-256 `c3181f9e15fd5ad8352d94b8fd6ed7f232375e29fe4df20a8102032259802896`).
- Findings on the draft:
  - It does not compile with the accepted Icon toolchain (`icont`):
    `&precision` is reported as an invalid keyword.
  - Its `exp_val` threshold change (`-744.4400719214`) would regress
    subnormal exponentials such as `exp(-745)` and `exp(-744.5)` (correctly
    returning the minimum subnormal with the accepted threshold).
  - Its `safe_mod` rewrite still returns `0` for large-quotient remainders
    (for example `1e308 mod 3`) because of the early `|q| >= 2^52` return.
- Decision: **draft rejected**; it remains only as a historical file under
  `work/v35/icon/`.
- Provable accepted-code bug fixed: the accepted decimal parser relied on
  Icon's `real()` for subnormal literals, but Icon's `real()` underflows to
  `0.0` for exponents around `-324`, and Icon treats `0.0` as a true condition
  (`if r := real(canon)` returned `0` early). `parse_decimal_literal` now falls
  back to a scaled parse (`mantissa * 1e-308 * 10^(e10+308)`) when the
  canonical `real()` result is zero, so `5e-324`, `4.9e-324`, `1e-323`,
  `1e-320`, and `3e-324` produce the correctly rounded binary64 values while
  values below half the minimum subnormal (`1e-324`, `2e-324`, `9e-325`) still
  yield `0`.
- New accepted SHA-256:
  `f412fdab5c111ad3756080ff7af75efc47d48919a7859e8bc9f7f85aa0a66874`.
- Verification: `tests/verify_v35.py icon` was re-run in the WSL overlay:
  1159 checks, 0 failures. The new transcript is recorded in
  `registry/correctness-v35.json`; the previous evidence directory is retained
  for history.
- Known limitation retained: Icon's built-in `real()` is not correctly rounded
  at extreme exponents (for example `real("1.0e308")` differs from the exact
  binary64 value by a few ULP). This affects `mod` on operands near the
  overflow limit, where the result is discontinuous in the input ULP. The
  accepted implementation keeps the runtime's decimal parser for normal
  numbers; full correctly-rounded decimal conversion was not adopted because
  it is outside the minimal-fix scope and the draft does not provide it.

## 3. Remaining QA review dispositions

| Language | Review finding | Final disposition |
|---|---|---|
| Fish | `--ans -00` / `0^ans` misclassified zero | Fixed in accepted code; dedicated regression in `tests/verify_v35.py`. |
| Pike | Degree tangent poles (`tan(90)`, `tan(-270)`) returned huge finite values | Fixed to `Error: domain`; dedicated regression in `tests/verify_v35.py`. |
| Nickle | `(-1.0001)^10001` reported overflow | Fixed with log-magnitude/parity handling; dedicated regression in `tests/verify_v35.py`. |
| Ring | Subnormal literals `1e-309`, `5e-324` lost | Fixed with bounded scaling; dedicated regression in `tests/verify_v35.py`. |
| Fantom | Failed malformed directive mutated mode/`ans` | Fixed to validate before mutating state; dedicated regression in `tests/verify_v35.py`. |
| Icon | `2epi` / `2esin(1)` reported syntax | Open interpretation; matches the reference lexer's greedy identifier rule. No change. |
| Umka | `2e` accepted as `2*e` instead of syntax | Reviewer proposal rejected against the contract (exponent only with digits; bare `e` is Euler's constant via implicit multiplication). No change. |
| Rebol | Blank line in stdin stops processing | Reviewer proposal rejected against the contract (blank line terminates stdin mode). No change. |

## 4. Source-hash consistency

After the Icon update, all 30 `registry/correctness-v35.json` entries match
the current `meta.json` and source-file SHA-256 digests on disk.
`tests/verify_v35.py --audit` reports 30 passing transcripts rescored,
34,775 checks, exit 0. `scripts/validate_manifests.py` reports 90 valid
manifests. No other accepted implementation source was changed.

## 5. Registry identity merge: ALGOL

`registry/languages.json` already carries the canonical implemented/candidate
identity `algol` (aliases `algol 68`, `algol68`, runtime `algol68g`). The
duplicate discovery row in `registry/candidates.json` used slug `algol-68`;
it was merged to slug `algol` so the upcoming ALGOL 68 work uses one stable
ID. The registry entry notes the merge.

## 6. Expansion from 88 to 100 distinct verified languages

Added 12 qualifying (`classification` in `language`/`esolang`, non-dialect)
implementations, each passing the unchanged V3.5 suite (`136` static + `1000`
deterministic randomized + `23` special checks; 1159 per standard transcript)
with no registry or test-suite relaxations:

| Slug | Language | Toolchain / environment | Notes on bridge boundary |
|---|---|---|---|
| gorillascript | GorillaScript 0.9.10 | Node.js | compiled to JS |
| angelscript | AngelScript 2.39.0 | C++ SDK host + static lib | script code in `calc.as` |
| octave | GNU Octave 11.3.0 | `octave-cli` (Windows) | source in Octave |
| objective-c | Objective-C (GNU runtime) | `gcc -x objective-c` (WSL overlay) | Objective-C classes + scalar libc/libm |
| algol | ALGOL 68 | Algol 68 Genie 3.1.2 (WSL overlay) | canonical slug `algol`; `run.py` bridges exit status and EOF newline handling; no language-level exit-status procedure in a68g |
| arturo | Arturo 0.11.1 | `arturo.exe` (Windows) | `run.py` routes panic output to stderr |
| factor | Factor 0.102 | `factor.exe -q` (Windows) | `run.py` forwards process I/O |
| oberon | Oberon (Oberon-07) | OBNC 0.17.2 + bundled TinyCC (Windows) | build-script fix to replace draft non-OBNC `LOOP`/`EXIT` constructs and invalid `CASE` `ELSE` with `WHILE`/`done` blocks before verification |
| red | Red 0.6.6 | `red-cli.exe` (Windows) | Red CLI lacks stderr port; `run.py` routes single-shot errors to stderr and supplies EOF on stdin |
| modula-2 | Modula-2 | GNU Modula-2 13.3.0 (`gm2-13`, WSL overlay) | coordinator-written `calc.mod` (tokenizer + Pratt tree evaluator); `build.sh`/`mapmods.py` lay out per-library `.def` directories with exact runtime prefixes; local `libm.def`/`libc.def` declare extra C symbols (`_Exit` to avoid reserved-word collision and gm2 loop-`EXIT` compiler crash) |
| verilog | Verilog / SystemVerilog | Icarus Verilog 12.0 (`iverilog -g2012`, `vvp`, WSL overlay) | coordinator-written `calc.sv` (`real` 64-bit + IEEE math system functions); overflow produces `inf` (checked in code); `fmod` computed by exact binary-remainder reduction; `run.py` passes argv via `+ARGFILE=` file and maps `$finish_and_return` exit code |
| webassembly | WebAssembly (WAT) | WABT `wat2wasm` 1.0.42 + Node.js 24 WebAssembly engine (Windows) | coordinator-written `calc.wat` tokenizer + recursive-descent parser/evaluator in linear memory; `run.js` supplies scalar `Math.*` imports, decimal-string-to-f64 for tokenizer-validated tokens, final number text formatting, and stdout/stderr/exit-code bridging (`process.exitCode` avoids Windows libuv close assertion) |

### Candidates rejected or set aside during this cycle (preserved, not counted)

- **LOLCODE (lci 0.11.2)** — `lci` stores `NUMBAR` as IEEE float32: probes show
  `1.0 + 1e-10 == 1.0` and `16777216.0 + 1.0 == 16777216.0`, and
  `MAEK "1e300" A NUMBAR` segfaults. Cannot meet 1e-9 relative tolerance across
  the binary64 range. Probe files preserved under
  `work/v35/scratch/lolcode-probes/`; never registered.
- **BASIC (Bywater BASIC 2.20pl2)** — interpreter prints startup banner and
  interactive prompts on output, `STR$` formats only 8 significant digits,
  `INPUT` buffers cap at 255 characters, `FUNCTION` recursion and several
  string/logical expression combinations trigger parser errors. Draft moved
  intact to `work/v35/scratch/basic-draft/` (not committed, not registered).
- **VHDL (Ubuntu `ghdl-mcode` 4.1.0)** — in this build `std.standard` lacks
  exception declarations and the parser treats `exception` and `raise` as
  identifiers (no exception handlers). Floating-point division by zero or
  overflow (`1.0e308 * 10.0`) aborts the simulation with `bound check failure`,
  so an error inside a multi-expression stdin session cannot be recovered in
  process. Also ~129 ms per `ghdl -r` startup. Rejected for V3.5.

### Rate-limit incident and concurrency policy

Parallel DeepSeek subagents (8 concurrent) hit provider frequency limits
(`usage exceeds frequency limit`) mid-cycle; some subagents finished evidence
generation (Arturo, Factor, ALGOL 68) before failing to report. Per user
instruction, all remaining work after that point ran sequentially (one task at a
time by the coordinator, zero parallel subagents), which eliminated rate-limit
errors. Completed subagent work (ALGOL 68, Arturo, Factor) was independently
re-checked (source hashes vs `results.json`, `verify_v35.py --audit`, manifest
validation) before merge.

### Final state and frozen dataset integrity

- `registry/progress.json` computed `distinct_verified = 100`, `implemented = 102`
  (includes dialects `jscript` and `vbscript`), `test_verified = 102`,
  `coverage_percent = 6.6667` (of 1500).
- `tests/verify_v35.py --audit` rescored 42 passing V3.5 transcripts (48,683
  checks); `registry/correctness-v35.json` holds 42 hash-consistent entries.
- `datasets/v0.1-beta` (the descriptive 90-implementation snapshot) is left
  **untouched and unmodified**. Its internal consistency check passes for all
  91 bundle file hashes, CSV/JSONL/Parquet parity, and privacy patterns. The
  full `scripts/check_beta35.py datasets/v0.1-beta` cross-check against live
  sources on disk intentionally fails at line 47 only for `icon`, whose
  accepted source changed after the snapshot (section 2 subnormal fix), and a
  fresh `beta35` rebuild cannot mix the new language inventory with the frozen
  20-session pilot source hashes (`beta35.py` line 244 guard). The checker was
  **not** weakened and `--website` was **not** run, so `website/explorer-data.js`
  and `website/polycalc-beta.zip` keep matching the frozen bundle.
