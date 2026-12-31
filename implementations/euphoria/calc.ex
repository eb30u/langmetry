include std/math.e as math
include std/io.e as io
constant T_NUM = 1, T_ADD = 2, T_MUL = 3, T_POW = 4, T_LP = 5
constant T_RP = 6, T_POST = 7, T_NAME = 8, T_MOD = 9, T_END = 10
constant PI = 3.14159265358979323846, EUL = 2.71828182845904523536
constant PHI = 1.6180339887498948482, LN10 = 2.302585092994045684
constant LN2 = 0.6931471805599453094, MAX_D = 1.7976931348623157e308
constant E_SYN = "Error: syntax", E_DIV = "Error: division by zero"
constant E_DOM = "Error: domain", E_OVF = "Error: overflow"
constant CONSTS = {"pi", "e", "tau", "phi", "ans"}
constant FUNCS = {"sqrt", "cbrt", "abs", "ln", "log", "log2", "exp", "sin", "cos", "tan",
                  "asin", "acos", "atan", "sinh", "cosh", "tanh", "asinh", "acosh", "atanh", "floor", "ceil", "round"}
sequence g_tokens = {}, g_err = ""
integer g_pos = 1, g_deg = 0
atom g_ans = 0.0
function fail(sequence msg)
    if length(g_err) = 0 then g_err = msg end if return 0 end function
function is_space(atom c) return c = 32 or (c >= 9 and c <= 13) end function
function is_digit(atom c) return c >= '0' and c <= '9' end function
function is_alpha(atom c) return (c >= 'a' and c <= 'z') or (c >= 'A' and c <= 'Z') end function
function is_alnum(atom c) return is_alpha(c) or is_digit(c) end function
function m_abs(atom x) if x < 0 then return -x end if return x end function
function finite_num(atom x) return x = x and x <= MAX_D and x >= -MAX_D end function
function chk(atom x)
    if not finite_num(x) then return fail(E_OVF) end if return x end function
function trim_ws(sequence s)
    integer a = 1, b = length(s)
    while a <= b and is_space(s[a]) do a += 1 end while
    while b >= a and is_space(s[b]) do b -= 1 end while
    if a > b then return "" end if return s[a..b] end function
function fmt_num(atom x)
    if x = 0 then return "0" end if return sprintf("%.15g", {x}) end function
function lex_num(sequence s, integer i)
    integer len = length(s), point_pos, negexp = 0, exp10 = 0, e10, nz = 0, k = 0, j
    sequence digs = {}
    atom mant = 0, val = 0
    while i <= len and is_digit(s[i]) do digs = append(digs, s[i] - '0') i += 1 end while
    point_pos = length(digs)
    if i <= len and s[i] = '.' then
        i += 1
        while i <= len and is_digit(s[i]) do digs = append(digs, s[i] - '0') i += 1 end while
    end if
    if i <= len and (s[i] = 'e' or s[i] = 'E') then
        j = i + 1
        if j <= len and (s[j] = '+' or s[j] = '-') then negexp = (s[j] = '-') j += 1 end if
        if j <= len and is_digit(s[j]) then
            i = j
            while i <= len and is_digit(s[i]) do
                if exp10 < 100000 then exp10 = exp10 * 10 + (s[i] - '0') end if i += 1 end while
            if negexp then exp10 = -exp10 end if
        end if
    end if
    for d = 1 to length(digs) do if digs[d] != 0 then nz = d exit end if end for
    if nz = 0 then return {{T_NUM, 0.0}, i} end if
    for d = nz to length(digs) do if k = 17 then exit end if mant = mant * 10 + digs[d] k += 1 end for
    e10 = exp10 + point_pos - nz - k + 1
    if e10 > 309 then fail(E_OVF)
    elsif e10 >= -340 then
        val = mant * power(10, e10)
        if not finite_num(val) then fail(E_OVF) end if
    end if
    return {{T_NUM, val}, i}
end function
function lex(sequence s)
    sequence toks = {}, word, types = {T_ADD, T_ADD, T_MUL, T_MUL, T_POW, T_LP, T_RP, T_POST, T_POST}
    integer i = 1, len = length(s), st, m
    sequence r
    while i <= len and length(g_err) = 0 do
        if is_space(s[i]) then i += 1
        elsif is_digit(s[i]) or (s[i] = '.' and i < len and is_digit(s[i + 1])) then
            r = lex_num(s, i) toks = append(toks, r[1]) i = r[2]
        elsif is_alpha(s[i]) then
            st = i
            while i <= len and is_alnum(s[i]) do i += 1 end while
            word = s[st..i - 1]
            if equal(word, "mod") then toks = append(toks, {T_MOD, word})
            else toks = append(toks, {T_NAME, word}) end if
        else
            m = find(s[i], "+-*/^()!%")
            if m = 0 then fail(E_SYN) else toks = append(toks, {types[m], s[i]}) end if i += 1
        end if
    end while
    return append(toks, {T_END, 0})
