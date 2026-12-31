// Polycalc expression evaluator in AngelScript 2.39.0.
// Hand-written tokenizer, recursive-descent parser and evaluator.
// Only process I/O, std::string add-on helpers, and scalar double math
// primitives (m_*) are provided by the thin C++ host.

// ---------------------------------------------------------------------------
// Global state
// ---------------------------------------------------------------------------
string g_src;
uint g_len = 0;
uint g_pos = 0;
string g_toktext;
double g_toknum = 0.0;
int g_tok = 0;
string g_err = "";
bool g_deg = false;
double g_ans = 0.0;

const int TK_EOF = 0;
const int TK_NUM = 1;
const int TK_IDENT = 2;
const int TK_PLUS = 3;
const int TK_MINUS = 4;
const int TK_STAR = 5;
const int TK_SLASH = 6;
const int TK_CARET = 7;
const int TK_LPAREN = 8;
const int TK_RPAREN = 9;
const int TK_BANG = 10;
const int TK_PERCENT = 11;

const double PI = 3.14159265358979323846;
const double EULER = 2.71828182845904523536;
const double TAU = 6.28318530717958647692;
const double PHI = 1.61803398874989484820;

// ---------------------------------------------------------------------------
// Character helpers
// ---------------------------------------------------------------------------
bool is_digit(uint8 c)
{
    return c >= 48 && c <= 57;
}

bool is_alpha(uint8 c)
{
    return (c >= 65 && c <= 90) || (c >= 97 && c <= 122) || c == 95;
}

bool is_alnum(uint8 c)
{
    return is_alpha(c) || is_digit(c);
}

bool is_space(uint8 c)
{
    return c == 32 || c == 9 || c == 10 || c == 13 || c == 12 || c == 11;
}

string trim(const string &in s)
{
    uint a = 0;
    uint b = s.length();
    while (a < b && is_space(s[a]))
        a++;
    while (b > a && is_space(s[b - 1]))
        b--;
    return s.substr(a, int(b - a));
}

// ---------------------------------------------------------------------------
// Tokenizer
// ---------------------------------------------------------------------------
bool tok_advance()
{
    if (g_err != "")
        return false;

    uint i = g_pos;
    while (i < g_len && is_space(g_src[i]))
        i++;

    if (i >= g_len) {
        g_pos = i;
        g_tok = TK_EOF;
        g_toktext = "";
        return true;
    }

    uint8 c = g_src[i];

    // Number: digits with optional fractional part and optional exponent.
    if (is_digit(c) || (c == 46 && i + 1 < g_len && is_digit(g_src[i + 1]))) {
        uint start = i;
        while (i < g_len && is_digit(g_src[i]))
            i++;
        if (i < g_len && g_src[i] == 46) {
            i++;
            while (i < g_len && is_digit(g_src[i]))
                i++;
        }
        // Exponent only when e/E is followed by optional sign and at least one digit.
        if (i < g_len && (g_src[i] == 101 || g_src[i] == 69)) {
            uint j = i + 1;
            if (j < g_len && (g_src[j] == 43 || g_src[j] == 45))
                j++;
            if (j < g_len && is_digit(g_src[j])) {
                i = j + 1;
                while (i < g_len && is_digit(g_src[i]))
                    i++;
            }
        }
        g_pos = i;
        g_tok = TK_NUM;
        g_toktext = g_src.substr(start, int(i - start));
        g_toknum = parseFloat(g_toktext);
        if (!m_isfinite(g_toknum)) {
            g_err = "overflow";
            return false;
        }
        return true;
    }

    // Identifier / keyword / constant / function name.
    if (is_alpha(c)) {
        uint start = i;
        while (i < g_len && is_alnum(g_src[i]))
            i++;
        g_pos = i;
        g_tok = TK_IDENT;
        g_toktext = g_src.substr(start, int(i - start));
        return true;
    }

    g_pos = i + 1;
    g_toktext = "";
    if (c == 43) { g_tok = TK_PLUS; return true; }
    if (c == 45) { g_tok = TK_MINUS; return true; }
    if (c == 42) { g_tok = TK_STAR; return true; }
    if (c == 47) { g_tok = TK_SLASH; return true; }
    if (c == 94) { g_tok = TK_CARET; return true; }
    if (c == 40) { g_tok = TK_LPAREN; return true; }
    if (c == 41) { g_tok = TK_RPAREN; return true; }
    if (c == 33) { g_tok = TK_BANG; return true; }
    if (c == 37) { g_tok = TK_PERCENT; return true; }

    g_err = "syntax";
    return false;
}

