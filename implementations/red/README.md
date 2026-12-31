# Red implementation

Independent Polycalc calculator in Red 0.6.6 (`calc.red`): hand-written
tokenizer and recursive-descent parser/evaluator for the full V3.5 spec
(operators/precedence, implicit multiplication, postfix `!`/`%`,
right-associative `^`, constants, `ans`, all 22 functions, RAD/DEG,
exact error kinds).

Run:

```
py -3 run.py [--deg|--rad] [--ans N] <expr>
```

With no expression, reads expressions from stdin (`#deg`/`#rad`/`#ans N`
directives, blank line or EOF ends the session).

`run.py` is a thin process bridge only: it locates the bundled Red CLI
in `.tools/v35/red/`, forwards argv/stdin, and routes single-shot error
lines to stderr because the Red CLI reports them on stdout.
