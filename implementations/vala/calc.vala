using GLib;

enum TokenType {
    END,
    NUMBER,
    IDENT,
    MOD,
    PLUS,
    MINUS,
    STAR,
    SLASH,
    CARET,
    BANG,
    PERCENT,
    LPAREN,
    RPAREN
}

errordomain CalcError {
    SYNTAX,
    DIVZERO,
    DOMAIN,
    OVERFLOW
}

const double CALC_PI = 3.141592653589793238462643383279502884;
const double CALC_E = 2.718281828459045235360287471352662498;
const double CALC_TAU = 6.283185307179586476925286766559005768;
const double CALC_PHI = 1.618033988749894848204586834365638118;
const double DBL_MAX_VAL = 1.7976931348623157e308;
const double LN2_VAL = 0.693147180559945309417232121458176568;

bool ascii_space (char c) {
    return c == ' ' || c == '\t' || c == '\n' || c == '\r' || c == (char) 0x0B || c == (char) 0x0C;
}

bool ascii_digit (char c) {
    return c >= '0' && c <= '9';
}

bool ascii_alpha (char c) {
    return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z');
}

bool ascii_alnum (char c) {
    return ascii_alpha (c) || ascii_digit (c);
}

bool is_finite_num (double x) {
    return x <= DBL_MAX_VAL && x >= -DBL_MAX_VAL;
}

CalcError syntax_error () {
    return new CalcError.SYNTAX ("Error: syntax");
}

CalcError divzero_error () {
    return new CalcError.DIVZERO ("Error: division by zero");
}

CalcError domain_error () {
    return new CalcError.DOMAIN ("Error: domain");
}

CalcError overflow_error () {
    return new CalcError.OVERFLOW ("Error: overflow");
}

class CalcLexer : Object {
    private string src;
    public int pos { get; private set; default = 0; }
    private int len;
    public TokenType kind = TokenType.END;
    public double num = 0.0;
    public string text = "";

    public CalcLexer (string source) {
        this.src = source;
        this.len = (int) source.length;
    }

    public void next () throws CalcError {
        while (pos < len && ascii_space (src[pos])) {
            pos++;
        }
        kind = TokenType.END;
        num = 0.0;
        text = "";

        if (pos >= len) {
            return;
        }

        char c = src[pos];
        if (ascii_digit (c) || c == '.') {
            int start = pos;
            int p = pos;
            bool before = false;
            bool after = false;
            while (p < len && ascii_digit (src[p])) {
                p++;
                before = true;
            }
            if (p < len && src[p] == '.') {
                p++;
                while (p < len && ascii_digit (src[p])) {
                    p++;
                    after = true;
                }
            }
            if (!before && !after) {
                throw syntax_error ();
            }
            if (p < len && (src[p] == 'e' || src[p] == 'E')) {
                int q = p + 1;
                if (q < len && (src[q] == '+' || src[q] == '-')) {
                    q++;
                }
                int qstart = q;
                while (q < len && ascii_digit (src[q])) {
                    q++;
                }
                if (q > qstart) {
                    p = q;
                }
            }
            string lit = src.substring (start, p - start);
            double v = double.parse (lit);
            if (!is_finite_num (v)) {
                throw overflow_error ();
            }
            pos = p;
            num = v;
            kind = TokenType.NUMBER;
            return;
        }

        if (ascii_alpha (c)) {
            int start = pos;
            while (pos < len && ascii_alnum (src[pos])) {
                pos++;
            }
            text = src.substring (start, pos - start);
            if (text == "mod") {
                kind = TokenType.MOD;
            } else {
                kind = TokenType.IDENT;
            }
            return;
        }

        pos++;
        if (c == '+') {
            kind = TokenType.PLUS;
        } else if (c == '-') {
            kind = TokenType.MINUS;
        } else if (c == '*') {
            kind = TokenType.STAR;
        } else if (c == '/') {
            kind = TokenType.SLASH;
        } else if (c == '^') {
            kind = TokenType.CARET;
        } else if (c == '!') {
            kind = TokenType.BANG;
        } else if (c == '%') {
            kind = TokenType.PERCENT;
        } else if (c == '(') {
            kind = TokenType.LPAREN;
        } else if (c == ')') {
            kind = TokenType.RPAREN;
        } else {
            throw syntax_error ();
        }
    }
}

bool is_constant_name (string name) {
    return name == "pi" || name == "e" || name == "tau" || name == "phi" || name == "ans";
}

