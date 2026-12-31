# Fish

Requires fish, cc. Fish 3.7 under Ubuntu/WSL. The shell implements the scanner, grammar, evaluation, state, angles, factorial and CLI protocol. A C math binding handles one binary64 primitive at a time because fish math limits large outputs. Requires libc and libm.

Build and run from this folder with the toolchain available.

```sh
cc -O2 primitive.c -lm -o primitive
fish --no-config calc.fish "2+3*4"
```

Omit the expression for line-based stdin. See [SPEC](../../spec/SPEC.md).
