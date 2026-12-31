-- Polycalc expression evaluator for Lua 5.4 (standard library only).
--
-- Usage:
--   lua calc.lua [--deg|--rad] [--ans <number>] <expression>
--   lua calc.lua [--deg|--rad] [--ans <number>]        (stdin mode)

local math_huge = math.huge
local LN2 = math.log(2)
local DEG_TO_RAD = math.pi / 180
local RAD_TO_DEG = 180 / math.pi

local USAGE = "Usage: lua calc.lua [--deg|--rad] [--ans <number>] [expression]"

local CONSTANTS = {
  pi = math.pi,
  e = math.exp(1),
  tau = 2 * math.pi,
  phi = (1 + math.sqrt(5)) / 2,
}

local CONSTANT_NAMES = {
  pi = true,
  e = true,
  tau = true,
  phi = true,
  ans = true,
}

local FUNCTION_NAMES = {
  sqrt = true,
  cbrt = true,
  abs = true,
  ln = true,
  log = true,
  log2 = true,
  exp = true,
  sin = true,
  cos = true,
  tan = true,
  asin = true,
  acos = true,
  atan = true,
  sinh = true,
  cosh = true,
  tanh = true,
  asinh = true,
  acosh = true,
  atanh = true,
  floor = true,
  ceil = true,
  round = true,
}

-- ---------------------------------------------------------------------------
-- Errors and numeric helpers
-- ---------------------------------------------------------------------------

local function raise_error(kind)
  error({ kind = kind }, 0)
end

local function syntax_error()
  raise_error("syntax")
end

local function is_finite(value)
  return value == value and value ~= math_huge and value ~= -math_huge
end

local function check_finite(value)
  if not is_finite(value) then
    raise_error("overflow")
  end
  if value == 0 then
    return 0.0
  end
  return value + 0.0
end

local function error_kind(err)
  if type(err) == "table" and type(err.kind) == "string" then
    return err.kind
  end
  return "syntax"
end

-- ---------------------------------------------------------------------------
-- Tokenizer
-- ---------------------------------------------------------------------------

local function is_digit(byte)
  return byte ~= nil and byte >= 48 and byte <= 57
end

local function is_alpha(byte)
  return byte ~= nil
    and ((byte >= 65 and byte <= 90)
      or (byte >= 97 and byte <= 122)
      or byte == 95)
end

local function is_alphanumeric(byte)
  return is_digit(byte) or is_alpha(byte)
end

