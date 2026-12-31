// calc.ring - Independent scientific calculator written in Ring 1.28.
//
// Usage:
//   ring calc.ring [--deg] [--ans <number>] "<expression>"
//   ring calc.ring [--deg] [--ans <number>]   (reads expressions from stdin)
//
// The expression language is implemented below with a hand-written
// tokenizer and Pratt parser. No eval() or external calculator is used.
//
// In Ring, main program statements appear before function definitions.

// ---------------------------------------------------------------------------
// Main program
// ---------------------------------------------------------------------------

func main
mode = "rad"
ans = 0
expr = ""
has_expr = 0
cli_error = ""

i = 3
nargs = len(sysargv)
while i <= nargs
    arg = sysargv[i]
    if arg = "--deg"
        mode = "deg"
        i = i + 1
    else
        if arg = "--rad"
            mode = "rad"
            i = i + 1
        else
            if arg = "--ans"
                if i + 1 <= nargs
                    nr = parse_number_text(sysargv[i + 1])
                    if nr[1] = 0
                        cli_error = nr[2]
                    else
                        ans = nr[2]
                    ok
                    i = i + 2
                else
                    cli_error = "Error: syntax"
                    i = i + 1
                ok
            else
                dr = try_directive_only(arg, mode, ans)
                if dr[1] = 1
                    mode = dr[2]
                    ans = dr[3]
                    i = i + 1
                else
                    if has_expr = 0
                        expr = arg
                        has_expr = 1
                        i = i + 1
                    else
                        cli_error = "Error: syntax"
                        i = i + 1
                    ok
                ok
            ok
        ok
    ok
end

if cli_error != ""
    fwrite(stderr, cli_error + nl)
    shutdown(1)
ok

if has_expr = 1
    res = process_input(expr, mode, ans, 1)
    if res[1] = 0
        fwrite(stderr, res[3] + nl)
        shutdown(1)
    else
        see res[3] + nl
    ok
else
    done = 0
    while done = 0
        line = ""
        give line
        if is_blank(line) = 1
            done = 1
        else
            res = process_input(line, mode, ans, 0)
            mode = res[4]
            ans = res[5]
            if res[2] != "silent"
                see res[3] + nl
            ok
        ok
    end
ok

// ---------------------------------------------------------------------------
// Character helpers
// ---------------------------------------------------------------------------

func is_space c
    if c = " "
        return 1
    ok
    if c = "\t"
        return 1
    ok
    if c = "\n"
        return 1
    ok
    if c = "\r"
        return 1
    ok
    if trim(c) = ""
        return 1
    ok
    return 0

func is_blank text
    i = 1
    n = len(text)
    while i <= n
        if is_space(text[i]) = 0
            return 0
        ok
        i = i + 1
    end
    return 1

func is_digit c
    digits = "0123456789"
    i = 1
    while i <= 10
        if digits[i] = c
            return 1
        ok
        i = i + 1
    end
    return 0

func is_alpha c
    letters = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
    i = 1
    while i <= 52
        if letters[i] = c
            return 1
        ok
        i = i + 1
    end
    return 0

func is_ident_char c
    if is_alpha(c) = 1
        return 1
    ok
    if is_digit(c) = 1
        return 1
    ok
    if c = "_"
        return 1
    ok
    return 0
// ---------------------------------------------------------------------------
// Tokenizer
// Token forms: [kind, value]
// kinds: num, ident, op, lparen, rparen, dir_deg, dir_rad, dir_ans, eof
// ---------------------------------------------------------------------------

