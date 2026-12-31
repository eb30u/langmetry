// Polycalc engineering calculator — dependency-free Haxe implementation.
// Targets JavaScript/Node.js: haxe -cp src -main Main -js calc.js

enum TokenKind {
    TNumber;
    TIdent;
    TPlus;
    TMinus;
    TStar;
    TSlash;
    TCaret;
    TBang;
    TPercent;
    TLParen;
    TRParen;
}

class CalcError {
    public var kind:String;

    public function new(kind:String) {
        this.kind = kind;
    }
}

class Token {
    public var kind:TokenKind;
    public var text:String;
    public var value:Float;

    public function new(kind:TokenKind, text:String, value:Float = 0) {
        this.kind = kind;
        this.text = text;
        this.value = value;
    }
}

class Context {
    public var deg:Bool;
    public var ans:Float;

    public function new() {
        this.deg = false;
        this.ans = 0;
    }
}

class Evaluator {
    public static final PI:Float = Math.PI;
    public static final E:Float = 2.718281828459045;
    public static final TAU:Float = 2 * Math.PI;
    public static final PHI:Float = (1 + Math.sqrt(5)) / 2;

    static final FUNCTION_NAMES = [
        "sqrt", "cbrt", "abs", "ln", "log", "log2", "exp",
        "sin", "cos", "tan", "asin", "acos", "atan",
        "sinh", "cosh", "tanh", "asinh", "acosh", "atanh",
        "floor", "ceil", "round"
    ];

    public static inline function fail(kind:String):CalcError {
        return new CalcError(kind);
    }

    public static function isConstantName(name:String):Bool {
        return name == "ans" || name == "pi" || name == "e" || name == "tau" || name == "phi";
    }

    public static function isFunctionName(name:String):Bool {
        return FUNCTION_NAMES.indexOf(name) != -1;
    }

    // --- Tokenizer ---------------------------------------------------------

    static function isDigit(ch:String):Bool {
        return ch >= "0" && ch <= "9";
    }

    static function isIdentStart(ch:String):Bool {
        return (ch >= "a" && ch <= "z") || (ch >= "A" && ch <= "Z") || ch == "_";
    }

    static function isIdentPart(ch:String):Bool {
        return isIdentStart(ch) || isDigit(ch);
    }

    public static function tokenize(input:String):Array<Token> {
        var tokens:Array<Token> = [];
        var i = 0;
        var n = input.length;

        while (i < n) {
            var ch = input.charAt(i);

            if (ch == " " || ch == "\t" || ch == "\r" || ch == "\n") {
                i++;
                continue;
            }

            // Number: digits with optional fraction and optional exponent.
            if (isDigit(ch) || (ch == "." && i + 1 < n && isDigit(input.charAt(i + 1)))) {
                var start = i;
                while (i < n && isDigit(input.charAt(i))) {
                    i++;
                }
                if (i < n && input.charAt(i) == ".") {
                    i++;
                    while (i < n && isDigit(input.charAt(i))) {
                        i++;
                    }
                }
                // e/E starts an exponent only when followed by an optional sign and a digit.
                if (i < n && (input.charAt(i) == "e" || input.charAt(i) == "E")) {
                    var j = i + 1;
                    if (j < n && (input.charAt(j) == "+" || input.charAt(j) == "-")) {
                        j++;
                    }
                    if (j < n && isDigit(input.charAt(j))) {
                        i = j;
                        while (i < n && isDigit(input.charAt(i))) {
                            i++;
                        }
                    }
                }
                var text = input.substring(start, i);
                var value = Std.parseFloat(text);
                if (!Math.isFinite(value)) {
                    throw fail("overflow");
                }
                tokens.push(new Token(TNumber, text, value));
                continue;
            }

            if (isIdentStart(ch)) {
                var start = i;
                i++;
                while (i < n && isIdentPart(input.charAt(i))) {
                    i++;
                }
                tokens.push(new Token(TIdent, input.substring(start, i)));
                continue;
            }

            var kind:TokenKind;
            switch (ch) {
                case "+": kind = TPlus;
                case "-": kind = TMinus;
                case "*": kind = TStar;
                case "/": kind = TSlash;
                case "^": kind = TCaret;
                case "!": kind = TBang;
                case "%": kind = TPercent;
                case "(": kind = TLParen;
                case ")": kind = TRParen;
                default: throw fail("syntax");
            }
            tokens.push(new Token(kind, ch));
            i++;
        }

        return tokens;
    }

