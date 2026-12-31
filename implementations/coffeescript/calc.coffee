# Polycalc engineering calculator — dependency-free CoffeeScript implementation.

fs = require 'fs'

class CalcError extends Error
  constructor: (kind) ->
    super kind
    @kind = kind

fail = (kind) ->
  throw new CalcError kind

CONSTANTS =
  pi: Math.PI
  e: Math.E
  tau: 2 * Math.PI
  phi: (1 + Math.sqrt(5)) / 2

FUNCTIONS = new Set [
  'sqrt', 'cbrt', 'abs', 'ln', 'log', 'log2', 'exp'
  'sin', 'cos', 'tan', 'asin', 'acos', 'atan'
  'sinh', 'cosh', 'tanh', 'asinh', 'acosh', 'atanh'
  'floor', 'ceil', 'round'
]

isConstantName = (name) ->
  name is 'ans' or Object.prototype.hasOwnProperty.call CONSTANTS, name

# --- Tokenizer ---------------------------------------------------------------

isDigit = (ch) ->
  ch >= '0' and ch <= '9'

isIdentStart = (ch) ->
  (ch >= 'a' and ch <= 'z') or (ch >= 'A' and ch <= 'Z') or ch is '_'

isIdentPart = (ch) ->
  isIdentStart(ch) or isDigit(ch)

tokenize = (input) ->
  tokens = []
  i = 0
  n = input.length

  while i < n
    ch = input[i]

    if ch is ' ' or ch is '\t' or ch is '\r' or ch is '\n'
      i++
      continue

    # Number: digits with optional fraction and optional exponent.
    if isDigit(ch) or (ch is '.' and i + 1 < n and isDigit(input[i + 1]))
      start = i
      while i < n and isDigit(input[i])
        i++
      if i < n and input[i] is '.'
        i++
        while i < n and isDigit(input[i])
          i++
      # Exponent only when e/E is followed by optional sign and at least one digit.
      if i < n and (input[i] is 'e' or input[i] is 'E')
        j = i + 1
        if j < n and (input[j] is '+' or input[j] is '-')
          j++
        if j < n and isDigit(input[j])
          i = j
          while i < n and isDigit(input[i])
            i++
      text = input.slice start, i
      value = Number text
      fail 'overflow' unless Number.isFinite value
      tokens.push type: 'number', value: value
      continue

    if isIdentStart(ch)
      start = i
      i++
      while i < n and isIdentPart(input[i])
        i++
      tokens.push type: 'ident', value: input.slice(start, i)
      continue

    if ch is '+' or ch is '-' or ch is '*' or ch is '/' or
       ch is '^' or ch is '!' or ch is '%' or ch is '(' or ch is ')'
      tokens.push type: ch, value: ch
      i++
      continue

    fail 'syntax'

  tokens

# --- Evaluation helpers ------------------------------------------------------

checkFinite = (value) ->
  fail 'overflow' unless Number.isFinite value
  value

factorial = (x) ->
  fail 'domain' if x < 0 or not Number.isInteger(x)
  fail 'overflow' if x > 170
  result = 1
  k = 2
  while k <= x
    result *= k
    fail 'overflow' unless Number.isFinite result
    k++
  result

