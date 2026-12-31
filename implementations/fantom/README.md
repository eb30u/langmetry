# Fantom

Requires java, py. Set FAN_HOME to Fantom 1.0.84. Use Java 17 and Python 3. The launcher passes literal arguments directly to the Fantom JVM script compiler. Only sys is used.

Build and run from this folder with the toolchain available.

```sh
py -3 run.py "2+3*4"
```

Omit the expression for line-based stdin. See [SPEC](../../spec/SPEC.md).
