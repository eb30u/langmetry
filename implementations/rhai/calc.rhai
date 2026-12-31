fn char_is_space(c) {
    let k = char_code(c);
    return k == 32 || (k >= 9 && k <= 13);
}

fn char_is_digit(c) {
    let k = char_code(c);
    return k >= 48 && k <= 57;
}

fn char_is_alpha(c) {
    let k = char_code(c);
    return (k >= 65 && k <= 90) || (k >= 97 && k <= 122);
}

fn char_is_ident_body(c) {
    return char_is_alpha(c) || char_is_digit(c);
}

fn matches_range(s, start, end, lit) {
    return end - start == lit.len() && s.sub_string(start, lit.len()) == lit;
}

fn starts_with_at(s, start, end, lit) {
    return end - start >= lit.len() && s.sub_string(start, lit.len()) == lit;
}

fn is_constant_name(name) {
    return name == "pi" || name == "e" || name == "tau" || name == "phi" || name == "ans";
}

fn is_function_name(name) {
    if name == "sqrt" || name == "cbrt" || name == "abs" || name == "ln" || name == "log" {
        return true;
    }
    if name == "log2" || name == "exp" || name == "sin" || name == "cos" || name == "tan" {
        return true;
    }
    if name == "asin" || name == "acos" || name == "atan" || name == "sinh" || name == "cosh" {
        return true;
    }
    if name == "tanh" || name == "asinh" || name == "acosh" || name == "atanh" {
        return true;
    }
    return name == "floor" || name == "ceil" || name == "round";
}

// Validate the decimal grammar before numeric conversion. In 2e the e
// is a constant. Consume the exponent only when a digit follows the sign.
fn scan_number(s, start) {
    let n = s.len();
    let i = start;
    while i < n && char_is_digit(s[i]) { i += 1; }
    if i < n && s[i] == '.' {
        i += 1;
        while i < n && char_is_digit(s[i]) { i += 1; }
    }
    if i < n && (s[i] == 'e' || s[i] == 'E') {
        let j = i + 1;
        if j < n && (s[j] == '+' || s[j] == '-') { j += 1; }
        if j < n && char_is_digit(s[j]) {
            i = j;
            while i < n && char_is_digit(s[i]) { i += 1; }
        }
    }
    return [true, parse_float(s.sub_string(start, i - start)), i];
}

fn tokenize(s) {
    let n = s.len();
    let i = 0;
    let tokens = [];
    while i < n {
        let c = s[i];
        if char_is_space(c) {
            i += 1;
        } else if char_is_digit(c) || (c == '.' && i + 1 < n && char_is_digit(s[i + 1])) {
            let r = scan_number(s, i);
            if !r[0] {
                return [false, "syntax"];
            }
            tokens.push(["num", r[1]]);
            i = r[2];
        } else if char_is_alpha(c) {
            let start = i;
            while i < n && char_is_ident_body(s[i]) {
                i += 1;
            }
            let name = s.sub_string(start, i - start);
            if name != "mod" && !is_constant_name(name) && !is_function_name(name) {
                return [false, "syntax"];
            }
            if name == "mod" {
                tokens.push(["op", "mod"]);
            } else {
                tokens.push(["id", name]);
            }
        } else if c == '+' {
            tokens.push(["op", "+"]);
            i += 1;
        } else if c == '-' {
            tokens.push(["op", "-"]);
            i += 1;
        } else if c == '*' {
            tokens.push(["op", "*"]);
            i += 1;
        } else if c == '/' {
            tokens.push(["op", "/"]);
            i += 1;
        } else if c == '^' {
            tokens.push(["op", "^"]);
            i += 1;
        } else if c == '!' {
            tokens.push(["op", "!"]);
            i += 1;
        } else if c == '%' {
            tokens.push(["op", "%"]);
            i += 1;
        } else if c == '(' {
            tokens.push(["op", "("]);
            i += 1;
        } else if c == ')' {
            tokens.push(["op", ")"]);
            i += 1;
        } else {
            return [false, "syntax"];
        }
    }
    tokens.push(["eof", ""]);
    return [true, tokens];
}

