// Polycalc engineering calculator — TypeScript implementation.
// Runs directly with Node 24+ (type stripping); no dependencies.

declare function require(name: string): any;
declare const process: any;

const fs = require("fs");

class CalcError extends Error {
  kind: string;
  constructor(kind: string) {
    super(kind);
    this.kind = kind;
  }
}

interface Token {
  type: string; // "num" | "ident" | "op" | "eof"
  value: string;
  num: number;
}

const CONSTANTS: { [name: string]: number } = {
  pi: Math.PI,
  e: Math.E,
  tau: Math.PI * 2,
  phi: (1 + Math.sqrt(5)) / 2,
};

const FUNCTIONS: { [name: string]: boolean } = {
  sqrt: true,
  cbrt: true,
  abs: true,
  ln: true,
  log: true,
  log2: true,
  exp: true,
  sin: true,
  cos: true,
  tan: true,
  asin: true,
  acos: true,
  atan: true,
  sinh: true,
  cosh: true,
  tanh: true,
  asinh: true,
  acosh: true,
  atanh: true,
  floor: true,
  ceil: true,
  round: true,
};

function isDigit(ch: string): boolean {
  return ch >= "0" && ch <= "9";
}

function isIdentStart(ch: string): boolean {
  return (ch >= "a" && ch <= "z") || (ch >= "A" && ch <= "Z") || ch === "_";
}

function isIdentPart(ch: string): boolean {
  return isIdentStart(ch) || isDigit(ch);
}

function tokenize(input: string): Token[] {
  const tokens: Token[] = [];
  const s = input;
  const n = s.length;
  let i = 0;

  while (i < n) {
    const ch = s[i];

    if (ch === " " || ch === "\t" || ch === "\r" || ch === "\n") {
      i++;
      continue;
    }

    if (isDigit(ch) || ch === ".") {
      const start = i;
      if (ch === ".") {
        if (i + 1 >= n || !isDigit(s[i + 1])) {
          throw new CalcError("syntax");
        }
        i++;
        while (i < n && isDigit(s[i])) i++;
      } else {
        while (i < n && isDigit(s[i])) i++;
        if (i < n && s[i] === ".") {
          i++;
          while (i < n && isDigit(s[i])) i++;
        }
      }

      // Exponent only when e/E is followed by optional sign and >=1 digit.
      if (i < n && (s[i] === "e" || s[i] === "E")) {
        let j = i + 1;
        if (j < n && (s[j] === "+" || s[j] === "-")) j++;
        if (j < n && isDigit(s[j])) {
          while (j < n && isDigit(s[j])) j++;
          i = j;
        }
      }

      const text = s.slice(start, i);
      const num = Number(text);
      if (!Number.isFinite(num)) {
        throw new CalcError("overflow");
      }
      tokens.push({ type: "num", value: text, num: num });
      continue;
    }

    if (isIdentStart(ch)) {
      const start = i;
      i++;
      while (i < n && isIdentPart(s[i])) i++;
      const name = s.slice(start, i);
      tokens.push({ type: "ident", value: name, num: 0 });
      continue;
    }

    if (
      ch === "+" ||
      ch === "-" ||
      ch === "*" ||
      ch === "/" ||
      ch === "^" ||
      ch === "!" ||
      ch === "%" ||
      ch === "(" ||
      ch === ")"
    ) {
      tokens.push({ type: "op", value: ch, num: 0 });
      i++;
      continue;
    }

    throw new CalcError("syntax");
  }

  tokens.push({ type: "eof", value: "", num: 0 });
  return tokens;
}

function ensureFinite(v: number): number {
  if (!Number.isFinite(v)) {
    throw new CalcError("overflow");
  }
  return v;
}

function factorial(x: number): number {
  if (!Number.isInteger(x) || x < 0) {
    throw new CalcError("domain");
  }
  if (x > 170) {
    throw new CalcError("overflow");
  }
  let result = 1;
  for (let k = 2; k <= x; k++) {
    result *= k;
  }
  return ensureFinite(result);
}