    // --- Evaluation helpers ------------------------------------------------

    public static inline function checkFinite(v:Float):Float {
        if (!Math.isFinite(v)) {
            throw fail("overflow");
        }
        return v;
    }

    public static inline function isInteger(x:Float):Bool {
        return Math.isFinite(x) && Math.ffloor(x) == x;
    }

    public static function factorial(x:Float):Float {
        if (x < 0 || !isInteger(x)) {
            throw fail("domain");
        }
        if (x > 170) {
            throw fail("overflow");
        }
        var result = 1.0;
        var k = 2.0;
        while (k <= x) {
            result *= k;
            if (!Math.isFinite(result)) {
                throw fail("overflow");
            }
            k += 1;
        }
        return result;
    }

    // Haxe's Math API omits these functions, so use the JavaScript Math
    // implementations (standard ES6 Math, available in Node.js).

    static inline function cbrt(x:Float):Float {
        return js.Syntax.code("Math.cbrt({0})", x);
    }

    static inline function log10(x:Float):Float {
        return js.Syntax.code("Math.log10({0})", x);
    }

    static inline function log2(x:Float):Float {
        return js.Syntax.code("Math.log2({0})", x);
    }

    static inline function sinh(x:Float):Float {
        return js.Syntax.code("Math.sinh({0})", x);
    }

    static inline function cosh(x:Float):Float {
        return js.Syntax.code("Math.cosh({0})", x);
    }

    static inline function tanh(x:Float):Float {
        return js.Syntax.code("Math.tanh({0})", x);
    }

    static inline function asinh(x:Float):Float {
        return js.Syntax.code("Math.asinh({0})", x);
    }

    static inline function acosh(x:Float):Float {
        return js.Syntax.code("Math.acosh({0})", x);
    }

    static inline function atanh(x:Float):Float {
        return js.Syntax.code("Math.atanh({0})", x);
    }

    public static function callFunction(name:String, x:Float, ctx:Context):Float {
        var r:Float = 0;
        switch (name) {
            case "sqrt":
                if (x < 0) {
                    throw fail("domain");
                }
                r = Math.sqrt(x);
            case "cbrt":
                r = cbrt(x);
            case "abs":
                r = Math.abs(x);
            case "ln":
                if (x <= 0) {
                    throw fail("domain");
                }
                r = Math.log(x);
            case "log":
                if (x <= 0) {
                    throw fail("domain");
                }
                r = log10(x);
            case "log2":
                if (x <= 0) {
                    throw fail("domain");
                }
                r = log2(x);
            case "exp":
                r = Math.exp(x);
            case "sin":
                r = Math.sin(ctx.deg ? x * Math.PI / 180 : x);
            case "cos":
                r = Math.cos(ctx.deg ? x * Math.PI / 180 : x);
            case "tan":
                r = Math.tan(ctx.deg ? x * Math.PI / 180 : x);
            case "asin":
                if (x < -1 || x > 1) {
                    throw fail("domain");
                }
                r = Math.asin(x);
                if (ctx.deg) {
                    r = r * 180 / Math.PI;
                }
            case "acos":
                if (x < -1 || x > 1) {
                    throw fail("domain");
                }
                r = Math.acos(x);
                if (ctx.deg) {
                    r = r * 180 / Math.PI;
                }
            case "atan":
                r = Math.atan(x);
                if (ctx.deg) {
                    r = r * 180 / Math.PI;
                }
            case "sinh":
                r = sinh(x);
            case "cosh":
                r = cosh(x);
            case "tanh":
                r = tanh(x);
            case "asinh":
                r = asinh(x);
            case "acosh":
                if (x < 1) {
                    throw fail("domain");
                }
                r = acosh(x);
            case "atanh":
                if (x <= -1 || x >= 1) {
                    throw fail("domain");
                }
                r = atanh(x);
            case "floor":
                r = Math.ffloor(x);
            case "ceil":
                r = Math.fceil(x);
            case "round":
                // Round halves away from zero.
                r = x >= 0 ? Math.ffloor(x + 0.5) : -Math.ffloor(-x + 0.5);
            default:
                throw fail("syntax");
        }
        return checkFinite(r);
    }

    public static function evaluate(expr:String, ctx:Context):Float {
        var tokens = tokenize(expr);
        var parser = new Parser(tokens, ctx);
        return parser.parse();
    }

    public static function formatNumber(value:Float):String {
        // Normalize negative zero.
        if (value == 0) {
            return "0";
        }
        return Std.string(value);
    }
}

