'use strict';

// Polycalc engineering calculator — dependency-free Node.js implementation.

const fs = require('fs');

class CalcError extends Error {
  constructor(kind) {
    super(kind);
    this.kind = kind;
  }
}

function fail(kind) {
  throw new CalcError(kind);
}

const CONSTANTS = {
  pi: Math.PI,
  e: Math.E,
  tau: 2 * Math.PI,
  phi: (1 + Math.sqrt(5)) / 2,
};

const FUNCTIONS = new Set([
  'sqrt', 'cbrt', 'abs', 'ln', 'log', 'log2', 'exp',
  'sin', 'cos', 'tan', 'asin', 'acos', 'atan',
  'sinh', 'cosh', 'tanh', 'asinh', 'acosh', 'atanh',
  'floor', 'ceil', 'round',
]);

function isConstantName(name) {
  return name === 'ans' || Object.prototype.hasOwnProperty.call(CONSTANTS, name);
}

// --- Tokenizer -------------------------------------------------------------

function isDigit(ch) {
  return ch >= '0' && ch <= '9';
}

function isIdentStart(ch) {
  return (ch >= 'a' && ch <= 'z') || (ch >= 'A' && ch <= 'Z') || ch === '_';
}

function isIdentPart(ch) {
  return isIdentStart(ch) || isDigit(ch);
}

function tokenize(input) {
  const tokens = [];
  let i = 0;
  const n = input.length;

  while (i < n) {
    const ch = input[i];

    if (ch === ' ' || ch === '\t' || ch === '\r' || ch === '\n') {
      i++;
      continue;
    }

    // Number: digits with optional fraction and optional exponent.
    if (isDigit(ch) || (ch === '.' && i + 1 < n && isDigit(input[i + 1]))) {
      const start = i;
      while (i < n && isDigit(input[i])) i++;
      if (i < n && input[i] === '.') {
        i++;
        while (i < n && isDigit(input[i])) i++;
      }
      // Exponent only when e/E is followed by optional sign and at least one digit.
      if (i < n && (input[i] === 'e' || input[i] === 'E')) {
        let j = i + 1;
        if (j < n && (input[j] === '+' || input[j] === '-')) j++;
        if (j < n && isDigit(input[j])) {
          i = j;
          while (i < n && isDigit(input[i])) i++;
        }
      }
      const text = input.slice(start, i);
      const value = Number(text);
      if (!Number.isFinite(value)) fail('overflow');
      tokens.push({ type: 'number', value });
      continue;
    }

    if (isIdentStart(ch)) {
      const start = i;
      i++;
      while (i < n && isIdentPart(input[i])) i++;
      tokens.push({ type: 'ident', value: input.slice(start, i) });
      continue;
    }

    if (ch === '+' || ch === '-' || ch === '*' || ch === '/' ||
        ch === '^' || ch === '!' || ch === '%' || ch === '(' || ch === ')') {
      tokens.push({ type: ch, value: ch });
      i++;
      continue;
    }

    fail('syntax');
  }

  return tokens;
}

// --- Evaluation helpers ----------------------------------------------------

function checkFinite(v) {
  if (!Number.isFinite(v)) fail('overflow');
  return v;
}

function factorial(x) {
  if (x < 0 || !Number.isInteger(x)) fail('domain');
  if (x > 170) fail('overflow');
  let r = 1;
  for (let k = 2; k <= x; k++) {
    r *= k;
    if (!Number.isFinite(r)) fail('overflow');
  }
  return r;
}

