# Smalltalk

Requires PharoConsole, py. Pharo 14 image and VM, Python 3 for argument transport. Set PHARO_IMAGE and PHARO_VM for a custom headless installation. The Smalltalk parser handles all evaluation.

Build and run from this folder with the toolchain available.

```sh
py -3 run_st.py "2+3*4"
```

Omit the expression for line-based stdin. See [SPEC](../../spec/SPEC.md).
