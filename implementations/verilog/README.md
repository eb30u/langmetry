# Verilog (SystemVerilog) implementation

Independent Polycalc calculator in SystemVerilog (`calc.sv`, compiled
with Icarus Verilog 12.0 `-g2012` and simulated by `vvp`): hand-written
tokenizer and recursive-descent parser/evaluator implementing the full
V3.5 spec — operators/precedence, implicit multiplication, postfix
`!`/`%`, `mod` (fmod with dividend sign, computed by exact binary
remainder reduction without quotient overflow), right-associative
`^`, constants, `ans`, all 22 functions, RAD/DEG, and exact error kinds.

Double-precision arithmetic uses Verilog `real` and the IEEE math
system functions (`$sqrt`, `$ln`, `$log10`, `$exp`, `$sin`, `$cos`,
`$tan`, `$asin`, `$acos`, `$atan`, `$sinh`, `$cosh`, `$tanh`, `$asinh`,
`$acosh`, `$atanh`, `$floor`, `$ceil`, `$pow`); domain and overflow
conditions are checked before calling them.

Build and run (inside WSL):

```
bash build.sh                     # produces calc.vvp
python3 run.py [--deg|--rad] [--ans N] <expr>
```

With no expression, `vvp` reads stdin directly (`#deg`/`#rad`/`#ans N`
directives, blank line or EOF ends the session). `run.py` only bridges
process arguments (written to a temporary file passed via `+ARGFILE=`)
and routes nonzero-exit error lines from stdout to stderr.
