-- Scientific calculator in MoonScript for Lua 5.4.

is_space = (c) ->
  b = string.byte(c)
  b != nil and (b == 32 or (b >= 9 and b <= 13))

is_digit = (c) ->
  b = string.byte(c)
  b != nil and b >= 48 and b <= 57

is_ident_start = (c) ->
  b = string.byte(c)
  b != nil and ((b >= 65 and b <= 90) or (b >= 97 and b <= 122) or b == 95)

is_ident_char = (c) ->
  b = string.byte(c)
  b != nil and ((b >= 65 and b <= 90) or (b >= 97 and b <= 122) or (b >= 48 and b <= 57) or b == 95)

CONSTS = {pi: true, e: true, tau: true, phi: true, ans: true}

FUNCS = {
  sqrt: true, cbrt: true, abs: true, ln: true, log: true, log2: true, exp: true,
  sin: true, cos: true, tan: true, asin: true, acos: true, atan: true,
  sinh: true, cosh: true, tanh: true, asinh: true, acosh: true, atanh: true,
  floor: true, ceil: true, round: true
}

LN2 = math.log(2)

fail = (kind) ->
  error({__calc_error: kind}, 0)

check_finite = (x) ->
  if x != x or x == math.huge or x == -math.huge
    fail "overflow"
  if x == 0
    return 0.0
  return x

trim = (s) ->
  i = 1
  n = #s
  while i <= n and is_space(string.sub(s, i, i))
    i += 1
  j = n
  while j >= i and is_space(string.sub(s, j, j))
    j -= 1
  if i > j
    return ""
  return string.sub(s, i, j)

get_constant = (name, state) ->
  if name == "pi"
    return math.pi
  elseif name == "e"
    return math.exp(1)
  elseif name == "tau"
    return 2 * math.pi
  elseif name == "phi"
    return (1 + math.sqrt(5)) / 2
  elseif name == "ans"
    return state.ans
  fail "syntax"

add_vals = (a, b) ->
  check_finite(a + b)

sub_vals = (a, b) ->
  check_finite(a - b)

mul_vals = (a, b) ->
  check_finite(a * b)

div_vals = (a, b) ->
  if b == 0
    fail "division by zero"
  check_finite(a / b)

mod_vals = (a, b) ->
  if b == 0
    fail "division by zero"
  check_finite(math.fmod(a, b))

neg_val = (a) ->
  check_finite(-a)

percent_val = (a) ->
  check_finite(a / 100)

factorial_val = (x) ->
  if x < 0 or math.floor(x) != x
    fail "domain"
  if x > 170
    fail "overflow"
  n = math.floor(x)
  r = 1.0
  i = 2
  while i <= n
    r = r * i
    i += 1
  return r

pow_vals = (a, b) ->
  if b == 0
    return 1.0
  if a == 0
    if b < 0
      fail "domain"
    return 0.0
  if a < 0 and math.floor(b) != b
    fail "domain"
  return check_finite(a ^ b)

sin_val = (x, deg) ->
  if deg
    a = math.fmod(x, 360)
    if a > 180
      a -= 360
    elseif a < -180
      a += 360
    q = math.floor(a / 90 + 0.5)
    r = a - q * 90
    if r == 0
      idx = q % 4
      if idx == 0
        return 0.0
      elseif idx == 1
        return 1.0
      elseif idx == 2
        return 0.0
      else
        return -1.0
    return check_finite(math.sin(a * math.pi / 180))
  return check_finite(math.sin(x))

cos_val = (x, deg) ->
  if deg
    a = math.fmod(x, 360)
    if a > 180
      a -= 360
    elseif a < -180
      a += 360
    q = math.floor(a / 90 + 0.5)
    r = a - q * 90
    if r == 0
      idx = q % 4
      if idx == 0
        return 1.0
      elseif idx == 1
        return 0.0
      elseif idx == 2
        return -1.0
      else
        return 0.0
    return check_finite(math.cos(a * math.pi / 180))
  return check_finite(math.cos(x))

