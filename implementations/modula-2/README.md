# Modula-2 implementation

Independent Polycalc calculator in Modula-2 (`calc.mod`, GNU Modula-2
13.3.0): hand-written tokenizer, Pratt parser building a small node
tree, and evaluator for the full V3.5 spec (operators/precedence,
implicit multiplication, postfix `!`/`%`, `mod`, right-associative
`^`, constants, `ans`, all 22 functions, RAD/DEG, exact error kinds).
Scalar math comes from C libm via the bundled local `libm.def`
(system libm declarations plus hyperbolic/log2/fmod); process exit uses
`_Exit` from the bundled local `libc.def`. Number literals are parsed
in LONGREAL and range-checked to double precision.

Build and run (inside WSL, toolchain overlay in `.tools/v35/linux`):

```
bash build.sh          # produces ./calc
python3 run.py [--deg|--rad] [--ans N] <expr>
```

With no expression, reads expressions from stdin (`#deg`/`#rad`/`#ans N`
directives, blank line or EOF ends the session). `build.sh` prepares
the local gm2 overlay layout (see `mapmods.py`); `run.py` is a thin
process bridge that only forwards I/O and sets `LD_LIBRARY_PATH`.