func tokenize text
    tokens = []
    i = 1
    n = len(text)
    while i <= n
        c = text[i]
        if is_space(c) = 1
            i = i + 1
        else
            if is_digit(c) = 1 or c = "."
                bad = 0
                if c = "."
                    if i < n
                        if is_digit(text[i + 1]) = 0
                            bad = 1
                        ok
                    else
                        bad = 1
                    ok
                ok
                if bad = 1
                    return [0, []]
                ok
                ms = ""
                more = 1
                while more = 1
                    if i <= n
                        if is_digit(text[i]) = 1
                            ms = ms + text[i]
                            i = i + 1
                        else
                            more = 0
                        ok
                    else
                        more = 0
                    ok
                end
                if i <= n
                    if text[i] = "."
                        ms = ms + "."
                        i = i + 1
                        more = 1
                        while more = 1
                            if i <= n
                                if is_digit(text[i]) = 1
                                    ms = ms + text[i]
                                    i = i + 1
                                else
                                    more = 0
                                ok
                            else
                                more = 0
                            ok
                        end
                    ok
                ok
                if len(ms) > 0
                    if ms[1] = "."
                        ms = "0" + ms
                    ok
                ok
                if len(ms) > 0
                    lm = len(ms)
                    if ms[lm] = "."
                        ms = ms + "0"
                    ok
                ok
                has_exp = 0
                exp_neg = 0
                exp_val = 0
                if i <= n
                    ch = text[i]
                    is_e = 0
                    if ch = "e" or ch = "E"
                        is_e = 1
                    ok
                    if is_e = 1
                        k = i + 1
                        sign_ch = ""
                        if k <= n
                            ck = text[k]
                            if ck = "+" or ck = "-"
                                sign_ch = ck
                                k = k + 1
                            ok
                        ok
                        okdig = 0
                        if k <= n
                            if is_digit(text[k]) = 1
                                okdig = 1
                            ok
                        ok
                        if okdig = 1
                            has_exp = 1
                            if sign_ch = "-"
                                exp_neg = 1
                            ok
                            i = k
                            more = 1
                            while more = 1
                                if i <= n
                                    if is_digit(text[i]) = 1
                                        if exp_val < 10000
                                            exp_val = exp_val * 10 + number(text[i])
                                        ok
                                        i = i + 1
                                    else
                                        more = 0
                                    ok
                                else
                                    more = 0
                                ok
                            end
                        ok
                    ok
                ok
                value = number(ms)
                if value != 0
                    if has_exp = 1
                        if exp_val != 0
                            if exp_neg = 1
                                while exp_val > 300 and value != 0
                                    value = value / pow(10, 300)
                                    exp_val = exp_val - 300
                                end
                                value = value / pow(10, exp_val)
                            else
                                value = value * pow(10, exp_val)
                            ok
                        ok
                    ok
                ok
                add(tokens, ["num", value])
            else
                if is_alpha(c) = 1
                    j = i
                    more = 1
                    while more = 1
                        if j <= n
                            if is_ident_char(text[j]) = 1
                                j = j + 1
                            else
                                more = 0
                            ok
                        else
                            more = 0
                        ok
                    end
                    name = substr(text, i, j - i)
                    add(tokens, ["ident", name])
                    i = j
                else
                    if c = "+" or c = "-" or c = "*" or c = "/" or c = "^" or c = "!" or c = "%"
                        add(tokens, ["op", c])
                        i = i + 1
                    else
                        if c = "("
                            add(tokens, ["lparen", "("])
                            i = i + 1
                        else
                            if c = ")"
                                add(tokens, ["rparen", ")"])
                                i = i + 1
                            else
                                if c = "#"
                                    j = i + 1
                                    more = 1
                                    while more = 1
                                        if j <= n
                                            if is_alpha(text[j]) = 1
                                                j = j + 1
                                            else
                                                more = 0
                                            ok
                                        else
                                            more = 0
                                        ok
                                    end
                                    if j = i + 1
                                        return [0, []]
                                    ok
                                    bad = 0
                                    if j <= n
                                        if is_ident_char(text[j]) = 1
                                            bad = 1
                                        ok
                                    ok
                                    if bad = 1
                                        return [0, []]
                                    ok
                                    dname = substr(text, i + 1, j - i - 1)
                                    if dname = "deg"
                                        add(tokens, ["dir_deg", "#deg"])
                                        i = j
                                    else
                                        if dname = "rad"
                                            add(tokens, ["dir_rad", "#rad"])
                                            i = j
                                        else
                                            if dname = "ans"
                                                add(tokens, ["dir_ans", "#ans"])
                                                i = j
                                            else
                                                return [0, []]
                                            ok
                                        ok
                                    ok
                                else
                                    return [0, []]
                                ok
                            ok
                        ok
                    ok
                ok
            ok
        ok
    end
    add(tokens, ["eof", ""])
    return [1, tokens]
