# calc

Independent scientific calculator written in OCaml (native code). The whole
program is the single self-contained source file `calc.ml` and uses only the
OCaml standard library.

## Dependencies

- OCaml native compiler (`ocamlopt`), any OCaml 4.x installation.
- No external libraries, no build system required.

## Build

    ocamlopt -o calc calc.ml

On Windows this produces `calc.exe`. For bytecode, `ocaml calc.ml` also works.

## Run

Single expression (optional `--deg` and `--ans <number>` may appear before or
after the expression):

    ./calc "2+3*4"
    ./calc --deg "sin(90)"
    ./calc "ans*2" --ans 10

Success prints the result to stdout and exits 0; errors print to stderr and
exit 1. An empty or malformed expression is `Error: syntax`.

With no expression argument, one expression per line is read from stdin and
one result or error is printed to stdout per line; a blank line or EOF stops
the program with exit code 0:

    printf '1+1\n2^10\n' | ./calc

Silent directives in stdin mode: `#deg`, `#rad`, and `#ans <number>`.

## Syntax

- Numbers: `12`, `.5`, `3.`, `1e-3`; an `e` not followed by an exponent is
  Euler's constant (`2e` is `2*e`, `2e3` is 2000).
- Precedence, low to high: `+ -`; `* / mod` and implicit multiplication
  (`2pi`, `2(3+4)`, `2sqrt(9)`; a number may not directly follow a value, so
  `2 3` is a syntax error); unary `+ -` (below `^`); right-associative `^`
  (`-2^2 = -4`, `2^-3` is allowed); repeated postfix `!` and `%` (`x/100`).
- `mod` is `fmod`: the remainder has the sign of the dividend.
- Constants: `pi`, `e`, `tau`, `phi`, `ans`.
- Parenthesized functions: `sqrt cbrt abs ln log log2 exp sin cos tan asin
  acos atan sinh cosh tanh asinh acosh atanh floor ceil round` (`log` is base
  10, `round` is half away from zero).
- `#deg` / `--deg` converts sin/cos/tan input and asin/acos/atan output.
- `0^0 = 1`; factorial is invalid (domain) for negatives and non-integers and
  overflows above 170.

## Errors

Exact messages: `Error: syntax`, `Error: division by zero` (including `mod`),
`Error: domain`, `Error: overflow`. `ans` starts at 0 and changes only after a
successful evaluation (or a valid `#ans` directive).