tan_val = (x, deg) ->
  if deg
    a = math.fmod(x, 360)
    if a > 180
      a -= 360
    elseif a < -180
      a += 360
    q = math.floor(a / 90 + 0.5)
    r = a - q * 90
    if r == 0
      idx = q % 4
      if idx == 1 or idx == 3
        fail "domain"
      return 0.0
    return check_finite(math.tan(a * math.pi / 180))
  return check_finite(math.tan(x))

asin_val = (x, deg) ->
  if x < -1 or x > 1
    fail "domain"
  r = math.asin(x)
  if deg
    r = r * 180 / math.pi
  return check_finite(r)

acos_val = (x, deg) ->
  if x < -1 or x > 1
    fail "domain"
  r = math.acos(x)
  if deg
    r = r * 180 / math.pi
  return check_finite(r)

atan_val = (x, deg) ->
  r = math.atan(x)
  if deg
    r = r * 180 / math.pi
  return check_finite(r)

sinh_val = (x) ->
  ax = math.abs(x)
  if ax < 0.1
    x2 = ax * ax
    r = ax + ax * x2 / 6 + ax * x2 * x2 / 120 + ax * x2 * x2 * x2 / 5040 + ax * x2 * x2 * x2 * x2 / 362880 + ax * x2 * x2 * x2 * x2 * x2 / 39916800
    if x < 0
      return -r
    return r
  q = math.exp(ax - LN2)
  check_finite(q)
  t = math.exp(-ax - LN2)
  r = q - t
  if x < 0
    return -r
  return r

cosh_val = (x) ->
  ax = math.abs(x)
  if ax < 0.1
    x2 = ax * ax
    return 1 + x2 / 2 + x2 * x2 / 24 + x2 * x2 * x2 / 720 + x2 * x2 * x2 * x2 / 40320 + x2 * x2 * x2 * x2 * x2 / 3628800 + x2 * x2 * x2 * x2 * x2 * x2 / 479001600
  q = math.exp(ax - LN2)
  check_finite(q)
  t = math.exp(-ax - LN2)
  return q + t

tanh_val = (x) ->
  ax = math.abs(x)
  if ax >= 20
    if x < 0
      return -1.0
    return 1.0
  if ax < 0.05
    x2 = ax * ax
    r = ax * (1 - x2 / 3 + 2 * x2 * x2 / 15 - 17 * x2 * x2 * x2 / 315 + 62 * x2 * x2 * x2 * x2 / 2835 - 1382 * x2 * x2 * x2 * x2 * x2 / 155925)
    if x < 0
      return -r
    return r
  e = math.exp(2 * ax)
  r = (e - 1) / (e + 1)
  if x < 0
    return -r
  return r

asinh_val = (x) ->
  if x == 0
    return 0.0
  ax = math.abs(x)
  if ax < 0.1
    x2 = ax * ax
    r = ax * (1 - x2 / 6 + 3 * x2 * x2 / 40 - 5 * x2 * x2 * x2 / 112 + 35 * x2 * x2 * x2 * x2 / 1152 - 63 * x2 * x2 * x2 * x2 * x2 / 2816 + 231 * x2 * x2 * x2 * x2 * x2 * x2 / 13312 - 143 * x2 * x2 * x2 * x2 * x2 * x2 * x2 / 10240)
  elseif ax > 1e150
    r = math.log(ax) + LN2
  else
    r = math.log(ax + math.sqrt(ax * ax + 1))
  if x < 0
    return -r
  return r

acosh_val = (x) ->
  if x < 1
    fail "domain"
  t = math.sqrt((x - 1) / 2)
  r = 2 * asinh_val(t)
  return check_finite(r)