// ---------------------------------------------------------------------------
// Name tables
// ---------------------------------------------------------------------------

func is_constant name
    if name = "pi"
        return 1
    ok
    if name = "e"
        return 1
    ok
    if name = "tau"
        return 1
    ok
    if name = "phi"
        return 1
    ok
    if name = "ans"
        return 1
    ok
    return 0

func is_function name
    if name = "sqrt"
        return 1
    ok
    if name = "cbrt"
        return 1
    ok
    if name = "abs"
        return 1
    ok
    if name = "ln"
        return 1
    ok
    if name = "log"
        return 1
    ok
    if name = "log2"
        return 1
    ok
    if name = "exp"
        return 1
    ok
    if name = "sin"
        return 1
    ok
    if name = "cos"
        return 1
    ok
    if name = "tan"
        return 1
    ok
    if name = "asin"
        return 1
    ok
    if name = "acos"
        return 1
    ok
    if name = "atan"
        return 1
    ok
    if name = "sinh"
        return 1
    ok
    if name = "cosh"
        return 1
    ok
    if name = "tanh"
        return 1
    ok
    if name = "asinh"
        return 1
    ok
    if name = "acosh"
        return 1
    ok
    if name = "atanh"
        return 1
    ok
    if name = "floor"
        return 1
    ok
    if name = "ceil"
        return 1
    ok
    if name = "round"
        return 1
    ok
    return 0

func const_value name, ans
    if name = "pi"
        return 3.14159265358979323846
    ok
    if name = "e"
        return 2.71828182845904523536
    ok
    if name = "tau"
        return 6.28318530717958647692
    ok
    if name = "phi"
        return 1.61803398874989484820
    ok
    return ans

// ---------------------------------------------------------------------------
// Parser (Pratt)
// Parser state st = [tokens, position, syntax_error_flag]
// AST nodes:
//   ["num", value]
//   ["const", name]
//   ["unary", op, child]
//   ["postfix", op, child]
//   ["binary", op, left, right]
//   ["call", name, arg]
// ---------------------------------------------------------------------------

func peek_kind st
    toks = st[1]
    p = st[2]
    if p > len(toks)
        return "eof"
    ok
    tok = toks[p]
    return tok[1]

func peek_val st
    toks = st[1]
    p = st[2]
    if p > len(toks)
        return ""
    ok
    tok = toks[p]
    return tok[2]

func advance st
    st[2] = st[2] + 1
    return 0

