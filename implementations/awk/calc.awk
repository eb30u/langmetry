# Polycalc expression calculator in GNU Awk (stdlib builtins only).
# Hand-written tokenizer and recursive-descent parser/evaluator.
# All execution runs inside BEGIN so ARGV tokens are never opened as input files.

BEGIN {
    NUM_RE = "^[+-]?([0-9]+([.][0-9]*)?|[.][0-9]+)([eE][+-]?[0-9]+)?$"
    deg_mode = 0
    ans_val = 0
    pos_count = 0
    errkind = ""

    for (cli_i = 1; cli_i < ARGC; cli_i++) {
        a = ARGV[cli_i]
        if (a == "--deg") {
            deg_mode = 1
        } else if (a == "--rad") {
            deg_mode = 0
        } else if (a == "--ans") {
            cli_i++
            if (cli_i >= ARGC || ARGV[cli_i] !~ NUM_RE) {
                errkind = "syntax"
                break
            }
            av = ARGV[cli_i] + 0
            if (!isfinite_num(av)) {
                errkind = "syntax"
                break
            }
            ans_val = av
        } else if (a == "--help" || a == "-h") {
            print "Usage: calc.awk [--deg] [--rad] [--ans N] <expr>"
            exit 0
        } else {
            pos_count++
            pos_args[pos_count] = a
        }
    }

    if (errkind != "") {
        print "Error: " errkind > "/dev/stderr"
        fflush("/dev/stderr")
        exit 1
    }

    # Prevent gawk from treating any remaining ARGV entries as input files.
    ARGC = 1

    if (pos_count == 0) {
        run_stdin()
        exit 0
    }

    expr = pos_args[1]
    for (i = 2; i <= pos_count; i++) expr = expr " " pos_args[i]
    v = evaluate(expr)
    if (errkind != "") {
        print "Error: " errkind > "/dev/stderr"
        fflush("/dev/stderr")
        exit 1
    }
    print format_number(v)
    fflush()
    exit 0
}

function fail(kind) {
    if (errkind == "") errkind = kind
    return 0
}

function isfinite_num(x,    s) {
    if (x != x) return 0
    s = sprintf("%g", x)
    if (tolower(s) ~ /inf|nan/) return 0
    return 1
}

function chk(x) {
    if (!isfinite_num(x)) return fail("overflow")
    return x
}

function pi_const() {
    return atan2(0, -1)
}

function my_floor(x,    i) {
    if (x >= 4503599627370496 || x <= -4503599627370496) return x
    i = int(x)
    if (i > x) i -= 1
    return i
}

function my_ceil(x,    i) {
    if (x >= 4503599627370496 || x <= -4503599627370496) return x
    i = int(x)
    if (i < x) i += 1
    return i
}

# exp wrapper that never passes out-of-range values to gawk exp() (avoids stderr warnings).
function my_exp(x) {
    if (x > 709.782712893384) return fail("overflow")
    if (x < -745.1332191019411) return 0
    return exp(x)
}

function power(base, exponent,    r) {
    if (base == 0 && exponent < 0) return fail("domain")
    if (base < 0 && exponent != my_floor(exponent)) return fail("domain")
    r = base ^ exponent
    return chk(r)
}

function factorial(x,    i, r) {
    if (!isfinite_num(x)) return fail("overflow")
    if (x < 0 || x != my_floor(x)) return fail("domain")
    if (x > 170) return fail("overflow")
    r = 1
    for (i = 2; i <= x; i++) r *= i
    return chk(r)
}

# ---------------------------------------------------------------------------
# Tokenizer
# ---------------------------------------------------------------------------

function add_tok(kind, val) {
    ntok++
    T_KIND[ntok] = kind
    T_VAL[ntok] = val
}

function is_dig(c) {
    return length(c) == 1 && index("0123456789", c) > 0
}

function tokenize(src,    i, n, ch, start, j, c, tok) {
    delete T_KIND
    delete T_VAL
    ntok = 0
    i = 1
    n = length(src)
    while (i <= n) {
        ch = substr(src, i, 1)
        if (ch == " " || ch == "\t" || ch == "\r" || ch == "\n" || ch == "\f" || ch == "\v") {
            i++
            continue
        }
        if (is_dig(ch) || (ch == "." && i + 1 <= n && is_dig(substr(src, i + 1, 1)))) {
            start = i
            while (i <= n && is_dig(substr(src, i, 1))) i++
            if (i <= n && substr(src, i, 1) == ".") {
                i++
                while (i <= n && is_dig(substr(src, i, 1))) i++
            }
            if (i <= n) {
                c = substr(src, i, 1)
                if (c == "e" || c == "E") {
                    j = i + 1
                    if (j <= n) {
                        c = substr(src, j, 1)
                        if (c == "+" || c == "-") j++
                    }
                    if (j <= n && is_dig(substr(src, j, 1))) {
                        i = j + 1
                        while (i <= n && is_dig(substr(src, i, 1))) i++
                    }
                }
            }
            add_tok("NUM", substr(src, start, i - start))
            continue
        }
        if (ch ~ /[A-Za-z_]/) {
            start = i
            while (i <= n && substr(src, i, 1) ~ /[A-Za-z0-9_]/) i++
            add_tok("ID", substr(src, start, i - start))
            continue
        }
        if (ch == "+" || ch == "-" || ch == "*" || ch == "/" || ch == "^") {
            add_tok("OP", ch)
        } else if (ch == "(") {
            add_tok("LP", ch)
        } else if (ch == ")") {
            add_tok("RP", ch)
        } else if (ch == "!") {
            add_tok("BANG", ch)
        } else if (ch == "%") {
            add_tok("PCT", ch)
        } else {
            return fail("syntax")
        }
        i++
    }
    add_tok("EOF", "")
    return 1
}

