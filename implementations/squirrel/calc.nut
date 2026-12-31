// Polycalc engineering calculator - Squirrel 3.1 implementation.
// Hand-written tokenizer, recursive-descent parser and evaluator in Squirrel.
// Invoked through run.py (which sets ::POLY_CLI_ARGS) or directly with sq:
//   sq calc.nut --deg "sin(30)"

const CALC_PI = 3.14159265358979323846;
const CALC_E = 2.71828182845904523536;
const CALC_TAU = 6.28318530717958647692;

::CALC_FUNC_NAMES <- [
    "sqrt", "cbrt", "abs", "ln", "log", "log2", "exp",
    "sin", "cos", "tan", "asin", "acos", "atan",
    "sinh", "cosh", "tanh", "asinh", "acosh", "atanh",
    "floor", "ceil", "round"
];

function calcFail(kind) {
    throw "CALC:" + kind;
}

function errorKindOf(err) {
    if (typeof err == "string" && err.len() > 5 && err.slice(0, 5) == "CALC:") {
        local k = err.slice(5);
        if (k == "syntax" || k == "division by zero" || k == "domain" || k == "overflow") {
            return k;
        }
    }
    return "syntax";
}

function calcFinite(x) {
    local s = ::format("%.17g", x);
    if (s == "inf" || s == "-inf" || s == "nan" || s == "-nan") {
        ::calcFail("overflow");
    }
    return x;
}

function isDigitCh(c) {
    return c >= 48 && c <= 57;
}

function isAlphaCh(c) {
    return (c >= 65 && c <= 90) || (c >= 97 && c <= 122);
}

function isAlnumCh(c) {
    return isDigitCh(c) || isAlphaCh(c);
}

function isSpaceCh(c) {
    return c == 32 || c == 9 || c == 10 || c == 13 || c == 12 || c == 11;
}

function isFuncName(name) {
    foreach (fn in ::CALC_FUNC_NAMES) {
        if (fn == name) return true;
    }
    return false;
}

function trimStr(s) {
    local n = s.len();
    local a = 0;
    local b = n;
    while (a < b && isSpaceCh(s[a])) a++;
    while (b > a && isSpaceCh(s[b - 1])) b--;
    return s.slice(a, b);
}

function splitWs(s) {
    local out = [];
    local n = s.len();
    local i = 0;
    while (i < n) {
        while (i < n && isSpaceCh(s[i])) i++;
        if (i >= n) break;
        local start = i;
        while (i < n && !isSpaceCh(s[i])) i++;
        out.append(s.slice(start, i));
    }
    return out;
}

function joinStrs(arr, sep) {
    local out = "";
    for (local i = 0; i < arr.len(); i++) {
        if (i > 0) out += sep;
        out += arr[i];
    }
    return out;
}

function parseStrictFloat(raw) {
    local s = trimStr(raw);
    local n = s.len();
    local i = 0;
    if (n == 0) return null;
    if (s[i] == 43 || s[i] == 45) i++;
    local digits = 0;
    while (i < n && isDigitCh(s[i])) { i++; digits++; }
    if (i < n && s[i] == 46) {
        i++;
        while (i < n && isDigitCh(s[i])) { i++; digits++; }
    }
    if (digits == 0) return null;
    if (i < n && (s[i] == 101 || s[i] == 69)) {
        i++;
        if (i < n && (s[i] == 43 || s[i] == 45)) i++;
        local ed = 0;
        while (i < n && isDigitCh(s[i])) { i++; ed++; }
        if (ed == 0) return null;
    }
    if (i != n) return null;
    local v = null;
    try { v = s.tofloat(); } catch (err) { return null; }
    return v;
}

// ---------------------------------------------------------------------------
// Tokenizer
// ---------------------------------------------------------------------------

