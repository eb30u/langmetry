-- calc.tl - independent scientific calculator (Teal for Lua 5.4)

local record Token
  kind: string
  text: string
  value: number
end

local record Node
  kind: string
  num: number
  name: string
  args: {Node}
end

local record State
  err: string
  ans: number
  deg: boolean
  toks: {Token}
  pos: integer
end

local ERR_SYNTAX: string = "syntax"
local ERR_DIVZERO: string = "division by zero"
local ERR_DOMAIN: string = "domain"
local ERR_OVERFLOW: string = "overflow"

local PI: number = math.pi
local TAU: number = 2.0 * math.pi
local EULER: number = math.exp(1.0)
local PHI: number = (1.0 + math.sqrt(5.0)) * 0.5
local LN2: number = math.log(2.0)
local LN10: number = math.log(10.0)
local RAD_PER_DEG: number = math.pi / 180.0
local DEG_PER_RAD: number = 180.0 / math.pi

local function is_digit(c: number): boolean
  return c >= 48 and c <= 57
end

local function is_alpha(c: number): boolean
  return (c >= 65 and c <= 90) or (c >= 97 and c <= 122) or c == 95
end

local function is_alnum(c: number): boolean
  return is_alpha(c) or is_digit(c)
end

local function is_space(c: number): boolean
  return c == 32 or c == 9 or c == 10 or c == 11 or c == 12 or c == 13
end

local function code_at(s: string, i: integer): number
  if i < 1 or i > #s then
    return -1
  end
  local b: number | nil = string.byte(s, i)
  if b ~= nil then
    return b
  end
  return -1
end

local function trim_ascii(s: string): string
  local n = #s
  local i = 1
  while i <= n and is_space(code_at(s, i)) do
    i = i + 1
  end
  local j = n
  while j >= i and is_space(code_at(s, j)) do
    j = j - 1
  end
  if j < i then
    return ""
  end
  return string.sub(s, i, j)
end

local function is_const_name(name: string): boolean
  return name == "pi" or name == "e" or name == "tau" or name == "phi" or name == "ans"
end

local function is_function_name(name: string): boolean
  return name == "sqrt" or name == "cbrt" or name == "abs" or name == "ln" or name == "log" or name == "log2" or name == "exp" or name == "sin" or name == "cos" or name == "tan" or name == "asin" or name == "acos" or name == "atan" or name == "sinh" or name == "cosh" or name == "tanh" or name == "asinh" or name == "acosh" or name == "atanh" or name == "floor" or name == "ceil" or name == "round"
end

local function new_node(kind: string): Node
  local args: {Node} = {}
  local node: Node = { kind = kind, num = 0.0, name = "", args = args }
  return node
end

local function num_node(v: number): Node
  local node = new_node("num")
  node.num = v
  return node
end

local function const_node(name: string): Node
  local node = new_node("const")
  node.name = name
  return node
end

local function unary_node(op: string, a: Node): Node
  local node = new_node("unary")
  node.name = op
  local args: {Node} = { a }
  node.args = args
  return node
end