function callFunction(name: string, x: number, deg: boolean): number {
  const toRad = (v: number): number => (v * Math.PI) / 180;
  const fromRad = (v: number): number => (v * 180) / Math.PI;
  let r: number;

  switch (name) {
    case "sqrt":
      if (x < 0) throw new CalcError("domain");
      r = Math.sqrt(x);
      break;
    case "cbrt":
      r = Math.cbrt(x);
      break;
    case "abs":
      r = Math.abs(x);
      break;
    case "ln":
      if (x <= 0) throw new CalcError("domain");
      r = Math.log(x);
      break;
    case "log":
      if (x <= 0) throw new CalcError("domain");
      r = Math.log10(x);
      break;
    case "log2":
      if (x <= 0) throw new CalcError("domain");
      r = Math.log2(x);
      break;
    case "exp":
      r = Math.exp(x);
      break;
    case "sin":
      r = Math.sin(deg ? toRad(x) : x);
      break;
    case "cos":
      r = Math.cos(deg ? toRad(x) : x);
      break;
    case "tan":
      r = Math.tan(deg ? toRad(x) : x);
      break;
    case "asin":
      if (x < -1 || x > 1) throw new CalcError("domain");
      r = Math.asin(x);
      if (deg) r = fromRad(r);
      break;
    case "acos":
      if (x < -1 || x > 1) throw new CalcError("domain");
      r = Math.acos(x);
      if (deg) r = fromRad(r);
      break;
    case "atan":
      r = Math.atan(x);
      if (deg) r = fromRad(r);
      break;
    case "sinh":
      r = Math.sinh(x);
      break;
    case "cosh":
      r = Math.cosh(x);
      break;
    case "tanh":
      r = Math.tanh(x);
      break;
    case "asinh":
      r = Math.asinh(x);
      break;
    case "acosh":
      if (x < 1) throw new CalcError("domain");
      r = Math.acosh(x);
      break;
    case "atanh":
      if (x <= -1 || x >= 1) throw new CalcError("domain");
      r = Math.atanh(x);
      break;
    case "floor":
      r = Math.floor(x);
      break;
    case "ceil":
      r = Math.ceil(x);
      break;
    case "round":
      r = x >= 0 ? Math.floor(x + 0.5) : -Math.floor(-x + 0.5);
      break;
    default:
      throw new CalcError("syntax");
  }

  return ensureFinite(r);
}

class Parser {
  tokens: Token[];
  pos: number;
  deg: boolean;
  ans: number;

  constructor(tokens: Token[], deg: boolean, ans: number) {
    this.tokens = tokens;
    this.pos = 0;
    this.deg = deg;
    this.ans = ans;
  }

  peek(): Token {
    return this.tokens[this.pos];
  }

  next(): Token {
    const t = this.tokens[this.pos];
    if (t.type !== "eof") this.pos++;
    return t;
  }

  parse(): number {
    if (this.peek().type === "eof") {
      throw new CalcError("syntax");
    }
    const v = this.parseAddSub();
    if (this.peek().type !== "eof") {
      throw new CalcError("syntax");
    }
    return v;
  }

  parseAddSub(): number {
    let left = this.parseMulDiv();
    while (true) {
      const t = this.peek();
      if (t.type === "op" && (t.value === "+" || t.value === "-")) {
        this.next();
        const right = this.parseMulDiv();
        if (t.value === "+") {
          left = ensureFinite(left + right);
        } else {
          left = ensureFinite(left - right);
        }
      } else {
        break;
      }
    }
    return left;
  }

  isImplicitStart(t: Token): boolean {
    if (t.type === "op" && t.value === "(") return true;
    if (t.type === "ident" && t.value !== "mod") {
      return (
        Object.prototype.hasOwnProperty.call(CONSTANTS, t.value) ||
        Object.prototype.hasOwnProperty.call(FUNCTIONS, t.value) ||
        t.value === "ans"
      );
    }
    return false;
  }

  parseMulDiv(): number {
    let left = this.parseUnary();
    while (true) {
      const t = this.peek();
      if (t.type === "op" && (t.value === "*" || t.value === "/")) {
        this.next();
        const right = this.parseUnary();
        if (t.value === "*") {
          left = ensureFinite(left * right);
        } else {
          if (right === 0) throw new CalcError("division by zero");
          left = ensureFinite(left / right);
        }
      } else if (t.type === "ident" && t.value === "mod") {
        this.next();
        const right = this.parseUnary();
        if (right === 0) throw new CalcError("division by zero");
        left = ensureFinite(left % right);
      } else if (this.isImplicitStart(t)) {
        const right = this.parseUnary();
        left = ensureFinite(left * right);
      } else {
        break;
      }
    }
    return left;
  }

  parseUnary(): number {
    const t = this.peek();
    if (t.type === "op" && (t.value === "+" || t.value === "-")) {
      this.next();
      const v = this.parseUnary();
      if (t.value === "-") {
        return ensureFinite(-v);
      }
      return v;
    }
    return this.parsePower();
  }

  parsePower(): number {
    const base = this.parsePostfix();
    const t = this.peek();
    if (t.type === "op" && t.value === "^") {
      this.next();
      const exponent = this.parseUnary();
      if (base === 0 && exponent < 0) {
        throw new CalcError("domain");
      }
      if (base < 0 && !Number.isInteger(exponent)) {
        throw new CalcError("domain");
      }
      return ensureFinite(Math.pow(base, exponent));
    }
    return base;
  }