func parse_expr st, min_prec
    lhs = parse_prefix(st)
    if st[3] = 1
        return 0
    ok
    done = 0
    while done = 0
        k = peek_kind(st)
        v = peek_val(st)
        op = ""
        lbp = 0
        rbp = 0
        is_implicit = 0
        if k = "op"
            if v = "+"
                op = "+"
                lbp = 10
                rbp = 11
            ok
            if v = "-"
                op = "-"
                lbp = 10
                rbp = 11
            ok
            if v = "*"
                op = "*"
                lbp = 20
                rbp = 21
            ok
            if v = "/"
                op = "/"
                lbp = 20
                rbp = 21
            ok
            if v = "^"
                op = "^"
                lbp = 40
                rbp = 40
            ok
        else
            if k = "ident"
                if v = "mod"
                    op = "mod"
                    lbp = 20
                    rbp = 21
                else
                    if is_constant(v) = 1
                        op = "*"
                        lbp = 20
                        rbp = 21
                        is_implicit = 1
                    else
                        if is_function(v) = 1
                            op = "*"
                            lbp = 20
                            rbp = 21
                            is_implicit = 1
                        ok
                    ok
                ok
            else
                if k = "lparen"
                    op = "*"
                    lbp = 20
                    rbp = 21
                    is_implicit = 1
                ok
            ok
        ok
        if lbp = 0 or lbp < min_prec
            done = 1
        else
            if is_implicit = 0
                advance(st)
            ok
            rhs = parse_expr(st, rbp)
            if st[3] = 1
                return 0
            ok
            prev = lhs
            lhs = ["binary", op, prev, rhs]
        ok
    end
    return lhs

func parse_prefix st
    k = peek_kind(st)
    v = peek_val(st)
    if k = "op"
        if v = "+" or v = "-"
            advance(st)
            operand = parse_expr(st, 30)
            if st[3] = 1
                return 0
            ok
            if v = "-"
                return ["unary", "-", operand]
            ok
            return ["unary", "+", operand]
        ok
        st[3] = 1
        return 0
    ok
    node = parse_primary(st)
    if st[3] = 1
        return 0
    ok
    done = 0
    while done = 0
        k2 = peek_kind(st)
        v2 = peek_val(st)
        if k2 = "op"
            if v2 = "!" or v2 = "%"
                advance(st)
                prev = node
                node = ["postfix", v2, prev]
            else
                done = 1
            ok
        else
            done = 1
        ok
    end
    return node

func parse_primary st
    k = peek_kind(st)
    v = peek_val(st)
    if k = "num"
        advance(st)
        return ["num", v]
    ok
    if k = "lparen"
        advance(st)
        node = parse_expr(st, 0)
        if st[3] = 1
            return 0
        ok
        if peek_kind(st) != "rparen"
            st[3] = 1
            return 0
        ok
        advance(st)
        return node
    ok
    if k = "ident"
        if is_constant(v) = 1
            advance(st)
            return ["const", v]
        ok
        if is_function(v) = 1
            advance(st)
            if peek_kind(st) != "lparen"
                st[3] = 1
                return 0
            ok
            advance(st)
            arg = parse_expr(st, 0)
            if st[3] = 1
                return 0
            ok
            if peek_kind(st) != "rparen"
                st[3] = 1
                return 0
            ok
            advance(st)
            return ["call", v, arg]
        ok
        st[3] = 1
        return 0
    ok
    st[3] = 1
    return 0
// ---------------------------------------------------------------------------
// Evaluation
// ---------------------------------------------------------------------------

func finite_result r
    if r != r
        return [0, "Error: domain"]
    ok
    if fabs(r) > number("1.7976931348623157e308")
        return [0, "Error: overflow"]
    ok
    return [1, r]

func to_rad x, mode
    if mode = "deg"
        return x * 3.14159265358979323846 / 180.0
    ok
    return x

func from_rad x, mode
    if mode = "deg"
        return x * 180.0 / 3.14159265358979323846
    ok
    return x

func factorial_value v
    if v < 0
        return [0, "Error: domain"]
    ok
    if v != floor(v)
        return [0, "Error: domain"]
    ok
    if v > 170
        return [0, "Error: overflow"]
    ok
    r = 1.0
    i = 2
    while i <= v
        r = r * i
        i = i + 1
    end
    return finite_result(r)

func eval_power a, b
    if a = 0
        if b = 0
            return [1, 1]
        ok
        if b < 0
            return [0, "Error: domain"]
        ok
        return [1, 0]
    ok
    if a < 0
        if b != floor(b)
            return [0, "Error: domain"]
        ok
    ok
    r = pow(a, b)
    return finite_result(r)

