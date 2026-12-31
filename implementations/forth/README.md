# Forth

Requires gforth. Requires Gforth 0.7.3 with floating point and extended math. Uses separate data and floating stacks and a table of trusted execution tokens. Input never reaches the Forth interpreter. Tested on Ubuntu under WSL.

Build and run from this folder with the toolchain available.

```sh
gforth calc.fs "2+3*4"
```

Omit the expression for line-based stdin. See [SPEC](../../spec/SPEC.md).