// ---------------------------------------------------------------------------
// Numeric helpers
// ---------------------------------------------------------------------------
double finite(double x)
{
    if (!m_isfinite(x)) {
        g_err = "overflow";
        return 0.0;
    }
    return x;
}

double factorial(double x)
{
    if (!m_isfinite(x)) {
        g_err = "overflow";
        return 0.0;
    }
    if (x < 0.0 || x != m_floor(x)) {
        g_err = "domain";
        return 0.0;
    }
    if (x > 170.0) {
        g_err = "overflow";
        return 0.0;
    }
    int n = int(x);
    double r = 1.0;
    for (int k = 2; k <= n; k++)
        r *= double(k);
    return finite(r);
}

double power(double b, double e)
{
    if (b == 0.0 && e < 0.0) {
        g_err = "domain";
        return 0.0;
    }
    if (b < 0.0 && e != m_floor(e)) {
        g_err = "domain";
        return 0.0;
    }
    double r = m_pow(b, e);
    return finite(r);
}

bool is_function(const string &in name)
{
    return name == "sqrt" || name == "cbrt" || name == "abs" ||
           name == "ln" || name == "log" || name == "log2" ||
           name == "exp" || name == "sin" || name == "cos" ||
           name == "tan" || name == "asin" || name == "acos" ||
           name == "atan" || name == "sinh" || name == "cosh" ||
           name == "tanh" || name == "asinh" || name == "acosh" ||
           name == "atanh" || name == "floor" || name == "ceil" ||
           name == "round";
}

double call_function(const string &in name, double x)
{
    if (!m_isfinite(x))
        return finite(x);

    if (name == "sqrt") {
        if (x < 0.0) { g_err = "domain"; return 0.0; }
        return finite(m_sqrt(x));
    }
    if (name == "cbrt")
        return finite(m_cbrt(x));
    if (name == "abs")
        return finite(m_fabs(x));
    if (name == "ln") {
        if (x <= 0.0) { g_err = "domain"; return 0.0; }
        return finite(m_log(x));
    }
    if (name == "log") {
        if (x <= 0.0) { g_err = "domain"; return 0.0; }
        return finite(m_log10(x));
    }
    if (name == "log2") {
        if (x <= 0.0) { g_err = "domain"; return 0.0; }
        return finite(m_log2(x));
    }
    if (name == "exp")
        return finite(m_exp(x));
    if (name == "sin" || name == "cos" || name == "tan") {
        double rad = g_deg ? x * (PI / 180.0) : x;
        if (name == "sin") return finite(m_sin(rad));
        if (name == "cos") return finite(m_cos(rad));
        return finite(m_tan(rad));
    }
    if (name == "asin" || name == "acos" || name == "atan") {
        if ((name == "asin" || name == "acos") && (x < -1.0 || x > 1.0)) {
            g_err = "domain";
            return 0.0;
        }
        double r;
        if (name == "asin") r = m_asin(x);
        else if (name == "acos") r = m_acos(x);
        else r = m_atan(x);
        if (g_deg)
            r = r * (180.0 / PI);
        return finite(r);
    }
    if (name == "sinh")
        return finite(m_sinh(x));
    if (name == "cosh")
        return finite(m_cosh(x));
    if (name == "tanh")
        return finite(m_tanh(x));
    if (name == "asinh")
        return finite(m_asinh(x));
    if (name == "acosh") {
        if (x < 1.0) { g_err = "domain"; return 0.0; }
        return finite(m_acosh(x));
    }
    if (name == "atanh") {
        if (x <= -1.0 || x >= 1.0) { g_err = "domain"; return 0.0; }
        return finite(m_atanh(x));
    }
    if (name == "floor")
        return finite(m_floor(x));
    if (name == "ceil")
        return finite(m_ceil(x));
    if (name == "round") {
        if (x >= 0.0)
            return finite(m_floor(x + 0.5));
        return finite(m_ceil(x - 0.5));
    }

    g_err = "syntax";
    return 0.0;
}

