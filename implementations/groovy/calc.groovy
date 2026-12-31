import java.io.BufferedReader
import java.io.IOException
import java.io.InputStreamReader

/**
 * Polycalc engineering calculator - stdlib-only Groovy implementation.
 *
 * Features a hand-written tokenizer, recursive-descent parser, and evaluator
 * covering the full Polycalc v1 specification.
 */
class Calc {

    static class CalcError extends RuntimeException {
        final String kind

        CalcError(String kind) {
            super(kind)
            this.kind = kind
        }
    }

    static void fail(String kind) {
        throw new CalcError(kind)
    }

    static double finite(double x) {
        if (!Double.isFinite(x)) {
            fail('overflow')
        }
        // Normalize negative zero to positive zero.
        if (x == 0.0d) {
            return 0.0d
        }
        return x
    }

    // -----------------------------------------------------------------------
    // Tokenizer
    // -----------------------------------------------------------------------

    enum Kind {
        NUMBER, IDENT, OP, LPAREN, RPAREN, BANG, PERCENT, EOF
    }

    static class Token {
        final Kind kind
        final String value

        Token(Kind kind, String value) {
            this.kind = kind
            this.value = value
        }
    }

    static boolean isDigit(String ch) {
        return ch >= '0' && ch <= '9'
    }

    static boolean isIdentStart(String ch) {
        return Character.isLetter(ch.charAt(0)) || ch == '_'
    }

    static boolean isIdentPart(String ch) {
        return Character.isLetterOrDigit(ch.charAt(0)) || ch == '_'
    }

    static List<Token> tokenize(String src) {
        List<Token> tokens = new ArrayList<>()
        int i = 0
        int n = src.length()
        while (i < n) {
            String ch = src[i]
            if (ch == ' ' || ch == '\t' || ch == '\r' || ch == '\n' || ch == '\f' || ch == '\u000B') {
                i++
                continue
            }
            if (isDigit(ch) || (ch == '.' && i + 1 < n && isDigit(src[i + 1]))) {
                int start = i
                while (i < n && isDigit(src[i])) {
                    i++
                }
                if (i < n && src[i] == '.') {
                    i++
                    while (i < n && isDigit(src[i])) {
                        i++
                    }
                }
                // An exponent starts only when e/E is followed by an optional
                // sign and at least one digit. Otherwise `e` remains a constant.
                if (i < n && (src[i] == 'e' || src[i] == 'E')) {
                    int j = i + 1
                    if (j < n && (src[j] == '+' || src[j] == '-')) {
                        j++
                    }
                    if (j < n && isDigit(src[j])) {
                        i = j + 1
                        while (i < n && isDigit(src[i])) {
                            i++
                        }
                    }
                }
                tokens.add(new Token(Kind.NUMBER, src.substring(start, i)))
                continue
            }
            if (isIdentStart(ch)) {
                int start = i
                while (i < n && isIdentPart(src[i])) {
                    i++
                }
                tokens.add(new Token(Kind.IDENT, src.substring(start, i)))
                continue
            }
            if (ch == '+' || ch == '-' || ch == '*' || ch == '/' || ch == '^') {
                tokens.add(new Token(Kind.OP, ch))
                i++
                continue
            }
            if (ch == '(') {
                tokens.add(new Token(Kind.LPAREN, '('))
                i++
                continue
            }
            if (ch == ')') {
                tokens.add(new Token(Kind.RPAREN, ')'))
                i++
                continue
            }
            if (ch == '!') {
                tokens.add(new Token(Kind.BANG, '!'))
                i++
                continue
            }
            if (ch == '%') {
                tokens.add(new Token(Kind.PERCENT, '%'))
                i++
                continue
            }
            fail('syntax')
        }
        tokens.add(new Token(Kind.EOF, ''))
        return tokens
    }

    // -----------------------------------------------------------------------
    // Constants, functions, and numeric helpers
    // -----------------------------------------------------------------------

    static boolean isConstant(String name) {
        return name == 'pi' || name == 'e' || name == 'tau' || name == 'phi'
    }