local function tokenize(s: string, st: State): {Token}
  local toks: {Token} = {}
  local n = #s
  local i = 1
  while i <= n do
    local c = code_at(s, i)
    if is_space(c) then
      i = i + 1
    elseif is_digit(c) or (c == 46 and is_digit(code_at(s, i + 1))) then
      local start = i
      while is_digit(code_at(s, i)) do
        i = i + 1
      end
      if code_at(s, i) == 46 then
        i = i + 1
        while is_digit(code_at(s, i)) do
          i = i + 1
        end
      end
      local ec = code_at(s, i)
      if ec == 101 or ec == 69 then
        local j = i + 1
        local sc = code_at(s, j)
        if sc == 43 or sc == 45 then
          j = j + 1
        end
        if is_digit(code_at(s, j)) then
          i = j
          while is_digit(code_at(s, i)) do
            i = i + 1
          end
        end
      end
      local text = string.sub(s, start, i - 1)
      local v = tonumber(text)
      local numval = 0.0
      if v ~= nil then
        numval = v * 1.0
      else
        numval = math.huge
      end
      local tok: Token = { kind = "num", text = text, value = numval }
      toks[#toks + 1] = tok
    elseif is_alpha(c) then
      local start = i
      while is_alnum(code_at(s, i)) do
        i = i + 1
      end
      local text = string.sub(s, start, i - 1)
      local kind = "name"
      if text == "mod" then
        kind = "op"
      end
      local tok: Token = { kind = kind, text = text, value = 0.0 }
      toks[#toks + 1] = tok
    elseif c == 43 or c == 45 or c == 42 or c == 47 or c == 94 or c == 33 or c == 37 or c == 40 or c == 41 then
      local text = string.sub(s, i, i)
      local tok: Token = { kind = "op", text = text, value = 0.0 }
      toks[#toks + 1] = tok
      i = i + 1
    else
      st.err = ERR_SYNTAX
      return toks
    end
  end
  local eof: Token = { kind = "eof", text = "", value = 0.0 }
  toks[#toks + 1] = eof
  return toks
end

local function peek(st: State): Token
  return st.toks[st.pos]
end

local function advance(st: State): Token
  local t = st.toks[st.pos]
  st.pos = st.pos + 1
  return t
end

local function parse_bp(st: State, min_bp: number): Node
  local t = peek(st)
  local left: Node = num_node(0.0)
  if t.kind == "num" then
    advance(st)
    left = num_node(t.value)
  elseif t.kind == "name" then
    local name = t.text
    if is_function_name(name) then
      advance(st)
      local lp = peek(st)
      if not (lp.kind == "op" and lp.text == "(") then
        st.err = ERR_SYNTAX
        return left
      end
      advance(st)
      local operand = parse_bp(st, 0)
      if st.err ~= "" then
        return left
      end
      local rp = peek(st)
      if not (rp.kind == "op" and rp.text == ")") then
        st.err = ERR_SYNTAX
        return left
      end
      advance(st)
      local call = new_node("call")
      call.name = name
      local args: {Node} = { operand }
      call.args = args
      left = call
    elseif is_const_name(name) then
      advance(st)
      left = const_node(name)
    else
      st.err = ERR_SYNTAX
      return left
    end
  elseif t.kind == "op" and (t.text == "+" or t.text == "-") then
    advance(st)
    local operand = parse_bp(st, 3)
    if st.err ~= "" then
      return left
    end
    left = unary_node(t.text, operand)
  elseif t.kind == "op" and t.text == "(" then
    advance(st)
    left = parse_bp(st, 0)
    if st.err ~= "" then
      return left
    end
    local rp = peek(st)
    if not (rp.kind == "op" and rp.text == ")") then
      st.err = ERR_SYNTAX
      return left
    end
    advance(st)
  else
    st.err = ERR_SYNTAX
    return left
  end

  while true do
    local nt = peek(st)
    local lbp = 0
    local rbp = 0
    local op = ""
    local implicit = false
    if nt.kind == "op" and (nt.text == "!" or nt.text == "%") then
      lbp = 5
      op = nt.text
    elseif nt.kind == "op" and (nt.text == "+" or nt.text == "-") then
      lbp = 1
      rbp = 1
      op = nt.text
    elseif nt.kind == "op" and (nt.text == "*" or nt.text == "/") then
      lbp = 2
      rbp = 2
      op = nt.text
    elseif nt.kind == "op" and nt.text == "mod" then
      lbp = 2
      rbp = 2
      op = "mod"
    elseif nt.kind == "op" and nt.text == "^" then
      lbp = 4
      rbp = 3
      op = "^"
    elseif nt.kind == "op" and nt.text == "(" then
      lbp = 2
      rbp = 2
      op = "*"
      implicit = true
    elseif nt.kind == "name" then
      lbp = 2
      rbp = 2
      op = "*"
      implicit = true
    else
      break
    end
    if lbp <= min_bp then
      break
    end
    if not implicit then
      advance(st)
    end
    if lbp == 5 then
      local p = new_node("postfix")
      p.name = op
      local args: {Node} = { left }
      p.args = args
      left = p
    else
      local right = parse_bp(st, rbp)
      if st.err ~= "" then
        return left
      end
      local b = new_node("binary")
      b.name = op
      local args: {Node} = { left, right }
      b.args = args
      left = b
    end
  end
  return left
end

local function finite_or(x: number, st: State): number
  if x ~= x then
    st.err = ERR_OVERFLOW
    return 0.0
  end
  if x == math.huge or x == -math.huge then
    st.err = ERR_OVERFLOW
    return 0.0
  end
  return x
end

local function log1p(y: number): number
  if math.abs(y) < 0.0001 then
    return y * (1.0 - y * (0.5 - y * (1.0 / 3.0 - y * (0.25 - y * (0.2 - y / 6.0)))))
  end
  return math.log(1.0 + y)
end

local function cbrt_fn(x: number): number
  if x == 0.0 then
    return x
  end
  local neg = x < 0.0
  local ax = math.abs(x)
  local r = ax ^ (1.0 / 3.0)
  r = (2.0 * r + ax / (r * r)) / 3.0
  r = (2.0 * r + ax / (r * r)) / 3.0
  r = (2.0 * r + ax / (r * r)) / 3.0
  if neg then
    return -r
  end
  return r
end

local function sinh_fn(x: number): number
  if math.abs(x) < 0.001 then
    local x2 = x * x
    return x * (1.0 + x2 * (1.0 / 6.0 + x2 * (1.0 / 120.0 + x2 / 5040.0)))
  end
  if math.abs(x) > 700.0 then
    local half = math.exp(math.abs(x) - LN2)
    return x < 0.0 and -half or half
  end
  return (math.exp(x) - math.exp(-x)) * 0.5
end

local function cosh_fn(x: number): number
  local ax = math.abs(x)
  if ax < 0.001 then
    local x2 = x * x
    return 1.0 + x2 * (0.5 + x2 * (1.0 / 24.0 + x2 / 720.0))
  end
  if ax > 700.0 then
    return math.exp(ax - LN2)
  end
  return (math.exp(ax) + math.exp(-ax)) * 0.5
end

local function tanh_fn(x: number): number
  if x > 20.0 then
    return 1.0
  end
  if x < -20.0 then
    return -1.0
  end
  if math.abs(x) < 0.001 then
    local x2 = x * x
    return x * (1.0 - x2 * (1.0 / 3.0 - x2 * (2.0 / 15.0 - x2 * (17.0 / 315.0))))
  end
  local e2 = math.exp(2.0 * x)
  return (e2 - 1.0) / (e2 + 1.0)
end

local function asinh_fn(x: number): number
  if x == 0.0 then
    return 0.0
  end
  local neg = x < 0.0
  local ax = math.abs(x)
  local r = 0.0
  if ax > 100000000.0 then
    r = math.log(ax) + LN2
  else
    r = log1p(ax + ax * ax / (math.sqrt(ax * ax + 1.0) + 1.0))
  end
  if neg then
    return -r
  end
  return r
end

local function acosh_fn(x: number): number
  if x > 100000000.0 then
    return math.log(x) + LN2
  end
  local t = x - 1.0
  return log1p(t + math.sqrt(t * (x + 1.0)))
end

local function atanh_fn(x: number): number
  return 0.5 * (log1p(x) - log1p(-x))
end

local function round_half_away(x: number): number
  local neg = x < 0.0
  local ax = math.abs(x)
  local f = math.floor(ax) * 1.0
  if ax - f >= 0.5 then
    f = f + 1.0
  end
  if neg then
    return -f
  end
  return f
end

local function eval_node(n: Node, st: State): number
  local kind = n.kind
  if kind == "num" then
    if n.num ~= n.num or n.num == math.huge or n.num == -math.huge then
      st.err = ERR_OVERFLOW
      return 0.0
    end
    return n.num
  elseif kind == "const" then
    if n.name == "pi" then
      return PI
    elseif n.name == "e" then
      return EULER
    elseif n.name == "tau" then
      return TAU
    elseif n.name == "phi" then
      return PHI
    elseif n.name == "ans" then
      return st.ans
    end
    st.err = ERR_SYNTAX
    return 0.0
  elseif kind == "unary" then
    local a = eval_node(n.args[1], st)
    if st.err ~= "" then
      return 0.0
    end
    if n.name == "-" then
      return -a
    end
    return a
  elseif kind == "postfix" then
    local a = eval_node(n.args[1], st)
    if st.err ~= "" then
      return 0.0
    end
    if n.name == "%" then
      return a / 100.0
    end
    if a < 0.0 or a ~= math.floor(a) then
      st.err = ERR_DOMAIN
      return 0.0
    end
    if a > 170.0 then
      st.err = ERR_OVERFLOW
      return 0.0
    end
    local r = 1.0
    local k = 2.0
    while k <= a do
      r = r * k
      k = k + 1.0
    end
    return r
  elseif kind == "binary" then
    local a = eval_node(n.args[1], st)
    if st.err ~= "" then
      return 0.0
    end
    local b = eval_node(n.args[2], st)
    if st.err ~= "" then
      return 0.0
    end
    local op = n.name
    if op == "+" then
      return finite_or(a + b, st)
    elseif op == "-" then
      return finite_or(a - b, st)
    elseif op == "*" then
      return finite_or(a * b, st)
    elseif op == "/" then
      if b == 0.0 then
        st.err = ERR_DIVZERO
        return 0.0
      end
      return finite_or(a / b, st)
    elseif op == "mod" then
      if b == 0.0 then
        st.err = ERR_DIVZERO
        return 0.0
      end
      return finite_or(math.fmod(a, b), st)
    elseif op == "^" then
      if a == 0.0 and b < 0.0 then
        st.err = ERR_DOMAIN
        return 0.0
      end
      if a < 0.0 and b ~= math.floor(b) then
        st.err = ERR_DOMAIN
        return 0.0
      end
      local r = a ^ b
      if r ~= r then
        st.err = ERR_DOMAIN
        return 0.0
      end
      return finite_or(r, st)
    end
    st.err = ERR_SYNTAX
    return 0.0
  elseif kind == "call" then
    local a = eval_node(n.args[1], st)
    if st.err ~= "" then
      return 0.0
    end
    local fn = n.name
    if fn == "sqrt" then
      if a < 0.0 then
        st.err = ERR_DOMAIN
        return 0.0
      end
      return finite_or(math.sqrt(a), st)
    elseif fn == "cbrt" then
      return finite_or(cbrt_fn(a), st)
    elseif fn == "abs" then
      return math.abs(a)
    elseif fn == "ln" then
      if a <= 0.0 then
        st.err = ERR_DOMAIN
        return 0.0
      end
      return finite_or(math.log(a), st)
    elseif fn == "log" then
      if a <= 0.0 then
        st.err = ERR_DOMAIN
        return 0.0
      end
      return finite_or(math.log(a) / LN10, st)
    elseif fn == "log2" then
      if a <= 0.0 then
        st.err = ERR_DOMAIN
        return 0.0
      end
      return finite_or(math.log(a) / LN2, st)
    elseif fn == "exp" then
      return finite_or(math.exp(a), st)
    elseif fn == "sin" then
      local x = a
      if st.deg then
        x = x * RAD_PER_DEG
      end
      return finite_or(math.sin(x), st)
    elseif fn == "cos" then
      local x = a
      if st.deg then
        x = x * RAD_PER_DEG
      end
      return finite_or(math.cos(x), st)
    elseif fn == "tan" then
      local x = a
      if st.deg then
        x = x * RAD_PER_DEG
      end
      return finite_or(math.tan(x), st)
    elseif fn == "asin" then
      if a < -1.0 or a > 1.0 then
        st.err = ERR_DOMAIN
        return 0.0
      end
      local r = math.asin(a)
      if st.deg then
        r = r * DEG_PER_RAD
      end
      return finite_or(r, st)
    elseif fn == "acos" then
      if a < -1.0 or a > 1.0 then
        st.err = ERR_DOMAIN
        return 0.0
      end
      local r = math.acos(a)
      if st.deg then
        r = r * DEG_PER_RAD
      end
      return finite_or(r, st)
    elseif fn == "atan" then
      local r = math.atan(a)
      if st.deg then
        r = r * DEG_PER_RAD
      end
      return finite_or(r, st)
    elseif fn == "sinh" then
      return finite_or(sinh_fn(a), st)
    elseif fn == "cosh" then
      return finite_or(cosh_fn(a), st)
    elseif fn == "tanh" then
      return finite_or(tanh_fn(a), st)
    elseif fn == "asinh" then
      return finite_or(asinh_fn(a), st)
    elseif fn == "acosh" then
      if a < 1.0 then
        st.err = ERR_DOMAIN
        return 0.0
      end
      return finite_or(acosh_fn(a), st)
    elseif fn == "atanh" then
      if a <= -1.0 or a >= 1.0 then
        st.err = ERR_DOMAIN
        return 0.0
      end
      return finite_or(atanh_fn(a), st)
    elseif fn == "floor" then
      return math.floor(a) * 1.0
    elseif fn == "ceil" then
      return math.ceil(a) * 1.0
    elseif fn == "round" then
      return round_half_away(a)
    end
    st.err = ERR_SYNTAX
    return 0.0
  end
  st.err = ERR_SYNTAX
  return 0.0
end

local function evaluate_text(text: string, st: State): number
  st.err = ""
  local toks = tokenize(text, st)
  if st.err ~= "" then
    return 0.0
  end
  st.toks = toks
  st.pos = 1
  local node = parse_bp(st, 0)
  if st.err ~= "" then
    return 0.0
  end
  local t = peek(st)
  if t.kind ~= "eof" then
    st.err = ERR_SYNTAX
    return 0.0
  end
  local v = eval_node(node, st)
  if st.err ~= "" then
    return 0.0
  end
  if v ~= v or v == math.huge or v == -math.huge then
    st.err = ERR_OVERFLOW
    return 0.0
  end
  return v
end

local function parse_number_literal(s: string, st: State): number
  local n = #s
  local i = 1
  while i <= n and is_space(code_at(s, i)) do
    i = i + 1
  end
  local start = i
  local c = code_at(s, i)
  if c == 43 or c == 45 then
    i = i + 1
  end
  local digits = 0
  while is_digit(code_at(s, i)) do
    i = i + 1
    digits = digits + 1
  end
  if code_at(s, i) == 46 then
    i = i + 1
    while is_digit(code_at(s, i)) do
      i = i + 1
      digits = digits + 1
    end
  end
  if digits == 0 then
    st.err = ERR_SYNTAX
    return 0.0
  end
  local ec = code_at(s, i)
  if ec == 101 or ec == 69 then
    local j = i + 1
    local sc = code_at(s, j)
    if sc == 43 or sc == 45 then
      j = j + 1
    end
    if not is_digit(code_at(s, j)) then
      st.err = ERR_SYNTAX
      return 0.0
    end
    i = j
    while is_digit(code_at(s, i)) do
      i = i + 1
    end
  end
  local stop = i
  while i <= n and is_space(code_at(s, i)) do
    i = i + 1
  end
  if i <= n then
    st.err = ERR_SYNTAX
    return 0.0
  end
  local text = string.sub(s, start, stop - 1)
  local v = tonumber(text)
  if v ~= nil then
    local fv = v * 1.0
    if fv ~= fv or fv == math.huge or fv == -math.huge then
      st.err = ERR_OVERFLOW
      return 0.0
    end
    return fv
  end
  st.err = ERR_OVERFLOW
  return 0.0
end

local function format_number(x: number): string
  if x == 0.0 then
    return "0"
  end
  return string.format("%.17g", x)
end

local function handle_directive(trimmed: string, st: State)
  local n = #trimmed
  local i = 2
  while i <= n and not is_space(code_at(trimmed, i)) do
    i = i + 1
  end
  local word = string.sub(trimmed, 2, i - 1)
  local rest = trim_ascii(string.sub(trimmed, i, n))
  if word == "deg" and rest == "" then
    st.deg = true
  elseif word == "rad" and rest == "" then
    st.deg = false
  elseif word == "ans" then
    st.err = ""
    local v = parse_number_literal(rest, st)
    if st.err == "" then
      st.ans = v
    end
    st.err = ""
  end
end

local function handle_line(trimmed: string, st: State)
  if string.sub(trimmed, 1, 1) == "#" then
    handle_directive(trimmed, st)
    return
  end
  local v = evaluate_text(trimmed, st)
  if st.err ~= "" then
    print("Error: " .. st.err)
  else
    print(format_number(v))
    st.ans = v
  end
end

local function main()
  local st: State = { err = "", ans = 0.0, deg = false, toks = {}, pos = 1 }
  local argc = #arg
  local expr: string | nil = nil
  local i = 1
  while i <= argc do
    local a = arg[i]
    if a == "--deg" then
      st.deg = true
      i = i + 1
    elseif a == "--ans" then
      if i + 1 > argc then
        io.stderr:write("Error: " .. ERR_SYNTAX .. "\n")
        os.exit(1)
      end
      st.err = ""
      local v = parse_number_literal(arg[i + 1], st)
      if st.err ~= "" then
        io.stderr:write("Error: " .. st.err .. "\n")
        os.exit(1)
      end
      st.ans = v
      i = i + 2
    else
      if expr ~= nil then
        io.stderr:write("Error: " .. ERR_SYNTAX .. "\n")
        os.exit(1)
      end
      expr = a
      i = i + 1
    end
  end
  if expr ~= nil then
    local v = evaluate_text(expr, st)
    if st.err ~= "" then
      io.stderr:write("Error: " .. st.err .. "\n")
      os.exit(1)
    end
    print(format_number(v))
    os.exit(0)
  end
  while true do
    local line: string | nil = io.read("l")
    if line ~= nil then
      local trimmed = trim_ascii(line)
      if trimmed == "" then
        break
      end
      handle_line(trimmed, st)
      io.flush()
    else
      break
    end
  end
  os.exit(0)
end

main()