atanh_val = (x) ->
  if x <= -1 or x >= 1
    fail "domain"
  ax = math.abs(x)
  if ax < 0.05
    x2 = ax * ax
    r = ax * (1 + x2 / 3 + x2 * x2 / 5 + x2 * x2 * x2 / 7 + x2 * x2 * x2 * x2 / 9 + x2 * x2 * x2 * x2 * x2 / 11)
    if x < 0
      return -r
    return r
  r = 0.5 * math.log((1 + ax) / (1 - ax))
  if x < 0
    return -r
  return r

floor_val = (x) ->
  return check_finite(math.floor(x) + 0.0)

ceil_val = (x) ->
  return check_finite(math.ceil(x) + 0.0)

round_val = (x) ->
  r = 0
  if x >= 0
    f = math.floor(x)
    r = if x - f >= 0.5 then f + 1 else f
  else
    c = math.ceil(x)
    r = if c - x >= 0.5 then c - 1 else c
  return check_finite(r + 0.0)

apply_func = (name, x, state) ->
  if name == "sqrt"
    if x < 0
      fail "domain"
    return check_finite(math.sqrt(x))
  elseif name == "cbrt"
    if x == 0
      return 0.0
    ax = math.abs(x)
    r = ax ^ (1 / 3)
    r = (2 * r + ax / (r * r)) / 3
    if x < 0
      r = -r
    return check_finite(r)
  elseif name == "abs"
    return check_finite(math.abs(x))
  elseif name == "ln"
    if x <= 0
      fail "domain"
    return check_finite(math.log(x))
  elseif name == "log"
    if x <= 0
      fail "domain"
    return check_finite(math.log(x, 10))
  elseif name == "log2"
    if x <= 0
      fail "domain"
    return check_finite(math.log(x, 2))
  elseif name == "exp"
    return check_finite(math.exp(x))
  elseif name == "sin"
    return sin_val(x, state.deg)
  elseif name == "cos"
    return cos_val(x, state.deg)
  elseif name == "tan"
    return tan_val(x, state.deg)
  elseif name == "asin"
    return asin_val(x, state.deg)
  elseif name == "acos"
    return acos_val(x, state.deg)
  elseif name == "atan"
    return atan_val(x, state.deg)
  elseif name == "sinh"
    return sinh_val(x)
  elseif name == "cosh"
    return cosh_val(x)
  elseif name == "tanh"
    return tanh_val(x)
  elseif name == "asinh"
    return asinh_val(x)
  elseif name == "acosh"
    return acosh_val(x)
  elseif name == "atanh"
    return atanh_val(x)
  elseif name == "floor"
    return floor_val(x)
  elseif name == "ceil"
    return ceil_val(x)
  elseif name == "round"
    return round_val(x)
  fail "syntax"

tokenize = (src) ->
  tokens = {}
  i = 1
  n = #src
  while i <= n
    c = string.sub(src, i, i)
    if is_space(c)
      i += 1
    elseif is_digit(c) or (c == "." and is_digit(string.sub(src, i + 1, i + 1)))
      start = i
      while i <= n and is_digit(string.sub(src, i, i))
        i += 1
      if i <= n and string.sub(src, i, i) == "."
        i += 1
        while i <= n and is_digit(string.sub(src, i, i))
          i += 1
      if i <= n and (string.sub(src, i, i) == "e" or string.sub(src, i, i) == "E")
        j = i + 1
        cj = string.sub(src, j, j)
        if cj == "+" or cj == "-"
          j += 1
        if is_digit(string.sub(src, j, j))
          i = j
          while i <= n and is_digit(string.sub(src, i, i))
            i += 1
      text = string.sub(src, start, i - 1)
      v = tonumber(text)
      if v == nil
        fail "syntax"
      v = v + 0.0
      if v != v or v == math.huge or v == -math.huge
        fail "overflow"
      table.insert(tokens, {t: "num", v: v})
    elseif is_ident_start(c)
      start = i
      i += 1
      while i <= n and is_ident_char(string.sub(src, i, i))
        i += 1
      name = string.sub(src, start, i - 1)
      if name == "mod"
        table.insert(tokens, {t: "op", v: "mod"})
      elseif CONSTS[name]
        table.insert(tokens, {t: "const", name: name})
      elseif FUNCS[name]
        table.insert(tokens, {t: "func", name: name})
      else
        fail "syntax"
    elseif c == "+" or c == "-" or c == "*" or c == "/" or c == "^" or c == "!" or c == "%" or c == "(" or c == ")"
      table.insert(tokens, {t: "op", v: c})
      i += 1
    else
      fail "syntax"
  table.insert(tokens, {t: "eof"})
  return tokens