bool is_function_name (string name) {
    return name == "sqrt" || name == "cbrt" || name == "abs" || name == "ln" ||
           name == "log" || name == "log2" || name == "exp" ||
           name == "sin" || name == "cos" || name == "tan" ||
           name == "asin" || name == "acos" || name == "atan" ||
           name == "sinh" || name == "cosh" || name == "tanh" ||
           name == "asinh" || name == "acosh" || name == "atanh" ||
           name == "floor" || name == "ceil" || name == "round";
}

double round_half_away (double x) {
    if (x == 0.0) {
        return 0.0;
    }
    if (x >= 0.0) {
        double fl = Math.floor (x);
        if (x - fl >= 0.5) {
            return fl + 1.0;
        }
        return fl;
    } else {
        double ce = Math.ceil (x);
        if (ce - x >= 0.5) {
            return ce - 1.0;
        }
        return ce;
    }
}

double factorial_value (double x) throws CalcError {
    if (!is_finite_num (x)) {
        throw overflow_error ();
    }
    if (x < 0.0 || Math.floor (x) != x) {
        throw domain_error ();
    }
    if (x > 170.0) {
        throw overflow_error ();
    }
    int n = (int) x;
    double r = 1.0;
    for (int i = 2; i <= n; i++) {
        r *= (double) i;
    }
    if (!is_finite_num (r)) {
        throw overflow_error ();
    }
    return r;
}

double power_value (double a, double b) throws CalcError {
    if (!is_finite_num (a) || !is_finite_num (b)) {
        throw overflow_error ();
    }
    if (a == 0.0) {
        if (b < 0.0) {
            throw domain_error ();
        }
        if (b == 0.0) {
            return 1.0;
        }
        return 0.0;
    }
    if (a < 0.0 && Math.floor (b) != b) {
        throw domain_error ();
    }
    double r = Math.pow (a, b);
    if (!is_finite_num (r)) {
        throw overflow_error ();
    }
    return r == 0.0 ? 0.0 : r;
}

class CalcParser : Object {
    private CalcLexer lex;
    private bool deg_mode;
    private double ans_value;

    public CalcParser (string source, bool deg_mode, double ans_value) throws CalcError {
        this.lex = new CalcLexer (source);
        this.deg_mode = deg_mode;
        this.ans_value = ans_value;
        this.lex.next ();
    }

    public double parse () throws CalcError {
        double v = parse_expr ();
        if (lex.kind != TokenType.END) {
            throw syntax_error ();
        }
        if (!is_finite_num (v)) {
            throw overflow_error ();
        }
        return v == 0.0 ? 0.0 : v;
    }

    private double parse_expr () throws CalcError {
        double v = parse_term ();
        while (lex.kind == TokenType.PLUS || lex.kind == TokenType.MINUS) {
            bool is_plus = (lex.kind == TokenType.PLUS);
            lex.next ();
            double r = parse_term ();
            if (is_plus) {
                v = v + r;
            } else {
                v = v - r;
            }
            if (!is_finite_num (v)) {
                throw overflow_error ();
            }
        }
        return v;
    }

    private bool implicit_start () {
        if (lex.kind == TokenType.LPAREN) {
            return true;
        }
        if (lex.kind == TokenType.IDENT) {
            return is_constant_name (lex.text) || is_function_name (lex.text);
        }
        return false;
    }

    private double parse_term () throws CalcError {
        double v = parse_factor ();
        while (true) {
            if (lex.kind == TokenType.STAR) {
                lex.next ();
                v = v * parse_factor ();
            } else if (lex.kind == TokenType.SLASH) {
                lex.next ();
                double r = parse_factor ();
                if (r == 0.0) {
                    throw divzero_error ();
                }
                v = v / r;
            } else if (lex.kind == TokenType.MOD) {
                lex.next ();
                double r = parse_factor ();
                if (r == 0.0) {
                    throw divzero_error ();
                }
                v = Math.fmod (v, r);
            } else if (implicit_start ()) {
                v = v * parse_factor ();
            } else {
                break;
            }
            if (!is_finite_num (v)) {
                throw overflow_error ();
            }
        }
        return v;
    }

    private double parse_factor () throws CalcError {
        if (lex.kind == TokenType.PLUS) {
            lex.next ();
            return parse_factor ();
        }
        if (lex.kind == TokenType.MINUS) {
            lex.next ();
            return -parse_factor ();
        }
        return parse_power ();
    }

