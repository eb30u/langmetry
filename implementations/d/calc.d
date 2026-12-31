/**
 * Polycalc engineering calculator — stdlib-only D implementation.
 *
 * A hand-written tokenizer and recursive-descent parser evaluating
 * floating-point expressions with the Polycalc v1 grammar.
 */
module calc;

import std.array : join, split;
import std.format : format;
import std.math : acos, acosh, asin, asinh, atan, atanh, cbrt, ceil, cos,
    cosh, exp, fabs, floor, isFinite, log, log10, log2, pow, sin, sinh,
    sqrt, tan, tanh, trunc;
import std.stdio : stderr, stdin, stdout, writeln;
import std.string : strip, toLower, toStringz;
import core.stdc.math : fmod;
import core.stdc.stdlib : strtod;

// ---------------------------------------------------------------------------
// Constants and errors
// ---------------------------------------------------------------------------

enum double PI_VALUE = 3.141592653589793;
enum double E_VALUE = 2.718281828459045;
enum double TAU_VALUE = 6.283185307179586;
enum double PHI_VALUE = 1.618033988749895;
enum double DEG_TO_RAD = PI_VALUE / 180.0;
enum double RAD_TO_DEG = 180.0 / PI_VALUE;

final class CalcError : Exception
{
    immutable string kind;

    this(string kind)
    {
        super(kind);
        this.kind = kind;
    }
}

noreturn fail(string kind)
{
    throw new CalcError(kind);
}

double finite(double value)
{
    if (!isFinite(value))
        fail("overflow");
    return value;
}

// ---------------------------------------------------------------------------
// Tokenizer
// ---------------------------------------------------------------------------

enum TokenKind
{
    number,
    ident,
    op,
    lparen,
    rparen,
    bang,
    percent,
    eof,
}

struct Token
{
    TokenKind kind;
    string text;
}

private bool isDigitChar(char ch)
{
    return ch >= '0' && ch <= '9';
}

private bool isAlphaChar(char ch)
{
    return (ch >= 'a' && ch <= 'z') || (ch >= 'A' && ch <= 'Z') || ch == '_';
}

Token[] tokenize(string src)
{
    Token[] tokens;
    size_t i = 0;

    while (i < src.length)
    {
        char ch = src[i];

        if (ch == ' ' || ch == '\t' || ch == '\r' || ch == '\n' ||
            ch == '\f' || ch == '\v')
        {
            i++;
            continue;
        }

        if (isDigitChar(ch) ||
            (ch == '.' && i + 1 < src.length && isDigitChar(src[i + 1])))
        {
            size_t start = i;
            while (i < src.length && isDigitChar(src[i]))
                i++;
            if (i < src.length && src[i] == '.')
            {
                i++;
                while (i < src.length && isDigitChar(src[i]))
                    i++;
            }
            // An exponent starts only when e/E is followed by an optional
            // sign and at least one digit; otherwise the number ends before
            // the e, which then acts as the constant e via implicit multiply.
            if (i < src.length && (src[i] == 'e' || src[i] == 'E'))
            {
                size_t j = i + 1;
                if (j < src.length && (src[j] == '+' || src[j] == '-'))
                    j++;
                if (j < src.length && isDigitChar(src[j]))
                {
                    i = j + 1;
                    while (i < src.length && isDigitChar(src[i]))
                        i++;
                }
            }
            tokens ~= Token(TokenKind.number, src[start .. i]);
            continue;
        }

        if (isAlphaChar(ch))
        {
            size_t start = i;
            while (i < src.length &&
                   (isAlphaChar(src[i]) || isDigitChar(src[i])))
                i++;
            tokens ~= Token(TokenKind.ident, src[start .. i]);
            continue;
        }

        switch (ch)
        {
        case '+':
        case '-':
        case '*':
        case '/':
        case '^':
            tokens ~= Token(TokenKind.op, src[i .. i + 1]);
            i++;
            continue;
        case '(':
            tokens ~= Token(TokenKind.lparen, "(");
            i++;
            continue;
        case ')':
            tokens ~= Token(TokenKind.rparen, ")");
            i++;
            continue;
        case '!':
            tokens ~= Token(TokenKind.bang, "!");
            i++;
            continue;
        case '%':
            tokens ~= Token(TokenKind.percent, "%");
            i++;
            continue;
        default:
            fail("syntax");
        }
    }

    tokens ~= Token(TokenKind.eof, "");
    return tokens;
}

// ---------------------------------------------------------------------------
// Numeric helpers
// ---------------------------------------------------------------------------

bool tryParseDouble(string text, out double value)
{
    if (text.length == 0)
        return false;
    auto cstr = cast(char*) toStringz(text);
    char* end = null;
    value = strtod(cstr, &end);
    return end == cstr + text.length;
}

double parseNumberLiteral(string text)
{
    auto cstr = cast(char*) toStringz(text);
    char* end = null;
    double value = strtod(cstr, &end);
    if (end != cstr + text.length)
        fail("syntax");
    return finite(value);
}

