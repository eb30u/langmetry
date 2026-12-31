// Polycalc engineering calculator — classic Windows Script Host JScript.
// Targets ECMAScript 3 (JScript 5.8), no external dependencies.

var PI = Math.PI;
var E = Math.E;
var TAU = 2 * Math.PI;
var PHI = (1 + Math.sqrt(5)) / 2;
var LN2 = Math.LN2;
var LN10 = Math.LN10;

// --- Errors ----------------------------------------------------------------

function fail(kind) {
    var err = new Error(kind);
    err.calcKind = kind;
    throw err;
}

function errorKind(e) {
    if (e && typeof e.calcKind === "string") {
        return e.calcKind;
    }
    return "syntax";
}

// --- Constants / function tables -------------------------------------------

function isConstantName(name) {
    return name === "ans" || name === "pi" || name === "e" ||
        name === "tau" || name === "phi";
}

function constantValue(name) {
    switch (name) {
        case "pi":
            return PI;
        case "e":
            return E;
        case "tau":
            return TAU;
        case "phi":
            return PHI;
    }
    return 0;
}

function isFunctionName(name) {
    switch (name) {
        case "sqrt":
        case "cbrt":
        case "abs":
        case "ln":
        case "log":
        case "log2":
        case "exp":
        case "sin":
        case "cos":
        case "tan":
        case "asin":
        case "acos":
        case "atan":
        case "sinh":
        case "cosh":
        case "tanh":
        case "asinh":
        case "acosh":
        case "atanh":
        case "floor":
        case "ceil":
        case "round":
            return true;
    }
    return false;
}

// --- Tokenizer -------------------------------------------------------------

function isDigit(ch) {
    return ch >= "0" && ch <= "9";
}

function isIdentStart(ch) {
    return (ch >= "a" && ch <= "z") || (ch >= "A" && ch <= "Z") || ch === "_";
}

function isIdentPart(ch) {
    return isIdentStart(ch) || isDigit(ch);
}

function tokenize(input) {
    var tokens = [];
    var i = 0;
    var n = input.length;
    var ch, start, j, text, value;

    while (i < n) {
        ch = input.charAt(i);

        if (ch === " " || ch === "\t" || ch === "\r" || ch === "\n") {
            i++;
            continue;
        }

        // Number: digits with optional fraction and optional exponent.
        if (isDigit(ch) || (ch === "." && i + 1 < n && isDigit(input.charAt(i + 1)))) {
            start = i;
            while (i < n && isDigit(input.charAt(i))) {
                i++;
            }
            if (i < n && input.charAt(i) === ".") {
                i++;
                while (i < n && isDigit(input.charAt(i))) {
                    i++;
                }
            }
            // Exponent only when e/E is followed by optional sign and at least one digit.
            if (i < n && (input.charAt(i) === "e" || input.charAt(i) === "E")) {
                j = i + 1;
                if (j < n && (input.charAt(j) === "+" || input.charAt(j) === "-")) {
                    j++;
                }
                if (j < n && isDigit(input.charAt(j))) {
                    i = j;
                    while (i < n && isDigit(input.charAt(i))) {
                        i++;
                    }
                }
            }
            text = input.substring(start, i);
            value = parseFloat(text);
            if (!isFinite(value)) {
                fail("overflow");
            }
            tokens.push({ type: "number", value: value });
            continue;
        }

        if (isIdentStart(ch)) {
            start = i;
            i++;
            while (i < n && isIdentPart(input.charAt(i))) {
                i++;
            }
            tokens.push({ type: "ident", value: input.substring(start, i) });
            continue;
        }

        if (ch === "+" || ch === "-" || ch === "*" || ch === "/" ||
            ch === "^" || ch === "!" || ch === "%" || ch === "(" || ch === ")") {
            tokens.push({ type: ch, value: ch });
            i++;
            continue;
        }

        fail("syntax");
    }

    return tokens;
}

// --- Evaluation helpers ----------------------------------------------------

function checkFinite(v) {
    if (typeof v !== "number" || !isFinite(v)) {
        fail("overflow");
    }
    if (v === 0) {
        return 0;
    }
    return v;
}

function isIntegerNumber(x) {
    return isFinite(x) && Math.floor(x) === x;
}

