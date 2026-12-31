# Nickle

Requires nickle. Nickle 2.97, standard library with Math and File. Tested on Ubuntu under WSL. Tokenizer and precedence parser use Nickle numbers, with 80-bit working precision for transcendental primitives.

Build and run from this folder with the toolchain available.

```sh
nickle calc.5c "2+3*4"
```

Omit the expression for line-based stdin. See [SPEC](../../spec/SPEC.md).