callFunction = (name, x, ctx) ->
  r = undefined
  switch name
    when 'sqrt'
      fail 'domain' if x < 0
      r = Math.sqrt x
    when 'cbrt'
      if Math.cbrt
        r = Math.cbrt x
      else
        sign = if x < 0 then -1 else 1
        r = if x is 0 then 0 else sign * Math.pow(Math.abs(x), 1 / 3)
    when 'abs'
      r = Math.abs x
    when 'ln'
      fail 'domain' if x <= 0
      r = Math.log x
    when 'log'
      fail 'domain' if x <= 0
      r = if Math.log10 then Math.log10(x) else Math.log(x) / Math.LN10
    when 'log2'
      fail 'domain' if x <= 0
      r = if Math.log2 then Math.log2(x) else Math.log(x) / Math.LN2
    when 'exp'
      r = Math.exp x
    when 'sin'
      r = Math.sin(if ctx.deg then x * Math.PI / 180 else x)
    when 'cos'
      r = Math.cos(if ctx.deg then x * Math.PI / 180 else x)
    when 'tan'
      r = Math.tan(if ctx.deg then x * Math.PI / 180 else x)
    when 'asin'
      fail 'domain' if x < -1 or x > 1
      r = Math.asin x
      r = r * 180 / Math.PI if ctx.deg
    when 'acos'
      fail 'domain' if x < -1 or x > 1
      r = Math.acos x
      r = r * 180 / Math.PI if ctx.deg
    when 'atan'
      r = Math.atan x
      r = r * 180 / Math.PI if ctx.deg
    when 'sinh'
      r = Math.sinh x
    when 'cosh'
      r = Math.cosh x
    when 'tanh'
      r = Math.tanh x
    when 'asinh'
      if Math.asinh
        r = Math.asinh x
      else
        r = Math.log(x + Math.sqrt(x * x + 1))
    when 'acosh'
      fail 'domain' if x < 1
      if Math.acosh
        r = Math.acosh x
      else
        r = Math.log(x + Math.sqrt(x * x - 1))
    when 'atanh'
      fail 'domain' if x <= -1 or x >= 1
      if Math.atanh
        r = Math.atanh x
      else
        r = 0.5 * Math.log((1 + x) / (1 - x))
    when 'floor'
      r = Math.floor x
    when 'ceil'
      r = Math.ceil x
    when 'round'
      r = if x >= 0 then Math.floor(x + 0.5) else -Math.floor(-x + 0.5)
    else
      fail 'syntax'
  checkFinite r

# --- Parser / evaluator ------------------------------------------------------

class Parser
  constructor: (@tokens, @ctx) ->
    @pos = 0

  peek: ->
    if @pos < @tokens.length then @tokens[@pos] else null

  next: ->
    @tokens[@pos++]

  parse: ->
    fail 'syntax' if @tokens.length is 0
    value = @parseExpr()
    fail 'syntax' if @pos < @tokens.length
    value

  parseExpr: ->
    value = @parseTerm()
    loop
      tok = @peek()
      break unless tok and (tok.type is '+' or tok.type is '-')
      @next()
      rhs = @parseTerm()
      value = if tok.type is '+' then checkFinite(value + rhs) else checkFinite(value - rhs)
    value

  parseTerm: ->
    value = @parseUnary()
    loop
      tok = @peek()
      break unless tok

      if tok.type is '*' or tok.type is '/'
        @next()
        rhs = @parseUnary()
        if tok.type is '*'
          value = checkFinite(value * rhs)
        else
          fail 'division by zero' if rhs is 0
          value = checkFinite(value / rhs)
      else if tok.type is 'ident' and tok.value is 'mod'
        @next()
        rhs = @parseUnary()
        fail 'division by zero' if rhs is 0
        value = checkFinite(value % rhs)
      else if @isImplicitMultiplication tok
        rhs = @parseUnary()
        value = checkFinite(value * rhs)
      else
        break
    value

  isImplicitMultiplication: (tok) ->
    prev = if @pos > 0 then @tokens[@pos - 1] else null
    return false unless prev
    leftOk = prev.type is 'number' or prev.type is ')' or
      (prev.type is 'ident' and isConstantName(prev.value))
    return false unless leftOk
    tok.type is '(' or
      (tok.type is 'ident' and (isConstantName(tok.value) or FUNCTIONS.has(tok.value)))

  parseUnary: ->
    tok = @peek()
    if tok and (tok.type is '+' or tok.type is '-')
      @next()
      value = @parseUnary()
      return if tok.type is '-' then checkFinite(-value) else value
    @parsePower()

  parsePower: ->
    base = @parsePostfix()
    tok = @peek()
    if tok and tok.type is '^'
      @next()
      exp = @parseUnary()
      fail 'domain' if base is 0 and exp < 0
      fail 'domain' if base < 0 and not Number.isInteger(exp)
      return checkFinite Math.pow(base, exp)
    base

  parsePostfix: ->
    value = @parsePrimary()
    loop
      tok = @peek()
      break unless tok and (tok.type is '!' or tok.type is '%')
      @next()
      if tok.type is '!'
        value = factorial value
      else
        value = checkFinite value / 100
    value

  parsePrimary: ->
    tok = @peek()
    fail 'syntax' unless tok

    if tok.type is 'number'
      @next()
      return tok.value

    if tok.type is '('
      @next()
      value = @parseExpr()
      close = @peek()
      fail 'syntax' unless close and close.type is ')'
      @next()
      return value

    if tok.type is 'ident'
      name = tok.value
      if isConstantName name
        @next()
        return if name is 'ans' then @ctx.ans else CONSTANTS[name]
      if FUNCTIONS.has name
        @next()
        open = @peek()
        fail 'syntax' unless open and open.type is '('
        @next()
        arg = @parseExpr()
        close = @peek()
        fail 'syntax' unless close and close.type is ')'
        @next()
        return callFunction name, arg, @ctx
      fail 'syntax'

    fail 'syntax'