  parsePostfix(): number {
    let v = this.parsePrimary();
    while (true) {
      const t = this.peek();
      if (t.type === "op" && t.value === "!") {
        this.next();
        v = factorial(v);
      } else if (t.type === "op" && t.value === "%") {
        this.next();
        v = ensureFinite(v / 100);
      } else {
        break;
      }
    }
    return v;
  }

  parsePrimary(): number {
    const t = this.peek();

    if (t.type === "num") {
      this.next();
      return t.num;
    }

    if (t.type === "op" && t.value === "(") {
      this.next();
      const v = this.parseAddSub();
      const close = this.peek();
      if (!(close.type === "op" && close.value === ")")) {
        throw new CalcError("syntax");
      }
      this.next();
      return v;
    }

    if (t.type === "ident") {
      const name = t.value;

      if (name === "ans") {
        this.next();
        return this.ans;
      }

      if (Object.prototype.hasOwnProperty.call(CONSTANTS, name)) {
        this.next();
        return CONSTANTS[name];
      }

      if (Object.prototype.hasOwnProperty.call(FUNCTIONS, name)) {
        this.next();
        const open = this.peek();
        if (!(open.type === "op" && open.value === "(")) {
          throw new CalcError("syntax");
        }
        this.next();
        const arg = this.parseAddSub();
        const close = this.peek();
        if (!(close.type === "op" && close.value === ")")) {
          throw new CalcError("syntax");
        }
        this.next();
        return callFunction(name, arg, this.deg);
      }

      throw new CalcError("syntax");
    }

    throw new CalcError("syntax");
  }
}

function evaluate(expr: string, deg: boolean, ans: number): number {
  const tokens = tokenize(expr);
  const parser = new Parser(tokens, deg, ans);
  const result = parser.parse();
  return ensureFinite(result);
}

function formatNumber(v: number): string {
  if (v === 0) return "0";
  return String(v);
}

function evaluateAndFormat(expr: string, deg: boolean, ans: number): number {
  const result = evaluate(expr, deg, ans);
  return result === 0 ? 0 : result;
}

function main(): void {
  const args: string[] = process.argv.slice(2);
  let deg = false;
  let ans = 0;
  let expr: string | null = null;
  let help = false;
  let argError = false;

  for (let i = 0; i < args.length; i++) {
    const a = args[i];
    if (a === "--deg") {
      deg = true;
    } else if (a === "--rad") {
      deg = false;
    } else if (a === "--ans") {
      i++;
      if (i >= args.length) {
        argError = true;
        break;
      }
      const n = Number(args[i]);
      if (!Number.isFinite(n)) {
        argError = true;
        break;
      }
      ans = n;
    } else if (a === "--help" || a === "-h") {
      help = true;
    } else {
      expr = a;
    }
  }

  if (argError) {
    process.stderr.write("Error: syntax\n");
    process.exit(1);
  }

  if (help && expr === null) {
    process.stdout.write(
      "Usage: node calc.ts [--deg] [--ans <number>] \"<expr>\"\n" +
        "       node calc.ts < input.txt\n"
    );
    process.exit(0);
  }

  if (expr !== null) {
    try {
      const value = evaluateAndFormat(expr, deg, ans);
      process.stdout.write(formatNumber(value) + "\n");
      process.exit(0);
    } catch (e) {
      if (e instanceof CalcError) {
        process.stderr.write("Error: " + e.kind + "\n");
        process.exit(1);
      }
      throw e;
    }
  }

  // Stdin mode.
  let input = "";
  try {
    input = fs.readFileSync(0, "utf8");
  } catch (e) {
    input = "";
  }
  const lines: string[] = input.split(/\r?\n/);
  const output: string[] = [];

  for (const raw of lines) {
    const line = raw.trim();
    if (line === "") break;

    if (line.charAt(0) === "#") {
      const parts = line.split(/\s+/);
      const directive = parts[0].toLowerCase();
      if (directive === "#deg") {
        deg = true;
      } else if (directive === "#rad") {
        deg = false;
      } else if (directive === "#ans" && parts.length >= 2) {
        const n = Number(parts[1]);
        if (Number.isFinite(n)) {
          ans = n === 0 ? 0 : n;
        }
      }
      continue;
    }

    try {
      const value = evaluateAndFormat(line, deg, ans);
      output.push(formatNumber(value));
      ans = value;
    } catch (e) {
      if (e instanceof CalcError) {
        output.push("Error: " + e.kind);
      } else {
        throw e;
      }
    }
  }

  if (output.length > 0) {
    process.stdout.write(output.join("\n") + "\n");
  }
  process.exit(0);
}

main();
