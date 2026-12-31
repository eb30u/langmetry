# Polycalc — ALGOL 68

Independent ALGOL 68 implementation of Polycalc for **Algol 68 Genie 3.1.2** (`a68g`).

- `calc.a68` contains the complete hand-written tokenizer, recursive-descent
  parser/evaluator, all functions/constants, error handling, number formatting
  and the CLI/stdin protocol.
- `run.py` is a deliberately thin launcher that only translates process I/O and
  exit status. It runs `a68g -script calc.a68 ...`, forwards arguments/stdout/
  stderr, appends a missing final newline on piped stdin (a68g's `readline`
  requires newline-terminated input), and maps the single `Error: ...` stderr
  line to exit code 1 (a68g has no in-language exit-status procedure).

## Usage

```sh
python3 run.py "2 + 3"
python3 run.py --deg "sin(30)"
python3 run.py "ans + 1" --ans 4
printf '#deg\n#ans 5\nsin(30)\nans + 2\n' | python3 run.py
```

Direct execution (without the exit-status wrapper):

```sh
a68g -script calc.a68 "2 + 3"
```

Notes:
- a68g traps on infinite/NaN `REAL` results, so arithmetic, powers and math
  functions use explicit overflow/domain guards before evaluating.
- `log` is base-10; `ln` is natural log; `log2` is computed from `ln`.
- Numbers are formatted manually as `d.dddddddddddddddde±NNN` (or `0` for zero)
  because a68g's default `REAL` output is not accepted by standard float parsers.