end function
function parse_num_arg(sequence s)
    sequence t, save_err = g_err
    integer idx = 1, sg = 1
    g_err = ""
    t = lex(s)
    if length(g_err) then g_err = save_err return {0, 0} end if
    g_err = save_err
    if t[idx][1] = T_ADD then
        if t[idx][2] = '-' then sg = -1 end if idx += 1 end if
    if t[idx][1] = T_NUM and t[idx + 1][1] = T_END then return {1, sg * t[idx][2]} end if
    return {0, 0}
end function
function calc_pow(atom a, atom b)
    atom lg
    if not finite_num(a) or not finite_num(b) then return fail(E_OVF) end if
    if b = 0 then return 1 end if
    if a = 0 then if b < 0 then return fail(E_DOM) end if return 0 end if
    if a < 0 and b != floor(b) then return fail(E_DOM) end if
    lg = b * log(m_abs(a))
    if lg > 709.782712893384 then return fail(E_OVF) end if
    if lg < -745.2 then return 0 end if
    return chk(power(a, b))
end function
function fact_val(atom x)
    atom r = 1
    if x < 0 or x != floor(x) then return fail(E_DOM) end if
    if x > 170 then return fail(E_OVF) end if
    for i = 2 to floor(x) do r = r * i end for return r end function
function calc_fn(integer idx, atom x)
    atom v, ax
    if idx = 1 then
        if x < 0 then return fail(E_DOM) end if return chk(sqrt(x))
    elsif idx = 2 then
        ax = m_abs(x) v = power(ax, 1.0 / 3.0)
        if v > 0 then v = (2 * v + ax / (v * v)) / 3 end if
        if x < 0 then v = -v end if return chk(v)
    elsif idx = 3 then return m_abs(x)
    elsif idx = 4 then
        if x <= 0 then return fail(E_DOM) end if return chk(log(x))
    elsif idx = 5 then
        if x <= 0 then return fail(E_DOM) end if return chk(log(x) / LN10)
    elsif idx = 6 then
        if x <= 0 then return fail(E_DOM) end if return chk(log(x) / LN2)
    elsif idx = 7 then
        if x > 709.782712893384 then return fail(E_OVF) end if return chk(exp(x))
    elsif idx >= 8 and idx <= 10 then
        if g_deg then x = x * PI / 180 end if
        if idx = 8 then return chk(sin(x)) elsif idx = 9 then return chk(cos(x)) else return chk(tan(x)) end if
    elsif idx = 11 or idx = 12 then
        if x < -1 or x > 1 then return fail(E_DOM) end if
        if idx = 11 then v = math:arcsin(x) else v = math:arccos(x) end if
        if g_deg then v = v * 180 / PI end if return chk(v)
    elsif idx = 13 then
        v = arctan(x) if g_deg then v = v * 180 / PI end if return chk(v)
    elsif idx = 14 then
        if m_abs(x) > 710 then return fail(E_OVF) end if return chk(sinh(x))
    elsif idx = 15 then
        if m_abs(x) > 710 then return fail(E_OVF) end if return chk(cosh(x))
    elsif idx = 16 then return chk(tanh(x))
    elsif idx = 17 then
        ax = m_abs(x)
        if ax > 1e8 then v = log(2 * ax) else v = log(ax + sqrt(ax * ax + 1)) end if
        if x < 0 then v = -v end if return chk(v)
    elsif idx = 18 then
        if x < 1 then return fail(E_DOM) end if
        if x > 1e8 then v = log(2 * x) else v = log(x + sqrt(x * x - 1)) end if return chk(v)
    elsif idx = 19 then
        if x <= -1 or x >= 1 then return fail(E_DOM) end if return chk(0.5 * log((1 + x) / (1 - x)))
    elsif idx = 20 then return floor(x)
    elsif idx = 21 then return -floor(-x)
    elsif x >= 0 then return floor(x + 0.5) else return -floor(-x + 0.5) end if
end function
function cur() return g_tokens[g_pos] end function
procedure adv() g_pos += 1 end procedure
function eat(integer tk)
    if length(g_err) = 0 and g_tokens[g_pos][1] = tk then adv() return 1 end if return 0 end function
function starts_implicit(sequence t)
    if t[1] = T_LP then return 1 end if
    if t[1] = T_NAME then return find(t[2], CONSTS) > 0 or find(t[2], FUNCS) > 0 end if
    return 0
end function
function const_val(integer idx)
    if idx = 1 then return PI elsif idx = 2 then return EUL elsif idx = 3 then return 2 * PI end if
    if idx = 4 then return PHI end if return g_ans end function