local function tokenize(source)
  local tokens = {}
  local count = 0
  local i = 1
  local length = #source

  local function add(token)
    count = count + 1
    tokens[count] = token
  end

  while i <= length do
    local byte = string.byte(source, i)

    if byte == 32 or byte == 9 or byte == 10 or byte == 13 or byte == 11 or byte == 12 then
      i = i + 1
    elseif (byte >= 48 and byte <= 57) or byte == 46 then
      local start = i
      local has_digits = false

      while i <= length and is_digit(string.byte(source, i)) do
        i = i + 1
        has_digits = true
      end

      if i <= length and string.byte(source, i) == 46 then
        i = i + 1
        while i <= length and is_digit(string.byte(source, i)) do
          i = i + 1
          has_digits = true
        end
      end

      if not has_digits then
        syntax_error()
      end

      -- An exponent starts only when e/E is followed by an optional sign and
      -- at least one digit. Otherwise the number ends before e/E.
      if i <= length then
        local marker = string.byte(source, i)
        if marker == 101 or marker == 69 then
          local j = i + 1
          local next_byte = j <= length and string.byte(source, j) or nil
          if next_byte == 43 or next_byte == 45 then
            j = j + 1
            next_byte = j <= length and string.byte(source, j) or nil
          end
          if is_digit(next_byte) then
            i = j
            while i <= length and is_digit(string.byte(source, i)) do
              i = i + 1
            end
          end
        end
      end

      local text = string.sub(source, start, i - 1)
      if string.sub(text, 1, 1) == "." then
        text = "0" .. text
      end
      text = string.gsub(text, "%.([eE])", ".0%1")
      if string.sub(text, -1) == "." then
        text = text .. "0"
      end

      local value = tonumber(text)
      if value == nil then
        syntax_error()
      end
      if not is_finite(value) then
        raise_error("overflow")
      end
      add({ kind = "number", value = value + 0.0 })
    elseif is_alpha(byte) then
      local start = i
      while i <= length and is_alphanumeric(string.byte(source, i)) do
        i = i + 1
      end
      local name = string.sub(source, start, i - 1)
      if name == "mod" then
        add({ kind = "op", value = "mod" })
      elseif FUNCTION_NAMES[name] then
        add({ kind = "ident", value = name, category = "function" })
      elseif CONSTANT_NAMES[name] then
        add({ kind = "ident", value = name, category = "constant" })
      else
        syntax_error()
      end
    else
      local char = string.sub(source, i, i)
      if char == "+" or char == "-" or char == "*" or char == "/" or char == "^" then
        add({ kind = "op", value = char })
        i = i + 1
      elseif char == "(" then
        add({ kind = "lparen" })
        i = i + 1
      elseif char == ")" then
        add({ kind = "rparen" })
        i = i + 1
      elseif char == "!" then
        add({ kind = "bang" })
        i = i + 1
      elseif char == "%" then
        add({ kind = "percent" })
        i = i + 1
      else
        syntax_error()
      end
    end
  end

  add({ kind = "eof" })
  return tokens
end

-- ---------------------------------------------------------------------------
-- Parser
-- ---------------------------------------------------------------------------

local Parser = {}
Parser.__index = Parser

function Parser.new(tokens)
  return setmetatable({ tokens = tokens, pos = 1 }, Parser)
end

function Parser:peek()
  return self.tokens[self.pos]
end

function Parser:advance()
  local token = self.tokens[self.pos]
  self.pos = self.pos + 1
  return token
end

function Parser:parse_primary()
  local token = self:peek()

  if token.kind == "number" then
    self:advance()
    return { kind = "number", value = token.value }
  elseif token.kind == "ident" then
    self:advance()
    if token.category == "function" then
      if self:peek().kind ~= "lparen" then
        syntax_error()
      end
      self:advance()
      local argument = self:parse_add()
      if self:peek().kind ~= "rparen" then
        syntax_error()
      end
      self:advance()
      return { kind = "call", name = token.value, arg = argument }
    end
    return { kind = "constant", name = token.value }
  elseif token.kind == "lparen" then
    self:advance()
    local expression = self:parse_add()
    if self:peek().kind ~= "rparen" then
      syntax_error()
    end
    self:advance()
    return expression
  end

  syntax_error()
end

function Parser:parse_postfix()
  local node = self:parse_primary()
  while true do
    local token = self:peek()
    if token.kind == "bang" then
      self:advance()
      node = { kind = "postfix", op = "!", operand = node }
    elseif token.kind == "percent" then
      self:advance()
      node = { kind = "postfix", op = "%", operand = node }
    else
      break
    end
  end
  return node
end

function Parser:parse_power()
  local base = self:parse_postfix()
  local token = self:peek()
  if token.kind == "op" and token.value == "^" then
    self:advance()
    local exponent = self:parse_unary()
    return { kind = "binary", op = "^", left = base, right = exponent }
  end
  return base
end

function Parser:parse_unary()
  local token = self:peek()
  if token.kind == "op" and (token.value == "+" or token.value == "-") then
    self:advance()
    local operand = self:parse_unary()
    return { kind = "unary", op = token.value, operand = operand }
  end
  return self:parse_power()
end