// ---------------------------------------------------------------------------
// Recursive-descent parser / evaluator
// ---------------------------------------------------------------------------
double parse_primary()
{
    if (g_err != "")
        return 0.0;

    if (g_tok == TK_NUM) {
        double v = g_toknum;
        if (!tok_advance())
            return 0.0;
        return v;
    }

    if (g_tok == TK_LPAREN) {
        if (!tok_advance())
            return 0.0;
        double v = parse_add();
        if (g_err != "")
            return 0.0;
        if (g_tok != TK_RPAREN) {
            g_err = "syntax";
            return 0.0;
        }
        if (!tok_advance())
            return 0.0;
        return v;
    }

    if (g_tok == TK_IDENT) {
        string name = g_toktext;
        if (!tok_advance())
            return 0.0;
        if (name == "ans")
            return finite(g_ans);
        if (name == "pi")
            return PI;
        if (name == "e")
            return EULER;
        if (name == "tau")
            return TAU;
        if (name == "phi")
            return PHI;
        if (is_function(name)) {
            if (g_tok != TK_LPAREN) {
                g_err = "syntax";
                return 0.0;
            }
            if (!tok_advance())
                return 0.0;
            double arg = parse_add();
            if (g_err != "")
                return 0.0;
            if (g_tok != TK_RPAREN) {
                g_err = "syntax";
                return 0.0;
            }
            if (!tok_advance())
                return 0.0;
            return call_function(name, arg);
        }
        g_err = "syntax";
        return 0.0;
    }

    g_err = "syntax";
    return 0.0;
}

double parse_postfix()
{
    double v = parse_primary();
    if (g_err != "")
        return 0.0;
    while (true) {
        if (g_tok == TK_BANG) {
            if (!tok_advance())
                return 0.0;
            v = factorial(v);
            if (g_err != "")
                return 0.0;
        } else if (g_tok == TK_PERCENT) {
            if (!tok_advance())
                return 0.0;
            v = finite(v / 100.0);
            if (g_err != "")
                return 0.0;
        } else {
            break;
        }
    }
    return v;
}

double parse_power()
{
    double b = parse_postfix();
    if (g_err != "")
        return 0.0;
    if (g_tok == TK_CARET) {
        if (!tok_advance())
            return 0.0;
        double e = parse_unary();
        if (g_err != "")
            return 0.0;
        return power(b, e);
    }
    return b;
}

double parse_unary()
{
    if (g_err != "")
        return 0.0;
    if (g_tok == TK_PLUS || g_tok == TK_MINUS) {
        int op = g_tok;
        if (!tok_advance())
            return 0.0;
        double v = parse_unary();
        if (g_err != "")
            return 0.0;
        if (op == TK_MINUS)
            return finite(-v);
        return v;
    }
    return parse_power();
}

double parse_mul()
{
    double v = parse_unary();
    if (g_err != "")
        return 0.0;
    while (true) {
        if (g_tok == TK_STAR || g_tok == TK_SLASH) {
            int op = g_tok;
            if (!tok_advance())
                return 0.0;
            double rhs = parse_unary();
            if (g_err != "")
                return 0.0;
            if (op == TK_STAR) {
                v = finite(v * rhs);
            } else {
                if (rhs == 0.0) {
                    g_err = "division by zero";
                    return 0.0;
                }
                v = finite(v / rhs);
            }
            if (g_err != "")
                return 0.0;
        } else if (g_tok == TK_IDENT && g_toktext == "mod") {
            if (!tok_advance())
                return 0.0;
            double rhs = parse_unary();
            if (g_err != "")
                return 0.0;
            if (rhs == 0.0) {
                g_err = "division by zero";
                return 0.0;
            }
            v = finite(m_fmod(v, rhs));
            if (g_err != "")
                return 0.0;
        } else if (g_tok == TK_LPAREN || (g_tok == TK_IDENT && g_toktext != "mod")) {
            // Implicit multiplication.
            double rhs = parse_unary();
            if (g_err != "")
                return 0.0;
            v = finite(v * rhs);
            if (g_err != "")
                return 0.0;
        } else {
            break;
        }
    }
    return v;
}

double parse_add()
{
    double v = parse_mul();
    if (g_err != "")
        return 0.0;
    while (g_tok == TK_PLUS || g_tok == TK_MINUS) {
        int op = g_tok;
        if (!tok_advance())
            return 0.0;
        double rhs = parse_mul();
        if (g_err != "")
            return 0.0;
        if (op == TK_PLUS)
            v = finite(v + rhs);
        else
            v = finite(v - rhs);
        if (g_err != "")
            return 0.0;
    }
    return v;
}

double evaluate(const string &in expr, double ans, bool deg)
{
    g_err = "";
    g_src = expr;
    g_len = expr.length();
    g_pos = 0;
    g_ans = ans;
    g_deg = deg;
    if (!tok_advance())
        return 0.0;
    if (g_tok == TK_EOF) {
        g_err = "syntax";
        return 0.0;
    }
    double v = parse_add();
    if (g_err != "")
        return 0.0;
    if (g_tok != TK_EOF) {
        g_err = "syntax";
        return 0.0;
    }
    return finite(v);
}