function parse_primary()
    sequence t = cur()
    integer idx
    atom v
    if t[1] = T_NUM then eat(T_NUM) return t[2] end if
    if t[1] = T_LP then
        eat(T_LP) v = parse_add()
        if not eat(T_RP) then fail(E_SYN) end if return v end if
    if t[1] = T_NAME then
        idx = find(t[2], CONSTS)
        if idx > 0 then eat(T_NAME) return const_val(idx) end if
        idx = find(t[2], FUNCS)
        if idx = 0 then return fail(E_SYN) end if
        eat(T_NAME)
        if not eat(T_LP) then return fail(E_SYN) end if
        v = parse_add()
        if not eat(T_RP) then return fail(E_SYN) end if
        if length(g_err) then return 0 end if return calc_fn(idx, v)
    end if
    return fail(E_SYN)
end function
function parse_postfix()
    atom v = parse_primary(), op
    while length(g_err) = 0 and g_tokens[g_pos][1] = T_POST do
        op = g_tokens[g_pos][2] eat(T_POST)
        if op = '!' then v = fact_val(v) else v = chk(v / 100) end if
    end while return v end function
function parse_power()
    atom b = parse_postfix(), e
    if length(g_err) = 0 and eat(T_POW) then
        e = parse_unary()
        if length(g_err) then return 0 end if return calc_pow(b, e) end if
    return b
end function
function parse_unary()
    atom op, v
    if g_tokens[g_pos][1] = T_ADD then
        op = g_tokens[g_pos][2] eat(T_ADD) v = parse_unary()
        if op = '-' then return -v end if return v end if
    return parse_power()
end function
function parse_mul()
    sequence t
    atom v = parse_unary(), w
    while length(g_err) = 0 do
        t = cur()
        if t[1] = T_MUL or t[1] = T_MOD then
            eat(t[1]) w = parse_unary()
            if length(g_err) then return 0 end if
            if t[1] = T_MOD then
                if w = 0 then v = fail(E_DIV) else v = chk(remainder(v, w)) end if
            elsif t[2] = '*' then v = chk(v * w)
            elsif w = 0 then v = fail(E_DIV) else v = chk(v / w) end if
        elsif starts_implicit(t) then w = parse_unary() v = chk(v * w)
        else exit end if
    end while return v end function
function parse_add()
    atom v = parse_mul(), w, op
    while length(g_err) = 0 and g_tokens[g_pos][1] = T_ADD do
        op = g_tokens[g_pos][2] eat(T_ADD) w = parse_mul()
        if op = '+' then v = chk(v + w) else v = chk(v - w) end if
    end while return v end function
function run_expr(sequence s)
    atom v = 0
    g_err = ""
    g_tokens = lex(s) g_pos = 1
    if length(g_err) = 0 then
        v = parse_add()
        if g_tokens[g_pos][1] != T_END then fail(E_SYN) end if end if
    if length(g_err) = 0 and not finite_num(v) then fail(E_OVF) end if
    if length(g_err) then return {0, 0} end if return {1, v} end function
procedure do_stdin()
    object line
    sequence r
    while 1 do
        line = gets(0)
        if atom(line) then exit end if
        line = trim_ws(line)
        if length(line) = 0 then exit end if
        if line[1] = '#' then
            if equal(line, "#deg") then g_deg = 1
            elsif equal(line, "#rad") then g_deg = 0
            elsif length(line) > 4 and equal(line[1..4], "#ans") and is_space(line[5]) then
                r = parse_num_arg(trim_ws(line[5..$]))
                if r[1] then g_ans = r[2] else puts(1, E_SYN & "\n") flush(1) end if
            else puts(1, E_SYN & "\n") flush(1) end if
        else
            r = run_expr(line)
            if r[1] then g_ans = r[2] puts(1, fmt_num(r[2]) & "\n")
            else puts(1, g_err & "\n") end if
            flush(1)
        end if
    end while
end procedure
sequence cl = command_line(), args = {}, a, expr = "", r
integer n, i = 1, has_expr = 0, bad = 0
if length(cl) >= 2 then
    a = cl[2] n = length(a)
    if (n >= 3 and equal(a[n - 2..n], ".ex")) or (n >= 4 and equal(a[n - 3..n], ".exw")) then
        if length(cl) >= 3 then args = cl[3..$] end if
    else args = cl[2..$] end if
end if
while i <= length(args) do
    a = args[i]
    if equal(a, "--deg") then g_deg = 1
    elsif equal(a, "--ans") then
        i += 1
        if i > length(args) then bad = 1
        else r = parse_num_arg(args[i]) if r[1] then g_ans = r[2] else bad = 1 end if end if
    elsif has_expr then bad = 1
    else expr = a has_expr = 1 end if
    i += 1
end while
if bad then puts(1, E_SYN & "\n") flush(1) abort(1)
elsif has_expr then
    r = run_expr(expr)
    if r[1] then puts(1, fmt_num(r[2]) & "\n")
    else puts(1, g_err & "\n") flush(1) abort(1) end if
else do_stdin() end if