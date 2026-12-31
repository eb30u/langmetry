# Polycalc in Factor 0.102

`calc.factor` is a self-contained implementation of the Polycalc expression
language. It contains a hand-written tokenizer and recursive-descent parser /
evaluator using Factor's built-in double-precision math words.

`run.py` is a thin launcher that locates the bundled Factor 0.102 interpreter
(`.tools/v35/factor/factor/factor.exe`) and forwards arguments, stdin, stdout,
stderr and exit status to `calc.factor`.

## Usage

```text
py -3 run.py "2 + 3"
py -3 run.py --deg "sin(90)"
py -3 run.py --ans 3 "ans + 1"
py -3 run.py            # stdin mode; #deg, #rad, #ans N directives
```

Errors print `Error: <kind>` (to stderr in single-shot mode, stdout in stdin
mode) and use exit code 1 in single-shot mode.