function tokenizeExpr(src) {
    local tokens = [];
    local n = src.len();
    local i = 0;
    while (i < n) {
        local c = src[i];
        if (isSpaceCh(c)) { i++; continue; }
        if (isDigitCh(c) || (c == 46 && i + 1 < n && isDigitCh(src[i + 1]))) {
            local start = i;
            while (i < n && isDigitCh(src[i])) i++;
            if (i < n && src[i] == 46) {
                i++;
                while (i < n && isDigitCh(src[i])) i++;
            }
            if (i < n && (src[i] == 101 || src[i] == 69)) {
                local j = i + 1;
                if (j < n && (src[j] == 43 || src[j] == 45)) j++;
                if (j < n && isDigitCh(src[j])) {
                    i = j + 1;
                    while (i < n && isDigitCh(src[i])) i++;
                }
            }
            local text = src.slice(start, i);
            local val = 0.0;
            try { val = text.tofloat(); } catch (err) { ::calcFail("syntax"); }
            ::calcFinite(val);
            tokens.append(["NUM", val]);
            continue;
        }
        if (isAlphaCh(c) || c == 95) {
            local start = i;
            while (i < n && (isAlnumCh(src[i]) || src[i] == 95)) i++;
            tokens.append(["IDENT", src.slice(start, i)]);
            continue;
        }
        if (c == 43 || c == 45 || c == 42 || c == 47 || c == 94) { // + - * / ^
            tokens.append(["OP", src.slice(i, i + 1)]);
        } else if (c == 40) { // (
            tokens.append(["LP", "("]);
        } else if (c == 41) { // )
            tokens.append(["RP", ")"]);
        } else if (c == 33) { // !
            tokens.append(["BANG", "!"]);
        } else if (c == 37) { // %
            tokens.append(["PCT", "%"]);
        } else {
            ::calcFail("syntax");
        }
        i++;
    }
    tokens.append(["EOF", ""]);
    return tokens;
}

// ---------------------------------------------------------------------------
// Math helpers
// ---------------------------------------------------------------------------

function factorialVal(x) {
    ::calcFinite(x);
    if (x < 0.0 || x != ::floor(x)) ::calcFail("domain");
    if (x > 170.0) ::calcFail("overflow");
    local n = x.tointeger();
    local r = 1.0;
    for (local i = 2; i <= n; i++) {
        r = r * i.tofloat();
    }
    return ::calcFinite(r);
}

function powerVal(baseV, exp) {
    if (baseV == 0.0 && exp < 0.0) ::calcFail("domain");
    if (baseV < 0.0 && exp != ::floor(exp)) ::calcFail("domain");
    local r = ::pow(baseV, exp);
    return ::calcFinite(r);
}

function cbrtVal(x) {
    local neg = x < 0.0;
    local a = neg ? -x : x;
    if (a == 0.0) return 0.0;
    local r = ::pow(a, 1.0 / 3.0);
    r = (2.0 * r + a / (r * r)) / 3.0;
    r = (2.0 * r + a / (r * r)) / 3.0;
    return ::calcFinite(neg ? -r : r);
}

// ---------------------------------------------------------------------------
// Recursive-descent parser / evaluator
// ---------------------------------------------------------------------------

class Parser {
    tokens = null;
    pos = 0;
    ansVal = 0.0;
    degMode = false;

    constructor(t, a, d) {
        this.tokens = t;
        this.pos = 0;
        this.ansVal = a;
        this.degMode = d;
    }

    function peek() {
        return this.tokens[this.pos];
    }

    function advance() {
        local tok = this.tokens[this.pos];
        this.pos++;
        return tok;
    }

    function parse() {
        if (this.peek()[0] == "EOF") ::calcFail("syntax");
        local v = this.parseAdd();
        if (this.peek()[0] != "EOF") ::calcFail("syntax");
        return ::calcFinite(v);
    }

    function parseAdd() {
        local v = this.parseMul();
        while (true) {
            local tok = this.peek();
            if (tok[0] == "OP" && (tok[1] == "+" || tok[1] == "-")) {
                local op = this.advance()[1];
                local rhs = this.parseMul();
                v = (op == "+") ? ::calcFinite(v + rhs) : ::calcFinite(v - rhs);
            } else {
                break;
            }
        }
        return v;
    }

    function parseMul() {
        local v = this.parseUnary();
        while (true) {
            local tok = this.peek();
            local k = tok[0];
            if (k == "OP" && (tok[1] == "*" || tok[1] == "/")) {
                local op = this.advance()[1];
                local rhs = this.parseUnary();
                if (op == "*") {
                    v = ::calcFinite(v * rhs);
                } else {
                    if (rhs == 0.0) ::calcFail("division by zero");
                    v = ::calcFinite(v / rhs);
                }
            } else if (k == "IDENT" && tok[1] == "mod") {
                this.advance();
                local rhs = this.parseUnary();
                if (rhs == 0.0) ::calcFail("division by zero");
                v = ::calcFinite(v % rhs);
            } else if (k == "LP" || (k == "IDENT" && tok[1] != "mod")) {
                local rhs = this.parseUnary();
                v = ::calcFinite(v * rhs);
            } else {
                break;
            }
        }
        return v;
    }

    function parseUnary() {
        local tok = this.peek();
        if (tok[0] == "OP" && (tok[1] == "+" || tok[1] == "-")) {
            local op = this.advance()[1];
            local v = this.parseUnary();
            return (op == "-") ? ::calcFinite(-v) : v;
        }
        return this.parsePower();
    }