# ---------------------------------------------------------------------------
# Recursive-descent parser / evaluator
# ---------------------------------------------------------------------------

function is_func(name) {
    return index(" sqrt cbrt abs ln log log2 exp sin cos tan asin acos atan sinh cosh tanh asinh acosh atanh floor ceil round ",
                 " " name " ") > 0
}

function evaluate(expr,    v) {
    errkind = ""
    tpos = 1
    if (!tokenize(expr)) return 0
    if (T_KIND[1] == "EOF") return fail("syntax")
    v = parse_add()
    if (errkind != "") return 0
    if (T_KIND[tpos] != "EOF") return fail("syntax")
    return chk(v)
}

function parse_add(    v, op, rhs) {
    v = parse_mul()
    while (errkind == "" && T_KIND[tpos] == "OP" && (T_VAL[tpos] == "+" || T_VAL[tpos] == "-")) {
        op = T_VAL[tpos]
        tpos++
        rhs = parse_mul()
        if (errkind != "") return 0
        if (op == "+") v = chk(v + rhs)
        else v = chk(v - rhs)
    }
    return v
}

function parse_mul(    v, op, rhs) {
    v = parse_unary()
    while (errkind == "") {
        if (T_KIND[tpos] == "OP" && (T_VAL[tpos] == "*" || T_VAL[tpos] == "/")) {
            op = T_VAL[tpos]
            tpos++
            rhs = parse_unary()
            if (errkind != "") return 0
            if (op == "*") {
                v = chk(v * rhs)
            } else {
                if (rhs == 0) return fail("division by zero")
                v = chk(v / rhs)
            }
        } else if (T_KIND[tpos] == "ID" && T_VAL[tpos] == "mod") {
            tpos++
            rhs = parse_unary()
            if (errkind != "") return 0
            if (rhs == 0) return fail("division by zero")
            v = chk(v % rhs)
        } else if (T_KIND[tpos] == "LP" || (T_KIND[tpos] == "ID" && T_VAL[tpos] != "mod")) {
            rhs = parse_unary()
            if (errkind != "") return 0
            v = chk(v * rhs)
        } else {
            break
        }
        if (errkind != "") return 0
    }
    return v
}

function parse_unary(    op, v) {
    if (T_KIND[tpos] == "OP" && (T_VAL[tpos] == "+" || T_VAL[tpos] == "-")) {
        op = T_VAL[tpos]
        tpos++
        v = parse_unary()
        if (errkind != "") return 0
        return (op == "-") ? chk(-v) : v
    }
    return parse_power()
}

function parse_power(    base, exponent) {
    base = parse_postfix()
    if (errkind != "") return 0
    if (T_KIND[tpos] == "OP" && T_VAL[tpos] == "^") {
        tpos++
        exponent = parse_unary()
        if (errkind != "") return 0
        return power(base, exponent)
    }
    return base
}

function parse_postfix(    v) {
    v = parse_primary()
    while (errkind == "") {
        if (T_KIND[tpos] == "BANG") {
            tpos++
            v = factorial(v)
        } else if (T_KIND[tpos] == "PCT") {
            tpos++
            v = chk(v / 100)
        } else {
            break
        }
        if (errkind != "") return 0
    }
    return v
}

function parse_primary(    name, v, pi) {
    if (T_KIND[tpos] == "NUM") {
        v = T_VAL[tpos] + 0
        tpos++
        return chk(v)
    }
    if (T_KIND[tpos] == "LP") {
        tpos++
        v = parse_add()
        if (errkind != "") return 0
        if (T_KIND[tpos] != "RP") return fail("syntax")
        tpos++
        return v
    }
    if (T_KIND[tpos] == "ID") {
        name = T_VAL[tpos]
        if (name == "ans") {
            tpos++
            return chk(ans_val)
        }
        pi = pi_const()
        if (name == "pi") { tpos++; return pi }
        if (name == "e") { tpos++; return exp(1) }
        if (name == "tau") { tpos++; return 2 * pi }
        if (name == "phi") { tpos++; return (1 + sqrt(5)) / 2 }
        if (is_func(name)) {
            tpos++
            if (T_KIND[tpos] != "LP") return fail("syntax")
            tpos++
            v = parse_add()
            if (errkind != "") return 0
            if (T_KIND[tpos] != "RP") return fail("syntax")
            tpos++
            return call_func(name, v)
        }
        return fail("syntax")
    }
    return fail("syntax")
}

