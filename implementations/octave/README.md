# GNU Octave 11.3.0

Hand-written tokenizer and recursive-descent parser/evaluator in `calc.m`.
`run.py` is only a thin process-I/O/argv launcher that invokes the bundled
Octave 11.3.0 CLI (`octave-cli.exe`) at
`.tools/v35/octave/octave-11.3.0-w64/mingw64/bin/octave-cli.exe` (resolved
relative to the repository root) with `calc.m`. No build step is needed.

From this directory:

```powershell
py -3 run.py "2+3*4"
py -3 run.py --deg "sin(30)"
py -3 run.py --ans 5 "ans+1"
```

Omit the expression to run in stdin batch mode (`#deg`, `#rad`, `#ans N`
directives; one expression per line; blank line or EOF ends the batch). Errors
print `Error: <kind>` to stderr with exit code 1 in single-shot mode, or as a
line on stdout in stdin mode. `calc.m` does not use `eval`/`feval`.
See the [protocol](../../spec/SPEC.md).
