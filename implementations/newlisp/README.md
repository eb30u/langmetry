# newLISP Scientific Calculator

A self-contained scientific calculator implemented from scratch in newLISP. It uses a hand-written tokenizer and recursive-descent/Pratt-style expression parser; it does not call an external calculator, use `eval`, or delegate parsing.

## Requirements

- newLISP (version 10.x or newer recommended)
- No external libraries or build step

## Run

Run a single expression:

```sh
newlisp calc.lsp "2 + 3 * 4"
newlisp calc.lsp --deg "sin(90)"
newlisp calc.lsp "ans + 1" --ans 41
```

Options:

- `--deg` selects degree mode for `sin`, `cos`, `tan` inputs and `asin`, `acos`, `atan` outputs.
- `--ans NUMBER` sets the initial value of `ans`.
- Options may appear before or after the expression.

Success prints to stdout and exits with status `0`. Errors print to stderr as `Error: syntax`, `Error: division by zero`, `Error: domain`, or `Error: overflow` and exit with status `1`.

Run in stdin mode when no expression argument is supplied:

```sh
newlisp calc.lsp
```

In stdin mode, each line is one expression. Results and errors are printed to stdout, one per line. A blank line or EOF exits with status `0`. The following silent directives are supported:

```text
#deg
#rad
#ans 12.5
```

`ans` starts at `0` and is updated only after a successful expression evaluation.

## Supported Syntax

- Decimal literals: `.5`, `3.`, `1e-3` (an exponent is recognized only when digits follow `e`; otherwise `e` is the Euler constant)
- Constants: `pi`, `e`, `tau`, `phi`, `ans`
- Operators: `+`, `-`, `*`, `/`, `mod` (sign follows the dividend), `^` (right-associative), unary `+`/`-`, postfix `!` and `%` (divide by 100)
- Implicit multiplication at multiplicative precedence before constants, functions, and `(`; adjacent number literals such as `2 3` are a syntax error
- Parenthesized functions: `sqrt`, `cbrt`, `abs`, `ln`, `log` (base 10), `log2`, `exp`, `sin`, `cos`, `tan`, `asin`, `acos`, `atan`, `sinh`, `cosh`, `tanh`, `asinh`, `acosh`, `atanh`, `floor`, `ceil`, `round` (half away from zero)
- `0^0 = 1`

Results are printed with 15 significant digits using `%.15g`; zero is printed as `0`.