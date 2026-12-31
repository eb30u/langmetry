# Pike

Requires pike8.0. Pike 8.0 with standard Math, String and Stdio modules. A one-token scanner drives a Pratt parser. Tested on Ubuntu under WSL.

Build and run from this folder with the toolchain available.

```sh
pike8.0 calc.pike "2+3*4"
```

Omit the expression for line-based stdin. See [SPEC](../../spec/SPEC.md).