// ---------------------------------------------------------------------------
// Formatting (uses std::string add-on formatFloat/formatInt)
// ---------------------------------------------------------------------------
string format_number(double v)
{
    if (v == 0.0)
        return "0";
    string s = formatFloat(v, "e", 0, 16);
    int epos = s.findFirst("e");
    if (epos < 0)
        return s;
    string mant = s.substr(0, uint(epos));
    string expPart = s.substr(uint(epos + 1));
    bool neg = false;
    if (mant.length() > 0 && mant[0] == 45) {
        neg = true;
        mant = mant.substr(1);
    }
    int dot = mant.findFirst(".");
    if (dot >= 0) {
        while (mant.length() > 0 && mant[mant.length() - 1] == 48)
            mant = mant.substr(0, mant.length() - 1);
        if (mant.length() > 0 && mant[mant.length() - 1] == 46)
            mant = mant.substr(0, mant.length() - 1);
    }
    int exp = int(parseInt(expPart));
    string res = neg ? "-" : "";
    res += mant;
    if (exp != 0) {
        res += "e";
        res += formatInt(exp);
    }
    return res;
}

// ---------------------------------------------------------------------------
// CLI helpers
// ---------------------------------------------------------------------------
bool parse_number_arg(const string &in raw, double &out val)
{
    string s = trim(raw);
    uint n = s.length();
    if (n == 0)
        return false;
    uint i = 0;
    if (s[i] == 43 || s[i] == 45)
        i++;
    bool digits = false;
    while (i < n && is_digit(s[i])) {
        i++;
        digits = true;
    }
    if (i < n && s[i] == 46) {
        i++;
        while (i < n && is_digit(s[i])) {
            i++;
            digits = true;
        }
    }
    if (!digits)
        return false;
    if (i < n && (s[i] == 101 || s[i] == 69)) {
        i++;
        if (i < n && (s[i] == 43 || s[i] == 45))
            i++;
        bool ed = false;
        while (i < n && is_digit(s[i])) {
            i++;
            ed = true;
        }
        if (!ed)
            return false;
    }
    if (i != n)
        return false;
    val = parseFloat(s);
    return m_isfinite(val);
}

bool directive_is(const string &in head, const string &in low, const string &in up)
{
    return head == low || head == up;
}

int run_stdin(bool deg, double ans)
{
    string line;
    while (poly_readline(line)) {
        string t = trim(line);
        if (t == "")
            break;
        if (t[0] == 35) {
            // Directive line: #deg, #rad, #ans <number>. Silent, unknown ignored.
            uint n = t.length();
            uint i = 0;
            while (i < n && !is_space(t[i]))
                i++;
            string head = t.substr(0, int(i));
            if (directive_is(head, "#deg", "#DEG")) {
                deg = true;
            } else if (directive_is(head, "#rad", "#RAD")) {
                deg = false;
            } else if (directive_is(head, "#ans", "#ANS")) {
                while (i < n && is_space(t[i]))
                    i++;
                uint j = i;
                while (j < n && !is_space(t[j]))
                    j++;
                string valstr = t.substr(i, int(j - i));
                double nv;
                if (parse_number_arg(valstr, nv))
                    ans = nv;
            }
            continue;
        }
        double r = evaluate(t, ans, deg);
        if (g_err != "") {
            poly_print("Error: " + g_err + "\n");
        } else {
            poly_print(format_number(r) + "\n");
            ans = r;
        }
    }
    return 0;
}

int main()
{
    bool deg = false;
    double ans = 0.0;
    bool have_pos = false;
    string positional = "";
    int argc = poly_argc();
    int i = 0;
    while (i < argc) {
        string arg = poly_arg(i);
        if (arg == "--deg") {
            deg = true;
        } else if (arg == "--rad") {
            deg = false;
        } else if (arg == "--ans") {
            if (i + 1 >= argc) {
                poly_eprint("Error: syntax\n");
                return 1;
            }
            i++;
            double nv;
            if (!parse_number_arg(poly_arg(i), nv)) {
                poly_eprint("Error: syntax\n");
                return 1;
            }
            ans = nv;
        } else if (arg == "--help" || arg == "-h") {
            poly_print("Usage: calc_host [--deg|--rad] [--ans N] <expr>\n");
            return 0;
        } else {
            if (have_pos)
                positional += " ";
            positional += arg;
            have_pos = true;
        }
        i++;
    }

    if (!have_pos)
        return run_stdin(deg, ans);

    double r = evaluate(positional, ans, deg);
    if (g_err != "") {
        poly_eprint("Error: " + g_err + "\n");
        return 1;
    }
    poly_print(format_number(r) + "\n");
    return 0;
}