fn parse_primary(tokens, pos) {
    let tok = tokens[pos];
    let kind = tok[0];
    if kind == "num" {
        return [true, ["num", tok[1]], pos + 1];
    }
    if kind == "op" && tok[1] == "(" {
        let inner = parse_add(tokens, pos + 1);
        if !inner[0] {
            return inner;
        }
        let p = inner[2];
        let close = tokens[p];
        if !(close[0] == "op" && close[1] == ")") {
            return [false, "syntax", p];
        }
        return [true, inner[1], p + 1];
    }
    if kind == "id" {
        let name = tok[1];
        if is_constant_name(name) {
            return [true, ["const", name], pos + 1];
        }
        if is_function_name(name) {
            let open = tokens[pos + 1];
            if !(open[0] == "op" && open[1] == "(") {
                return [false, "syntax", pos + 1];
            }
            let arg = parse_add(tokens, pos + 2);
            if !arg[0] {
                return arg;
            }
            let p = arg[2];
            let close = tokens[p];
            if !(close[0] == "op" && close[1] == ")") {
                return [false, "syntax", p];
            }
            return [true, ["call", name, arg[1]], p + 1];
        }
    }
    return [false, "syntax", pos];
}

fn parse_postfix(tokens, pos) {
    let base = parse_primary(tokens, pos);
    if !base[0] {
        return base;
    }
    let node = base[1];
    let p = base[2];
    while true {
        let tok = tokens[p];
        if tok[0] == "op" && (tok[1] == "!" || tok[1] == "%") {
            node = ["postfix", tok[1], node];
            p += 1;
        } else {
            break;
        }
    }
    return [true, node, p];
}

fn parse_power(tokens, pos) {
    let left = parse_postfix(tokens, pos);
    if !left[0] {
        return left;
    }
    let tok = tokens[left[2]];
    if tok[0] == "op" && tok[1] == "^" {
        let right = parse_unary(tokens, left[2] + 1);
        if !right[0] {
            return right;
        }
        return [true, ["binary", "^", left[1], right[1]], right[2]];
    }
    return left;
}

fn parse_unary(tokens, pos) {
    let tok = tokens[pos];
    if tok[0] == "op" && (tok[1] == "+" || tok[1] == "-") {
        let op = tok[1];
        let child = parse_unary(tokens, pos + 1);
        if !child[0] {
            return child;
        }
        return [true, ["unary", op, child[1]], child[2]];
    }
    return parse_power(tokens, pos);
}

fn parse_mul(tokens, pos) {
    let left = parse_unary(tokens, pos);
    if !left[0] {
        return left;
    }
    let node = left[1];
    let p = left[2];
    while true {
        let tok = tokens[p];
        let kind = tok[0];
        if kind == "op" && (tok[1] == "*" || tok[1] == "/" || tok[1] == "mod") {
            let op = tok[1];
            let right = parse_unary(tokens, p + 1);
            if !right[0] {
                return right;
            }
            node = ["binary", op, node, right[1]];
            p = right[2];
        } else if kind == "id" || (kind == "op" && tok[1] == "(") {
            let right = parse_unary(tokens, p);
            if !right[0] {
                return right;
            }
            node = ["binary", "*", node, right[1]];
            p = right[2];
        } else {
            break;
        }
    }
    return [true, node, p];
}

fn parse_add(tokens, pos) {
    let left = parse_mul(tokens, pos);
    if !left[0] {
        return left;
    }
    let node = left[1];
    let p = left[2];
    while true {
        let tok = tokens[p];
        if tok[0] == "op" && (tok[1] == "+" || tok[1] == "-") {
            let op = tok[1];
            let right = parse_mul(tokens, p + 1);
            if !right[0] {
                return right;
            }
            node = ["binary", op, node, right[1]];
            p = right[2];
        } else {
            break;
        }
    }
    return [true, node, p];
}

