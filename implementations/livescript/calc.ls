# Polycalc engineering calculator - dependency-free LiveScript implementation.

fs = require('fs')

fail = (kind) ->
  throw { calc: true, kind: kind }

checkFinite = (value) ->
  fail('overflow') unless Number.isFinite(value)
  value

CONSTANTS =
  pi: Math.PI
  e: Math.E
  tau: 2 * Math.PI
  phi: (1 + Math.sqrt(5)) / 2

FUNCTIONS = new Set([
  'sqrt', 'cbrt', 'abs', 'ln', 'log', 'log2', 'exp',
  'sin', 'cos', 'tan', 'asin', 'acos', 'atan',
  'sinh', 'cosh', 'tanh', 'asinh', 'acosh', 'atanh',
  'floor', 'ceil', 'round'
])

isConstantName = (name) ->
  (name is 'ans') or Object.prototype.hasOwnProperty.call(CONSTANTS, name)

# --- Tokenizer ---------------------------------------------------------------

isDigit = (ch) ->
  (ch >= '0') and (ch <= '9')

isIdentStart = (ch) ->
  ((ch >= 'a') and (ch <= 'z')) or ((ch >= 'A') and (ch <= 'Z')) or (ch is '_')

isIdentPart = (ch) ->
  isIdentStart(ch) or isDigit(ch)

tokenize = (input) ->
  tokens = []
  i = 0
  n = input.length

  while i < n
    ch = input[i]

    if (ch is ' ') or (ch is '\t') or (ch is '\r') or (ch is '\n') or (ch is '\f') or (ch is '\v')
      i += 1
      continue

    # Number: digits with optional fraction and optional exponent.
    if isDigit(ch) or ((ch is '.') and ((i + 1) < n) and isDigit(input[i + 1]))
      start = i
      while (i < n) and isDigit(input[i])
        i += 1
      if (i < n) and (input[i] is '.')
        i += 1
        while (i < n) and isDigit(input[i])
          i += 1
      # Exponent only when e/E is followed by optional sign and at least one digit.
      if (i < n) and ((input[i] is 'e') or (input[i] is 'E'))
        j = i + 1
        if (j < n) and ((input[j] is '+') or (input[j] is '-'))
          j += 1
        if (j < n) and isDigit(input[j])
          i = j + 1
          while (i < n) and isDigit(input[i])
            i += 1
      text = input.slice(start, i)
      value = Number(text)
      fail('overflow') unless Number.isFinite(value)
      tokens.push({ type: 'number', value: value })
      continue

    if isIdentStart(ch)
      start = i
      i += 1
      while (i < n) and isIdentPart(input[i])
        i += 1
      tokens.push({ type: 'ident', value: input.slice(start, i) })
      continue

    if (ch is '+') or (ch is '-') or (ch is '*') or (ch is '/') or (ch is '^') or (ch is '!') or (ch is '%') or (ch is '(') or (ch is ')')
      tokens.push({ type: ch, value: ch })
      i += 1
      continue

    fail('syntax')

  tokens

# --- Evaluation helpers ------------------------------------------------------

factorial = (x) ->
  fail('domain') if (x < 0) or (not Number.isInteger(x))
  fail('overflow') if x > 170
  result = 1
  k = 2
  while k <= x
    result *= k
    fail('overflow') unless Number.isFinite(result)
    k += 1
  result

toRadians = (x, deg) ->
  if deg then x * Math.PI / 180 else x

