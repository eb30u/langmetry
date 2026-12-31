# Scientific Calculator (Regina REXX)

An independent command-line scientific calculator implemented in REXX for Regina. It uses a hand-written tokenizer and recursive-descent parser; no external calculator, eval facility, or delegated parser is used.

## Files

- `calc.rexx` — complete calculator source.
- `README.md` — build, run, and dependency notes.

## Dependencies

- Regina REXX (a modern Regina 3.9+ installation is recommended).
- No third-party packages or external libraries are required. The source implements numerical series directly. The tested Linux invocation requires /dev/stderr and the -a argument mode.

## Build

There is no build step. Run the source file directly with Regina.

## Run

```text
regina -a calc.rexx "1+2*3"
regina -a calc.rexx --deg "sin(90)"
regina -a calc.rexx "ans+1" --ans 5
regina -a calc.rexx "ans*2" --ans 2.5 --deg
```

The optional `--deg` and `--ans <number>` options may appear before or after the single expression argument. With no expression argument, the calculator reads expressions from standard input, one per line:

```text
regina -a calc.rexx < input.txt
```

In line mode, a blank line or EOF exits with status 0. Each non-blank line writes either a result or an error to standard output. Silent state directives are supported on their own lines:

```text
#deg
#rad
#ans 12.5
```

`#deg` and `#rad` select degree/radian mode for `sin`, `cos`, `tan`, `asin`, `acos`, and `atan`. `#ans <number>` sets the current `ans` value. Successful evaluations update `ans`; errors do not.

## Behavior

- Supported numeric forms include `.5`, `3.`, and `1e-3`. An exponent is consumed only when digits follow; otherwise `e` is the constant.
- Supported operators and syntax include `+`, `-`, `*`, `/`, `mod`, implicit multiplication before constants/functions/`(`, unary `+`/`-`, right-associative `^`, and repeated postfix `!` and `%` (divide by 100).
- Constants: `pi`, `e`, `tau`, `phi`, `ans`.
- Functions: `sqrt`, `cbrt`, `abs`, `ln`, `log` (base 10), `log2`, `exp`, `sin`, `cos`, `tan`, `asin`, `acos`, `atan`, `sinh`, `cosh`, `tanh`, `asinh`, `acosh`, `atanh`, `floor`, `ceil`, `round` (half away from zero).
- Nonzero results are printed with 15 significant digits; zero is printed as `0`.
- Errors are exactly `Error: syntax`, `Error: division by zero`, `Error: domain`, or `Error: overflow`. In expression mode, errors go to standard error with exit status 1. In standard-input mode, errors are written to standard output and the process exits 0 when the stream ends or a blank line is reached.