evaluate = (expr, ctx) ->
  tokens = tokenize expr
  parser = new Parser tokens, ctx
  parser.parse()

formatNumber = (value) ->
  value = 0 if Object.is value, -0
  String value

# --- CLI ---------------------------------------------------------------------

parseAnsValue = (text) ->
  value = Number text
  fail 'syntax' if Number.isNaN value
  fail 'overflow' unless Number.isFinite value
  value

runStdin = (ctx) ->
  input = ''
  try
    input = fs.readFileSync 0, 'utf8'
  catch e
    input = ''
  lines = input.split /\r?\n/
  out = []

  for rawLine in lines
    line = rawLine.trim()
    break if line is ''

    if line.startsWith '#'
      parts = line.slice(1).trim().split /\s+/
      directive = parts[0]
      if directive is 'deg'
        ctx.deg = true
      else if directive is 'rad'
        ctx.deg = false
      else if directive is 'ans' and parts.length > 1
        try
          ctx.ans = parseAnsValue parts[1]
        catch e
          null # Ignore invalid #ans directives.
      continue

    try
      value = evaluate line, ctx
      out.push formatNumber value
      ctx.ans = value
    catch e
      if e instanceof CalcError
        out.push "Error: #{e.kind}"
      else
        out.push 'Error: syntax'

  if out.length > 0
    process.stdout.write out.join('\n') + '\n'

main = ->
  args = process.argv.slice 2
  ctx = deg: false, ans: 0
  positional = []
  i = 0

  while i < args.length
    arg = args[i]
    if arg is '--deg'
      ctx.deg = true
    else if arg is '--rad'
      ctx.deg = false
    else if arg is '--ans'
      if i + 1 >= args.length
        process.stderr.write 'Error: syntax\n'
        process.exit 1
      i++
      try
        ctx.ans = parseAnsValue args[i]
      catch e
        kind = if e instanceof CalcError then e.kind else 'syntax'
        process.stderr.write "Error: #{kind}\n"
        process.exit 1
    else if arg is '--help'
      process.stdout.write 'Usage: node calc.js [--deg] [--rad] [--ans <number>] "<expr>"\n'
      process.exit 0
    else
      positional.push arg
    i++

  if positional.length is 0
    runStdin ctx
    process.exit 0

  expr = positional.join ' '
  try
    value = evaluate expr, ctx
    process.stdout.write formatNumber(value) + '\n'
    process.exit 0
  catch e
    kind = if e instanceof CalcError then e.kind else 'syntax'
    process.stderr.write "Error: #{kind}\n"
    process.exit 1

main()