fn pi_value() {
    return 3.141592653589793238462643383279502884;
}

fn e_value() {
    return 2.718281828459045235360287471352662498;
}

fn tau_value() {
    return 6.283185307179586476925286766559005768;
}

fn phi_value() {
    return 1.618033988749894848204586834365638118;
}

fn finite_result(v) {
    if calc_is_finite(v) {
        return [true, v];
    }
    return [false, "overflow"];
}

fn apply_percent(x) {
    return finite_result(x / 100.0);
}

fn apply_factorial(x) {
    if !calc_is_finite(x) {
        return [false, "overflow"];
    }
    if x < 0.0 || x != calc_floor(x) {
        return [false, "domain"];
    }
    if x > 170.0 {
        return [false, "overflow"];
    }
    let result = 1.0;
    let k = 2.0;
    while k <= x {
        result *= k;
        if !calc_is_finite(result) {
            return [false, "overflow"];
        }
        k += 1.0;
    }
    return [true, result];
}

fn apply_power(a, b) {
    if b == 0.0 {
        return [true, 1.0];
    }
    if a == 0.0 {
        if b < 0.0 {
            return [false, "domain"];
        }
        return [true, 0.0];
    }
    if a < 0.0 {
        if b != calc_floor(b) {
            return [false, "domain"];
        }
        if a == -1.0 {
            if calc_fmod(b, 2.0) == 0.0 {
                return [true, 1.0];
            }
            return [true, -1.0];
        }
    }
    return finite_result(calc_pow(a, b));
}

fn apply_binary(op, a, b) {
    if op == "+" {
        return finite_result(a + b);
    }
    if op == "-" {
        return finite_result(a - b);
    }
    if op == "*" {
        return finite_result(a * b);
    }
    if op == "/" {
        if b == 0.0 {
            return [false, "div0"];
        }
        return finite_result(a / b);
    }
    if op == "mod" {
        if b == 0.0 {
            return [false, "div0"];
        }
        return finite_result(calc_fmod(a, b));
    }
    if op == "^" {
        return apply_power(a, b);
    }
    return [false, "syntax"];
}

fn apply_sin(x, deg) {
    if !deg {
        return finite_result(calc_sin(x));
    }
    let rem = calc_fmod(x, 360.0);
    if rem < 0.0 {
        rem += 360.0;
    }
    if rem == 0.0 || rem == 180.0 {
        return [true, 0.0];
    }
    if rem == 90.0 {
        return [true, 1.0];
    }
    if rem == 270.0 {
        return [true, -1.0];
    }
    return finite_result(calc_sin(calc_to_radians(x)));
}

fn apply_cos(x, deg) {
    if !deg {
        return finite_result(calc_cos(x));
    }
    let rem = calc_fmod(x, 360.0);
    if rem < 0.0 {
        rem += 360.0;
    }
    if rem == 0.0 {
        return [true, 1.0];
    }
    if rem == 90.0 || rem == 270.0 {
        return [true, 0.0];
    }
    if rem == 180.0 {
        return [true, -1.0];
    }
    return finite_result(calc_cos(calc_to_radians(x)));
}

fn apply_tan(x, deg) {
    if deg {
        let rem = calc_fmod(x, 360.0);
        if rem < 0.0 {
            rem += 360.0;
        }
        if rem == 90.0 || rem == 270.0 {
            return [false, "domain"];
        }
        if rem == 0.0 || rem == 180.0 {
            return [true, 0.0];
        }
        return finite_result(calc_tan(calc_to_radians(x)));
    }
    if calc_abs(calc_cos(x)) < 0.00000000000001 {
        return [false, "domain"];
    }
    return finite_result(calc_tan(x));
}