function callFunction(name, x, ctx) {
  let r;
  switch (name) {
    case 'sqrt':
      if (x < 0) fail('domain');
      r = Math.sqrt(x);
      break;
    case 'cbrt':
      if (Math.cbrt) {
        r = Math.cbrt(x);
      } else {
        r = x === 0 ? 0 : Math.sign(x) * Math.pow(Math.abs(x), 1 / 3);
      }
      break;
    case 'abs':
      r = Math.abs(x);
      break;
    case 'ln':
      if (x <= 0) fail('domain');
      r = Math.log(x);
      break;
    case 'log':
      if (x <= 0) fail('domain');
      r = Math.log10 ? Math.log10(x) : Math.log(x) / Math.LN10;
      break;
    case 'log2':
      if (x <= 0) fail('domain');
      r = Math.log2 ? Math.log2(x) : Math.log(x) / Math.LN2;
      break;
    case 'exp':
      r = Math.exp(x);
      break;
    case 'sin':
      r = Math.sin(ctx.deg ? x * Math.PI / 180 : x);
      break;
    case 'cos':
      r = Math.cos(ctx.deg ? x * Math.PI / 180 : x);
      break;
    case 'tan':
      r = Math.tan(ctx.deg ? x * Math.PI / 180 : x);
      break;
    case 'asin':
      if (x < -1 || x > 1) fail('domain');
      r = Math.asin(x);
      if (ctx.deg) r = r * 180 / Math.PI;
      break;
    case 'acos':
      if (x < -1 || x > 1) fail('domain');
      r = Math.acos(x);
      if (ctx.deg) r = r * 180 / Math.PI;
      break;
    case 'atan':
      r = Math.atan(x);
      if (ctx.deg) r = r * 180 / Math.PI;
      break;
    case 'sinh':
      r = Math.sinh(x);
      break;
    case 'cosh':
      r = Math.cosh(x);
      break;
    case 'tanh':
      r = Math.tanh(x);
      break;
    case 'asinh':
      if (Math.asinh) {
        r = Math.asinh(x);
      } else {
        r = Math.log(x + Math.sqrt(x * x + 1));
      }
      break;
    case 'acosh':
      if (x < 1) fail('domain');
      if (Math.acosh) {
        r = Math.acosh(x);
      } else {
        r = Math.log(x + Math.sqrt(x * x - 1));
      }
      break;
    case 'atanh':
      if (x <= -1 || x >= 1) fail('domain');
      if (Math.atanh) {
        r = Math.atanh(x);
      } else {
        r = 0.5 * Math.log((1 + x) / (1 - x));
      }
      break;
    case 'floor':
      r = Math.floor(x);
      break;
    case 'ceil':
      r = Math.ceil(x);
      break;
    case 'round':
      r = x >= 0 ? Math.floor(x + 0.5) : -Math.floor(-x + 0.5);
      break;
    default:
      fail('syntax');
  }
  return checkFinite(r);
}

// --- Parser / evaluator ----------------------------------------------------

class Parser {
  constructor(tokens, ctx) {
    this.tokens = tokens;
    this.pos = 0;
    this.ctx = ctx;
  }

  peek() {
    return this.pos < this.tokens.length ? this.tokens[this.pos] : null;
  }

  next() {
    return this.tokens[this.pos++];
  }

  parse() {
    if (this.tokens.length === 0) fail('syntax');
    const value = this.parseExpr();
    if (this.pos < this.tokens.length) fail('syntax');
    return value;
  }

  parseExpr() {
    let value = this.parseTerm();
    for (;;) {
      const tok = this.peek();
      if (!tok || (tok.type !== '+' && tok.type !== '-')) break;
      this.next();
      const rhs = this.parseTerm();
      value = tok.type === '+'
        ? checkFinite(value + rhs)
        : checkFinite(value - rhs);
    }
    return value;
  }

  parseTerm() {
    let value = this.parseUnary();
    for (;;) {
      const tok = this.peek();
      if (!tok) break;

      if (tok.type === '*' || tok.type === '/') {
        this.next();
        const rhs = this.parseUnary();
        if (tok.type === '*') {
          value = checkFinite(value * rhs);
        } else {
          if (rhs === 0) fail('division by zero');
          value = checkFinite(value / rhs);
        }
      } else if (tok.type === 'ident' && tok.value === 'mod') {
        this.next();
        const rhs = this.parseUnary();
        if (rhs === 0) fail('division by zero');
        value = checkFinite(value % rhs);
      } else if (this.isImplicitMultiplication(tok)) {
        const rhs = this.parseUnary();
        value = checkFinite(value * rhs);
      } else {
        break;
      }
    }
    return value;
  }

  isImplicitMultiplication(tok) {
    const prev = this.pos > 0 ? this.tokens[this.pos - 1] : null;
    if (!prev) return false;
    const leftOk = prev.type === 'number' || prev.type === ')' ||
      (prev.type === 'ident' && isConstantName(prev.value));
    if (!leftOk) return false;
    const rightOk = tok.type === '(' ||
      (tok.type === 'ident' && (isConstantName(tok.value) || FUNCTIONS.has(tok.value)));
    return rightOk;
  }

  parseUnary() {
    const tok = this.peek();
    if (tok && (tok.type === '+' || tok.type === '-')) {
      this.next();
      const value = this.parseUnary();
      return tok.type === '-' ? checkFinite(-value) : value;
    }
    return this.parsePower();
  }