func eval_function name, x, mode
    if name = "sqrt"
        if x < 0
            return [0, "Error: domain"]
        ok
        return finite_result(sqrt(x))
    ok
    if name = "cbrt"
        if x = 0
            return [1, 0]
        ok
        sgn = 1
        a = x
        if x < 0
            sgn = -1
            a = -x
        ok
        y = pow(a, 1.0 / 3.0)
        if y = 0
            return [1, 0]
        ok
        y = (2.0 * y + a / (y * y)) / 3.0
        y = (2.0 * y + a / (y * y)) / 3.0
        y = (2.0 * y + a / (y * y)) / 3.0
        return [1, sgn * y]
    ok
    if name = "abs"
        return [1, fabs(x)]
    ok
    if name = "ln"
        if x <= 0
            return [0, "Error: domain"]
        ok
        return finite_result(log(x))
    ok
    if name = "log"
        if x <= 0
            return [0, "Error: domain"]
        ok
        return finite_result(log10(x))
    ok
    if name = "log2"
        if x <= 0
            return [0, "Error: domain"]
        ok
        return finite_result(log(x) / 0.6931471805599453)
    ok
    if name = "exp"
        return finite_result(exp(x))
    ok
    if name = "sin"
        return finite_result(sin(to_rad(x, mode)))
    ok
    if name = "cos"
        return finite_result(cos(to_rad(x, mode)))
    ok
    if name = "tan"
        return finite_result(tan(to_rad(x, mode)))
    ok
    if name = "asin"
        if x < -1.0 or x > 1.0
            return [0, "Error: domain"]
        ok
        return finite_result(from_rad(asin(x), mode))
    ok
    if name = "acos"
        if x < -1.0 or x > 1.0
            return [0, "Error: domain"]
        ok
        return finite_result(from_rad(acos(x), mode))
    ok
    if name = "atan"
        return finite_result(from_rad(atan(x), mode))
    ok
    if name = "sinh"
        return finite_result(sinh(x))
    ok
    if name = "cosh"
        return finite_result(cosh(x))
    ok
    if name = "tanh"
        return finite_result(tanh(x))
    ok
    if name = "asinh"
        if x = 0
            return [1, 0]
        ok
        a = fabs(x)
        if a < 0.0001
            y = x - x * x * x / 6.0 + 3.0 * x * x * x * x * x / 40.0
            return [1, y]
        ok
        if a > number("1e150")
            y = log(a) + 0.6931471805599453
        else
            y = log(a + sqrt(a * a + 1.0))
        ok
        if x < 0
            y = -y
        ok
        return [1, y]
    ok
    if name = "acosh"
        if x < 1.0
            return [0, "Error: domain"]
        ok
        if x = 1.0
            return [1, 0]
        ok
        if x > number("1e150")
            y = log(x) + 0.6931471805599453
        else
            y = log(x + sqrt((x - 1.0) * (x + 1.0)))
        ok
        return [1, y]
    ok
    if name = "atanh"
        if x <= -1.0 or x >= 1.0
            return [0, "Error: domain"]
        ok
        if x = 0
            return [1, 0]
        ok
        a = fabs(x)
        if a < 0.0001
            y = x + x * x * x / 3.0 + x * x * x * x * x / 5.0
            return [1, y]
        ok
        y = 0.5 * log((1.0 + x) / (1.0 - x))
        return [1, y]
    ok
    if name = "floor"
        return [1, floor(x)]
    ok
    if name = "ceil"
        return [1, ceil(x)]
    ok
    if name = "round"
        if x >= 0
            return [1, floor(x + 0.5)]
        ok
        return [1, ceil(x - 0.5)]
    ok
    return [0, "Error: syntax"]

