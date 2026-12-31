# Icon

Requires icont, iconx. Icon 9.4.3 translator and executor on Ubuntu/WSL. Recursive descent with explicit token records and failure checks. Use iconx explicitly for the compiled bytecode.

Build and run from this folder with the toolchain available.

```sh
icont -s -o calc calc.icn
iconx calc "2+3*4"
```

Omit the expression for line-based stdin. See [SPEC](../../spec/SPEC.md).
