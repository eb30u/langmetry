# Scheme

Use the bare scheme-script command from Petite Chez Scheme 8.4. The absolute launcher path changes argument handling on the tested Windows host. The expression parser is in `calc.ss`.

No build step is required. Run from this folder.

```sh
scheme-script calc.ss "2+3*4"
```

Omit the expression for stdin mode. See the [protocol](../../spec/SPEC.md) and [manifest](meta.json).