function call_func(name, x,    r, rad, t, ax, ln2) {
    if (name == "sqrt") {
        if (x < 0) return fail("domain")
        return chk(sqrt(x))
    }
    if (name == "cbrt") {
        if (x < 0) return chk(-((-x) ^ (1.0 / 3.0)))
        return chk(x ^ (1.0 / 3.0))
    }
    if (name == "abs") return (x < 0) ? -x : x
    if (name == "ln") {
        if (x <= 0) return fail("domain")
        return chk(log(x))
    }
    if (name == "log") {
        if (x <= 0) return fail("domain")
        return chk(log(x) / 2.30258509299404568402)
    }
    if (name == "log2") {
        if (x <= 0) return fail("domain")
        return chk(log(x) / 0.69314718055994530942)
    }
    if (name == "exp") {
        r = my_exp(x)
        if (errkind != "") return 0
        return chk(r)
    }
    if (name == "sin" || name == "cos" || name == "tan") {
        rad = deg_mode ? (x * pi_const() / 180.0) : x
        if (name == "sin") return chk(sin(rad))
        if (name == "cos") return chk(cos(rad))
        r = cos(rad)
        if (r == 0) return fail("overflow")
        return chk(sin(rad) / r)
    }
    if (name == "asin") {
        if (x < -1 || x > 1) return fail("domain")
        r = atan2(x, sqrt(1 - x * x))
        if (deg_mode) r = r * 180.0 / pi_const()
        return chk(r)
    }
    if (name == "acos") {
        if (x < -1 || x > 1) return fail("domain")
        r = atan2(sqrt(1 - x * x), x)
        if (deg_mode) r = r * 180.0 / pi_const()
        return chk(r)
    }
    if (name == "atan") {
        r = atan2(x, 1)
        if (deg_mode) r = r * 180.0 / pi_const()
        return chk(r)
    }
    if (name == "sinh") {
        ax = (x < 0) ? -x : x
        if (ax > 710.47586) return fail("overflow")
        ln2 = 0.69314718055994530942
        if (ax < 350) {
            r = my_exp(x)
            if (errkind != "") return 0
            r = (r - 1 / r) / 2
        } else {
            r = exp(x - ln2) - exp(-x - ln2)
        }
        return chk(r)
    }
    if (name == "cosh") {
        ax = (x < 0) ? -x : x
        if (ax > 710.47586) return fail("overflow")
        ln2 = 0.69314718055994530942
        if (ax < 350) {
            r = my_exp(x)
            if (errkind != "") return 0
            r = (r + 1 / r) / 2
        } else {
            r = exp(x - ln2) + exp(-x - ln2)
        }
        return chk(r)
    }
    if (name == "tanh") {
        if (x >= 0) {
            t = my_exp(-2 * x)
            if (errkind != "") return 0
            return chk((1 - t) / (1 + t))
        }
        t = my_exp(2 * x)
        if (errkind != "") return 0
        return chk((t - 1) / (t + 1))
    }
    if (name == "asinh") {
        ax = (x < 0) ? -x : x
        if (ax > 1e150) r = log(ax) + 0.69314718055994530942
        else r = log(ax + sqrt(ax * ax + 1))
        return chk((x < 0) ? -r : r)
    }
    if (name == "acosh") {
        if (x < 1) return fail("domain")
        if (x > 1e154) r = log(x) + 0.69314718055994530942
        else r = log(x + sqrt(x - 1) * sqrt(x + 1))
        return chk(r)
    }
    if (name == "atanh") {
        if (x <= -1 || x >= 1) return fail("domain")
        if (x == 0) return 0
        return chk(0.5 * log((1 + x) / (1 - x)))
    }
    if (name == "floor") return chk(my_floor(x))
    if (name == "ceil") return chk(my_ceil(x))
    if (name == "round") {
        if (x >= 0) return chk(my_floor(x + 0.5))
        return chk(my_ceil(x - 0.5))
    }
    return fail("syntax")
}

function format_number(v) {
    if (v == 0) return "0"
    return sprintf("%.17g", v)
}

# ---------------------------------------------------------------------------
# Stdin batch mode
# ---------------------------------------------------------------------------

function run_stdin(    line, trim, n, parts, d, v) {
    while ((getline line) > 0) {
        sub(/\r$/, "", line)
        trim = line
        gsub(/^[ \t\f\v]+|[ \t\f\v]+$/, "", trim)
        if (trim == "") break
        if (substr(trim, 1, 1) == "#") {
            n = split(trim, parts, /[ \t]+/)
            d = tolower(parts[1])
            if (d == "#deg") deg_mode = 1
            else if (d == "#rad") deg_mode = 0
            else if (d == "#ans" && n >= 2 && parts[2] ~ NUM_RE) {
                v = parts[2] + 0
                if (isfinite_num(v)) ans_val = v
            }
            continue
        }
        v = evaluate(trim)
        if (errkind != "") {
            print "Error: " errkind
        } else {
            print format_number(v)
            ans_val = v
        }
        fflush()
    }
    fflush()
    return 0
}