class Parser {
    final tokens:Array<Token>;
    final ctx:Context;
    var pos:Int;

    public function new(tokens:Array<Token>, ctx:Context) {
        this.tokens = tokens;
        this.ctx = ctx;
        this.pos = 0;
    }

    function peek():Null<Token> {
        return pos < tokens.length ? tokens[pos] : null;
    }

    function next():Token {
        return tokens[pos++];
    }

    public function parse():Float {
        if (tokens.length == 0) {
            throw Evaluator.fail("syntax");
        }
        var value = parseExpr();
        if (pos < tokens.length) {
            throw Evaluator.fail("syntax");
        }
        return value;
    }

    function parseExpr():Float {
        var value = parseTerm();
        while (true) {
            var tok = peek();
            if (tok == null || (tok.kind != TPlus && tok.kind != TMinus)) {
                break;
            }
            next();
            var rhs = parseTerm();
            value = tok.kind == TPlus
                ? Evaluator.checkFinite(value + rhs)
                : Evaluator.checkFinite(value - rhs);
        }
        return value;
    }

    function parseTerm():Float {
        var value = parseUnary();
        while (true) {
            var tok = peek();
            if (tok == null) {
                break;
            }

            if (tok.kind == TStar || tok.kind == TSlash) {
                next();
                var rhs = parseUnary();
                if (tok.kind == TStar) {
                    value = Evaluator.checkFinite(value * rhs);
                } else {
                    if (rhs == 0) {
                        throw Evaluator.fail("division by zero");
                    }
                    value = Evaluator.checkFinite(value / rhs);
                }
            } else if (tok.kind == TIdent && tok.text == "mod") {
                next();
                var rhs = parseUnary();
                if (rhs == 0) {
                    throw Evaluator.fail("division by zero");
                }
                value = Evaluator.checkFinite(value % rhs);
            } else if (isImplicitMultiplication(tok)) {
                var rhs = parseUnary();
                value = Evaluator.checkFinite(value * rhs);
            } else {
                break;
            }
        }
        return value;
    }

    function isImplicitMultiplication(tok:Token):Bool {
        if (pos == 0) {
            return false;
        }
        var prev = tokens[pos - 1];
        var leftOk = prev.kind == TNumber
            || prev.kind == TRParen
            || (prev.kind == TIdent && Evaluator.isConstantName(prev.text));
        if (!leftOk) {
            return false;
        }
        return tok.kind == TLParen
            || (tok.kind == TIdent
                && (Evaluator.isConstantName(tok.text) || Evaluator.isFunctionName(tok.text)));
    }

    function parseUnary():Float {
        var tok = peek();
        if (tok != null && (tok.kind == TPlus || tok.kind == TMinus)) {
            next();
            var value = parseUnary();
            return tok.kind == TMinus ? Evaluator.checkFinite(-value) : value;
        }
        return parsePower();
    }

    function parsePower():Float {
        var base = parsePostfix();
        var tok = peek();
        if (tok != null && tok.kind == TCaret) {
            next();
            var exponent = parseUnary();
            if (base == 0 && exponent < 0) {
                throw Evaluator.fail("domain");
            }
            if (base < 0 && !Evaluator.isInteger(exponent)) {
                throw Evaluator.fail("domain");
            }
            return Evaluator.checkFinite(Math.pow(base, exponent));
        }
        return base;
    }

    function parsePostfix():Float {
        var value = parsePrimary();
        while (true) {
            var tok = peek();
            if (tok == null) {
                break;
            }
            if (tok.kind == TBang) {
                next();
                value = Evaluator.factorial(value);
            } else if (tok.kind == TPercent) {
                next();
                value = Evaluator.checkFinite(value / 100);
            } else {
                break;
            }
        }
        return value;
    }