double factorial(double x)
{
    if (x < 0.0 || x != floor(x))
        fail("domain");
    if (x > 170.0)
        fail("overflow");
    double result = 1.0;
    for (int k = 2; k <= cast(int) x; k++)
        result *= k;
    return finite(result);
}

double power(double base, double exponent)
{
    if (base == 0.0 && exponent < 0.0)
        fail("domain");
    if (base < 0.0 && exponent != floor(exponent))
        fail("domain");
    return finite(pow(base, exponent));
}

double roundHalfAwayFromZero(double x)
{
    double whole = trunc(x);
    double fraction = x - whole;
    if (fraction >= 0.5)
        return whole + 1.0;
    if (fraction <= -0.5)
        return whole - 1.0;
    return whole;
}

bool lookupConstant(string name, out double value)
{
    switch (name)
    {
    case "pi":
        value = PI_VALUE;
        return true;
    case "e":
        value = E_VALUE;
        return true;
    case "tau":
        value = TAU_VALUE;
        return true;
    case "phi":
        value = PHI_VALUE;
        return true;
    default:
        return false;
    }
}

bool isFunctionName(string name)
{
    switch (name)
    {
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
    default:
        return false;
    }
}

double callFunction(string name, double x, bool deg)
{
    switch (name)
    {
    case "sqrt":
        if (x < 0.0)
            fail("domain");
        return finite(sqrt(x));
    case "cbrt":
        return finite(cbrt(x));
    case "abs":
        return finite(fabs(x));
    case "ln":
        if (x <= 0.0)
            fail("domain");
        return finite(log(x));
    case "log":
        if (x <= 0.0)
            fail("domain");
        return finite(log10(x));
    case "log2":
        if (x <= 0.0)
            fail("domain");
        return finite(log2(x));
    case "exp":
        return finite(exp(x));
    case "sin":
        return finite(sin(deg ? x * DEG_TO_RAD : x));
    case "cos":
        return finite(cos(deg ? x * DEG_TO_RAD : x));
    case "tan":
        return finite(tan(deg ? x * DEG_TO_RAD : x));
    case "asin":
        if (x < -1.0 || x > 1.0)
            fail("domain");
        return finite(deg ? asin(x) * RAD_TO_DEG : asin(x));
    case "acos":
        if (x < -1.0 || x > 1.0)
            fail("domain");
        return finite(deg ? acos(x) * RAD_TO_DEG : acos(x));
    case "atan":
        return finite(deg ? atan(x) * RAD_TO_DEG : atan(x));
    case "sinh":
        return finite(sinh(x));
    case "cosh":
        return finite(cosh(x));
    case "tanh":
        return finite(tanh(x));
    case "asinh":
        return finite(asinh(x));
    case "acosh":
        if (x < 1.0)
            fail("domain");
        return finite(acosh(x));
    case "atanh":
        if (x <= -1.0 || x >= 1.0)
            fail("domain");
        return finite(atanh(x));
    case "floor":
        return finite(floor(x));
    case "ceil":
        return finite(ceil(x));
    case "round":
        return finite(roundHalfAwayFromZero(x));
    default:
        fail("syntax");
    }
}

// ---------------------------------------------------------------------------
// Parser / evaluator
// ---------------------------------------------------------------------------

final class Parser
{
    private const(Token)[] tokens;
    private size_t pos;
    private double ans;
    private bool deg;

    this(const(Token)[] tokens, double ans, bool deg)
    {
        this.tokens = tokens;
        this.ans = ans;
        this.deg = deg;
    }

    private Token peek() const
    {
        return tokens[pos];
    }

    private void advance()
    {
        pos++;
    }

    double parse()
    {
        if (peek().kind == TokenKind.eof)
            fail("syntax");
        double value = parseAdd();
        if (peek().kind != TokenKind.eof)
            fail("syntax");
        return finite(value);
    }

    private double parseAdd()
    {
        double value = parseMul();
        while (true)
        {
            auto tok = peek();
            if (tok.kind != TokenKind.op ||
                (tok.text != "+" && tok.text != "-"))
                break;
            advance();
            double rhs = parseMul();
            value = tok.text == "+" ? finite(value + rhs)
                                    : finite(value - rhs);
        }
        return value;
    }

    private double parseMul()
    {
        double value = parseUnary();
        while (true)
        {
            auto tok = peek();
            if (tok.kind == TokenKind.op &&
                (tok.text == "*" || tok.text == "/"))
            {
                advance();
                double rhs = parseUnary();
                if (tok.text == "*")
                {
                    value = finite(value * rhs);
                }
                else
                {
                    if (rhs == 0.0)
                        fail("division by zero");
                    value = finite(value / rhs);
                }
            }
            else if (tok.kind == TokenKind.ident && tok.text == "mod")
            {
                advance();
                double rhs = parseUnary();
                if (rhs == 0.0)
                    fail("division by zero");
                value = finite(fmod(value, rhs));
            }
            else if (tok.kind == TokenKind.lparen ||
                     (tok.kind == TokenKind.ident && tok.text != "mod"))
            {
                // Implicit multiplication.
                double rhs = parseUnary();
                value = finite(value * rhs);
            }
            else
            {
                break;
            }
        }
        return value;
    }

