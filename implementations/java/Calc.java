import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStreamReader;
import java.util.ArrayList;
import java.util.List;

/** Polycalc engineering calculator - stdlib-only Java 17 implementation. */
public final class Calc {

    static final class CalcError extends RuntimeException {
        final String kind;

        CalcError(String kind) {
            super(kind);
            this.kind = kind;
        }
    }

    static CalcError fail(String kind) {
        throw new CalcError(kind);
    }

    static double finite(double x) {
        if (!Double.isFinite(x)) {
            fail("overflow");
        }
        return x;
    }

    // -----------------------------------------------------------------------
    // Tokenizer
    // -----------------------------------------------------------------------

    enum Kind {
        NUMBER, IDENT, OP, LPAREN, RPAREN, BANG, PERCENT, EOF
    }

    static final class Token {
        final Kind kind;
        final String value;

        Token(Kind kind, String value) {
            this.kind = kind;
            this.value = value;
        }
    }

    static boolean isDigit(char ch) {
        return ch >= '0' && ch <= '9';
    }

    static boolean isIdentStart(char ch) {
        return Character.isLetter(ch) || ch == '_';
    }

    static boolean isIdentPart(char ch) {
        return Character.isLetterOrDigit(ch) || ch == '_';
    }

    static List<Token> tokenize(String src) {
        List<Token> tokens = new ArrayList<>();
        int i = 0;
        int n = src.length();
        while (i < n) {
            char ch = src.charAt(i);
            if (ch == ' ' || ch == '\t' || ch == '\r' || ch == '\n' || ch == '\f' || ch == '\u000B') {
                i++;
                continue;
            }
            if (isDigit(ch) || (ch == '.' && i + 1 < n && isDigit(src.charAt(i + 1)))) {
                int start = i;
                while (i < n && isDigit(src.charAt(i))) {
                    i++;
                }
                if (i < n && src.charAt(i) == '.') {
                    i++;
                    while (i < n && isDigit(src.charAt(i))) {
                        i++;
                    }
                }
                // Exponent only if e/E followed by optional sign and at least one digit.
                if (i < n && (src.charAt(i) == 'e' || src.charAt(i) == 'E')) {
                    int j = i + 1;
                    if (j < n && (src.charAt(j) == '+' || src.charAt(j) == '-')) {
                        j++;
                    }
                    if (j < n && isDigit(src.charAt(j))) {
                        i = j + 1;
                        while (i < n && isDigit(src.charAt(i))) {
                            i++;
                        }
                    }
                }
                tokens.add(new Token(Kind.NUMBER, src.substring(start, i)));
                continue;
            }
            if (isIdentStart(ch)) {
                int start = i;
                while (i < n && isIdentPart(src.charAt(i))) {
                    i++;
                }
                tokens.add(new Token(Kind.IDENT, src.substring(start, i)));
                continue;
            }
            if (ch == '+' || ch == '-' || ch == '*' || ch == '/' || ch == '^') {
                tokens.add(new Token(Kind.OP, String.valueOf(ch)));
                i++;
                continue;
            }
            if (ch == '(') {
                tokens.add(new Token(Kind.LPAREN, "("));
                i++;
                continue;
            }
            if (ch == ')') {
                tokens.add(new Token(Kind.RPAREN, ")"));
                i++;
                continue;
            }
            if (ch == '!') {
                tokens.add(new Token(Kind.BANG, "!"));
                i++;
                continue;
            }
            if (ch == '%') {
                tokens.add(new Token(Kind.PERCENT, "%"));
                i++;
                continue;
            }
            fail("syntax");
        }
        tokens.add(new Token(Kind.EOF, ""));
        return tokens;
    }

    // -----------------------------------------------------------------------
    // Parser / evaluator
    // -----------------------------------------------------------------------

    static boolean isConstant(String name) {
        return name.equals("pi") || name.equals("e") || name.equals("tau") || name.equals("phi");
    }

    static double constantValue(String name) {
        switch (name) {
            case "pi":
                return Math.PI;
            case "e":
                return Math.E;
            case "tau":
                return Math.PI * 2.0;
            case "phi":
                return (1.0 + Math.sqrt(5.0)) / 2.0;
            default:
                fail("syntax");
                return 0.0;
        }
    }

    static boolean isFunction(String name) {
        switch (name) {
            case "sqrt": case "cbrt": case "abs": case "ln": case "log": case "log2":
            case "exp": case "sin": case "cos": case "tan": case "asin": case "acos":
            case "atan": case "sinh": case "cosh": case "tanh": case "asinh":
            case "acosh": case "atanh": case "floor": case "ceil": case "round":
                return true;
            default:
                return false;
        }
    }

    static double factorial(double x) {
        if (!Double.isFinite(x)) {
            fail("overflow");
        }
        if (x < 0 || x != Math.floor(x)) {
            fail("domain");
        }
        if (x > 170) {
            fail("overflow");
        }
        double result = 1.0;
        int n = (int) x;
        for (int k = 2; k <= n; k++) {
            result *= k;
        }
        return finite(result);
    }

