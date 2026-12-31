module calc;

import std::io;
import std::math;

extern fn double c_strtod(char* str, char** endptr) @cname("strtod");
extern fn double c_cbrt(double x) @cname("cbrt");
extern fn double c_fmod(double x, double y) @cname("fmod");
extern fn double c_pow(double x, double y) @cname("pow");
extern fn void* c_malloc(sz size) @cname("malloc");
extern fn void* c_realloc(void* ptr, sz size) @cname("realloc");
extern fn void c_free(void* ptr) @cname("free");

const int ERR_SYNTAX = 1;
const int ERR_DIV_ZERO = 2;
const int ERR_DOMAIN = 3;
const int ERR_OVERFLOW = 4;

int g_err = 0;

fn double fail(int kind)
{
    if (g_err == 0) g_err = kind;
    return 0.0;
}

fn String error_kind_str(int kind)
{
    switch (kind)
    {
        case ERR_DIV_ZERO: return "division by zero";
        case ERR_DOMAIN:   return "domain";
        case ERR_OVERFLOW: return "overflow";
        default:           return "syntax";
    }
}

fn double finite(double v)
{
    if (!math::is_finite(v)) return fail(ERR_OVERFLOW);
    return v;
}

fn bool is_digit(char c) => c >= '0' && c <= '9';
fn bool is_alpha(char c) => (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || c == '_';
fn bool is_alnum(char c) => is_digit(c) || is_alpha(c);
fn bool is_space(char c) => c == ' ' || c == '\t' || c == '\r' || c == '\n' || c == '\f' || c == '\v';

fn bool parse_full_double(String s, double* out)
{
    char* buf = (char*)c_malloc(s.len + 1);
    if (buf == null) return false;
    defer c_free(buf);
    for (sz i = 0; i < s.len; i++) buf[i] = s[i];
    buf[s.len] = 0;
    char* endp = null;
    double v = c_strtod(buf, &endp);
    if (endp != buf + s.len || endp == buf) return false;
    *out = v;
    return true;
}

fn bool eq_lower(String s, String lower_lit)
{
    if (s.len != lower_lit.len) return false;
    for (sz i = 0; i < s.len; i++)
    {
        char c = s[i];
        if (c >= 'A' && c <= 'Z') c += 32;
        if (c != lower_lit[i]) return false;
    }
    return true;
}

// ---------------------------------------------------------------------------
// Tokenizer
// ---------------------------------------------------------------------------

enum TokenKind
{
    NUMBER,
    IDENT,
    PLUS,
    MINUS,
    STAR,
    SLASH,
    CARET,
    LPAREN,
    RPAREN,
    BANG,
    PERCENT,
    END_TOKEN
}

struct Token
{
    TokenKind kind;
    String text;
    double value;
}

struct TokenList
{
    Token* data;
    sz len;
    sz cap;
    char* backing;
}

fn void push_token(TokenList* list, Token tok)
{
    if (list.len >= list.cap)
    {
        list.cap = list.cap == 0 ? 64 : list.cap * 2;
        list.data = (Token*)c_realloc(list.data, list.cap * Token::size);
    }
    list.data[list.len++] = tok;
}

fn bool tokenize(String src, TokenList* out)
{
    // Null-terminated backing buffer so strtod can parse number slices in place.
    char* backing = (char*)c_malloc(src.len + 1);
    if (backing == null)
    {
        fail(ERR_SYNTAX);
        return false;
    }
    for (sz i = 0; i < src.len; i++) backing[i] = src[i];
    backing[src.len] = 0;
    out.backing = backing;
    String s = (String)(backing[:src.len]);

    sz i = 0;
    while (i < src.len)
    {
        char ch = s[i];
        if (is_space(ch))
        {
            i++;
            continue;
        }
        if (is_digit(ch) || (ch == '.' && i + 1 < src.len && is_digit(s[i + 1])))
        {
            sz start = i;
            while (i < src.len && is_digit(s[i])) i++;
            if (i < src.len && s[i] == '.')
            {
                i++;
                while (i < src.len && is_digit(s[i])) i++;
            }
            if (i < src.len && (s[i] == 'e' || s[i] == 'E'))
            {
                sz j = i + 1;
                if (j < src.len && (s[j] == '+' || s[j] == '-')) j++;
                if (j < src.len && is_digit(s[j]))
                {
                    i = j + 1;
                    while (i < src.len && is_digit(s[i])) i++;
                }
            }
            String text = (String)(backing[start : i - start]);
            char* endp = null;
            double val = c_strtod(backing + start, &endp);
            if (endp != backing + i)
            {
                fail(ERR_SYNTAX);
                return false;
            }
            push_token(out, { .kind = TokenKind.NUMBER, .text = text, .value = val });
            continue;
        }
        if (is_alpha(ch))
        {
            sz start = i;
            while (i < src.len && is_alnum(s[i])) i++;
            String text = (String)(backing[start : i - start]);
            push_token(out, { .kind = TokenKind.IDENT, .text = text, .value = 0.0 });
            continue;
        }
        TokenKind kind;
        switch (ch)
        {
            case '+': kind = TokenKind.PLUS; break;
            case '-': kind = TokenKind.MINUS; break;
            case '*': kind = TokenKind.STAR; break;
            case '/': kind = TokenKind.SLASH; break;
            case '^': kind = TokenKind.CARET; break;
            case '(': kind = TokenKind.LPAREN; break;
            case ')': kind = TokenKind.RPAREN; break;
            case '!': kind = TokenKind.BANG; break;
            case '%': kind = TokenKind.PERCENT; break;
            default:
                fail(ERR_SYNTAX);
                return false;
        }
        push_token(out, { .kind = kind, .text = s[i : 1], .value = 0.0 });
        i++;
    }
    push_token(out, { .kind = TokenKind.END_TOKEN, .text = "", .value = 0.0 });
    return true;
}

// ---------------------------------------------------------------------------
// Parser / evaluator (recursive descent)
// ---------------------------------------------------------------------------

struct Parser
{
    TokenList* toks;
    sz pos;
    double ans;
    bool deg;
}

fn Token peek(Parser* p) => p.toks.data[p.pos];
fn Token advance(Parser* p) => p.toks.data[p.pos++];

fn double factorial(double x)
{
    if (!math::is_finite(x)) return fail(ERR_OVERFLOW);
    if (x < 0.0 || x != math::floor(x)) return fail(ERR_DOMAIN);
    if (x > 170.0) return fail(ERR_OVERFLOW);
    double r = 1.0;
    int n = (int)x;
    for (int k = 2; k <= n; k++) r *= (double)k;
    return finite(r);
}

fn double power(double base, double exponent)
{
    if (base == 0.0 && exponent < 0.0) return fail(ERR_DOMAIN);
    if (base < 0.0 && exponent != math::floor(exponent)) return fail(ERR_DOMAIN);
    return finite(c_pow(base, exponent));
}

fn bool is_function(String name)
{
    return name == "sqrt" || name == "cbrt" || name == "abs" ||
           name == "ln" || name == "log" || name == "log2" || name == "exp" ||
           name == "sin" || name == "cos" || name == "tan" ||
           name == "asin" || name == "acos" || name == "atan" ||
           name == "sinh" || name == "cosh" || name == "tanh" ||
           name == "asinh" || name == "acosh" || name == "atanh" ||
           name == "floor" || name == "ceil" || name == "round";
}

fn double call_function(String name, double x, bool deg)
{
    if (g_err != 0) return 0.0;
    if (name == "sqrt")
    {
        if (x < 0.0) return fail(ERR_DOMAIN);
        return finite(math::sqrt(x));
    }
    if (name == "cbrt") return finite(c_cbrt(x));
    if (name == "abs") return finite(x < 0.0 ? -x : x);
    if (name == "ln")
    {
        if (x <= 0.0) return fail(ERR_DOMAIN);
        return finite(math::ln(x));
    }
    if (name == "log")
    {
        if (x <= 0.0) return fail(ERR_DOMAIN);
        return finite(math::log10(x));
    }
    if (name == "log2")
    {
        if (x <= 0.0) return fail(ERR_DOMAIN);
        return finite(math::log2(x));
    }
    if (name == "exp") return finite(math::exp(x));
    if (name == "sin") return finite(math::sin(deg ? x * (math::PI / 180.0) : x));
    if (name == "cos") return finite(math::cos(deg ? x * (math::PI / 180.0) : x));
    if (name == "tan") return finite(math::tan(deg ? x * (math::PI / 180.0) : x));
    if (name == "asin")
    {
        if (x < -1.0 || x > 1.0) return fail(ERR_DOMAIN);
        double r = math::asin(x);
        return finite(deg ? r * (180.0 / math::PI) : r);
    }
    if (name == "acos")
    {
        if (x < -1.0 || x > 1.0) return fail(ERR_DOMAIN);
        double r = math::acos(x);
        return finite(deg ? r * (180.0 / math::PI) : r);
    }
    if (name == "atan")
    {
        double r = math::atan(x);
        return finite(deg ? r * (180.0 / math::PI) : r);
    }
    if (name == "sinh") return finite(math::sinh(x));
    if (name == "cosh") return finite(math::cosh(x));
    if (name == "tanh") return finite(math::tanh(x));
    if (name == "asinh") return finite(math::asinh(x));
    if (name == "acosh")
    {
        if (x < 1.0) return fail(ERR_DOMAIN);
        return finite(math::acosh(x));
    }
    if (name == "atanh")
    {
        if (x <= -1.0 || x >= 1.0) return fail(ERR_DOMAIN);
        return finite(math::atanh(x));
    }
    if (name == "floor") return finite(math::floor(x));
    if (name == "ceil") return finite(math::ceil(x));
    if (name == "round") return finite(math::round(x));
    return fail(ERR_SYNTAX);
}

fn double parse(Parser* p)
{
    if (peek(p).kind == TokenKind.END_TOKEN) return fail(ERR_SYNTAX);
    double value = parse_add(p);
    if (g_err != 0) return 0.0;
    if (peek(p).kind != TokenKind.END_TOKEN) return fail(ERR_SYNTAX);
    return finite(value);
}

fn double parse_add(Parser* p)
{
    double value = parse_mul(p);
    while (g_err == 0 && (peek(p).kind == TokenKind.PLUS || peek(p).kind == TokenKind.MINUS))
    {
        TokenKind op = advance(p).kind;
        double rhs = parse_mul(p);
        if (g_err != 0) return 0.0;
        value = finite(op == TokenKind.PLUS ? value + rhs : value - rhs);
    }
    return value;
}

fn double parse_mul(Parser* p)
{
    double value = parse_unary(p);
    while (g_err == 0)
    {
        Token tok = peek(p);
        if (tok.kind == TokenKind.STAR || tok.kind == TokenKind.SLASH)
        {
            advance(p);
            double rhs = parse_unary(p);
            if (g_err != 0) return 0.0;
            if (tok.kind == TokenKind.STAR)
            {
                value = finite(value * rhs);
            }
            else
            {
                if (rhs == 0.0) return fail(ERR_DIV_ZERO);
                value = finite(value / rhs);
            }
        }
        else if (tok.kind == TokenKind.IDENT && tok.text == "mod")
        {
            advance(p);
            double rhs = parse_unary(p);
            if (g_err != 0) return 0.0;
            if (rhs == 0.0) return fail(ERR_DIV_ZERO);
            value = finite(c_fmod(value, rhs));
        }
        else if (tok.kind == TokenKind.LPAREN || (tok.kind == TokenKind.IDENT && tok.text != "mod"))
        {
            double rhs = parse_unary(p);
            if (g_err != 0) return 0.0;
            value = finite(value * rhs);
        }
        else
        {
            break;
        }
    }
    return value;
}

fn double parse_unary(Parser* p)
{
    Token tok = peek(p);
    if (tok.kind == TokenKind.PLUS || tok.kind == TokenKind.MINUS)
    {
        advance(p);
        double value = parse_unary(p);
        if (g_err != 0) return 0.0;
        return tok.kind == TokenKind.MINUS ? finite(-value) : value;
    }
    return parse_power(p);
}

fn double parse_power(Parser* p)
{
    double base = parse_postfix(p);
    if (g_err != 0) return 0.0;
    if (peek(p).kind == TokenKind.CARET)
    {
        advance(p);
        double exponent = parse_unary(p);
        if (g_err != 0) return 0.0;
        return power(base, exponent);
    }
    return base;
}

fn double parse_postfix(Parser* p)
{
    double value = parse_primary(p);
    while (g_err == 0)
    {
        TokenKind k = peek(p).kind;
        if (k == TokenKind.BANG)
        {
            advance(p);
            value = factorial(value);
        }
        else if (k == TokenKind.PERCENT)
        {
            advance(p);
            value = finite(value / 100.0);
        }
        else
        {
            break;
        }
    }
    return value;
}

fn double parse_primary(Parser* p)
{
    if (g_err != 0) return 0.0;
    Token tok = peek(p);
    if (tok.kind == TokenKind.NUMBER)
    {
        advance(p);
        return finite(tok.value);
    }
    if (tok.kind == TokenKind.LPAREN)
    {
        advance(p);
        double value = parse_add(p);
        if (g_err != 0) return 0.0;
        if (peek(p).kind != TokenKind.RPAREN) return fail(ERR_SYNTAX);
        advance(p);
        return value;
    }
    if (tok.kind == TokenKind.IDENT)
    {
        String name = tok.text;
        if (name == "ans")
        {
            advance(p);
            return finite(p.ans);
        }
        if (name == "pi")
        {
            advance(p);
            return math::PI;
        }
        if (name == "e")
        {
            advance(p);
            return (double)math::E;
        }
        if (name == "tau")
        {
            advance(p);
            return math::TAU;
        }
        if (name == "phi")
        {
            advance(p);
            return 1.61803398874989484820458683436563811772;
        }
        if (is_function(name))
        {
            advance(p);
            if (peek(p).kind != TokenKind.LPAREN) return fail(ERR_SYNTAX);
            advance(p);
            double arg = parse_add(p);
            if (g_err != 0) return 0.0;
            if (peek(p).kind != TokenKind.RPAREN) return fail(ERR_SYNTAX);
            advance(p);
            return call_function(name, arg, p.deg);
        }
        return fail(ERR_SYNTAX);
    }
    return fail(ERR_SYNTAX);
}

fn bool evaluate(String expr, double ans, bool deg, double* out, int* err_kind)
{
    g_err = 0;
    TokenList toks = { .data = null, .len = 0, .cap = 0, .backing = null };
    bool ok = tokenize(expr, &toks);
    double result = 0.0;
    if (ok)
    {
        Parser p = { .toks = &toks, .pos = 0, .ans = ans, .deg = deg };
        result = parse(&p);
    }
    int code = g_err;
    if (code != 0) ok = false;
    if (toks.data != null) c_free(toks.data);
    if (toks.backing != null) c_free(toks.backing);
    if (ok) *out = result;
    *err_kind = code;
    return ok;
}

fn void print_number(double v)
{
    if (v == 0.0)
    {
        io::printfn("0");
    }
    else
    {
        io::printfn("%.17g", v);
    }
}

// ---------------------------------------------------------------------------
// CLI and stdin modes
// ---------------------------------------------------------------------------

fn void next_word(String line, sz* pos, String* word)
{
    sz i = *pos;
    while (i < line.len && is_space(line[i])) i++;
    sz start = i;
    while (i < line.len && !is_space(line[i])) i++;
    *pos = i;
    *word = line[start : i - start];
}

fn int run_stdin(bool deg, double ans)
{
    while (true)
    {
        String? line_opt = io::treadline();
        String line;
        if (try s = line_opt)
        {
            line = s.trim();
        }
        else
        {
            break;
        }
        if (line.len == 0) break;
        if (line[0] == '#')
        {
            sz pos = 0;
            String cmd;
            String arg1;
            next_word(line, &pos, &cmd);
            next_word(line, &pos, &arg1);
            if (eq_lower(cmd, "#deg"))
            {
                deg = true;
            }
            else if (eq_lower(cmd, "#rad"))
            {
                deg = false;
            }
            else if (eq_lower(cmd, "#ans") && arg1.len > 0)
            {
                double v = 0.0;
                if (parse_full_double(arg1, &v)) ans = v;
            }
            continue;
        }
        double result = 0.0;
        int err_kind = 0;
        if (evaluate(line, ans, deg, &result, &err_kind))
        {
            print_number(result);
            ans = result;
        }
        else
        {
            io::printfn("Error: %s", error_kind_str(err_kind));
        }
    }
    return 0;
}

fn int main(String[] args)
{
    bool deg = false;
    double ans = 0.0;

    String* pos_args = (String*)c_malloc((sz)(args.len > 1 ? args.len - 1 : 1) * String::size);
    if (pos_args == null) return 1;
    defer c_free(pos_args);
    sz pos_count = 0;

    for (sz i = 1; i < args.len; i++)
    {
        String arg = args[i];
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
            if (i + 1 >= args.len)
            {
                io::eprintfn("Error: syntax");
                return 1;
            }
            i++;
            if (!parse_full_double(args[i], &ans))
            {
                io::eprintfn("Error: syntax");
                return 1;
            }
        }
        else if (arg == "--help" || arg == "-h")
        {
            io::printfn("Usage: calc [--deg|--rad] [--ans N] <expr>");
            return 0;
        }
        else
        {
            pos_args[pos_count++] = arg;
        }
    }

    if (pos_count == 0) return run_stdin(deg, ans);

    // Join positional arguments with single spaces like Python " ".join(positional).
    sz total = 1;
    for (sz i = 0; i < pos_count; i++) total += pos_args[i].len + (i > 0 ? 1 : 0);
    char* joined = (char*)c_malloc(total);
    if (joined == null) return 1;
    defer c_free(joined);
    sz off = 0;
    for (sz i = 0; i < pos_count; i++)
    {
        if (i > 0) joined[off++] = ' ';
        for (sz j = 0; j < pos_args[i].len; j++) joined[off++] = pos_args[i][j];
    }
    joined[off] = 0;
    String expr = (String)(joined[:off]);

    double result = 0.0;
    int err_kind = 0;
    if (!evaluate(expr, ans, deg, &result, &err_kind))
    {
        io::eprintfn("Error: %s", error_kind_str(err_kind));
        return 1;
    }
    print_number(result);
    return 0;
}
