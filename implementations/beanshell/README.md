# Scientific Calculator (`calc.bsh`)

`calc.bsh` is a self-contained scientific calculator written from scratch in
BeanShell (`bsh 2.0b6`) for Java 17. It contains its own tokenizer and
recursive-descent parser/evaluator; it does not use `eval`, `bsh.eval`, an
external calculator, or any third-party library.

## Files

- `calc.bsh` - calculator source (BeanShell script).
- `README.md` - this document.

## Dependencies

- Java 17 (JRE or JDK).
- BeanShell 2.0b6 (`bsh-2.0b6.jar`). No other libraries.

No build step is required; `calc.bsh` is interpreted directly by BeanShell.

## Running

With the `bsh` launcher on the `PATH`:

```
bsh calc.bsh "1 + 2 * 3"
bsh calc.bsh --deg "sin(90)"
bsh calc.bsh "ans + 1" --ans 5
```

Or directly with the jar:

```
java -cp bsh-2.0b6.jar bsh.Interpreter calc.bsh "2^10"
```

### Command-line mode

```
calc.bsh [--deg] [--ans <number>] <expression>
```

- The expression must be a single argument (it may be empty, which is a
  syntax error). More than one expression argument is a syntax error.
- `--deg` and `--ans <number>` may appear before or after the expression, in
  any order. Default mode is radians; `ans` starts at 0.
- Success: result printed to stdout, exit code 0.
- Failure: error printed to stderr, exit code 1.
- With no expression argument, input is read from stdin.

### Stdin mode

One expression per line; one result or error is printed to stdout per line.
Reading stops at the first blank (empty or whitespace-only) line or at EOF,
and the process exits with code 0. `ans` starts at 0 (or at the `--ans` value)
and is updated only after successful evaluation.

Directives (silent on success, one per line):

- `#deg` - interpret `sin`, `cos`, `tan` arguments and `asin`, `acos`, `atan`
  results in degrees.
- `#rad` - switch back to radians (default).
- `#ans <number>` - set the value of `ans`.

## Language

- Numbers: decimal literals such as `.5`, `3.`, `1e-3`, `2.5E+4`. An `e`/`E`
  begins an exponent only when digits follow (after an optional sign);
  otherwise `e` is the Euler constant (e.g. `2e` = `2 * e`).
- ASCII whitespace is ignored between tokens.
- Constants: `pi`, `e`, `tau`, `phi`, `ans`.
- Operators, lowest to highest precedence:
  1. `+`, `-` (binary, left-associative)
  2. `*`, `/`, `mod` (floating-point remainder with the sign of the dividend),
     and implicit multiplication (left-associative). Implicit multiplication
     is allowed only before a constant, a function, or `(` - e.g. `2pi`,
     `3sin(1)`, `2(3+4)`; two adjacent numbers such as `2 3` are a syntax
     error.
  3. Unary `+`, `-` (lower than `^`, so `-2^2 = -4`, while `2^-3` is allowed)
  4. `^` (right-associative: `2^3^2 = 512`; `0^0 = 1`)
  5. Repeated postfix `!` (factorial) and `%` (divide by 100), e.g. `5!!`,
     `50%%`.
- Functions (parentheses required):
  `sqrt`, `cbrt`, `abs`, `ln`, `log` (base 10), `log2`, `exp`,
  `sin`, `cos`, `tan`, `asin`, `acos`, `atan`,
  `sinh`, `cosh`, `tanh`, `asinh`, `acosh`, `atanh`,
  `floor`, `ceil`, `round` (half away from zero).

## Output and errors

- Results are printed in plain decimal with full double precision (at least
  12 significant digits for non-exact values); zero is printed as `0`.
- Errors are exact strings:
  - `Error: syntax`
  - `Error: division by zero` (also for `mod` by zero)
  - `Error: domain` (invalid math ranges, e.g. `sqrt(-1)`, `ln(0)`,
    `asin(2)`, `acosh(0.5)`, `atanh(1)`, negative base to a fractional
    power, `0` to a negative power, invalid factorial such as `(-1)!` or
    `(1.5)!`)
  - `Error: overflow` (non-finite results and factorial above 170)

## Examples

```
$ bsh calc.bsh "2 + 3 * 4"
14
$ bsh calc.bsh "2^3^2"
512
$ bsh calc.bsh "-2^2"
-4
$ bsh calc.bsh "5 mod 3"
2
$ bsh calc.bsh --deg "asin(0.5)"
30.000000000000004
$ printf '2+3\nans*2\n\n9+9\n' | bsh calc.bsh
5
10
```