    function parsePower() {
        local baseV = this.parsePostfix();
        local tok = this.peek();
        if (tok[0] == "OP" && tok[1] == "^") {
            this.advance();
            local exponent = this.parseUnary();
            return ::powerVal(baseV, exponent);
        }
        return baseV;
    }

    function parsePostfix() {
        local v = this.parsePrimary();
        while (true) {
            local k = this.peek()[0];
            if (k == "BANG") {
                this.advance();
                v = ::factorialVal(v);
            } else if (k == "PCT") {
                this.advance();
                v = ::calcFinite(v / 100.0);
            } else {
                break;
            }
        }
        return v;
    }

    function parsePrimary() {
        local tok = this.peek();
        local k = tok[0];
        if (k == "NUM") {
            this.advance();
            return tok[1];
        }
        if (k == "LP") {
            this.advance();
            local v = this.parseAdd();
            if (this.peek()[0] != "RP") ::calcFail("syntax");
            this.advance();
            return v;
        }
        if (k == "IDENT") {
            local name = tok[1];
            if (name == "ans") {
                this.advance();
                return ::calcFinite(this.ansVal);
            }
            if (name == "pi") { this.advance(); return CALC_PI; }
            if (name == "e") { this.advance(); return CALC_E; }
            if (name == "tau") { this.advance(); return CALC_TAU; }
            if (name == "phi") { this.advance(); return (1.0 + ::sqrt(5.0)) / 2.0; }
            if (::isFuncName(name)) {
                this.advance();
                if (this.peek()[0] != "LP") ::calcFail("syntax");
                this.advance();
                local arg = this.parseAdd();
                if (this.peek()[0] != "RP") ::calcFail("syntax");
                this.advance();
                return this.callFn(name, arg);
            }
            ::calcFail("syntax");
        }
        ::calcFail("syntax");
    }

    function callFn(name, x) {
        local deg = this.degMode;
        local r = 0.0;
        if (name == "sqrt") {
            if (x < 0.0) ::calcFail("domain");
            return ::calcFinite(::sqrt(x));
        } else if (name == "cbrt") {
            return ::cbrtVal(x);
        } else if (name == "abs") {
            return x < 0.0 ? -x : x;
        } else if (name == "ln") {
            if (x <= 0.0) ::calcFail("domain");
            return ::calcFinite(::log(x));
        } else if (name == "log") {
            if (x <= 0.0) ::calcFail("domain");
            return ::calcFinite(::log10(x));
        } else if (name == "log2") {
            if (x <= 0.0) ::calcFail("domain");
            return ::calcFinite(::log(x) / ::log(2.0));
        } else if (name == "exp") {
            return ::calcFinite(::exp(x));
        } else if (name == "sin" || name == "cos" || name == "tan") {
            local rad = deg ? (x * (CALC_PI / 180.0)) : x;
            if (name == "sin") r = ::sin(rad);
            else if (name == "cos") r = ::cos(rad);
            else r = ::tan(rad);
            return ::calcFinite(r);
        } else if (name == "asin" || name == "acos" || name == "atan") {
            if (name != "atan" && (x < -1.0 || x > 1.0)) ::calcFail("domain");
            if (name == "asin") r = ::asin(x);
            else if (name == "acos") r = ::acos(x);
            else r = ::atan(x);
            if (deg) r = r * (180.0 / CALC_PI);
            return ::calcFinite(r);
        } else if (name == "sinh") {
            return ::calcFinite(0.5 * ::exp(x) - 0.5 * ::exp(-x));
        } else if (name == "cosh") {
            return ::calcFinite(0.5 * ::exp(x) + 0.5 * ::exp(-x));
        } else if (name == "tanh") {
            if (x >= 0.0) return ::calcFinite(1.0 - 2.0 / (::exp(2.0 * x) + 1.0));
            return ::calcFinite(2.0 / (::exp(-2.0 * x) + 1.0) - 1.0);
        } else if (name == "asinh") {
            local a = x < 0.0 ? -x : x;
            if (a > 1e150) r = ::log(a) + ::log(2.0);
            else r = ::log(a + ::sqrt(a * a + 1.0));
            return ::calcFinite(x < 0.0 ? -r : r);
        } else if (name == "acosh") {
            if (x < 1.0) ::calcFail("domain");
            if (x > 1e150) r = ::log(x) + ::log(2.0);
            else r = ::log(x + ::sqrt(x - 1.0) * ::sqrt(x + 1.0));
            return ::calcFinite(r);
        } else if (name == "atanh") {
            if (x <= -1.0 || x >= 1.0) ::calcFail("domain");
            return ::calcFinite(0.5 * ::log((1.0 + x) / (1.0 - x)));
        } else if (name == "floor") {
            return ::calcFinite(::floor(x));
        } else if (name == "ceil") {
            return ::calcFinite(::ceil(x));
        } else if (name == "round") {
            return ::calcFinite(x >= 0.0 ? ::floor(x + 0.5) : ::ceil(x - 0.5));
        }
        ::calcFail("syntax");
        return 0.0;
    }
}

