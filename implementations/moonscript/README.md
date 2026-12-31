# MoonScript Scientific Calculator

`calc.moon` is a self-contained scientific calculator written from scratch in MoonScript for Lua 5.4. It uses only the Lua standard library (no external calculator, parser, or `load`/`eval`).

## Dependencies

- Lua 5.4
- MoonScript (provides the `moonc` compiler and `moon` launcher)

## Build

Compile the MoonScript source to Lua:

```
moonc calc.moon
```

This produces `calc.lua`, which runs on Lua 5.4:

```
lua calc.lua "1 + 2 * 3"
```

Alternatively, run the source directly with the MoonScript launcher:

```
moon calc.moon "1 + 2 * 3"
```

## Run

Single expression (one argument, even if empty):

```
lua calc.lua "sqrt(2)^2 + 3!"
lua calc.lua --deg "sin(30) + cos(60)"
lua calc.lua "ans + 1" --ans 41
lua calc.lua --ans 41 "ans + 1"
```

`--deg` selects degree mode for `sin`, `cos`, `tan` inputs and `asin`, `acos`, `atan` outputs. `--ans <number>` sets the initial `ans` value. Both options may appear before or after the expression.

Standard input mode (no expression argument): one expression per line, one result or error per line on stdout. A blank line or EOF stops input and exits with status 0.

```
#deg
sin(30)
#ans 10
ans + 1

```

Directives `#deg`, `#rad` and `#ans <number>` are silent. `ans` starts at 0 and is updated only after a successful evaluation.

## Language

- Numbers: `.5`, `3.`, `1e-3`. An `e` that is not followed by an exponent (optional sign plus digits) is the constant `e`.
- Constants: `pi`, `e`, `tau`, `phi`, `ans`.
- Operators: `+`, `-`, `*`, `/`, `mod` (fmod, sign of dividend), implicit multiplication (same precedence as `*`, allowed before a constant, function, or `(`), unary `+`/`-`, right-associative `^`, postfix `!` and `%` (divide by 100).
- Functions: `sqrt`, `cbrt`, `abs`, `ln`, `log` (base 10), `log2`, `exp`, `sin`, `cos`, `tan`, `asin`, `acos`, `atan`, `sinh`, `cosh`, `tanh`, `asinh`, `acosh`, `atanh`, `floor`, `ceil`, `round` (half away from zero).
- Errors: `Error: syntax`, `Error: division by zero`, `Error: domain`, `Error: overflow`.