    static double constantValue(String name) {
        switch (name) {
            case 'pi':
                return Math.PI
            case 'e':
                return Math.E
            case 'tau':
                return Math.PI * 2.0d
            case 'phi':
                return (1.0d + Math.sqrt(5.0d)) / 2.0d
            default:
                fail('syntax')
                return 0.0d
        }
    }

    static boolean isFunction(String name) {
        switch (name) {
            case 'sqrt':
            case 'cbrt':
            case 'abs':
            case 'ln':
            case 'log':
            case 'log2':
            case 'exp':
            case 'sin':
            case 'cos':
            case 'tan':
            case 'asin':
            case 'acos':
            case 'atan':
            case 'sinh':
            case 'cosh':
            case 'tanh':
            case 'asinh':
            case 'acosh':
            case 'atanh':
            case 'floor':
            case 'ceil':
            case 'round':
                return true
            default:
                return false
        }
    }

    static double factorial(double x) {
        if (!Double.isFinite(x)) {
            fail('overflow')
        }
        if (x < 0.0d || x != Math.floor(x)) {
            fail('domain')
        }
        if (x > 170.0d) {
            fail('overflow')
        }
        double result = 1.0d
        int n = (int) x
        for (int k = 2; k <= n; k++) {
            result *= k
        }
        return finite(result)
    }

    static double power(double base, double exponent) {
        if (base == 0.0d && exponent < 0.0d) {
            fail('domain')
        }
        if (base < 0.0d && exponent != Math.floor(exponent)) {
            fail('domain')
        }
        double result = Math.pow(base, exponent)
        if (Double.isNaN(result)) {
            fail('domain')
        }
        return finite(result)
    }

    // -----------------------------------------------------------------------
    // Parser / evaluator
    // -----------------------------------------------------------------------

    static class Parser {
        final List<Token> tokens
        int pos = 0
        final double ans
        final boolean deg

        Parser(List<Token> tokens, double ans, boolean deg) {
            this.tokens = tokens
            this.ans = ans
            this.deg = deg
        }

        Token peek() {
            return tokens.get(pos)
        }

        Token advance() {
            Token tok = tokens.get(pos)
            pos++
            return tok
        }

        boolean peekOp(String op) {
            Token tok = peek()
            return tok.kind == Kind.OP && tok.value == op
        }

        double parse() {
            if (peek().kind == Kind.EOF) {
                Calc.fail('syntax')
            }
            double value = parseAdd()
            if (peek().kind != Kind.EOF) {
                Calc.fail('syntax')
            }
            return Calc.finite(value)
        }

        double parseAdd() {
            double value = parseMul()
            while (peekOp('+') || peekOp('-')) {
                String op = advance().value
                double rhs = parseMul()
                if (op == '+') {
                    value = Calc.finite(value + rhs)
                } else {
                    value = Calc.finite(value - rhs)
                }
            }
            return value
        }

        double parseMul() {
            double value = parseUnary()
            while (true) {
                Token tok = peek()
                if (tok.kind == Kind.OP && (tok.value == '*' || tok.value == '/')) {
                    String op = advance().value
                    double rhs = parseUnary()
                    if (op == '*') {
                        value = Calc.finite(value * rhs)
                    } else {
                        if (rhs == 0.0d) {
                            Calc.fail('division by zero')
                        }
                        value = Calc.finite(value / rhs)
                    }
                } else if (tok.kind == Kind.IDENT && tok.value == 'mod') {
                    advance()
                    double rhs = parseUnary()
                    if (rhs == 0.0d) {
                        Calc.fail('division by zero')
                    }
                    value = Calc.finite(value % rhs)
                } else if (tok.kind == Kind.LPAREN
                        || (tok.kind == Kind.IDENT && tok.value != 'mod')) {
                    // Implicit multiplication.
                    double rhs = parseUnary()
                    value = Calc.finite(value * rhs)
                } else {
                    break
                }
            }
            return value
        }

        double parseUnary() {
            Token tok = peek()
            if (tok.kind == Kind.OP && (tok.value == '+' || tok.value == '-')) {
                advance()
                double value = parseUnary()
                return tok.value == '-' ? Calc.finite(-value) : value
            }
            return parsePower()
        }