    private double parse_power () throws CalcError {
        double b = parse_postfix ();
        if (lex.kind == TokenType.CARET) {
            lex.next ();
            double e = parse_factor ();
            return power_value (b, e);
        }
        return b;
    }

    private double parse_postfix () throws CalcError {
        double v = parse_primary ();
        while (true) {
            if (lex.kind == TokenType.BANG) {
                lex.next ();
                v = factorial_value (v);
            } else if (lex.kind == TokenType.PERCENT) {
                lex.next ();
                v = v / 100.0;
            } else {
                break;
            }
            if (!is_finite_num (v)) {
                throw overflow_error ();
            }
        }
        return v == 0.0 ? 0.0 : v;
    }

    private double constant_value (string name) {
        if (name == "pi") {
            return CALC_PI;
        }
        if (name == "e") {
            return CALC_E;
        }
        if (name == "tau") {
            return CALC_TAU;
        }
        if (name == "phi") {
            return CALC_PHI;
        }
        return ans_value;
    }
    private double eval_function (string name, double x) throws CalcError {
        double r;
        if (name == "sqrt") {
            if (x < 0.0) {
                throw domain_error ();
            }
            r = Math.sqrt (x);
        } else if (name == "cbrt") {
            r = Math.cbrt (x);
        } else if (name == "abs") {
            r = x < 0.0 ? -x : x;
        } else if (name == "ln") {
            if (x <= 0.0) {
                throw domain_error ();
            }
            r = Math.log (x);
        } else if (name == "log") {
            if (x <= 0.0) {
                throw domain_error ();
            }
            r = Math.log10 (x);
        } else if (name == "log2") {
            if (x <= 0.0) {
                throw domain_error ();
            }
            r = Math.log2 (x);
        } else if (name == "exp") {
            r = Math.exp (x);
        } else if (name == "sin") {
            r = Math.sin (deg_mode ? (x / 180.0) * CALC_PI : x);
        } else if (name == "cos") {
            r = Math.cos (deg_mode ? (x / 180.0) * CALC_PI : x);
        } else if (name == "tan") {
            r = Math.tan (deg_mode ? (x / 180.0) * CALC_PI : x);
        } else if (name == "asin") {
            if (x < -1.0 || x > 1.0) {
                throw domain_error ();
            }
            r = Math.asin (x);
            if (deg_mode) {
                r = (r * 180.0) / CALC_PI;
            }
        } else if (name == "acos") {
            if (x < -1.0 || x > 1.0) {
                throw domain_error ();
            }
            r = Math.acos (x);
            if (deg_mode) {
                r = (r * 180.0) / CALC_PI;
            }
        } else if (name == "atan") {
            r = Math.atan (x);
            if (deg_mode) {
                r = (r * 180.0) / CALC_PI;
            }
        } else if (name == "sinh") {
            r = Math.sinh (x);
        } else if (name == "cosh") {
            r = Math.cosh (x);
        } else if (name == "tanh") {
            r = Math.tanh (x);
        } else if (name == "asinh") {
            r = Math.asinh (x);
        } else if (name == "acosh") {
            if (x < 1.0) {
                throw domain_error ();
            }
            r = Math.acosh (x);
        } else if (name == "atanh") {
            if (x <= -1.0 || x >= 1.0) {
                throw domain_error ();
            }
            r = Math.atanh (x);
        } else if (name == "floor") {
            r = Math.floor (x);
        } else if (name == "ceil") {
            r = Math.ceil (x);
        } else if (name == "round") {
            r = round_half_away (x);
        } else {
            throw syntax_error ();
        }
        if (!is_finite_num (r)) {
            throw overflow_error ();
        }
        return r == 0.0 ? 0.0 : r;
    }

    private double parse_primary () throws CalcError {
        if (lex.kind == TokenType.NUMBER) {
            double v = lex.num;
            lex.next ();
            return v;
        }
        if (lex.kind == TokenType.IDENT) {
            string name = lex.text;
            lex.next ();
            if (is_constant_name (name)) {
                return constant_value (name);
            }
            if (is_function_name (name)) {
                if (lex.kind != TokenType.LPAREN) {
                    throw syntax_error ();
                }
                lex.next ();
                double arg = parse_expr ();
                if (lex.kind != TokenType.RPAREN) {
                    throw syntax_error ();
                }
                lex.next ();
                return eval_function (name, arg);
            }
            throw syntax_error ();
        }
        if (lex.kind == TokenType.LPAREN) {
            lex.next ();
            double v = parse_expr ();
            if (lex.kind != TokenType.RPAREN) {
                throw syntax_error ();
            }
            lex.next ();
            return v;
        }
        throw syntax_error ();
    }
}