func eval_node node, mode, ans
    t = node[1]
    if t = "num"
        return finite_result(node[2])
    ok
    if t = "const"
        return [1, const_value(node[2], ans)]
    ok
    if t = "unary"
        r = eval_node(node[3], mode, ans)
        if r[1] = 0
            return r
        ok
        if node[2] = "-"
            return [1, -r[2]]
        ok
        return [1, r[2]]
    ok
    if t = "postfix"
        r = eval_node(node[3], mode, ans)
        if r[1] = 0
            return r
        ok
        v = r[2]
        if node[2] = "%"
            return [1, v / 100.0]
        ok
        return factorial_value(v)
    ok
    if t = "binary"
        lr = eval_node(node[3], mode, ans)
        if lr[1] = 0
            return lr
        ok
        rr = eval_node(node[4], mode, ans)
        if rr[1] = 0
            return rr
        ok
        a = lr[2]
        b = rr[2]
        op = node[2]
        if op = "+"
            return finite_result(a + b)
        ok
        if op = "-"
            return finite_result(a - b)
        ok
        if op = "*"
            return finite_result(a * b)
        ok
        if op = "/"
            if b = 0
                return [0, "Error: division by zero"]
            ok
            return finite_result(a / b)
        ok
        if op = "mod"
            if b = 0
                return [0, "Error: division by zero"]
            ok
            return finite_result(fmod(a, b))
        ok
        if op = "^"
            return eval_power(a, b)
        ok
        return [0, "Error: syntax"]
    ok
    if t = "call"
        ar = eval_node(node[3], mode, ans)
        if ar[1] = 0
            return ar
        ok
        return eval_function(node[2], ar[2], mode)
    ok
    return [0, "Error: syntax"]
// ---------------------------------------------------------------------------
// Output formatting: at least 12 significant digits, zero printed as 0
// ---------------------------------------------------------------------------

func format_number x
    if x = 0
        return "0"
    ok
    a = fabs(x)
    if a >= 0.0001
        if a < 1000000000000000.0
            decimals(15)
            return string(x)
        ok
    ok
    e = floor(log(a) / 2.302585092994046)
    guard = 0
    p = pow(10, e)
    while a < p
        if guard > 400
            p = a
        else
            e = e - 1
            p = pow(10, e)
            guard = guard + 1
        ok
    end
    guard = 0
    p2 = pow(10, e + 1)
    while a >= p2
        if guard > 400
            p2 = a + 1.0
        else
            e = e + 1
            p2 = pow(10, e + 1)
            guard = guard + 1
        ok
    end
    if e < -300
        m = (x * number("1e300")) / pow(10, e + 300)
    else
        m = x / pow(10, e)
    ok
    decimals(14)
    ms = string(m)
    if fabs(m) >= 10.0
        e = e + 1
        if e < -300
            m = (x * number("1e300")) / pow(10, e + 300)
        else
            m = x / pow(10, e)
        ok
        ms = string(m)
    ok
    decimals(0)
    if e = 0
        es = "0"
    else
        if e > 0
            es = "+" + string(e)
        else
            es = string(e)
        ok
    ok
    return ms + "e" + es

// ---------------------------------------------------------------------------
// Input processing
// Returns [ok, kind, text, new_mode, new_ans]
// kind: "result", "error", "silent"
// ---------------------------------------------------------------------------