        double parsePower() {
            double base = parsePostfix()
            if (peekOp('^')) {
                advance()
                double exponent = parseUnary()
                return Calc.power(base, exponent)
            }
            return base
        }

        double parsePostfix() {
            double value = parsePrimary()
            while (true) {
                Token tok = peek()
                if (tok.kind == Kind.BANG) {
                    advance()
                    value = Calc.factorial(value)
                } else if (tok.kind == Kind.PERCENT) {
                    advance()
                    value = Calc.finite(value / 100.0d)
                } else {
                    break
                }
            }
            return value
        }

        double parsePrimary() {
            Token tok = peek()
            if (tok.kind == Kind.NUMBER) {
                advance()
                try {
                    return Calc.finite(Double.parseDouble(tok.value))
                } catch (NumberFormatException e) {
                    Calc.fail('syntax')
                }
            }
            if (tok.kind == Kind.LPAREN) {
                advance()
                double value = parseAdd()
                if (peek().kind != Kind.RPAREN) {
                    Calc.fail('syntax')
                }
                advance()
                return value
            }
            if (tok.kind == Kind.IDENT) {
                String name = tok.value
                if (name == 'ans') {
                    advance()
                    return Calc.finite(ans)
                }
                if (Calc.isConstant(name)) {
                    advance()
                    return Calc.constantValue(name)
                }
                if (Calc.isFunction(name)) {
                    advance()
                    if (peek().kind != Kind.LPAREN) {
                        Calc.fail('syntax')
                    }
                    advance()
                    double arg = parseAdd()
                    if (peek().kind != Kind.RPAREN) {
                        Calc.fail('syntax')
                    }
                    advance()
                    return call(name, arg)
                }
                Calc.fail('syntax')
            }
            Calc.fail('syntax')
            return 0.0d
        }

        double call(String name, double x) {
            switch (name) {
                case 'sqrt':
                    if (x < 0.0d) {
                        Calc.fail('domain')
                    }
                    return Calc.finite(Math.sqrt(x))
                case 'cbrt':
                    return Calc.finite(Math.cbrt(x))
                case 'abs':
                    return Calc.finite(Math.abs(x))
                case 'ln':
                    if (x <= 0.0d) {
                        Calc.fail('domain')
                    }
                    return Calc.finite(Math.log(x))
                case 'log':
                    if (x <= 0.0d) {
                        Calc.fail('domain')
                    }
                    return Calc.finite(Math.log10(x))
                case 'log2':
                    if (x <= 0.0d) {
                        Calc.fail('domain')
                    }
                    return Calc.finite(Math.log(x) / Math.log(2.0d))
                case 'exp':
                    return Calc.finite(Math.exp(x))
                case 'sin':
                    return Calc.finite(Math.sin(deg ? Math.toRadians(x) : x))
                case 'cos':
                    return Calc.finite(Math.cos(deg ? Math.toRadians(x) : x))
                case 'tan':
                    return Calc.finite(Math.tan(deg ? Math.toRadians(x) : x))
                case 'asin':
                    if (x < -1.0d || x > 1.0d) {
                        Calc.fail('domain')
                    }
                    return Calc.finite(deg ? Math.toDegrees(Math.asin(x)) : Math.asin(x))
                case 'acos':
                    if (x < -1.0d || x > 1.0d) {
                        Calc.fail('domain')
                    }
                    return Calc.finite(deg ? Math.toDegrees(Math.acos(x)) : Math.acos(x))
                case 'atan':
                    return Calc.finite(deg ? Math.toDegrees(Math.atan(x)) : Math.atan(x))
                case 'sinh':
                    return Calc.finite(Math.sinh(x))
                case 'cosh':
                    return Calc.finite(Math.cosh(x))
                case 'tanh':
                    return Calc.finite(Math.tanh(x))
                case 'asinh':
                    double ax = Math.abs(x)
                    double asinhValue
                    if (ax > 1e154d) {
                        asinhValue = Math.log(ax) + Math.log(2.0d)
                    } else if (ax < 1e-154d) {
                        asinhValue = ax
                    } else {
                        asinhValue = Math.log(ax + Math.sqrt(ax * ax + 1.0d))
                    }
                    return Calc.finite(Math.copySign(asinhValue, x))
                case 'acosh':
                    if (x < 1.0d) {
                        Calc.fail('domain')
                    }
                    double acoshValue
                    if (x > 1e154d) {
                        acoshValue = Math.log(x) + Math.log(2.0d)
                    } else {
                        acoshValue = Math.log(x + Math.sqrt(x * x - 1.0d))
                    }
                    return Calc.finite(acoshValue)
                case 'atanh':
                    if (x <= -1.0d || x >= 1.0d) {
                        Calc.fail('domain')
                    }
                    return Calc.finite(0.5d * Math.log((1.0d + x) / (1.0d - x)))
                case 'floor':
                    return Calc.finite(Math.floor(x))
                case 'ceil':
                    return Calc.finite(Math.ceil(x))
                case 'round':
                    if (x >= 0.0d) {
                        return Calc.finite(Math.floor(x + 0.5d))
                    }
                    return Calc.finite(Math.ceil(x - 0.5d))
                default:
                    Calc.fail('syntax')
                    return 0.0d
            }
        }
    }