    static double power(double base, double exponent) {
        if (base == 0.0 && exponent < 0) {
            fail("domain");
        }
        if (base < 0 && exponent != Math.floor(exponent)) {
            fail("domain");
        }
        double result = Math.pow(base, exponent);
        if (Double.isNaN(result)) {
            fail("domain");
        }
        return finite(result);
    }

    static final class Parser {
        final List<Token> tokens;
        int pos = 0;
        final double ans;
        final boolean deg;

        Parser(List<Token> tokens, double ans, boolean deg) {
            this.tokens = tokens;
            this.ans = ans;
            this.deg = deg;
        }

        Token peek() {
            return tokens.get(pos);
        }

        Token advance() {
            Token tok = tokens.get(pos);
            pos++;
            return tok;
        }

        boolean peekOp(String op) {
            Token tok = peek();
            return tok.kind == Kind.OP && tok.value.equals(op);
        }

        double parse() {
            if (peek().kind == Kind.EOF) {
                fail("syntax");
            }
            double value = parseAdd();
            if (peek().kind != Kind.EOF) {
                fail("syntax");
            }
            return finite(value);
        }

        double parseAdd() {
            double value = parseMul();
            while (peekOp("+") || peekOp("-")) {
                String op = advance().value;
                double rhs = parseMul();
                if (op.equals("+")) {
                    value = finite(value + rhs);
                } else {
                    value = finite(value - rhs);
                }
            }
            return value;
        }

        double parseMul() {
            double value = parseUnary();
            while (true) {
                Token tok = peek();
                if (tok.kind == Kind.OP && (tok.value.equals("*") || tok.value.equals("/"))) {
                    String op = advance().value;
                    double rhs = parseUnary();
                    if (op.equals("*")) {
                        value = finite(value * rhs);
                    } else {
                        if (rhs == 0.0) {
                            fail("division by zero");
                        }
                        value = finite(value / rhs);
                    }
                } else if (tok.kind == Kind.IDENT && tok.value.equals("mod")) {
                    advance();
                    double rhs = parseUnary();
                    if (rhs == 0.0) {
                        fail("division by zero");
                    }
                    value = finite(value % rhs);
                } else if (tok.kind == Kind.LPAREN
                        || (tok.kind == Kind.IDENT && !tok.value.equals("mod"))) {
                    // Implicit multiplication.
                    double rhs = parseUnary();
                    value = finite(value * rhs);
                } else {
                    break;
                }
            }
            return value;
        }

        double parseUnary() {
            Token tok = peek();
            if (tok.kind == Kind.OP && (tok.value.equals("+") || tok.value.equals("-"))) {
                advance();
                double value = parseUnary();
                return tok.value.equals("-") ? finite(-value) : value;
            }
            return parsePower();
        }

        double parsePower() {
            double base = parsePostfix();
            if (peekOp("^")) {
                advance();
                double exponent = parseUnary();
                return power(base, exponent);
            }
            return base;
        }

        double parsePostfix() {
            double value = parsePrimary();
            while (true) {
                Token tok = peek();
                if (tok.kind == Kind.BANG) {
                    advance();
                    value = factorial(value);
                } else if (tok.kind == Kind.PERCENT) {
                    advance();
                    value = finite(value / 100.0);
                } else {
                    break;
                }
            }
            return value;
        }

        double parsePrimary() {
            Token tok = peek();
            if (tok.kind == Kind.NUMBER) {
                advance();
                try {
                    return finite(Double.parseDouble(tok.value));
                } catch (NumberFormatException e) {
                    fail("syntax");
                }
            }
            if (tok.kind == Kind.LPAREN) {
                advance();
                double value = parseAdd();
                if (peek().kind != Kind.RPAREN) {
                    fail("syntax");
                }
                advance();
                return value;
            }
            if (tok.kind == Kind.IDENT) {
                String name = tok.value;
                if (name.equals("ans")) {
                    advance();
                    return finite(ans);
                }
                if (isConstant(name)) {
                    advance();
                    return constantValue(name);
                }
                if (isFunction(name)) {
                    advance();
                    if (peek().kind != Kind.LPAREN) {
                        fail("syntax");
                    }
                    advance();
                    double arg = parseAdd();
                    if (peek().kind != Kind.RPAREN) {
                        fail("syntax");
                    }
                    advance();
                    return call(name, arg);
                }
                fail("syntax");
            }
            fail("syntax");
            return 0.0;
        }

