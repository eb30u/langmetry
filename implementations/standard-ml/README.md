# Standard ML

Requires Python 3 for argument transport and Poly/ML 5.7.1 for evaluation. Put poly on PATH. The expression parser is in `calc.sml`.

No build step is required. Run from this folder.

```sh
py -3 run_sml.py "2+3*4"
```

Omit the expression for stdin mode. See the [protocol](../../spec/SPEC.md) and [manifest](meta.json).
