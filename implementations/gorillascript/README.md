# GorillaScript Scientific Calculator

Independent scientific calculator written in GorillaScript 0.9.10 and compiled to
Node.js. All calculator logic lives in `calc.gs`: a hand-written tokenizer,
recursive-descent parser, AST evaluator, math functions, number formatting, and
CLI/stdin driver. It does not use `eval`, an external parser, or an external
calculator.

## Files

- `calc.gs` — complete calculator source.
- `build.cjs` — build wrapper that shims legacy GorillaScript 0.9.10 runtime
  assumptions (callable `Map`/`Set`/`WeakMap`, `os.tmpDir`) and invokes the
  vendored GorillaScript compiler CLI.
- `calc.js` — compiled output (generated, ignored by git).

## Dependencies

- Node.js (modern release with ES2015+ `Math` functions).
- GorillaScript 0.9.10 compiler for rebuilding only. This repository provides it
  at `.tools/v35/npm/node_modules/gorillascript`, resolved by `build.cjs`
  relative to this directory. No npm packages are needed at runtime; only Node's
  built-in `fs` module is used.

## Build

From this directory:

```sh
node build.cjs --compile calc.gs
```

This writes `calc.js` here. (The same compiler invocation is recorded in
`meta.json` as `["node", "build.cjs", "--compile", "calc.gs"]`.)

## Run

Single expression:

```sh
node calc.js "2 + 3 * 4"
node calc.js --deg "sin(90)"
node calc.js --ans 10 "ans + 5"
node calc.js "ans + 5" --ans 10
node calc.js --rad "sin(pi/2)"
```

Flags `--deg`, `--rad`, and `--ans <number>` may appear before or after the
expression. An empty expression argument prints `Error: syntax` on stderr and
exits 1. Success prints the number to stdout and exits 0; errors print
`Error: syntax`, `Error: division by zero`, `Error: domain`, or
`Error: overflow` to stderr and exit 1.

With no expression argument, stdin mode reads one expression per line until a
blank line or EOF, prints one result or `Error: <kind>` line per expression to
stdout, exits 0, and updates `ans` only after successes. Directives `#deg`,
`#rad`, and `#ans <number>` are silent; invalid directives report a syntax
error without changing mode or `ans`.

Example:

```powershell
@("#deg", "#ans 5", "sin(30)", "ans + 2", "") | node calc.js
```

## Supported Syntax

- Decimal literals including `.5`, `3.`, and scientific notation with `e`/`E`
  when followed by an optional sign and digits; otherwise `e` is the constant
  `e` (e.g. `2e` = `2 * e`).
- Binary `+`, `-`, `*`, `/`, `mod` (floating-point remainder with the sign of
  the dividend), and right-associative `^`.
- Unary `+` and `-` with lower precedence than `^` (`-2^2 = -4`).
- Implicit multiplication at the multiplicative level before a constant,
  function call, or `(` (`2pi`, `2(3+4)`, `2sin(pi/2)`).
- Repeatable postfix `!` (factorial, integers 0..170; 171 overflows) and `%`
  (percent, divide by 100).
- Constants `pi`, `e`, `tau`, `phi`, and `ans` (default `0`).
- Functions `sqrt`, `cbrt`, `abs`, `ln`, `log`, `log2`, `exp`, `sin`, `cos`,
  `tan`, `asin`, `acos`, `atan`, `sinh`, `cosh`, `tanh`, `asinh`, `acosh`,
  `atanh`, `floor`, `ceil`, and `round` (half away from zero).
- `0^0 = 1`; negative bases with non-integer exponents are domain errors;
  negative zero prints as `0`.

## Limitations

- Uses IEEE-754 double-precision arithmetic, not arbitrary precision.
- No complex numbers, matrices, unit conversion, or symbolic math.
- Building requires the GorillaScript compiler (the vendored copy in
  `.tools/v35/npm/node_modules/gorillascript`); running only requires Node.js.
- GorillaScript 0.9.10 targets an older Node.js runtime, so `build.cjs` patches
  legacy `Map`/`Set`/`WeakMap` call behavior and `os.tmpDir` before loading the
  compiler.