function factorial(x) {
    if (x < 0 || !isIntegerNumber(x)) {
        fail("domain");
    }
    if (x > 170) {
        fail("overflow");
    }
    var r = 1;
    for (var k = 2; k <= x; k++) {
        r *= k;
        if (!isFinite(r)) {
            fail("overflow");
        }
    }
    return r;
}

// Accurate log(1 + u) for small |u|.
function log1p(u) {
    if (Math.abs(u) < 1e-4) {
        return u * (1 - u * (1 / 2 - u * (1 / 3 - u * (1 / 4 - u / 5))));
    }
    return Math.log(1 + u);
}

function cubeRoot(x) {
    if (x === 0) {
        return 0;
    }
    var neg = x < 0;
    var a = neg ? -x : x;
    var y = Math.pow(a, 1 / 3);
    y = (2 * y + a / (y * y)) / 3;
    y = (2 * y + a / (y * y)) / 3;
    return neg ? -y : y;
}

function sinhValue(x) {
    var ep = Math.exp(x);
    var em = Math.exp(-x);
    return (ep - em) / 2;
}

function coshValue(x) {
    var ep = Math.exp(x);
    var em = Math.exp(-x);
    return (ep + em) / 2;
}

function tanhValue(x) {
    var a = Math.abs(x);
    var t;
    if (a > 20) {
        t = 1;
    } else {
        var e = Math.exp(-2 * a);
        t = (1 - e) / (1 + e);
    }
    return x < 0 ? -t : t;
}

function asinhValue(x) {
    if (x === 0) {
        return 0;
    }
    var neg = x < 0;
    var a = neg ? -x : x;
    var r;
    if (a > 1e150) {
        r = Math.log(a) + LN2;
    } else {
        r = log1p(a + (a * a) / (1 + Math.sqrt(a * a + 1)));
    }
    return neg ? -r : r;
}

function acoshValue(x) {
    if (x < 1) {
        fail("domain");
    }
    if (x === 1) {
        return 0;
    }
    if (x > 1e150) {
        return Math.log(x) + LN2;
    }
    var d = x - 1;
    return log1p(d + Math.sqrt(d * (x + 1)));
}

function atanhValue(x) {
    if (x <= -1 || x >= 1) {
        fail("domain");
    }
    if (x === 0) {
        return 0;
    }
    if (x > -0.5) {
        return 0.5 * log1p((2 * x) / (1 - x));
    }
    return 0.5 * (Math.log(1 + x) - Math.log(1 - x));
}

function roundHalfAway(x) {
    if (x === 0) {
        return 0;
    }
    var neg = x < 0;
    var a = neg ? -x : x;
    if (a >= 4503599627370496) {
        return x;
    }
    var f = Math.floor(a);
    if (a - f >= 0.5) {
        f = f + 1;
    }
    return neg ? -f : f;
}

function callFunction(name, x, ctx) {
    var r;
    switch (name) {
        case "sqrt":
            if (x < 0) {
                fail("domain");
            }
            r = Math.sqrt(x);
            break;
        case "cbrt":
            r = cubeRoot(x);
            break;
        case "abs":
            r = Math.abs(x);
            break;
        case "ln":
            if (x <= 0) {
                fail("domain");
            }
            r = Math.log(x);
            break;
        case "log":
            if (x <= 0) {
                fail("domain");
            }
            r = Math.log(x) / LN10;
            break;
        case "log2":
            if (x <= 0) {
                fail("domain");
            }
            r = Math.log(x) / LN2;
            break;
        case "exp":
            r = Math.exp(x);
            break;
        case "sin":
            r = Math.sin(ctx.deg ? x * PI / 180 : x);
            break;
        case "cos":
            r = Math.cos(ctx.deg ? x * PI / 180 : x);
            break;
        case "tan":
            r = Math.tan(ctx.deg ? x * PI / 180 : x);
            break;
        case "asin":
            if (x < -1 || x > 1) {
                fail("domain");
            }
            r = Math.asin(x);
            if (ctx.deg) {
                r = r * 180 / PI;
            }
            break;
        case "acos":
            if (x < -1 || x > 1) {
                fail("domain");
            }
            r = Math.acos(x);
            if (ctx.deg) {
                r = r * 180 / PI;
            }
            break;
        case "atan":
            r = Math.atan(x);
            if (ctx.deg) {
                r = r * 180 / PI;
            }
            break;
        case "sinh":
            r = sinhValue(x);
            break;
        case "cosh":
            r = coshValue(x);
            break;
        case "tanh":
            r = tanhValue(x);
            break;
        case "asinh":
            r = asinhValue(x);
            break;
        case "acosh":
            r = acoshValue(x);
            break;
        case "atanh":
            r = atanhValue(x);
            break;
        case "floor":
            r = Math.floor(x);
            break;
        case "ceil":
            r = Math.ceil(x);
            break;
        case "round":
            r = roundHalfAway(x);
            break;
        default:
            fail("syntax");
    }
    return checkFinite(r);
}