function Parser:parse_mul()
  local left = self:parse_unary()
  while true do
    local token = self:peek()
    if token.kind == "op"
      and (token.value == "*" or token.value == "/" or token.value == "mod")
    then
      self:advance()
      local right = self:parse_unary()
      left = { kind = "binary", op = token.value, left = left, right = right }
    elseif token.kind == "lparen" or token.kind == "ident" then
      -- Implicit multiplication: number/constant/paren followed by a
      -- constant, function, or opening parenthesis.
      local right = self:parse_unary()
      left = { kind = "binary", op = "*", left = left, right = right }
    else
      break
    end
  end
  return left
end

function Parser:parse_add()
  local left = self:parse_mul()
  while true do
    local token = self:peek()
    if token.kind == "op" and (token.value == "+" or token.value == "-") then
      self:advance()
      local right = self:parse_mul()
      left = { kind = "binary", op = token.value, left = left, right = right }
    else
      break
    end
  end
  return left
end

function Parser:parse()
  local node = self:parse_add()
  if self:peek().kind ~= "eof" then
    syntax_error()
  end
  return node
end

-- ---------------------------------------------------------------------------
-- Functions and operators
-- ---------------------------------------------------------------------------

local function cbrt(value)
  if value == 0 then
    return 0.0
  end
  local sign = 1
  local magnitude = value
  if value < 0 then
    sign = -1
    magnitude = -value
  end
  local root = magnitude ^ (1 / 3)
  -- One Newton step improves accuracy for exact cubes.
  root = root - (root * root * root - magnitude) / (3 * root * root)
  return sign * root
end

local function sinh(value)
  if value == 0 then
    return 0.0
  end
  if math.abs(value) < 1e-5 then
    return value + value * value * value / 6
  end
  return (math.exp(value) - math.exp(-value)) / 2
end

local function cosh(value)
  if value == 0 then
    return 1.0
  end
  if math.abs(value) < 1e-5 then
    return 1 + value * value / 2
  end
  return (math.exp(value) + math.exp(-value)) / 2
end

local function tanh(value)
  if value == 0 then
    return 0.0
  end
  local magnitude = math.abs(value)
  if magnitude > 20 then
    return value > 0 and 1.0 or -1.0
  end
  if magnitude < 1e-5 then
    return value - value * value * value / 3
  end
  local e2x = math.exp(2 * value)
  return (e2x - 1) / (e2x + 1)
end

local function asinh(value)
  if value == 0 then
    return 0.0
  end
  local sign = 1
  local magnitude = value
  if value < 0 then
    sign = -1
    magnitude = -value
  end
  if magnitude < 1e-5 then
    return value - value * value * value / 6
  end
  if magnitude > 1e150 then
    return sign * (math.log(magnitude) + LN2)
  end
  return sign * math.log(magnitude + math.sqrt(magnitude * magnitude + 1))
end

local function acosh(value)
  if value < 1 then
    raise_error("domain")
  end
  if value == 1 then
    return 0.0
  end
  if value > 1e150 then
    return math.log(value) + LN2
  end
  local radicand = value * value - 1
  if radicand < 0 then
    radicand = 0
  end
  return math.log(value + math.sqrt(radicand))
end

local function atanh(value)
  if value <= -1 or value >= 1 then
    raise_error("domain")
  end
  if value == 0 then
    return 0.0
  end
  if math.abs(value) < 1e-5 then
    return value + value * value * value / 3
  end
  return 0.5 * math.log((1 + value) / (1 - value))
end

local function factorial(value)
  if value < 0 or value ~= math.floor(value) then
    raise_error("domain")
  end
  if value > 170 then
    raise_error("overflow")
  end
  local result = 1.0
  local limit = math.tointeger(value)
  for i = 2, limit do
    result = result * i
  end
  return check_finite(result)
end