fn apply_function(name, x, deg) {
    if !calc_is_finite(x) {
        return [false, "overflow"];
    }
    if name == "sqrt" {
        if x < 0.0 {
            return [false, "domain"];
        }
        return finite_result(calc_sqrt(x));
    }
    if name == "cbrt" {
        return finite_result(calc_cbrt(x));
    }
    if name == "abs" {
        return finite_result(calc_abs(x));
    }
    if name == "ln" {
        if x <= 0.0 {
            return [false, "domain"];
        }
        return finite_result(calc_ln(x));
    }
    if name == "log" {
        if x <= 0.0 {
            return [false, "domain"];
        }
        return finite_result(calc_log10(x));
    }
    if name == "log2" {
        if x <= 0.0 {
            return [false, "domain"];
        }
        return finite_result(calc_log2(x));
    }
    if name == "exp" {
        return finite_result(calc_exp(x));
    }
    if name == "sin" {
        return apply_sin(x, deg);
    }
    if name == "cos" {
        return apply_cos(x, deg);
    }
    if name == "tan" {
        return apply_tan(x, deg);
    }
    if name == "asin" {
        if x < -1.0 || x > 1.0 {
            return [false, "domain"];
        }
        let r = calc_asin(x);
        if deg {
            r = calc_to_degrees(r);
        }
        return finite_result(r);
    }
    if name == "acos" {
        if x < -1.0 || x > 1.0 {
            return [false, "domain"];
        }
        let r = calc_acos(x);
        if deg {
            r = calc_to_degrees(r);
        }
        return finite_result(r);
    }
    if name == "atan" {
        let r = calc_atan(x);
        if deg {
            r = calc_to_degrees(r);
        }
        return finite_result(r);
    }
    if name == "sinh" {
        return finite_result(calc_sinh(x));
    }
    if name == "cosh" {
        return finite_result(calc_cosh(x));
    }
    if name == "tanh" {
        return finite_result(calc_tanh(x));
    }
    if name == "asinh" {
        return finite_result(calc_asinh(x));
    }
    if name == "acosh" {
        if x < 1.0 {
            return [false, "domain"];
        }
        return finite_result(calc_acosh(x));
    }
    if name == "atanh" {
        if x <= -1.0 || x >= 1.0 {
            return [false, "domain"];
        }
        return finite_result(calc_atanh(x));
    }
    if name == "floor" {
        return finite_result(calc_floor(x));
    }
    if name == "ceil" {
        return finite_result(calc_ceil(x));
    }
    if name == "round" {
        return finite_result(calc_round(x));
    }
    return [false, "syntax"];
}

fn eval_node(node, deg, ans) {
    let kind = node[0];
    if kind == "num" {
        return finite_result(node[1]);
    }
    if kind == "const" {
        let name = node[1];
        if name == "pi" { return [true, pi_value()]; }
        if name == "e" { return [true, e_value()]; }
        if name == "tau" { return [true, tau_value()]; }
        if name == "phi" { return [true, phi_value()]; }
        if name == "ans" { return [true, ans]; }
        return [false, "syntax"];
    }
    if kind == "unary" {
        let op = node[1];
        let r = eval_node(node[2], deg, ans);
        if !r[0] {
            return r;
        }
        let v = r[1];
        if op == "-" {
            v = -v;
        }
        return finite_result(v);
    }
    if kind == "postfix" {
        let op = node[1];
        let r = eval_node(node[2], deg, ans);
        if !r[0] {
            return r;
        }
        if op == "!" {
            return apply_factorial(r[1]);
        }
        return apply_percent(r[1]);
    }
    if kind == "binary" {
        let op = node[1];
        let l = eval_node(node[2], deg, ans);
        if !l[0] {
            return l;
        }
        let rr = eval_node(node[3], deg, ans);
        if !rr[0] {
            return rr;
        }
        return apply_binary(op, l[1], rr[1]);
    }
    if kind == "call" {
        let name = node[1];
        let r = eval_node(node[2], deg, ans);
        if !r[0] {
            return r;
        }
        return apply_function(name, r[1], deg);
    }
    return [false, "syntax"];
}