  parsePower() {
    const base = this.parsePostfix();
    const tok = this.peek();
    if (tok && tok.type === '^') {
      this.next();
      const exp = this.parseUnary();
      if (base === 0 && exp < 0) fail('domain');
      if (base < 0 && !Number.isInteger(exp)) fail('domain');
      const r = Math.pow(base, exp);
      return checkFinite(r);
    }
    return base;
  }

  parsePostfix() {
    let value = this.parsePrimary();
    for (;;) {
      const tok = this.peek();
      if (!tok || (tok.type !== '!' && tok.type !== '%')) break;
      this.next();
      if (tok.type === '!') {
        value = factorial(value);
      } else {
        value = checkFinite(value / 100);
      }
    }
    return value;
  }

  parsePrimary() {
    const tok = this.peek();
    if (!tok) fail('syntax');

    if (tok.type === 'number') {
      this.next();
      return tok.value;
    }

    if (tok.type === '(') {
      this.next();
      const value = this.parseExpr();
      const close = this.peek();
      if (!close || close.type !== ')') fail('syntax');
      this.next();
      return value;
    }

    if (tok.type === 'ident') {
      const name = tok.value;
      if (isConstantName(name)) {
        this.next();
        return name === 'ans' ? this.ctx.ans : CONSTANTS[name];
      }
      if (FUNCTIONS.has(name)) {
        this.next();
        const open = this.peek();
        if (!open || open.type !== '(') fail('syntax');
        this.next();
        const arg = this.parseExpr();
        const close = this.peek();
        if (!close || close.type !== ')') fail('syntax');
        this.next();
        return callFunction(name, arg, this.ctx);
      }
      fail('syntax');
    }

    fail('syntax');
  }
}

function evaluate(expr, ctx) {
  const tokens = tokenize(expr);
  const parser = new Parser(tokens, ctx);
  return parser.parse();
}

function formatNumber(value) {
  if (Object.is(value, -0)) value = 0;
  return String(value);
}

// --- CLI -------------------------------------------------------------------

function parseAnsValue(text) {
  const value = Number(text);
  if (Number.isNaN(value)) fail('syntax');
  if (!Number.isFinite(value)) fail('overflow');
  return value;
}

function runStdin(ctx) {
  let input = '';
  try {
    input = fs.readFileSync(0, 'utf8');
  } catch (e) {
    input = '';
  }
  const lines = input.split(/\r?\n/);
  const out = [];

  for (const rawLine of lines) {
    const line = rawLine.trim();
    if (line === '') break;

    if (line.startsWith('#')) {
      const parts = line.slice(1).trim().split(/\s+/);
      const directive = parts[0];
      if (directive === 'deg') {
        ctx.deg = true;
      } else if (directive === 'rad') {
        ctx.deg = false;
      } else if (directive === 'ans' && parts.length > 1) {
        try {
          ctx.ans = parseAnsValue(parts[1]);
        } catch (e) {
          // Ignore invalid #ans directives.
        }
      }
      continue;
    }

    try {
      const value = evaluate(line, ctx);
      out.push(formatNumber(value));
      ctx.ans = value;
    } catch (e) {
      if (e instanceof CalcError) {
        out.push(`Error: ${e.kind}`);
      } else {
        out.push('Error: syntax');
      }
    }
  }

  if (out.length > 0) {
    process.stdout.write(out.join('\n') + '\n');
  }
}

function main() {
  const args = process.argv.slice(2);
  const ctx = { deg: false, ans: 0 };
  const positional = [];

  for (let i = 0; i < args.length; i++) {
    const arg = args[i];
    if (arg === '--deg') {
      ctx.deg = true;
    } else if (arg === '--rad') {
      ctx.deg = false;
    } else if (arg === '--ans') {
      if (i + 1 >= args.length) {
        process.stderr.write('Error: syntax\n');
        process.exit(1);
      }
      try {
        ctx.ans = parseAnsValue(args[++i]);
      } catch (e) {
        process.stderr.write(`Error: ${e instanceof CalcError ? e.kind : 'syntax'}\n`);
        process.exit(1);
      }
    } else if (arg === '--help') {
      process.stdout.write('Usage: node calc.js [--deg] [--ans <number>] "<expr>"\n');
      process.exit(0);
    } else {
      positional.push(arg);
    }
  }

  if (positional.length === 0) {
    runStdin(ctx);
    process.exit(0);
  }

  const expr = positional.join(' ');
  try {
    const value = evaluate(expr, ctx);
    process.stdout.write(formatNumber(value) + '\n');
    process.exit(0);
  } catch (e) {
    const kind = e instanceof CalcError ? e.kind : 'syntax';
    process.stderr.write(`Error: ${kind}\n`);
    process.exit(1);
  }
}

main();
