# Koka

Requires koka, gcc. Koka 3.2.9 with MinGW GCC. Requires the MinGW runtime on PATH. C bindings provide primitive math, formatting and byte IO.

Build and run from this folder with the toolchain available.

```sh
koka --builddir=build35 --output=calc.exe --cc=gcc -O2 calc.kk
py -3 launch.py "2+3*4"
```

Omit the expression for line-based stdin. See [SPEC](../../spec/SPEC.md).

Python 3.9+ launcher strips the single leading LF emitted by the MinGW runtime on stderr. It forwards stdin, stdout and exit status unchanged. Include launcher cost in any future timings.
