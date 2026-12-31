# Scientific Calculator (`calc`)

A self-contained command-line scientific calculator written in Bash tested on Ubuntu under WSL. Tokenization, recursive-descent parsing, precedence, state, and CLI handling are implemented in Bash. `awk` is invoked only for primitive floating-point arithmetic and math-function evaluation; it never parses expressions.

## Files

- `calc` — executable Bash source (shebang: `#!/usr/bin/env bash`)

## Dependencies

- Bash 4 or newer with coprocess support
- A POSIX-compatible `awk` on `PATH`
- No build step, installation, network access, or external calculator is required

## Build

There is no build step. Make `calc` executable if needed:

```sh
chmod +x calc
```

## Run

### CLI expression mode

Pass exactly one expression argument. Empty or whitespace-only expressions are syntax errors.

```sh
./calc "2 + 3 * 4"
./calc "sqrt(2)^2"
./calc --deg "sin(90)"
./calc "ans + 1" --ans 5
./calc --ans 5 "ans + 1"
```

Options `--deg` and `--ans <number>` may appear before or after the expression. The default angle mode is radians. A CLI success writes the result to stdout and exits `0`; an error writes `Error: ...` to stderr and exits `1`.

### Standard-input mode

With no expression argument, `calc` reads one expression per line. Each result or error is written to stdout on its own line. Reading stops at a blank (or whitespace-only) line or EOF, and the process exits `0`.

```sh
printf '2+3\n#deg\nsin(90)\n#rad\ncos(0)\n\nignored\n' | ./calc
```

Silent directives are recognized on their own lines in stdin mode:

- `#deg` — use degrees for `sin`, `cos`, `tan` inputs and `asin`, `acos`, `atan` outputs
- `#rad` — use radians (the default)
- `#ans <number>` — set the stored answer silently

`ans` starts at `0` and changes only after a successful expression result or a successful `#ans` directive.

## Expression Rules

- Numbers: `12`, `.5`, `3.`, `1e-3`, `2.5e+4`. An `e` is treated as the exponent marker only when valid digits follow (with an optional sign); otherwise `e` is Euler's constant. For example, `2e` means `2 * e`, while `2e-3` is `0.002`.
- ASCII whitespace is ignored between tokens.
- Constants: `pi`, `e`, `tau`, `phi`, `ans`.
- Binary operators: `+`, `-`, `*`, `/`, `mod` (floating-point remainder with the dividend's sign), and `^`.
- Postfix operators (repeatable, left to right): `!` (factorial) and `%` (divide by `100`).
- Functions require parentheses: `sqrt`, `cbrt`, `abs`, `ln`, `log` (base 10), `log2`, `exp`, `sin`, `cos`, `tan`, `asin`, `acos`, `atan`, `sinh`, `cosh`, `tanh`, `asinh`, `acosh`, `atanh`, `floor`, `ceil`, `round` (half away from zero).
- Precedence, lowest to highest: `+ -`; `* / mod` and implicit multiplication; unary `+ -`; right-associative `^`; repeated postfix `! %`.
- Implicit multiplication is allowed before a constant, function, or `(` (for example `2pi`, `3sin(1)`, `2(3+4)`, `(2)(3)`). Two adjacent numbers such as `2 3`, or a number immediately after a completed value such as `(2)3` or `pi 2`, are syntax errors.
- `0^0 = 1`; `-2^2 = -4`; `2^-3` is allowed; `2^3^2 = 2^(3^2)`.
- Factorials accept non-negative integers only; values greater than `170` overflow.

## Errors

Errors use these exact messages:

- `Error: syntax`
- `Error: division by zero` (including `mod` by zero)
- `Error: domain` (bad function ranges, negative base with fractional exponent, `0` to a negative power, invalid factorial, or `tan` at an exact degree singularity)
- `Error: overflow` (non-finite results, non-finite literals, or factorial greater than `170`)

Output values are printed in decimal/scientific form with 15 significant digits of precision, and zero is printed as `0`.