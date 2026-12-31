# Common Lisp

Requires SBCL with its standard libraries. The expression parser is in `calc.lisp`.

No build step is required. Run from this folder.

```sh
sbcl --script calc.lisp "2+3*4"
```

Omit the expression for stdin mode. See the [protocol](../../spec/SPEC.md) and [manifest](meta.json).