    static double evaluate(String expr, double ans, boolean deg) {
        List<Token> tokens = tokenize(expr)
        return new Parser(tokens, ans, deg).parse()
    }

    static String formatNumber(double value) {
        if (value == 0.0d) {
            return '0'
        }
        return Double.toString(value)
    }

    // -----------------------------------------------------------------------
    // CLI
    // -----------------------------------------------------------------------

    static int runStdin(boolean deg, double ans) {
        try {
            BufferedReader reader = new BufferedReader(new InputStreamReader(System.in))
            String raw
            while ((raw = reader.readLine()) != null) {
                String line = raw.trim()
                if (line.isEmpty()) {
                    break
                }
                if (line.startsWith('#')) {
                    String[] parts = line.split('\\s+')
                    String directive = parts[0].toLowerCase()
                    if (directive == '#deg') {
                        deg = true
                    } else if (directive == '#rad') {
                        deg = false
                    } else if (directive == '#ans' && parts.length >= 2) {
                        try {
                            ans = Double.parseDouble(parts[1])
                        } catch (NumberFormatException e) {
                            // Ignore a malformed directive value.
                        }
                    }
                    continue
                }
                try {
                    double result = evaluate(line, ans, deg)
                    System.out.println(formatNumber(result))
                    ans = result
                } catch (CalcError exc) {
                    System.out.println('Error: ' + exc.kind)
                }
                System.out.flush()
            }
        } catch (IOException e) {
            // Treat a read failure as EOF.
        }
        return 0
    }

    static int runMain(String[] argv) {
        boolean deg = false
        double ans = 0.0d
        List<String> positional = new ArrayList<>()
        int i = 0
        try {
            while (i < argv.length) {
                String arg = argv[i]
                if (arg == '--deg') {
                    deg = true
                } else if (arg == '--rad') {
                    deg = false
                } else if (arg == '--ans') {
                    if (i + 1 >= argv.length) {
                        fail('syntax')
                    }
                    i++
                    try {
                        ans = Double.parseDouble(argv[i])
                    } catch (NumberFormatException e) {
                        fail('syntax')
                    }
                } else if (arg == '--help' || arg == '-h') {
                    System.out.println('Usage: groovy calc.groovy [--deg] [--rad] [--ans N] <expr>')
                    return 0
                } else {
                    positional.add(arg)
                }
                i++
            }
        } catch (CalcError exc) {
            System.err.println('Error: ' + exc.kind)
            return 1
        }

        if (positional.isEmpty()) {
            return runStdin(deg, ans)
        }

        String expr = positional.join(' ')
        try {
            double result = evaluate(expr, ans, deg)
            System.out.println(formatNumber(result))
        } catch (CalcError exc) {
            System.err.println('Error: ' + exc.kind)
            return 1
        }
        return 0
    }

    static void main(String[] argv) {
        System.exit(runMain(argv))
    }
}

Calc.main(args)