local function apply_binary(operator, left, right)
  if operator == "+" then
    return check_finite(left + right)
  elseif operator == "-" then
    return check_finite(left - right)
  elseif operator == "*" then
    return check_finite(left * right)
  elseif operator == "/" then
    if right == 0 then
      raise_error("division by zero")
    end
    return check_finite(left / right)
  elseif operator == "mod" then
    if right == 0 then
      raise_error("division by zero")
    end
    return check_finite(math.fmod(left, right))
  elseif operator == "^" then
    if left == 0 then
      if right == 0 then
        return 1.0
      end
      if right < 0 then
        raise_error("domain")
      end
    elseif left < 0 and right ~= math.floor(right) then
      raise_error("domain")
    end
    return check_finite(left ^ right)
  end
  syntax_error()
end

local function apply_unary(operator, value)
  if operator == "-" then
    return check_finite(-value)
  end
  return check_finite(value)
end

local function apply_function(name, value, state)
  local result

  if name == "sqrt" then
    if value < 0 then
      raise_error("domain")
    end
    result = math.sqrt(value)
  elseif name == "cbrt" then
    result = cbrt(value)
  elseif name == "abs" then
    result = math.abs(value)
  elseif name == "ln" then
    if value <= 0 then
      raise_error("domain")
    end
    result = math.log(value)
  elseif name == "log" then
    if value <= 0 then
      raise_error("domain")
    end
    result = math.log(value, 10)
  elseif name == "log2" then
    if value <= 0 then
      raise_error("domain")
    end
    result = math.log(value, 2)
  elseif name == "exp" then
    result = math.exp(value)
  elseif name == "sin" then
    if state.angle == "deg" then
      value = value * DEG_TO_RAD
    end
    result = math.sin(value)
  elseif name == "cos" then
    if state.angle == "deg" then
      value = value * DEG_TO_RAD
    end
    result = math.cos(value)
  elseif name == "tan" then
    if state.angle == "deg" then
      value = value * DEG_TO_RAD
    end
    result = math.tan(value)
  elseif name == "asin" then
    if value < -1 or value > 1 then
      raise_error("domain")
    end
    result = math.asin(value)
    if state.angle == "deg" then
      result = result * RAD_TO_DEG
    end
  elseif name == "acos" then
    if value < -1 or value > 1 then
      raise_error("domain")
    end
    result = math.acos(value)
    if state.angle == "deg" then
      result = result * RAD_TO_DEG
    end
  elseif name == "atan" then
    result = math.atan(value)
    if state.angle == "deg" then
      result = result * RAD_TO_DEG
    end
  elseif name == "sinh" then
    result = sinh(value)
  elseif name == "cosh" then
    result = cosh(value)
  elseif name == "tanh" then
    result = tanh(value)
  elseif name == "asinh" then
    result = asinh(value)
  elseif name == "acosh" then
    result = acosh(value)
  elseif name == "atanh" then
    result = atanh(value)
  elseif name == "floor" then
    result = math.floor(value)
  elseif name == "ceil" then
    result = math.ceil(value)
  elseif name == "round" then
    local sign = value < 0 and -1 or 1
    local magnitude = math.abs(value)
    local whole = math.floor(magnitude)
    if magnitude - whole >= 0.5 then
      whole = whole + 1
    end
    result = sign * whole
  else
    syntax_error()
  end

  return check_finite(result)
end

-- ---------------------------------------------------------------------------
-- Evaluator
-- ---------------------------------------------------------------------------

local function evaluate_node(node, state)
  local kind = node.kind

  if kind == "number" then
    return node.value
  elseif kind == "constant" then
    if node.name == "ans" then
      return state.ans + 0.0
    end
    return CONSTANTS[node.name]
  elseif kind == "unary" then
    local value = evaluate_node(node.operand, state)
    return apply_unary(node.op, value)
  elseif kind == "binary" then
    local left = evaluate_node(node.left, state)
    local right = evaluate_node(node.right, state)
    return apply_binary(node.op, left, right)
  elseif kind == "postfix" then
    local value = evaluate_node(node.operand, state)
    if node.op == "!" then
      return factorial(value)
    end
    return check_finite(value / 100)
  elseif kind == "call" then
    local argument = evaluate_node(node.arg, state)
    return apply_function(node.name, argument, state)
  end

  syntax_error()
