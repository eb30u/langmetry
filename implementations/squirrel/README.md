# Squirrel

Use Python 3 and Squirrel 3.1 built with SQUSEDOUBLE. Supply sq-double.exe locally or a matching sq on PATH. The Python launcher transports arguments. The expression parser is in `calc.nut`.

No build step is required. Run from this folder.

```sh
py -3 run.py "2+3*4"
```

Omit the expression for stdin mode. See the [protocol](../../spec/SPEC.md) and [manifest](meta.json).
