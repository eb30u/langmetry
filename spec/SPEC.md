# Polycalc — Calculator Spec v1

This is the contract every language implementation targets. The shared test
vectors in `tests/vectors/*.json` are normative alongside this document.

## Expression language

### Numbers

Decimal numbers with optional fractional part and optional exponent:

- `12`, `.5`, `3.14`, `1.5e-3`, `2E+4`

No hex/octal in v1.

Exponent tokenization: `e`/`E` starts an exponent only when followed by an
optional sign and at least one digit (`1.5e-3`, `2E+4`). Otherwise the number
ends before the `e`, which then acts as the constant `e` through implicit
multiplication: `2e` = `2 * e`, `2e*3` = `2 * e * 3`. Note `2e+3` is the number
`2000` (valid exponent), and `2e-3` is `0.002`.

### Precedence (lowest to highest)

1. `+`, `-` binary — left-associative.
2. `*`, `/`, `mod` — left-associative; implicit multiplication behaves like `*`.
   `mod` is floating-point remainder with the sign of the dividend (`fmod`).
3. Unary `+`, `-`. Example: `-2^2 = -(2^2) = -4`.
4. `^` — right-associative; right operand may start with unary signs
   (`2^-3`). Example: `2^3^2 = 512`.
5. Postfix `!` (factorial) and `%` (percent = divide by 100), applied to a
   primary. Example: `3! = 6`, `50% = 0.5`, `2^3! = 2^(3!) = 64`.
6. Primary: number, constant, function call, parenthesized expression.

`%` is **percent postfix**, not modulo. Modulo is the `mod` keyword.

### Implicit multiplication

Allowed between a number/constant/closing paren and a constant/function/opening
paren: `2pi`, `2(3+4)`, `(1+2)(3+4)`, `2sin(pi/2)`. Two numbers side by side
(`2 3`) are a syntax error.

### Constants

`pi`, `e`, `tau`, `phi`.

### Functions (one argument, parentheses required)

`sqrt`, `cbrt`, `abs`, `ln` (natural log), `log` (base 10), `log2`, `exp`,
`sin`, `cos`, `tan`, `asin`, `acos`, `atan`, `sinh`, `cosh`, `tanh`, `asinh`,
`acosh`, `atanh`, `floor`, `ceil`, `round`.

### Angle mode

Default RAD. In DEG mode, `sin`/`cos`/`tan` take degrees and
`asin`/`acos`/`atan` return degrees.

### `ans`

Constant holding the previous result; `0` when not provided.

### Errors

Exact printed form (one line):

- `Error: syntax`
- `Error: division by zero`
- `Error: domain`
- `Error: overflow`

Domain errors: `sqrt(<0)`, `cbrt` is fine for negatives, `ln`/`log`/`log2` of
non-positive numbers, `asin`/`acos` outside `[-1, 1]`, `acosh(<1)`, `atanh`
outside `(-1, 1)`, factorial of a negative or non-integer number, `0` to a
negative power. `mod` by zero is `Error: division by zero`. `0^0 = 1`.
Overflow: result is infinite or NaN (e.g. `1e308 * 10`, `exp(1000)`).
A negative base with a non-integer exponent (e.g. `(-2)^0.5`) is `Error: domain`.
`round` rounds halves away from zero (`round(2.5) = 3`, `round(-2.5) = -3`).
An empty expression argument (`calc ""`) is `Error: syntax` in single-shot
mode (in stdin mode a blank line just exits).

Errors print to **stderr** and exit code **1**. Success prints the result to
**stdout** and exits **0**.

### Result formatting

Any decimal representation parseable by standard float parsers; scientific
notation is fine. Negative zero prints as `0`.

## CLI contract

- `<run> "<expr>"` → evaluate and print one line.
- `<run> --deg "<expr>"` → DEG mode.
- `<run> --ans <number> "<expr>"` → set `ans`.
- Flags may appear before or after the expression.
- `<run>` with no expression → stdin mode (see below).
- `<run> --help` is optional.

### Stdin mode

Used by the web playground through every adapter (Piston, TIO, local).

- Reads lines from stdin until EOF or a blank line.
- Each non-blank line is one expression; print exactly one line per
  expression: either the result or `Error: <kind>` (to **stdout** in this
  mode, so streaming runners capture it).
- After a successful line, `ans` is updated to that result.
- Directive lines starting with `#` produce no output:
  - `#deg` / `#rad` — set angle mode;
  - `#ans <number>` — set `ans`.
- Exit code is `0` at EOF/blank line even if some lines produced errors.

Example session:

```
#deg
#ans 5
sin(30)
ans + 2
```
stdout:
```
0.5
2.5
```

(`ans` becomes `0.5` after the `sin(30)` line, so `ans + 2` is `2.5`.)

## `langs/<slug>/meta.json`

```json
{
  "language": "Python",
  "slug": "python",
  "source": "calc.py",
  "run": [
    ["py", "-3", "calc.py"],
    ["python3", "calc.py"],
    ["python", "calc.py"]
  ],
  "build": null,
  "toolchain": ["py"],
  "status": "done",
  "supported": [
    "arithmetic", "precedence", "implicit", "postfix", "functions",
    "trigonometry", "constants", "errors", "ans"
  ],
  "notes": "",
  "web": {
    "browser": null,
    "piston": "python",
    "tio": "python3",
    "local": "python"
  }
}
```

- `run`: alternatives tried in order; first whose executable is available wins.
  Executables are looked up on `PATH`, or relative to the language folder if
  the token contains a path separator or ends with `.exe`/`.bat`/`.cmd`.
- `build`: optional alternatives run once in the language folder before tests.
- `toolchain`: executables required to run.
- `status`: `done` (all categories), `partial` (some), `todo` (skipped).
- `supported`: categories this implementation claims; the runner requires only
  those to pass. Unsupported categories are coverage gaps.
- `source`: main source file (for the web playground).
- `web`: adapter → service language identifier (`null` = unsupported).

## Test vectors

Each file in `spec/tests/` is a JSON array of cases:

```json
{ "id": "add-1", "expr": "2 + 3", "expected": 5 }
```

Optional fields: `"error": "division by zero"`, `"mode": "deg"`, `"ans": 5`,
`"tolerance": 1e-9`.

Numeric comparison: `abs(actual - expected) <= tolerance * max(1, abs(expected))`
(default tolerance `1e-9`). Error cases require exit code 1 and stderr line
`Error: <kind>`.
