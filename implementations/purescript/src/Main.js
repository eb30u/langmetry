import fs from "node:fs";

export const getArgs = () => process.argv.slice(2);

export const readStdin = () => {
  try {
    return fs.readFileSync(0, "utf8");
  } catch (e) {
    return "";
  }
};

export const writeStdout = (s) => () => {
  process.stdout.write(s);
};

export const writeStderr = (s) => () => {
  process.stderr.write(s);
};

export const setExitCode = (code) => () => {
  process.exitCode = code;
};

export const arrayLength = (xs) => xs.length;

export const arrayIndex = (i) => (xs) => (i >= 0 && i < xs.length ? xs[i] : "");

export const strLength = (s) => s.length;

export const charAt = (i) => (s) => (i >= 0 && i < s.length ? s.charAt(i) : "");

export const substring = (start) => (end) => (s) => s.slice(start, end);

export const lowerString = (s) => s.toLowerCase();

export const parseNumber = (s) => Number(s);

export const numberToString = (n) => {
  if (n === 0) return "0";
  return String(n);
};

export const intToNumber = (i) => i;

export const intFromNumber = (n) => Math.trunc(n);

export const isFiniteNumber = (n) => Number.isFinite(n);

export const isNaNNumber = (n) => Number.isNaN(n);

export const isIntegerNumber = (n) => Number.isInteger(n);

export const mathPi = Math.PI;

export const mathE = Math.E;

export const mathAbs = (x) => Math.abs(x);

export const mathSqrt = (x) => Math.sqrt(x);

export const mathCbrt = (x) => Math.cbrt(x);

export const mathLn = (x) => Math.log(x);

export const mathLog10 = (x) => Math.log10(x);

export const mathLog2 = (x) => Math.log2(x);

export const mathExp = (x) => Math.exp(x);

export const mathSin = (x) => Math.sin(x);

export const mathCos = (x) => Math.cos(x);

export const mathTan = (x) => Math.tan(x);

export const mathAsin = (x) => Math.asin(x);

export const mathAcos = (x) => Math.acos(x);

export const mathAtan = (x) => Math.atan(x);

export const mathSinh = (x) => Math.sinh(x);

export const mathCosh = (x) => Math.cosh(x);

export const mathTanh = (x) => Math.tanh(x);

export const mathAsinh = (x) => Math.asinh(x);

export const mathAcosh = (x) => Math.acosh(x);

export const mathAtanh = (x) => Math.atanh(x);

export const mathFloor = (x) => Math.floor(x);

export const mathCeil = (x) => Math.ceil(x);

export const mathPow = (x) => (y) => Math.pow(x, y);

export const mathFmod = (x) => (y) => x % y;

// Constant-stack outer driver for stdin line evaluation. PureScript Effect values are
// zero-argument thunks; stepFn is curried (input)(len)(pos)(ans)(deg) -> Effect LineStep.
export const runLineLoopFFI = (input) => (len) => (pos0) => (ans0) => (deg0) => (stepFn) => () => {
  let pos = pos0;
  let ans = ans0;
  let deg = deg0;
  while (pos < len) {
    const next = stepFn(input)(len)(pos)(ans)(deg)();
    if (next.done) break;
    pos = next.pos;
    ans = next.ans;
    deg = next.deg;
  }
};