callFunction = (name, x, ctx) ->
  r = 0

  if name is 'sqrt'
    fail('domain') if x < 0
    r = Math.sqrt(x)
  else if name is 'cbrt'
    r = Math.cbrt(x)
  else if name is 'abs'
    r = Math.abs(x)
  else if name is 'ln'
    fail('domain') if x <= 0
    r = Math.log(x)
  else if name is 'log'
    fail('domain') if x <= 0
    r = Math.log10(x)
  else if name is 'log2'
    fail('domain') if x <= 0
    r = Math.log2(x)
  else if name is 'exp'
    r = Math.exp(x)
  else if name is 'sin'
    r = Math.sin(toRadians(x, ctx.deg))
  else if name is 'cos'
    r = Math.cos(toRadians(x, ctx.deg))
  else if name is 'tan'
    r = Math.tan(toRadians(x, ctx.deg))
  else if name is 'asin'
    fail('domain') if (x < -1) or (x > 1)
    r = Math.asin(x)
    r = r * 180 / Math.PI if ctx.deg
  else if name is 'acos'
    fail('domain') if (x < -1) or (x > 1)
    r = Math.acos(x)
    r = r * 180 / Math.PI if ctx.deg
  else if name is 'atan'
    r = Math.atan(x)
    r = r * 180 / Math.PI if ctx.deg
  else if name is 'sinh'
    r = Math.sinh(x)
  else if name is 'cosh'
    r = Math.cosh(x)
  else if name is 'tanh'
    r = Math.tanh(x)
  else if name is 'asinh'
    r = Math.asinh(x)
  else if name is 'acosh'
    fail('domain') if x < 1
    r = Math.acosh(x)
  else if name is 'atanh'
    fail('domain') if (x <= -1) or (x >= 1)
    r = Math.atanh(x)
  else if name is 'floor'
    r = Math.floor(x)
  else if name is 'ceil'
    r = Math.ceil(x)
  else if name is 'round'
    if x >= 0
      r = Math.floor(x + 0.5)
    else
      r = -(Math.floor(-x + 0.5))
  else
    fail('syntax')

  checkFinite(r)

# --- Parser / evaluator ------------------------------------------------------

peek = (p) ->
  if p.pos < p.tokens.length then p.tokens[p.pos] else null

advance = (p) ->
  tok = p.tokens[p.pos]
  p.pos += 1
  tok

parseExpr = (p) ->
  value = parseTerm(p)
  while true
    tok = peek(p)
    break unless tok and ((tok.type is '+') or (tok.type is '-'))
    advance(p)
    rhs = parseTerm(p)
    if tok.type is '+'
      value = checkFinite(value + rhs)
    else
      value = checkFinite(value - rhs)
  value

isImplicitMultiplication = (p, tok) ->
  prev = if p.pos > 0 then p.tokens[p.pos - 1] else null
  return false unless prev
  leftOk = (prev.type is 'number') or (prev.type is ')') or ((prev.type is 'ident') and isConstantName(prev.value))
  return false unless leftOk
  rightOk = (tok.type is '(') or ((tok.type is 'ident') and (isConstantName(tok.value) or FUNCTIONS.has(tok.value)))
  rightOk

parseTerm = (p) ->
  value = parseUnary(p)
  while true
    tok = peek(p)
    break unless tok

    if (tok.type is '*') or (tok.type is '/')
      advance(p)
      rhs = parseUnary(p)
      if tok.type is '*'
        value = checkFinite(value * rhs)
      else
        fail('division by zero') if rhs is 0
        value = checkFinite(value / rhs)
    else if (tok.type is 'ident') and (tok.value is 'mod')
      advance(p)
      rhs = parseUnary(p)
      fail('division by zero') if rhs is 0
      value = checkFinite(value % rhs)
    else if isImplicitMultiplication(p, tok)
      rhs = parseUnary(p)
      value = checkFinite(value * rhs)
    else
      break

  value

parseUnary = (p) ->
  tok = peek(p)
  if tok and ((tok.type is '+') or (tok.type is '-'))
    advance(p)
    value = parseUnary(p)
    return if tok.type is '-' then checkFinite(-value) else value
  parsePower(p)

parsePower = (p) ->
  base = parsePostfix(p)
  tok = peek(p)
  if tok and (tok.type is '^')
    advance(p)
    exp = parseUnary(p)
    fail('domain') if (base is 0) and (exp < 0)
    fail('domain') if (base < 0) and (not Number.isInteger(exp))
    return checkFinite(Math.pow(base, exp))
  base

