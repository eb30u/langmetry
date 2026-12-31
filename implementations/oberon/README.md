# Polycalc — Oberon (OBNC 0.17.2)

Independent implementation in Oberon-07 (`calc.Mod`) with a hand-written
tokenizer and Pratt/recursive-descent parser/evaluator. All expression logic
lives in `calc.Mod`; standard OBNC modules are used for I/O and scalar math.

## Build

```powershell
cmd /c build.cmd
```

`build.cmd` locates the bundled OBNC 0.17.2 toolchain under
`.tools/v35/obnc/obnc-0.17.2`, puts it on `PATH`, and builds `calc.exe`.

## Run

```powershell
py -3 run.py "2 + 3"
py -3 run.py --deg "sin(90)"
py -3 run.py --ans 5 "ans + 2"
Get-Content exprs.txt | py -3 run.py
```

`run.py` only adds the OBNC directory to `PATH` for the runtime DLLs and
forwards arguments, standard streams, and the exit code to `calc.exe`.

## Notes

- Results are formatted to 15 significant digits from double-precision values.
- Error kinds: `syntax`, `division by zero`, `domain`, `overflow`.
- Errors go to stderr with exit code 1 in single-shot mode; in stdin mode they
  are printed to stdout and evaluation continues, with `ans` updated only on
  success.
