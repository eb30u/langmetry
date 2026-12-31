# Polycalc — Arturo

Independent scientific calculator implementation in Arturo 0.11.1.

## Files

- `calc.art` — standalone tokenizer, recursive-descent parser and evaluator
  (no host eval or delegation). Implements the Polycalc v1 expression language,
  CLI flags, exact error kinds and stdin protocol.
- `run.py` — thin Python process bridge that locates the bundled
  `.tools/v35/arturo/arturo.exe` relative to the repository root and forwards
  argv/stdin. On a nonzero exit code it routes Arturo's stdout message to stderr
  so single-shot errors follow the CLI contract.
- `meta.json` — manifest (schema 1.0.0).

## Running

From the repository root:

```powershell
. .\env.ps1
py -3 -B implementations/arturo/run.py "2+3*4"
py -3 -B implementations/arturo/run.py --deg "sin(90)"
py -3 -B implementations/arturo/run.py --ans 5 "ans+1"
@("#deg", "#ans 5", "sin(30)", "ans + 2", "") | py -3 -B implementations/arturo/run.py
```

The first command prints `14`; stdin mode prints `0.5` and `2.5`.

## Notes

- Default angle mode is RAD; `--deg` / `--rad` and `#deg` / `#rad` are
  supported. `--ans N` and `#ans N` set `ans`.
- Errors print `Error: syntax`, `Error: division by zero`, `Error: domain` or
  `Error: overflow`; single-shot errors go to stderr with exit code 1, while
  stdin mode prints errors to stdout and exits 0 at EOF or a blank line.
- Uses binary64 floating point; `mod` follows the sign of the dividend,
  `round` rounds halves away from zero, factorial 170 is finite and 171
  overflows.
- Arturo 0.11.1's `drop` is unary, `cbrt` is not built in (implemented in
  `calc.art`), binary operators are right-associative in the host language
  (expressions are explicitly parenthesized), and `panic.unstyled` provides
  the nonzero exit path.