parsePostfix = (p) ->
  value = parsePrimary(p)
  while true
    tok = peek(p)
    break unless tok and ((tok.type is '!') or (tok.type is '%'))
    advance(p)
    if tok.type is '!'
      value = factorial(value)
    else
      value = checkFinite(value / 100)
  value

parsePrimary = (p) ->
  tok = peek(p)
  fail('syntax') unless tok

  if tok.type is 'number'
    advance(p)
    return tok.value

  if tok.type is '('
    advance(p)
    value = parseExpr(p)
    close = peek(p)
    fail('syntax') unless close and (close.type is ')')
    advance(p)
    return value

  if tok.type is 'ident'
    name = tok.value
    if isConstantName(name)
      advance(p)
      if name is 'ans'
        return p.ctx.ans
      return CONSTANTS[name]
    if FUNCTIONS.has(name)
      advance(p)
      open = peek(p)
      fail('syntax') unless open and (open.type is '(')
      advance(p)
      arg = parseExpr(p)
      close = peek(p)
      fail('syntax') unless close and (close.type is ')')
      advance(p)
      return callFunction(name, arg, p.ctx)
    fail('syntax')

  fail('syntax')

parse = (p) ->
  fail('syntax') if p.tokens.length is 0
  value = parseExpr(p)
  fail('syntax') if p.pos < p.tokens.length
  value

evaluate = (expr, ctx) ->
  tokens = tokenize(expr)
  p = { tokens: tokens, pos: 0, ctx: ctx }
  parse(p)

formatNumber = (value) ->
  value = 0 if Object.is(value, -0)
  String(value)

# --- CLI ---------------------------------------------------------------------

parseAnsValue = (text) ->
  s = String(text).trim()
  fail('syntax') if s is ''
  value = Number(s)
  fail('syntax') if Number.isNaN(value)
  fail('overflow') unless Number.isFinite(value)
  value

runStdin = (ctx) ->
  input = ''
  try
    input = fs.readFileSync(0, 'utf8')
  catch e
    input = ''
  lines = input.split(/\r?\n/)
  out = []

  for rawLine in lines
    line = rawLine.trim()
    break if line is ''

    if line.slice(0, 1) is '#'
      parts = line.slice(1).trim().split(/\s+/)
      directive = parts[0]
      if directive is 'deg'
        ctx.deg = true
      else if directive is 'rad'
        ctx.deg = false
      else if (directive is 'ans') and (parts.length > 1)
        try
          ctx.ans = parseAnsValue(parts[1])
        catch e
          null
      continue

    try
      value = evaluate(line, ctx)
      out.push(formatNumber(value))
      ctx.ans = value
    catch e
      if e and e.calc
        out.push('Error: ' + e.kind)
      else
        out.push('Error: syntax')

  if out.length > 0
    process.stdout.write(out.join('\n') + '\n')

main = ->
  args = process.argv.slice(2)
  ctx = { deg: false, ans: 0 }
  positional = []
  i = 0

  while i < args.length
    arg = args[i]
    if arg is '--deg'
      ctx.deg = true
    else if arg is '--rad'
      ctx.deg = false
    else if arg is '--ans'
      if (i + 1) >= args.length
        process.stderr.write('Error: syntax\n')
        process.exitCode = 1
        return
      i += 1
      try
        ctx.ans = parseAnsValue(args[i])
      catch e
        kind = if e and e.calc then e.kind else 'syntax'
        process.stderr.write('Error: ' + kind + '\n')
        process.exitCode = 1
        return
    else if (arg is '--help') or (arg is '-h')
      process.stdout.write('Usage: node calc.js [--deg] [--rad] [--ans <number>] "<expr>"\n')
      process.exitCode = 0
      return
    else
      positional.push(arg)
    i += 1

  if positional.length is 0
    runStdin(ctx)
    process.exitCode = 0
    return

  expr = positional.join(' ')
  try
    value = evaluate(expr, ctx)
    process.stdout.write(formatNumber(value) + '\n')
    process.exitCode = 0
  catch e
    kind = if e and e.calc then e.kind else 'syntax'
    process.stderr.write('Error: ' + kind + '\n')
    process.exitCode = 1
  return

main()