function evaluateExpr(expr, ans, deg) {
    local tokens = ::tokenizeExpr(expr);
    local parser = Parser(tokens, ans, deg);
    return parser.parse();
}

function formatNumber(value) {
    local s = ::format("%.17g", value);
    if (s == "-0" || s == "0") return "0";
    return s;
}

// ---------------------------------------------------------------------------
// CLI / stdin driver
// ---------------------------------------------------------------------------

function stdinProcessLine(rawLine, state, charTable) {
    local line = ::trimStr(rawLine);
    if (line == "") return false;
    if (line[0] == 35) { // '#'
        local parts = ::splitWs(line);
        local directive = parts[0].tolower();
        if (directive == "#deg") {
            state.deg = true;
        } else if (directive == "#rad") {
            state.deg = false;
        } else if (directive == "#ans" && parts.len() >= 2) {
            local v = ::parseStrictFloat(parts[1]);
            if (typeof v == "float") state.ans = v;
        }
        return true;
    }
    local kind = null;
    local result = 0.0;
    try {
        result = ::evaluateExpr(line, state.ans, state.deg);
    } catch (err) {
        kind = ::errorKindOf(err);
    }
    if (kind == null) {
        ::print(::formatNumber(result) + "\n");
        ::stdout.flush();
        state.ans = result;
    } else {
        ::print("Error: " + kind + "\n");
        ::stdout.flush();
    }
    return true;
}

function runStdinMode(degInit, ansInit) {
    local charTable = [];
    charTable.append("");
    for (local i = 1; i < 256; i++) {
        charTable.append(::format("%c", i));
    }
    local state = { deg = degInit, ans = ansInit };
    local line = "";
    local stop = false;
    while (!stop) {
        local c = 0;
        local ok = true;
        try {
            c = ::stdin.readn('c');
        } catch (err) {
            ok = false;
        }
        if (!ok) {
            if (line.len() > 0) ::stdinProcessLine(line, state, charTable);
            break;
        }
        if (c == 10) {
            stop = !::stdinProcessLine(line, state, charTable);
            line = "";
        } else {
            if (c < 0) c += 256;
            line += charTable[c];
        }
    }
    ::stdout.flush();
    return 0;
}

function runCli(argv) {
    local deg = false;
    local ans = 0.0;
    local positional = [];
    local i = 0;
    try {
        while (i < argv.len()) {
            local arg = argv[i];
            if (arg == "--deg") {
                deg = true;
            } else if (arg == "--rad") {
                deg = false;
            } else if (arg == "--ans") {
                if (i + 1 >= argv.len()) ::calcFail("syntax");
                i++;
                local v = ::parseStrictFloat(argv[i]);
                if (typeof v != "float") ::calcFail("syntax");
                ans = v;
            } else if (arg == "--help" || arg == "-h") {
                ::print("Usage: calc.nut [--deg] [--rad] [--ans N] <expr>\n");
                ::stdout.flush();
                return 0;
            } else {
                positional.append(arg);
            }
            i++;
        }
    } catch (err) {
        ::error("Error: " + ::errorKindOf(err) + "\n");
        ::stderr.flush();
        return 1;
    }

    if (positional.len() == 0) {
        return ::runStdinMode(deg, ans);
    }

    local expr = ::joinStrs(positional, " ");
    local kind = null;
    local result = 0.0;
    try {
        result = ::evaluateExpr(expr, ans, deg);
    } catch (err) {
        kind = ::errorKindOf(err);
    }
    if (kind == null) {
        ::print(::formatNumber(result) + "\n");
        ::stdout.flush();
        return 0;
    }
    ::error("Error: " + kind + "\n");
    ::stderr.flush();
    return 1;
}

local cliArgs = [];
try {
    cliArgs = ::POLY_CLI_ARGS;
} catch (err) {
    cliArgs = vargv;
}
local exitCode = 0;
try {
    exitCode = ::runCli(cliArgs);
} catch (err) {
    ::error("Error: syntax\n");
    ::stderr.flush();
    exitCode = 1;
}
return exitCode;
