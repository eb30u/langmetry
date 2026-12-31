# Objective-C

Native Objective-C implementation using a custom root class, the GNU
Objective-C runtime (`libobjc`) and libm. The tokenizer (`PCTokenizer`),
recursive-descent parser/evaluator (`PCEvaluator`) and CLI (`PCCLI`) are
implemented as Objective-C classes in `calc.m`.

Build and run from this folder with the toolchain available (the build script
locates the extracted GCC/Objective-C overlay at `../../.tools/v35/linux/usr`,
overridable with `POLYCALC_OBJC_OVERLAY`):

```sh
bash build.sh
bash run.sh "2+3*4"
bash run.sh --deg "sin(90)"
```

Omit the expression for line-based stdin. See [SPEC](../../spec/SPEC.md).
