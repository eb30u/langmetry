# Rhai Scientific Calculator

An independent scientific calculator implemented in Rhai, with a minimal Rust launcher for CLI I/O and primitive math bindings.

## Files

- `calc.rhai` — tokenizer, recursive-descent parser, evaluator, state handling, and directives.
- `src/main.rs` — minimal Rust launcher for arguments, stdin/stdout, and primitive `f64` math bindings.
- `Cargo.toml` — package manifest with the `rhai = "1"` (Rhai 1.x) dependency.

## Build and Run

Requires Rust/Cargo and the Rhai 1.x crate available to Cargo.

```powershell
cargo build --release
```

Run a single expression:

```powershell
cargo run -- "2 + 3 * 4"
cargo run -- --deg "sin(90)"
cargo run -- --ans 5 "ans + 1"
cargo run -- "ans + 1" --ans 5
```

`--deg` and `--ans <number>` may appear before or after the single expression argument. An empty expression argument is a syntax error. With no expression argument, the calculator reads stdin one expression per line.

```powershell
@(
  '#deg',
  'sin(90)',
  '1 / 3',
  '#ans 5',
  'ans + 1',
  ''
) | cargo run --
```

A blank line (ASCII whitespace only) or EOF stops stdin mode with exit code 0. Each non-directive line writes one result or one error to stdout. Directives are silent:

- `#deg` / `#rad` — select degrees or radians for `sin`, `cos`, `tan` input and `asin`, `acos`, `atan` output.
- `#ans <number>` — set the current answer value.

`ans` starts at `0`, persists across stdin lines, and changes only after a successful expression or valid `#ans` directive.

## Language

- Decimal literals: `.5`, `3.`, `1e-3`; an exponent is recognized only when digits follow, otherwise `e` is the constant.
- Constants: `pi`, `e`, `tau`, `phi`, `ans`.
- Operators: `+`, `-`, `*`, `/`, `mod` (remainder with the dividend's sign), `^`, postfix `!` and `%` (divide by 100).
- Parenthesized functions: `sqrt`, `cbrt`, `abs`, `ln`, `log` (base 10), `log2`, `exp`, `sin`, `cos`, `tan`, `asin`, `acos`, `atan`, `sinh`, `cosh`, `tanh`, `asinh`, `acosh`, `atanh`, `floor`, `ceil`, `round` (half away from zero).
- Implicit multiplication is allowed at multiplicative precedence before a constant, function, or `(`, but adjacent numeric literals such as `2 3` (including `(2) 3` or `2 3pi`) are a syntax error.
- Precedence from low to high: `+ -`; `* / mod` and implicit multiplication; unary `+ -`; right-associative `^`; repeated postfix `! %`.

Examples:

```text
2pi
2sin(1)
2(3)
(2)(3)      -> 6
(2)3        -> Error: syntax
2 3         -> Error: syntax
-2^2        -> -4
2^-3        -> 0.125
3!!         -> 720
50%         -> 0.5
5 mod 2     -> 1
-5 mod 3    -> -2
log2(8)     -> 3
```

Numbers use decimal digits with an optional `.` and optional `e` exponent (an exponent is consumed only when digits follow its optional `+`/`-` sign; otherwise `e` is the Euler constant, as in `2e`). Only lowercase `e` denotes the exponent.

Factorials require a non-negative integer input (`x!` gives `Error: domain` for negative or non-integer values, and `Error: overflow` for `x > 170`). `0^0` is `1`; `0` to a negative power is `Error: domain`; negative bases with non-integer exponents give `Error: domain`. Non-finite intermediate or final values give `Error: overflow`. Postfix `%` divides by 100; `mod` is binary remainder with the sign of the dividend, and `mod 0` or division by zero gives `Error: division by zero`.

## Errors and Output

Errors use exactly:

- `Error: syntax`
- `Error: division by zero`
- `Error: domain`
- `Error: overflow`

Successful CLI runs print one decimal result to stdout and exit `0`; CLI errors print exactly the error message to stderr and exit `1`. Results are printed in non-exponential decimal notation with at least 12 significant digits (trailing zeros are appended after the decimal point when needed, e.g. `3` prints as `3.00000000000`), except zero, which is printed as `0`.

With no expression argument (flags still allowed), stdin is read one line at a time. Blank or ASCII-whitespace-only lines and EOF stop reading with exit code `0`. Each ordinary line prints one result or one of the four exact errors to stdout, and `ans` updates only on a successful expression. Directives produce no output and update state only on success: `#deg`, `#rad`, and `#ans <number>` (a decimal number with optional leading sign and surrounding ASCII whitespace).

## Dependencies

Only `rhai = "1"` (Rhai 1.x) is used. No external calculator, network access, or delegated expression evaluator is used.
