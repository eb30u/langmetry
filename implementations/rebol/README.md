# Rebol 3

Use the Oldes Windows x64 bulk interpreter as `rebol3-bulk-windows-x64.exe` on PATH and Python 3 for process I/O. No build step is needed. From this directory run `py -3 run.py "2+3*4"`. Omit the argument for a redirected batch and close stdin at the end. Input is buffered until EOF. Persistent latency is unsupported.

The Rebol script handles tokenization, parsing, state, evaluation, angle conversion and the hyperbolic functions. The launcher routes failed CLI output to stderr. See the [protocol](../../spec/SPEC.md).
