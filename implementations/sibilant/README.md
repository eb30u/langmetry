# Sibilant Scientific Calculator

An independent scientific calculator written from scratch in Sibilant Lisp and compiled to Node.js.

## Files

- `calc.sibilant` — complete calculator source: tokenizer, recursive-descent parser/evaluator, math functions, number formatting, and CLI/stdin driver.
- `README.md` — this file.

## Dependencies

- [Node.js](https://nodejs.org/) (a modern release with ES2015+ `Math` functions and `String.prototype.startsWith`).
- The Sibilant compiler, installed separately, e.g. `npm install --prefix . sibilant` (or `npm install --save-dev sibilant` and use `npx sibilant`).

The calculator itself has no third-party runtime dependencies. It only uses Node.js built-ins (`fs` for reading stdin).

## Build

Compile the Sibilant source to JavaScript:

```sh
sibilant -o . calc.sibilant
```

This writes `calc.js` next to the source (if your Sibilant CLI version prints compiled JavaScript to stdout instead, use `sibilant -o . calc.sibilant > calc.js`). You can also run the source directly with Sibilant:

```sh
sibilant calc.sibilant "2+3*4"
```

## Run

After compiling, run with Node:

```sh
node calc.js "2+3*4"
node calc.js --deg "sin(90)"
node calc.js "ans+1" --ans 41
node calc.js --ans 10 "ans*2"
```

The CLI accepts one expression argument (an empty expression is `Error: syntax`). `--deg` and `--ans <number>` may appear before or after the expression. Success prints the result to stdout and exits `0`; errors print to stderr and exit `1`.

Without an expression argument, the calculator reads stdin, one expression per line, printing one result or error line to stdout for each line. It stops at a blank line or EOF and exits `0`. Directives are silent:

```text
#deg
sin(90)
#rad
sin(pi/2)
#ans 10
ans+1
```

- `#deg` / `#rad` switch trigonometric input (`sin`, `cos`, `tan`) and inverse-trig output (`asin`, `acos`, `atan`) between degrees and radians.
- `#ans <number>` sets the current answer without producing output.
- `ans` starts at `0` and updates only after successful evaluations.

## Language Summary

- Numbers: decimal forms such as `.5`, `3.`, and `1e-3`; an `e` without following exponent digits is the constant `e`.
- Operators (low to high): binary `+` `-`; `*` `/` `mod` and implicit multiplication; unary `+` `-`; right-associative `^`; repeated postfix `!` and `%` (divide by 100).
- Constants: `pi`, `e`, `tau`, `phi`, `ans`.
- Functions: `sqrt`, `cbrt`, `abs`, `ln`, `log` (base 10), `log2`, `exp`, `sin`, `cos`, `tan`, `asin`, `acos`, `atan`, `sinh`, `cosh`, `tanh`, `asinh`, `acosh`, `atanh`, `floor`, `ceil`, `round` (half away from zero).
- Errors: `Error: syntax`, `Error: division by zero`, `Error: domain`, `Error: overflow`.