func process_input text, mode, ans, require_expr
    tr = tokenize(text)
    if tr[1] = 0
        return [0, "error", "Error: syntax", mode, ans]
    ok
    tokens = tr[2]
    pos = 1
    done = 0
    while done = 0
        tok = tokens[pos]
        k = tok[1]
        if k = "dir_deg"
            mode = "deg"
            pos = pos + 1
        else
            if k = "dir_rad"
                mode = "rad"
                pos = pos + 1
            else
                if k = "dir_ans"
                    pos = pos + 1
                    sgn = 1
                    stok = tokens[pos]
                    if stok[1] = "op"
                        if stok[2] = "-"
                            sgn = -1
                            pos = pos + 1
                        else
                            if stok[2] = "+"
                                pos = pos + 1
                            ok
                        ok
                    ok
                    ntok = tokens[pos]
                    if ntok[1] != "num"
                        return [0, "error", "Error: syntax", mode, ans]
                    ok
                    nv = ntok[2] * sgn
                    if nv != nv
                        return [0, "error", "Error: domain", mode, ans]
                    ok
                    if fabs(nv) > number("1.7976931348623157e308")
                        return [0, "error", "Error: overflow", mode, ans]
                    ok
                    ans = nv
                    pos = pos + 1
                else
                    done = 1
                ok
            ok
        ok
    end
    cur = tokens[pos]
    if cur[1] = "eof"
        if require_expr = 1
            return [0, "error", "Error: syntax", mode, ans]
        ok
        return [1, "silent", "", mode, ans]
    ok
    st = [tokens, pos, 0]
    node = parse_expr(st, 0)
    if st[3] = 1
        return [0, "error", "Error: syntax", mode, ans]
    ok
    endpos = st[2]
    etok = tokens[endpos]
    if etok[1] != "eof"
        return [0, "error", "Error: syntax", mode, ans]
    ok
    ev = eval_node(node, mode, ans)
    if ev[1] = 0
        return [0, "error", ev[2], mode, ans]
    ok
    val = ev[2]
    if val != val
        return [0, "error", "Error: domain", mode, ans]
    ok
    if fabs(val) > number("1.7976931348623157e308")
        return [0, "error", "Error: overflow", mode, ans]
    ok
    out = format_number(val)
    return [1, "result", out, mode, val]

func parse_number_text s
    tr = tokenize(s)
    if tr[1] = 0
        return [0, "Error: syntax"]
    ok
    toks = tr[2]
    p = 1
    sgn = 1
    tok = toks[p]
    if tok[1] = "op"
        if tok[2] = "-"
            sgn = -1
            p = p + 1
        else
            if tok[2] = "+"
                p = p + 1
            ok
        ok
    ok
    tok = toks[p]
    if tok[1] != "num"
        return [0, "Error: syntax"]
    ok
    v = tok[2] * sgn
    p = p + 1
    tok = toks[p]
    if tok[1] != "eof"
        return [0, "Error: syntax"]
    ok
    if v != v
        return [0, "Error: domain"]
    ok
    if fabs(v) > number("1.7976931348623157e308")
        return [0, "Error: overflow"]
    ok
    return [1, v]

func try_directive_only text, mode, ans
    tr = tokenize(text)
    if tr[1] = 0
        return [0, mode, ans]
    ok
    toks = tr[2]
    p = 1
    count = 0
    more = 1
    while more = 1
        tok = toks[p]
        k = tok[1]
        if k = "dir_deg"
            mode = "deg"
            p = p + 1
            count = count + 1
        else
            if k = "dir_rad"
                mode = "rad"
                p = p + 1
                count = count + 1
            else
                if k = "dir_ans"
                    p = p + 1
                    sgn = 1
                    stok = toks[p]
                    if stok[1] = "op"
                        if stok[2] = "-"
                            sgn = -1
                            p = p + 1
                        else
                            if stok[2] = "+"
                                p = p + 1
                            ok
                        ok
                    ok
                    ntok = toks[p]
                    if ntok[1] != "num"
                        return [0, mode, ans]
                    ok
                    ans = ntok[2] * sgn
                    p = p + 1
                    count = count + 1
                else
                    more = 0
                ok
            ok
        ok
    end
    tok = toks[p]
    if tok[1] = "eof"
        if count > 0
            return [1, mode, ans]
        ok
    ok
    return [0, mode, ans]

func fmod a,b
    remainder = fabs(a)
    divisor = fabs(b)
    while remainder >= divisor
        part = divisor
        while part <= remainder / 2
            part = part * 2
        end
        remainder = remainder - part
    end
    if a < 0
        return -remainder
    ok
    return remainder