parse_expr = nil
parse_add = nil
parse_mul = nil
parse_unary = nil
parse_power = nil
parse_postfix = nil
parse_primary = nil

parse_expr = (p) ->
  return parse_add(p)

parse_add = (p) ->
  left = parse_mul(p)
  while true
    tok = p.tokens[p.pos]
    if tok.t == "op" and (tok.v == "+" or tok.v == "-")
      p.pos += 1
      right = parse_mul(p)
      if tok.v == "+"
        left = add_vals(left, right)
      else
        left = sub_vals(left, right)
    else
      break
  return left

parse_mul = (p) ->
  left = parse_unary(p)
  while true
    tok = p.tokens[p.pos]
    if tok.t == "op" and tok.v == "*"
      p.pos += 1
      right = parse_unary(p)
      left = mul_vals(left, right)
    elseif tok.t == "op" and tok.v == "/"
      p.pos += 1
      right = parse_unary(p)
      left = div_vals(left, right)
    elseif tok.t == "op" and tok.v == "mod"
      p.pos += 1
      right = parse_unary(p)
      left = mod_vals(left, right)
    elseif tok.t == "const" or tok.t == "func" or (tok.t == "op" and tok.v == "(")
      right = parse_unary(p)
      left = mul_vals(left, right)
    else
      break
  return left

parse_unary = (p) ->
  tok = p.tokens[p.pos]
  if tok.t == "op" and tok.v == "+"
    p.pos += 1
    return parse_unary(p)
  elseif tok.t == "op" and tok.v == "-"
    p.pos += 1
    v = parse_unary(p)
    return neg_val(v)
  else
    return parse_power(p)

parse_power = (p) ->
  base = parse_postfix(p)
  tok = p.tokens[p.pos]
  if tok.t == "op" and tok.v == "^"
    p.pos += 1
    exponent = parse_unary(p)
    return pow_vals(base, exponent)
  return base

parse_postfix = (p) ->
  v = parse_primary(p)
  while true
    tok = p.tokens[p.pos]
    if tok.t == "op" and tok.v == "!"
      p.pos += 1
      v = factorial_val(v)
    elseif tok.t == "op" and tok.v == "%"
      p.pos += 1
      v = percent_val(v)
    else
      break
  return v

parse_primary = (p) ->
  tok = p.tokens[p.pos]
  if tok.t == "num"
    p.pos += 1
    return tok.v
  elseif tok.t == "const"
    p.pos += 1
    return get_constant(tok.name, p.state)
  elseif tok.t == "func"
    p.pos += 1
    open = p.tokens[p.pos]
    if open.t != "op" or open.v != "("
      fail "syntax"
    p.pos += 1
    arg = parse_expr(p)
    close = p.tokens[p.pos]
    if close.t != "op" or close.v != ")"
      fail "syntax"
    p.pos += 1
    return apply_func(tok.name, arg, p.state)
  elseif tok.t == "op" and tok.v == "("
    p.pos += 1
    v = parse_expr(p)
    close = p.tokens[p.pos]
    if close.t != "op" or close.v != ")"
      fail "syntax"
    p.pos += 1
    return v
  else
    fail "syntax"

evaluate_expression = (src, state) ->
  tokens = tokenize(src)
  p = {tokens: tokens, pos: 1, state: state}
  result = parse_expr(p)
  tok = p.tokens[p.pos]
  if tok.t != "eof"
    fail "syntax"
  return result