    function parsePrimary():Float {
        var tok = peek();
        if (tok == null) {
            throw Evaluator.fail("syntax");
        }

        if (tok.kind == TNumber) {
            next();
            return tok.value;
        }

        if (tok.kind == TLParen) {
            next();
            var value = parseExpr();
            var close = peek();
            if (close == null || close.kind != TRParen) {
                throw Evaluator.fail("syntax");
            }
            next();
            return value;
        }

        if (tok.kind == TIdent) {
            var name = tok.text;
            if (Evaluator.isConstantName(name)) {
                next();
                return switch (name) {
                    case "pi": Evaluator.PI;
                    case "e": Evaluator.E;
                    case "tau": Evaluator.TAU;
                    case "phi": Evaluator.PHI;
                    case "ans": ctx.ans;
                    default: throw Evaluator.fail("syntax");
                };
            }
            if (Evaluator.isFunctionName(name)) {
                next();
                var open = peek();
                if (open == null || open.kind != TLParen) {
                    throw Evaluator.fail("syntax");
                }
                next();
                var arg = parseExpr();
                var close = peek();
                if (close == null || close.kind != TRParen) {
                    throw Evaluator.fail("syntax");
                }
                next();
                return Evaluator.callFunction(name, arg, ctx);
            }
            throw Evaluator.fail("syntax");
        }

        throw Evaluator.fail("syntax");
    }
}

class Main {
    static inline function writeStdout(text:String):Void {
        js.Syntax.code("process.stdout.write({0})", text);
    }

    static inline function writeStderr(text:String):Void {
        js.Syntax.code("process.stderr.write({0})", text);
    }

    static function errorKind(e:Dynamic):String {
        if (Std.isOfType(e, CalcError)) {
            var err:CalcError = cast e;
            return err.kind;
        }
        return "syntax";
    }

    static function parseAnsValue(text:String):Float {
        var value:Float = js.Syntax.code("Number({0})", text);
        if (Math.isNaN(value)) {
            throw new CalcError("syntax");
        }
        if (!Math.isFinite(value)) {
            throw new CalcError("overflow");
        }
        return value;
    }

    static function runStdin(ctx:Context):Void {
        var input:String = "";
        try {
            input = js.Syntax.code("require('fs').readFileSync(0, 'utf8')");
        } catch (e:Dynamic) {
            input = "";
        }

        var whitespace = ~/\s+/;
        var lines = input.split("\n");
        var output:Array<String> = [];

        for (rawLine in lines) {
            var line = StringTools.trim(rawLine);
            if (line == "") {
                break;
            }

            if (StringTools.startsWith(line, "#")) {
                var parts = whitespace.split(StringTools.trim(line.substr(1)));
                var directive = parts.length > 0 ? parts[0] : "";
                if (directive == "deg") {
                    ctx.deg = true;
                } else if (directive == "rad") {
                    ctx.deg = false;
                } else if (directive == "ans" && parts.length > 1) {
                    try {
                        ctx.ans = parseAnsValue(parts[1]);
                    } catch (e:Dynamic) {
                        // Ignore invalid #ans directives.
                    }
                }
                continue;
            }

            try {
                var value = Evaluator.evaluate(line, ctx);
                output.push(Evaluator.formatNumber(value));
                ctx.ans = value;
            } catch (e:Dynamic) {
                output.push("Error: " + errorKind(e));
            }
        }

        if (output.length > 0) {
            writeStdout(output.join("\n") + "\n");
        }
    }

    static function main():Void {
        var args:Array<String> = cast js.Syntax.code("process.argv.slice(2)");
        var ctx = new Context();
        var positional:Array<String> = [];

        var i = 0;
        while (i < args.length) {
            var arg = args[i];
            if (arg == "--deg") {
                ctx.deg = true;
            } else if (arg == "--rad") {
                ctx.deg = false;
            } else if (arg == "--ans") {
                if (i + 1 >= args.length) {
                    writeStderr("Error: syntax\n");
                    js.Syntax.code("process.exit(1)");
                    return;
                }
                i++;
                try {
                    ctx.ans = parseAnsValue(args[i]);
                } catch (e:Dynamic) {
                    writeStderr("Error: " + errorKind(e) + "\n");
                    js.Syntax.code("process.exit(1)");
                    return;
                }
            } else if (arg == "--help") {
                writeStdout("Usage: node calc.js [--deg|--rad] [--ans <number>] \"<expr>\"\n");
                js.Syntax.code("process.exit(0)");
                return;
            } else {
                positional.push(arg);
            }
            i++;
        }

        if (positional.length == 0) {
            runStdin(ctx);
            js.Syntax.code("process.exit(0)");
            return;
        }

        var expr = positional.join(" ");
        try {
            var value = Evaluator.evaluate(expr, ctx);
            writeStdout(Evaluator.formatNumber(value) + "\n");
            js.Syntax.code("process.exit(0)");
        } catch (e:Dynamic) {
            writeStderr("Error: " + errorKind(e) + "\n");
            js.Syntax.code("process.exit(1)");
        }
    }
}
