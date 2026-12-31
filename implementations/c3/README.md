# C3

Use C3C for the native Windows build. The expression parser is in `calc.c3`.

Build and run from this folder.

```sh
c3c compile calc.c3 -o calc
./calc.exe "2+3*4"
```

Omit the expression for stdin mode. See the [protocol](../../spec/SPEC.md) and [manifest](meta.json).
