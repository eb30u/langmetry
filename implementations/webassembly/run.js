// Thin WebAssembly host bridge for the Polycalc WAT implementation.
// All tokenizer/parser/evaluator/error logic runs inside calc.wasm.
// This host only supplies scalar libm functions (Math.*), conversion of
// already-validated decimal number strings to f64, final number-to-text
// formatting, and stdout/stderr/exit-code bridging.

"use strict";
const fs = require("fs");
const path = require("path");

const here = __dirname;
const wasmBytes = fs.readFileSync(path.join(here, "calc.wasm"));

const outLines = [];
const errLines = [];
let memory = null;
const decoder = new TextDecoder();

const imports = {
  math: {
    pow: Math.pow,
    sin: Math.sin,
    cos: Math.cos,
    tan: Math.tan,
    asin: Math.asin,
    acos: Math.acos,
    atan: Math.atan,
    sinh: Math.sinh,
    cosh: Math.cosh,
    tanh: Math.tanh,
    asinh: Math.asinh,
    acosh: Math.acosh,
    atanh: Math.atanh,
    exp: Math.exp,
    ln: Math.log,
    log10: Math.log10,
    log2: Math.log2,
    cbrt: Math.cbrt,
  },
  h: {
    parse_f64: (ptr, len) => Number(decoder.decode(new Uint8Array(memory.buffer, ptr, len))),
    num_line: (v) => {
      outLines.push((v === 0 ? "0" : String(v)) + "\n");
    },
    put: (ptr, len, stream) => {
      const text = decoder.decode(new Uint8Array(memory.buffer, ptr, len));
      if (stream === 0) outLines.push(text);
      else errLines.push(text);
    },
  },
};

const instance = new WebAssembly.Instance(new WebAssembly.Module(wasmBytes), imports);
memory = instance.exports.mem;
const inBufAddr = Number(instance.exports.in_buf_addr.value !== undefined
  ? instance.exports.in_buf_addr.value
  : instance.exports.in_buf_addr);

function writeInput(buf) {
  new Uint8Array(memory.buffer, inBufAddr, buf.length).set(buf);
}

const args = process.argv.slice(2);
let exitCode = 0;
if (args.length > 0) {
  const buf = Buffer.from(args.join("\n"), "utf8");
  writeInput(buf);
  exitCode = instance.exports.run_cli(buf.length) | 0;
} else {
  const buf = fs.readFileSync(0);
  writeInput(buf);
  instance.exports.run_stdin(buf.length);
  exitCode = 0;
}

if (outLines.length) process.stdout.write(outLines.join(""));
if (errLines.length) process.stderr.write(errLines.join(""));
process.exitCode = exitCode;