parse_number_string = (s) ->
  t = trim(s)
  if t == ""
    return nil, "syntax"
  n = #t
  i = 1
  sign = 1.0
  c = string.sub(t, 1, 1)
  if c == "+" or c == "-"
    if c == "-"
      sign = -1.0
    i = 2
  start = i
  digits_before = 0
  while i <= n and is_digit(string.sub(t, i, i))
    digits_before += 1
    i += 1
  digits_after = 0
  if i <= n and string.sub(t, i, i) == "."
    i += 1
    while i <= n and is_digit(string.sub(t, i, i))
      digits_after += 1
      i += 1
  if digits_before == 0 and digits_after == 0
    return nil, "syntax"
  if i <= n and (string.sub(t, i, i) == "e" or string.sub(t, i, i) == "E")
    j = i + 1
    cj = string.sub(t, j, j)
    if cj == "+" or cj == "-"
      j += 1
    if is_digit(string.sub(t, j, j))
      i = j
      while i <= n and is_digit(string.sub(t, i, i))
        i += 1
  if i <= n
    return nil, "syntax"
  v = tonumber(string.sub(t, start, i - 1))
  if v == nil
    return nil, "syntax"
  v = v * sign + 0.0
  if v != v or v == math.huge or v == -math.huge
    return nil, "overflow"
  return v, nil

apply_directive = (line, state) ->
  body = trim(string.sub(line, 2))
  if body == "deg"
    state.deg = true
    return true, nil
  elseif body == "rad"
    state.deg = false
    return true, nil
  elseif string.sub(body, 1, 3) == "ans" and (#body == 3 or is_space(string.sub(body, 4, 4)))
    rest = trim(string.sub(body, 4))
    if rest == ""
      return false, "syntax"
    v, err = parse_number_string(rest)
    if v == nil
      return false, err or "syntax"
    state.ans = v
    return true, nil
  return false, "syntax"

process_input = (input, state) ->
  trimmed = trim(input)
  if string.sub(trimmed, 1, 1) == "#"
    ok, err = apply_directive(trimmed, state)
    if ok
      return "directive", nil, nil
    return "error", nil, err
  fn = ->
    evaluate_expression(input, state)
  ok, res = pcall(fn)
  if ok
    state.ans = res
    return "value", res, nil
  if type(res) == "table" and res.__calc_error != nil
    return "error", nil, res.__calc_error
  return "error", nil, "syntax"

format_number = (x) ->
  if x == 0
    return "0"
  return string.format("%.15g", x)

report_cli_error = (kind) ->
  io.stderr\write("Error: " .. kind .. "\n")
  os.exit(1)

main = ->
  state = {deg: false, ans: 0.0}
  args = {}
  if arg != nil
    idx = 1
    while idx <= #arg
      table.insert(args, arg[idx])
      idx += 1
  expr = nil
  i = 1
  while i <= #args
    a = args[i]
    if a == "--deg"
      state.deg = true
      i += 1
    elseif a == "--ans"
      if i + 1 > #args
        report_cli_error("syntax")
      v, err = parse_number_string(args[i + 1])
      if v == nil
        report_cli_error(err or "syntax")
      state.ans = v
      i += 2
    elseif string.sub(a, 1, 6) == "--ans="
      v, err = parse_number_string(string.sub(a, 7))
      if v == nil
        report_cli_error(err or "syntax")
      state.ans = v
      i += 1
    else
      if expr != nil
        report_cli_error("syntax")
      expr = a
      i += 1
  if expr != nil
    kind, value, err = process_input(expr, state)
    if kind == "directive"
      os.exit(0)
    elseif kind == "value"
      print(format_number(value))
      os.exit(0)
    else
      report_cli_error(err)
  else
    while true
      line = io.read("l")
      if line == nil
        break
      trimmed = trim(line)
      if trimmed == ""
        break
      kind, value, err = process_input(line, state)
      if kind == "value"
        print(format_number(value))
      elseif kind == "error"
        print("Error: " .. err)
    os.exit(0)

main()