        double call(String name, double x) {
            switch (name) {
                case "sqrt":
                    if (x < 0) {
                        fail("domain");
                    }
                    return finite(Math.sqrt(x));
                case "cbrt":
                    return finite(Math.cbrt(x));
                case "abs":
                    return finite(Math.abs(x));
                case "ln":
                    if (x <= 0) {
                        fail("domain");
                    }
                    return finite(Math.log(x));
                case "log":
                    if (x <= 0) {
                        fail("domain");
                    }
                    return finite(Math.log10(x));
                case "log2":
                    if (x <= 0) {
                        fail("domain");
                    }
                    return finite(Math.log(x) / Math.log(2.0));
                case "exp":
                    return finite(Math.exp(x));
                case "sin":
                    return finite(Math.sin(deg ? Math.toRadians(x) : x));
                case "cos":
                    return finite(Math.cos(deg ? Math.toRadians(x) : x));
                case "tan":
                    return finite(Math.tan(deg ? Math.toRadians(x) : x));
                case "asin":
                    if (x < -1 || x > 1) {
                        fail("domain");
                    }
                    return finite(deg ? Math.toDegrees(Math.asin(x)) : Math.asin(x));
                case "acos":
                    if (x < -1 || x > 1) {
                        fail("domain");
                    }
                    return finite(deg ? Math.toDegrees(Math.acos(x)) : Math.acos(x));
                case "atan":
                    return finite(deg ? Math.toDegrees(Math.atan(x)) : Math.atan(x));
                case "sinh":
                    return finite(Math.sinh(x));
                case "cosh":
                    return finite(Math.cosh(x));
                case "tanh":
                    return finite(Math.tanh(x));
                case "asinh":
                    return finite(Math.copySign(
                            Math.log(Math.abs(x) + Math.sqrt(x * x + 1.0)), x));
                case "acosh":
                    if (x < 1) {
                        fail("domain");
                    }
                    return finite(Math.log(x + Math.sqrt(x * x - 1.0)));
                case "atanh":
                    if (x <= -1 || x >= 1) {
                        fail("domain");
                    }
                    return finite(0.5 * Math.log((1.0 + x) / (1.0 - x)));
                case "floor":
                    return finite(Math.floor(x));
                case "ceil":
                    return finite(Math.ceil(x));
                case "round":
                    if (x >= 0) {
                        return finite(Math.floor(x + 0.5));
                    }
                    return finite(Math.ceil(x - 0.5));
                default:
                    fail("syntax");
                    return 0.0;
            }
        }
    }

    static double evaluate(String expr, double ans, boolean deg) {
        List<Token> tokens = tokenize(expr);
        return new Parser(tokens, ans, deg).parse();
    }

    static String formatNumber(double value) {
        if (value == 0.0) {
            return "0";
        }
        return Double.toString(value);
    }

    // -----------------------------------------------------------------------
    // CLI
    // -----------------------------------------------------------------------

    static int runStdin(boolean deg, double ans) {
        try {
            BufferedReader reader = new BufferedReader(new InputStreamReader(System.in));
            String raw;
            while ((raw = reader.readLine()) != null) {
                String line = raw.trim();
                if (line.isEmpty()) {
                    break;
                }
                if (line.startsWith("#")) {
                    String[] parts = line.trim().split("\\s+");
                    String directive = parts[0].toLowerCase();
                    if (directive.equals("#deg")) {
                        deg = true;
                    } else if (directive.equals("#rad")) {
                        deg = false;
                    } else if (directive.equals("#ans") && parts.length >= 2) {
                        try {
                            ans = Double.parseDouble(parts[1]);
                        } catch (NumberFormatException e) {
                            // ignore malformed directive value
                        }
                    }
                    continue;
                }
                try {
                    double result = evaluate(line, ans, deg);
                    System.out.println(formatNumber(result));
                    ans = result;
                } catch (CalcError exc) {
                    System.out.println("Error: " + exc.kind);
                }
                System.out.flush();
            }
        } catch (IOException e) {
            // treat as EOF
        }
        return 0;
    }

    static int runMain(String[] argv) {
        boolean deg = false;
        double ans = 0.0;
        List<String> positional = new ArrayList<>();
        int i = 0;
        try {
            while (i < argv.length) {
                String arg = argv[i];
                if (arg.equals("--deg")) {
                    deg = true;
                } else if (arg.equals("--rad")) {
                    deg = false;
                } else if (arg.equals("--ans")) {
                    if (i + 1 >= argv.length) {
                        fail("syntax");
                    }
                    i++;
                    try {
                        ans = Double.parseDouble(argv[i]);
                    } catch (NumberFormatException e) {
                        fail("syntax");
                    }
                } else if (arg.equals("--help") || arg.equals("-h")) {
                    System.out.println("Usage: java Calc [--deg] [--ans N] <expr>");
                    return 0;
                } else {
                    positional.add(arg);
                }
                i++;
            }
        } catch (CalcError exc) {
            System.err.println("Error: " + exc.kind);
            return 1;
        }

        if (positional.isEmpty()) {
            return runStdin(deg, ans);
        }

        String expr = String.join(" ", positional);
        try {
            double result = evaluate(expr, ans, deg);
            System.out.println(formatNumber(result));
        } catch (CalcError exc) {
            System.err.println("Error: " + exc.kind);
            return 1;
        }
        return 0;
    }

    public static void main(String[] args) {
        System.exit(runMain(args));
    }
}