// --- Parser / evaluator ----------------------------------------------------

function Parser(tokens, ctx) {
    this.tokens = tokens;
    this.pos = 0;
    this.ctx = ctx;
}

Parser.prototype.peek = function () {
    return this.pos < this.tokens.length ? this.tokens[this.pos] : null;
};

Parser.prototype.next = function () {
    return this.tokens[this.pos++];
};

Parser.prototype.parse = function () {
    if (this.tokens.length === 0) {
        fail("syntax");
    }
    var value = this.parseExpr();
    if (this.pos < this.tokens.length) {
        fail("syntax");
    }
    return value;
};

Parser.prototype.parseExpr = function () {
    var value = this.parseTerm();
    var tok, rhs;
    for (;;) {
        tok = this.peek();
        if (!tok || (tok.type !== "+" && tok.type !== "-")) {
            break;
        }
        this.next();
        rhs = this.parseTerm();
        if (tok.type === "+") {
            value = checkFinite(value + rhs);
        } else {
            value = checkFinite(value - rhs);
        }
    }
    return value;
};

Parser.prototype.parseTerm = function () {
    var value = this.parseUnary();
    var tok, rhs;
    for (;;) {
        tok = this.peek();
        if (!tok) {
            break;
        }
        if (tok.type === "*" || tok.type === "/") {
            this.next();
            rhs = this.parseUnary();
            if (tok.type === "*") {
                value = checkFinite(value * rhs);
            } else {
                if (rhs === 0) {
                    fail("division by zero");
                }
                value = checkFinite(value / rhs);
            }
        } else if (tok.type === "ident" && tok.value === "mod") {
            this.next();
            rhs = this.parseUnary();
            if (rhs === 0) {
                fail("division by zero");
            }
            value = checkFinite(value % rhs);
        } else if (this.isImplicitMultiplication(tok)) {
            rhs = this.parseUnary();
            value = checkFinite(value * rhs);
        } else {
            break;
        }
    }
    return value;
};

Parser.prototype.isImplicitMultiplication = function (tok) {
    var prev = this.pos > 0 ? this.tokens[this.pos - 1] : null;
    if (!prev) {
        return false;
    }
    var leftOk = prev.type === "number" || prev.type === ")" ||
        (prev.type === "ident" && isConstantName(prev.value));
    if (!leftOk) {
        return false;
    }
    var rightOk = tok.type === "(" ||
        (tok.type === "ident" && (isConstantName(tok.value) || isFunctionName(tok.value)));
    return rightOk;
};

Parser.prototype.parseUnary = function () {
    var tok = this.peek();
    if (tok && (tok.type === "+" || tok.type === "-")) {
        this.next();
        var value = this.parseUnary();
        return tok.type === "-" ? checkFinite(-value) : value;
    }
    return this.parsePower();
};

Parser.prototype.parsePower = function () {
    var base = this.parsePostfix();
    var tok = this.peek();
    if (tok && tok.type === "^") {
        this.next();
        var exponent = this.parseUnary();
        if (base === 0 && exponent < 0) {
            fail("domain");
        }
        if (base < 0 && !isIntegerNumber(exponent)) {
            fail("domain");
        }
        var r = Math.pow(base, exponent);
        return checkFinite(r);
    }
    return base;
};

Parser.prototype.parsePostfix = function () {
    var value = this.parsePrimary();
    var tok;
    for (;;) {
        tok = this.peek();
        if (!tok || (tok.type !== "!" && tok.type !== "%")) {
            break;
        }
        this.next();
        if (tok.type === "!") {
            value = factorial(value);
        } else {
            value = checkFinite(value / 100);
        }
    }
    return value;
};