    private double parseUnary()
    {
        auto tok = peek();
        if (tok.kind == TokenKind.op &&
            (tok.text == "+" || tok.text == "-"))
        {
            advance();
            double value = parseUnary();
            return tok.text == "-" ? finite(-value) : value;
        }
        return parsePower();
    }

    private double parsePower()
    {
        double base = parsePostfix();
        auto tok = peek();
        if (tok.kind == TokenKind.op && tok.text == "^")
        {
            advance();
            double exponent = parseUnary();
            return power(base, exponent);
        }
        return base;
    }

    private double parsePostfix()
    {
        double value = parsePrimary();
        while (true)
        {
            auto tok = peek();
            if (tok.kind == TokenKind.bang)
            {
                advance();
                value = factorial(value);
            }
            else if (tok.kind == TokenKind.percent)
            {
                advance();
                value = finite(value / 100.0);
            }
            else
            {
                break;
            }
        }
        return value;
    }

    private double parsePrimary()
    {
        auto tok = peek();
        switch (tok.kind)
        {
        case TokenKind.number:
            advance();
            return parseNumberLiteral(tok.text);
        case TokenKind.lparen:
            advance();
            double value = parseAdd();
            if (peek().kind != TokenKind.rparen)
                fail("syntax");
            advance();
            return value;
        case TokenKind.ident:
            string name = tok.text;
            if (name == "ans")
            {
                advance();
                return finite(ans);
            }
            double constant;
            if (lookupConstant(name, constant))
            {
                advance();
                return constant;
            }
            if (isFunctionName(name))
            {
                advance();
                if (peek().kind != TokenKind.lparen)
                    fail("syntax");
                advance();
                double arg = parseAdd();
                if (peek().kind != TokenKind.rparen)
                    fail("syntax");
                advance();
                return callFunction(name, arg, deg);
            }
            fail("syntax");
        default:
            fail("syntax");
        }
    }
}

double evaluate(string expr, double ans, bool deg)
{
    auto tokens = tokenize(expr);
    auto parser = new Parser(tokens, ans, deg);
    double result = parser.parse();
    // Normalize negative zero to positive zero.
    if (result == 0.0)
        result = 0.0;
    return result;
}

// ---------------------------------------------------------------------------
// Formatting and CLI
// ---------------------------------------------------------------------------

string formatNumber(double value)
{
    if (value == 0.0)
        return "0";
    return format("%.17g", value);
}

int runStdin(bool deg, double ans)
{
    foreach (rawLine; stdin.byLine())
    {
        string line = strip(rawLine).idup;
        if (line.length == 0)
            break;

        if (line[0] == '#')
        {
            auto parts = split(line);
            auto directive = toLower(parts[0]);
            if (directive == "#deg")
            {
                deg = true;
            }
            else if (directive == "#rad")
            {
                deg = false;
            }
            else if (directive == "#ans" && parts.length >= 2)
            {
                double parsed;
                if (tryParseDouble(parts[1], parsed))
                    ans = parsed;
            }
            continue;
        }

        try
        {
            double result = evaluate(line, ans, deg);
            stdout.writeln(formatNumber(result));
            ans = result;
        }
        catch (CalcError exc)
        {
            stdout.writeln("Error: " ~ exc.kind);
        }
        stdout.flush();
    }
    return 0;
}

int main(string[] args)
{
    bool deg = false;
    double ans = 0.0;
    string[] positional;

    try
    {
        for (size_t i = 1; i < args.length; i++)
        {
            string arg = args[i];
            if (arg == "--deg")
            {
                deg = true;
            }
            else if (arg == "--rad")
            {
                deg = false;
            }
            else if (arg == "--ans")
            {
                if (i + 1 >= args.length)
                    fail("syntax");
                i++;
                double parsed;
                if (!tryParseDouble(args[i], parsed))
                    fail("syntax");
                ans = parsed;
            }
            else if (arg == "--help" || arg == "-h")
            {
                writeln("Usage: calc [--deg|--rad] [--ans N] <expr>");
                return 0;
            }
            else
            {
                positional ~= arg;
            }
        }
    }
    catch (CalcError exc)
    {
        stderr.writeln("Error: " ~ exc.kind);
        return 1;
    }

    if (positional.length == 0)
        return runStdin(deg, ans);

    string expr = join(positional, " ");
    try
    {
        double result = evaluate(expr, ans, deg);
        stdout.writeln(formatNumber(result));
        return 0;
    }
    catch (CalcError exc)
    {
        stderr.writeln("Error: " ~ exc.kind);
        return 1;
    }
}