fn evaluate_expression(expr, deg, ans) {
    let tk = tokenize(expr);
    if !tk[0] {
        return [false, tk[1]];
    }
    let tokens = tk[1];
    let parsed = parse_add(tokens, 0);
    if !parsed[0] {
        return [false, parsed[1]];
    }
    let end_tok = tokens[parsed[2]];
    if end_tok[0] != "eof" {
        return [false, "syntax"];
    }
    return eval_node(parsed[1], deg, ans);
}

fn error_message(code) {
    if code == "div0" {
        return "Error: division by zero";
    }
    if code == "domain" {
        return "Error: domain";
    }
    if code == "overflow" {
        return "Error: overflow";
    }
    return "Error: syntax";
}

fn parse_full_number_range(s, start, end) {
    let a = start;
    let b = end;
    while a < b && char_is_space(s[a]) {
        a += 1;
    }
    while b > a && char_is_space(s[b - 1]) {
        b -= 1;
    }
    if a >= b {
        return [false, 0.0, false];
    }
    let sign = 1.0;
    if s[a] == '+' {
        a += 1;
    } else if s[a] == '-' {
        sign = -1.0;
        a += 1;
    }
    if a >= b {
        return [false, 0.0, false];
    }
    let c = s[a];
    if !(char_is_digit(c) || (c == '.' && a + 1 < b && char_is_digit(s[a + 1]))) {
        return [false, 0.0, false];
    }
    let r = scan_number(s, a);
    if !r[0] || r[2] != b {
        return [false, 0.0, false];
    }
    let value = sign * r[1];
    if !calc_is_finite(value) {
        return [true, value, true];
    }
    return [true, value, false];
}

fn process_line(line, deg, ans) {
    let n = line.len();
    let start = 0;
    let end = n;
    while start < end && char_is_space(line[start]) {
        start += 1;
    }
    while end > start && char_is_space(line[end - 1]) {
        end -= 1;
    }
    if start >= end {
        return ["", true, deg, ans];
    }
    if matches_range(line, start, end, "#deg") {
        return ["", true, true, ans];
    }
    if matches_range(line, start, end, "#rad") {
        return ["", true, false, ans];
    }
    if starts_with_at(line, start, end, "#ans") {
        let after = start + 4;
        if after >= end || !char_is_space(line[after]) {
            return ["", true, deg, ans];
        }
        let parsed = parse_full_number_range(line, after, end);
        if !parsed[0] {
            return ["", true, deg, ans];
        }
        if parsed[2] {
            return ["", true, deg, ans];
        }
        return ["", true, deg, parsed[1]];
    }
    if line[start] == '#' { return ["", true, deg, ans]; }
    let res = evaluate_expression(line, deg, ans);
    if res[0] {
        return [format_number(res[1]), false, deg, res[1]];
    }
    return [error_message(res[1]), false, deg, ans];
}

fn cli_error(message, deg, ans) {
    return ["cli", "", message, 1, deg, ans];
}

fn process_cli(args) {
    let deg = false;
    let ans = 0.0;
    let expressions = [];
    let n = args.len();
    let i = 0;
    while i < n {
        let a = args[i];
        if a == "--deg" {
            deg = true;
            i += 1;
        } else if a == "--ans" {
            if i + 1 >= n {
                return cli_error("Error: syntax", deg, ans);
            }
            let raw = args[i + 1];
            let p = parse_full_number_range(raw, 0, raw.len());
            if !p[0] {
                return cli_error("Error: syntax", deg, ans);
            }
            if p[2] {
                return cli_error("Error: overflow", deg, ans);
            }
            ans = p[1];
            i += 2;
        } else {
            expressions.push(a);
            i += 1;
        }
    }
    if expressions.len() == 0 {
        return ["stdin", "", "", 0, deg, ans];
    }
    if expressions.len() > 1 {
        return cli_error("Error: syntax", deg, ans);
    }
    let res = evaluate_expression(expressions[0], deg, ans);
    if res[0] {
        return ["cli", format_number(res[1]), "", 0, deg, res[1]];
    }
    return cli_error(error_message(res[1]), deg, ans);
}
