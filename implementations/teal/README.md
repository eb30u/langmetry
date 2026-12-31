# calc.tl - Scientific Calculator (Teal for Lua 5.4)

An independent, self-contained scientific calculator written from scratch
in Teal (typed Lua targeting Lua 5.4). It contains its own tokenizer,
Pratt parser and evaluator: no `eval`, no delegated parsing, no external
calculator code and no third-party libraries.

## Files

- `calc.tl` - complete calculator source (single self-contained file)
- `README.md` - this document

## Dependencies

- Teal compiler `tl` (build-time only) - https://teal-language.github.io/
- Lua 5.4 runtime (to execute the generated `calc.lua`, or `tl run`)

Tested with Teal 0.24.8 and Lua 5.4. No external Lua libraries or rocks are used.

## Build

```sh
tl check calc.tl
tl gen calc.tl          # writes calc.lua for execution by Lua 5.4
```

## Run

```sh
lua calc.lua "1 + 2 * 3"            # 7
lua calc.lua --deg "sin(30)"        # 0.5
lua calc.lua "sin(30)" --deg        # 0.5 (flags may follow the expression)
lua calc.lua --ans 10 "ans * 2"     # 20
lua calc.lua "ans * 2" --ans 10     # 20
lua calc.lua ""                     # Error: syntax (stderr, exit 1)
```

(Use `lua5.4` or `lua54` if that is the name of the Lua 5.4 binary on
your system. `tl run calc.tl ...` also works.)

With no expression argument the calculator reads stdin, one expression
per line, writing one result or error line per line to stdout. A blank
line or EOF ends the session with exit status 0:

```
$ lua calc.lua
1 + 1
2
ans * 3
6
#deg
sin(30)
0.5
#ans 10
ans + 1
11
#rad
sin(pi / 2)
1

```

Exit status: `0` on success (and when stdin ends); `1` when the CLI
expression or a `--ans` value is invalid (the error text goes to stderr).
In stdin mode errors are printed to stdout as result lines instead.

## Expression language

- Numbers: decimal literals such as `.5`, `3.`, `1e-3`, `2.5E+4`.
  `e`/`E` starts an exponent only when digits (optionally after `+`/`-`)
  follow; otherwise `e` is Euler's constant (`2e` = `2 * e`).
- Constants: `pi`, `e`, `tau`, `phi`, `ans` (initially `0`; updated only
  after a successful evaluation).
- Binary operators, lowest to highest precedence:
  1. `+`, `-` (left associative)
  2. `*`, `/`, `mod`, and implicit multiplication (left associative).
     `mod` is `math.fmod` (sign of the dividend). Implicit multiplication
     is inserted only before a constant, a function name, or `(`
     (`2pi`, `2sin(3)`, `2(3)`); two adjacent numbers such as `2 3` are a
     syntax error.
  3. unary `+`, `-` (lower than `^`: `-2^2 = -4`, `2^-3` is allowed)
  4. `^` (right associative: `2^3^2 = 512`)
  5. postfix `!` (factorial) and `%` (divide by 100), repeatable and
     applied left to right: `5!% = 1.2`, `50%% = 0.005`
- Functions (parentheses required):
  `sqrt cbrt abs ln log log2 exp sin cos tan asin acos atan sinh cosh
  tanh asinh acosh atanh floor ceil round`
  - `log` is base 10, `log2` is base 2.
  - `round` rounds halves away from zero.
- Angle mode: radians by default; `--deg` on the command line or the
  `#deg` / `#rad` directives switch `sin cos tan` input and
  `asin acos atan` output between degrees and radians.
- Directives (stdin mode only, silent): `#deg`, `#rad`, `#ans <number>`.
- Results are printed with `%.17g` (up to 17 significant digits); zero always prints as `0`.
- Errors are exactly: `Error: syntax`, `Error: division by zero`,
  `Error: domain`, `Error: overflow`.
  - `0^0 = 1`; `0^negative`, a negative base to a fractional power,
    out-of-range math functions, and non-integer or negative factorials
    are `domain`.
  - Non-finite results and factorials above `170!` are `overflow`.