Parser.prototype.parsePrimary = function () {
    var tok = this.peek();
    if (!tok) {
        fail("syntax");
    }

    if (tok.type === "number") {
        this.next();
        return tok.value;
    }

    if (tok.type === "(") {
        this.next();
        var value = this.parseExpr();
        var close = this.peek();
        if (!close || close.type !== ")") {
            fail("syntax");
        }
        this.next();
        return value;
    }

    if (tok.type === "ident") {
        var name = tok.value;
        if (isConstantName(name)) {
            this.next();
            return name === "ans" ? this.ctx.ans : constantValue(name);
        }
        if (isFunctionName(name)) {
            this.next();
            var open = this.peek();
            if (!open || open.type !== "(") {
                fail("syntax");
            }
            this.next();
            var arg = this.parseExpr();
            var end = this.peek();
            if (!end || end.type !== ")") {
                fail("syntax");
            }
            this.next();
            return callFunction(name, arg, this.ctx);
        }
        fail("syntax");
    }

    fail("syntax");
};

function evaluate(expr, ctx) {
    var tokens = tokenize(expr);
    var parser = new Parser(tokens, ctx);
    return parser.parse();
}

// --- Formatting / CLI helpers ----------------------------------------------

function formatNumber(value) {
    if (value === 0) {
        return "0";
    }
    return String(value);
}

function trimWS(text) {
    return text.replace(/^\s+|\s+$/g, "");
}

function parseAnsValue(text) {
    var s = trimWS(text);
    if (s === "") {
        return 0;
    }
    if (s === "Infinity" || s === "+Infinity" || s === "-Infinity") {
        fail("overflow");
    }
    if (!/^[+-]?(\d+(\.\d*)?|\.\d+)([eE][+-]?\d+)?$/.test(s)) {
        fail("syntax");
    }
    var value = parseFloat(s);
    if (!isFinite(value)) {
        fail("overflow");
    }
    if (value === 0) {
        return 0;
    }
    return value;
}

// --- Stdin mode ------------------------------------------------------------

function runStdin(ctx) {
    var rawLine, line, body, parts, directive, value;

    while (!WScript.StdIn.AtEndOfStream) {
        rawLine = WScript.StdIn.ReadLine();
        line = trimWS(rawLine);
        if (line === "") {
            break;
        }

        if (line.charAt(0) === "#") {
            body = trimWS(line.substring(1));
            parts = body === "" ? [""] : body.split(/\s+/);
            directive = parts[0];
            if (directive === "deg") {
                ctx.deg = true;
            } else if (directive === "rad") {
                ctx.deg = false;
            } else if (directive === "ans" && parts.length > 1) {
                try {
                    ctx.ans = parseAnsValue(parts[1]);
                } catch (e) {
                    // Ignore invalid #ans directives.
                }
            }
            continue;
        }

        try {
            value = evaluate(line, ctx);
            WScript.StdOut.WriteLine(formatNumber(value));
            ctx.ans = value;
        } catch (e) {
            WScript.StdOut.WriteLine("Error: " + errorKind(e));
        }
    }
}

// --- Main ------------------------------------------------------------------

function main() {
    var args = WScript.Arguments;
    var ctx = { deg: false, ans: 0 };
    var positional = [];
    var i, arg, expr, value, kind;

    for (i = 0; i < args.length; i++) {
        arg = args(i);
        if (arg === "--deg") {
            ctx.deg = true;
        } else if (arg === "--rad") {
            ctx.deg = false;
        } else if (arg === "--ans") {
            if (i + 1 >= args.length) {
                WScript.StdErr.WriteLine("Error: syntax");
                WScript.Quit(1);
            }
            i++;
            try {
                ctx.ans = parseAnsValue(args(i));
            } catch (e) {
                kind = errorKind(e);
                WScript.StdErr.WriteLine("Error: " + kind);
                WScript.Quit(1);
            }
        } else if (arg === "--help" || arg === "-h") {
            WScript.StdOut.WriteLine("Usage: cscript //nologo //B //E:JScript calc.js [--deg] [--rad] [--ans N] \"<expr>\"");
            return;
        } else {
            positional.push(arg);
        }
    }

    if (positional.length === 0) {
        runStdin(ctx);
        return;
    }

    expr = positional.join(" ");
    try {
        value = evaluate(expr, ctx);
        WScript.StdOut.WriteLine(formatNumber(value));
    } catch (e) {
        kind = errorKind(e);
        WScript.StdErr.WriteLine("Error: " + kind);
        WScript.Quit(1);
    }
}

main();
