# Imba

Use the Imba compiler and Node.js. The generated JavaScript is a build product. The expression parser is in `calc.imba`.

Build and run from this folder.

```sh
imbac calc.imba
node calc.js "2+3*4"
```

Omit the expression for stdin mode. See the [protocol](../../spec/SPEC.md) and [manifest](meta.json).
