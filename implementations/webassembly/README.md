# WebAssembly implementation

Independent Polycalc calculator in WebAssembly text format (`calc.wat`),
compiled to `calc.wasm` with WABT `wat2wasm` 1.0.42 and executed on the
Node.js V8 WebAssembly engine.

`calc.wat` contains the complete hand-written tokenizer, recursive-descent
parser/evaluator, state (`ans`, RAD/DEG mode) and error classification in
WebAssembly linear memory and globals, using native `f64` arithmetic
(`sqrt`, `floor`, `ceil`, `abs`, `add`, `sub`, `mul`, `div`). `mod` is an
exact binary-remainder reduction (`fmod`, sign of dividend). Transcendental
scalar functions call the standard host `Math.*` libm functions via WASM
imports; `parse_f64` converts tokenizer-validated number substrings to f64.

`run.js` and `run.py` are thin host bridges only: they load the module,
move input bytes into linear memory, format the final numeric result,
forward lines to stdout/stderr, and propagate the exit code.

Build and run (Windows, native):

```
py -3 build.py                        # produces calc.wasm
py -3 run.py [--deg|--rad] [--ans N] <expr>
```

With no expression, reads stdin (`#deg`/`#rad`/`#ans N` directives,
blank line or EOF ends the session).
