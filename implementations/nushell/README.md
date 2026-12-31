# Nushell Scientific Calculator

`calc.nu` is a self-contained scientific calculator written in Nushell 0.110. It uses its own tokenizer and Pratt parser; it does not call an external calculator or use `eval`.

## Requirements and build

- Nushell 0.110.x
- No build step
- No external dependencies, plugins, network access, or installation

Run the script directly with `nu`:

```powershell
nu calc.nu "2 + 3 * 4"
```

## CLI usage

Pass the expression as one quoted argument. `--deg` and `--ans <number>` may appear before or after the expression.

```powershell
nu calc.nu "2^3^2"
nu calc.nu --deg "sin(90)"
nu calc.nu "ans + 1" --ans 5
nu calc.nu --ans 5 "ans + 1"
```

- A successful CLI evaluation prints the result to stdout and exits with status 0.
- An error prints exactly `Error: syntax`, `Error: division by zero`, `Error: domain`, or `Error: overflow` to stderr and exits with status 1.
- Passing an empty string as the expression is a syntax error.
- If no expression argument is given, the calculator reads stdin one expression per line. It prints one result or error per line to stdout and exits with status 0 when it reaches a blank line or EOF.
- `ans` starts at 0 unless set with `--ans`. It changes only after a successful evaluation (or an explicit `#ans` directive).

Example batch input:

```powershell
@"
#deg
sin(30)
#ans 10
ans * 2
#rad
cos(0)
"@ | nu calc.nu
```

## Language

### Numbers and constants

- Decimal forms: `.5`, `3.`, `1e-3`, `2.5E+4`
- An `e` or `E` is an exponent marker only when an optional sign is followed by at least one digit. Otherwise lowercase `e` is the constant `e` (for example, `2e` means `2 * e`).
- Constants: `pi`, `e`, `tau`, `phi`, `ans`
- ASCII whitespace is ignored.

### Operators and precedence

From lowest to highest:

1. `+`, `-` (left associative)
2. `*`, `/`, `mod`, and implicit multiplication (left associative)
3. Prefix unary `+`, `-` (lower than `^`)
4. `^` (right associative)
5. Repeated postfix `!` (factorial) and `%` (divide by 100)

Implicit multiplication is allowed before a constant, a function name, or `(`. Two adjacent number literals such as `2 3` are a syntax error.

Examples: `-2^2 = -4`, `2^-3 = 0.125`, `2pi`, `2sqrt(9)`, `(1+2)(3+4)`.

`mod` follows `fmod` semantics: a nonzero remainder has the sign of the dividend. Division or modulo by zero reports `Error: division by zero`.

### Functions

Functions require parentheses and take one argument:

`sqrt`, `cbrt`, `abs`, `ln`, `log` (base 10), `log2`, `exp`, `sin`, `cos`, `tan`, `asin`, `acos`, `atan`, `sinh`, `cosh`, `tanh`, `asinh`, `acosh`, `atanh`, `floor`, `ceil`, `round` (half away from zero).

### Angle mode and directives

Angles are in radians by default. `--deg` or the silent `#deg` directive makes `sin`, `cos`, and `tan` take degrees and `asin`, `acos`, and `atan` return degrees. `#rad` restores radians.

In stdin mode, these directive lines are silent (they produce no output):

- `#deg` — switch to degrees
- `#rad` — switch to radians
- `#ans <number>` — set `ans` directly

### Math rules and errors

- `0^0 = 1`
- `0` raised to a negative power, negative bases with non-integer exponents, and invalid function/factorial domains report `Error: domain`
- Factorials accept nonnegative integers up to 170; non-integers and negatives are domain errors, and values greater than 170 are overflow errors
- Non-finite results, including arithmetic overflow and `exp`/hyperbolic overflow, report `Error: overflow`
- Results use full-precision floating-point formatting with zero printed as `0`