string error_text (CalcError e) {
    switch (e.code) {
        case CalcError.SYNTAX:
            return "Error: syntax";
        case CalcError.DIVZERO:
            return "Error: division by zero";
        case CalcError.DOMAIN:
            return "Error: domain";
        default:
            return "Error: overflow";
    }
}

string format_result (double v) {
    if (v == 0.0) {
        return "0";
    }
    if (!is_finite_num (v)) {
        return "Error: overflow";
    }
    return "%.15g".printf (v);
}

string trim_ascii (string s) {
    int n = (int) s.length;
    int a = 0;
    int b = n;
    while (a < b && ascii_space (s[a])) {
        a++;
    }
    while (b > a && ascii_space (s[b - 1])) {
        b--;
    }
    return s.substring (a, b - a);
}

bool parse_number_literal (string raw, out double value) {
    string s = trim_ascii (raw);
    value = 0.0;
    if (s.length == 0) {
        return false;
    }
    string body = s;
    bool neg = false;
    if (body[0] == '+' || body[0] == '-') {
        neg = (body[0] == '-');
        body = body.substring (1);
    }
    if (body.length == 0) {
        return false;
    }
    try {
        CalcLexer lex = new CalcLexer (body);
        lex.next ();
        if (lex.kind != TokenType.NUMBER || lex.text.length != 0) {
            return false;
        }
        if (lex.pos != (int) body.length) {
            return false;
        }
        value = neg ? -lex.num : lex.num;
        return true;
    } catch (CalcError e) {
        return false;
    }
}

bool handle_directive (string line, ref bool deg_mode, ref double ans_value) throws CalcError {
    if (!line.has_prefix ("#")) {
        return false;
    }
    if (line == "#deg") {
        deg_mode = true;
        return true;
    }
    if (line == "#rad") {
        deg_mode = false;
        return true;
    }
    if (line.has_prefix ("#ans")) {
        string rest = line.substring (4);
        if (rest.length > 0 && !ascii_space (rest[0])) {
            throw syntax_error ();
        }
        double v;
        if (!parse_number_literal (rest, out v)) {
            throw syntax_error ();
        }
        ans_value = v == 0.0 ? 0.0 : v;
        return true;
    }
    throw syntax_error ();
}

void process_stdin (bool initial_deg, double initial_ans) {
    bool deg_mode = initial_deg;
    double ans_value = initial_ans;
    string? raw;
    while ((raw = stdin.read_line ()) != null) {
        string line = trim_ascii (raw);
        if (line.length == 0) {
            break;
        }
        try {
            if (handle_directive (line, ref deg_mode, ref ans_value)) {
                continue;
            }
        } catch (CalcError e) {
            stdout.printf ("%s\n", error_text (e));
            continue;
        }
        try {
            CalcParser p = new CalcParser (line, deg_mode, ans_value);
            double result = p.parse ();
            ans_value = result;
            stdout.printf ("%s\n", format_result (result));
        } catch (CalcError e) {
            stdout.printf ("%s\n", error_text (e));
        }
    }
}

int main (string[] args) {
    bool deg_mode = false;
    double ans_value = 0.0;
    string? expr = null;
    bool bad_cli = false;

    for (int i = 1; i < args.length; i++) {
        string arg = args[i];
        if (arg == "--deg") {
            deg_mode = true;
        } else if (arg == "--ans") {
            if (i + 1 >= args.length) {
                bad_cli = true;
                break;
            }
            double v;
            if (!parse_number_literal (args[i + 1], out v)) {
                bad_cli = true;
                break;
            }
            ans_value = v == 0.0 ? 0.0 : v;
            i++;
        } else if (expr == null) {
            expr = arg;
        } else {
            bad_cli = true;
            break;
        }
    }

    if (bad_cli) {
        stderr.printf ("Error: syntax\n");
        return 1;
    }

    if (expr == null) {
        process_stdin (deg_mode, ans_value);
        return 0;
    }

    try {
        CalcParser p = new CalcParser (expr, deg_mode, ans_value);
        double result = p.parse ();
        stdout.printf ("%s\n", format_result (result));
        return 0;
    } catch (CalcError e) {
        stderr.printf ("%s\n", error_text (e));
        return 1;
    }
}