end

local function evaluate_expression(expression, angle_mode, ans)
  local tokens = tokenize(expression)
  local parser = Parser.new(tokens)
  local ast = parser:parse()
  local state = { angle = angle_mode, ans = ans }
  return evaluate_node(ast, state)
end

-- ---------------------------------------------------------------------------
-- Formatting and CLI
-- ---------------------------------------------------------------------------

local function format_number(value)
  if value == 0 then
    return "0"
  end
  return string.format("%.15g", value)
end

local function trim(text)
  return (text:gsub("^%s+", ""):gsub("%s+$", ""))
end

local function parse_ans_value(text)
  local value = tonumber(text)
  if value == nil then
    syntax_error()
  end
  if not is_finite(value) then
    raise_error("overflow")
  end
  if value == 0 then
    return 0.0
  end
  return value + 0.0
end

local function handle_directive(line, state)
  local command, rest = line:match("^#(%S+)%s*(.*)$")
  if not command then
    return
  end
  command = command:lower()
  if command == "deg" then
    state.angle = "deg"
  elseif command == "rad" then
    state.angle = "rad"
  elseif command == "ans" then
    local value = tonumber(rest)
    if value ~= nil and is_finite(value) then
      if value == 0 then
        state.ans = 0.0
      else
        state.ans = value + 0.0
      end
    end
  end
end

local function run_stdin(state)
  io.stdout:setvbuf("line")
  for line in io.lines() do
    line = line:gsub("\r$", "")
    local trimmed = trim(line)
    if trimmed == "" then
      break
    end
    if trimmed:sub(1, 1) == "#" then
      handle_directive(trimmed, state)
    else
      local ok, result = pcall(evaluate_expression, trimmed, state.angle, state.ans)
      if ok then
        io.stdout:write(format_number(result) .. "\n")
        state.ans = result
      else
        io.stdout:write("Error: " .. error_kind(result) .. "\n")
      end
    end
  end
  return 0
end

local function fail_single_shot(err)
  io.stderr:write("Error: " .. error_kind(err) .. "\n")
  io.stderr:flush()
  return 1
end

local function main()
  local angle_mode = "rad"
  local ans = 0.0
  local expression = nil
  local show_help = false

  local i = 1
  while i <= #arg do
    local argument = arg[i]
    if argument == "--deg" then
      angle_mode = "deg"
    elseif argument == "--rad" then
      angle_mode = "rad"
    elseif argument == "--help" then
      show_help = true
    elseif argument == "--ans" then
      i = i + 1
      local value = arg[i]
      if value == nil then
        return fail_single_shot({ kind = "syntax" })
      end
      local ok, parsed = pcall(parse_ans_value, value)
      if not ok then
        return fail_single_shot(parsed)
      end
      ans = parsed
    elseif argument:sub(1, 6) == "--ans=" then
      local ok, parsed = pcall(parse_ans_value, argument:sub(7))
      if not ok then
        return fail_single_shot(parsed)
      end
      ans = parsed
    else
      if expression ~= nil then
        return fail_single_shot({ kind = "syntax" })
      end
      expression = argument
    end
    i = i + 1
  end

  if show_help then
    io.stdout:write(USAGE .. "\n")
    io.stdout:flush()
    return 0
  end

  if expression == nil then
    local state = { angle = angle_mode, ans = ans }
    local code = run_stdin(state)
    io.stdout:flush()
    return code
  end

  local ok, result = pcall(evaluate_expression, expression, angle_mode, ans)
  if ok then
    io.stdout:write(format_number(result) .. "\n")
    io.stdout:flush()
    return 0
  end
  return fail_single_shot(result)
end

os.exit(main())
