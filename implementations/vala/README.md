# Vala

Requires valac. GLib, GObject, GCC and libm. Native build from Vala emitted C.

Build and run from this folder with the toolchain available.

```sh
valac -X -lm -o calc calc.vala
./calc "2+3*4"
```

Omit the expression for line-based stdin. See [SPEC](../../spec/SPEC.md).
