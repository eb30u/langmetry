## Polycalc engineering calculator — stdlib-only Nim implementation.
##
## Hand-written tokenizer and recursive-descent parser supporting the full
## Polycalc v1 expression language, single-shot CLI and stdin session mode.

import std/[math, os, strutils]

# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------

type
  CalcError = object of CatchableError
    kind: string

proc fail(kind: string) {.noreturn.} =
  var err = newException(CalcError, kind)
  err.kind = kind
  raise err

proc finite(x: float): float =
  if classify(x) in {fcNan, fcInf, fcNegInf}:
    fail("overflow")
  x

# C standard library helpers with exact IEEE semantics.
proc cStrtod(nptr: cstring, endptr: ptr cstring): cdouble
  {.importc: "strtod", header: "<stdlib.h>".}
proc cFmod(x, y: cdouble): cdouble
  {.importc: "fmod", header: "<math.h>".}
proc cCbrt(x: cdouble): cdouble
  {.importc: "cbrt", header: "<math.h>".}

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

const
  Pi = 3.14159265358979323846
  EValue = 2.71828182845904523536
  Tau = 6.28318530717958647692
  Phi = 1.61803398874989484820

proc isConstant(name: string): bool =
  name in ["pi", "e", "tau", "phi"]

proc constantValue(name: string): float =
  case name
  of "pi": Pi
  of "e": EValue
  of "tau": Tau
  of "phi": Phi
  else: fail("syntax")

proc isFunction(name: string): bool =
  name in [
    "sqrt", "cbrt", "abs", "ln", "log", "log2", "exp",
    "sin", "cos", "tan", "asin", "acos", "atan",
    "sinh", "cosh", "tanh", "asinh", "acosh", "atanh",
    "floor", "ceil", "round",
  ]

# ---------------------------------------------------------------------------
# Tokenizer
# ---------------------------------------------------------------------------

type
  TokenKind = enum
    tkNumber, tkIdent, tkOp, tkLParen, tkRParen, tkBang, tkPercent, tkEof

  Token = object
    kind: TokenKind
    value: string

proc isDigitChar(ch: char): bool {.inline.} =
  ch in {'0'..'9'}

proc isIdentStart(ch: char): bool {.inline.} =
  ch in {'a'..'z', 'A'..'Z', '_'}

proc isIdentPart(ch: char): bool {.inline.} =
  ch in {'a'..'z', 'A'..'Z', '0'..'9', '_'}

proc tokenize(src: string): seq[Token] =
  var i = 0
  let n = src.len
  while i < n:
    let ch = src[i]
    if ch in {' ', '\t', '\r', '\n', '\f', '\v'}:
      inc i
      continue

    # Number: digits with optional fractional part and optional exponent.
    # e/E starts an exponent only when followed by an optional sign and at
    # least one digit; otherwise the number ends before the `e`.
    if isDigitChar(ch) or (ch == '.' and i + 1 < n and isDigitChar(src[i + 1])):
      let start = i
      while i < n and isDigitChar(src[i]):
        inc i
      if i < n and src[i] == '.':
        inc i
        while i < n and isDigitChar(src[i]):
          inc i
      if i < n and src[i] in {'e', 'E'}:
        var j = i + 1
        if j < n and src[j] in {'+', '-'}:
          inc j
        if j < n and isDigitChar(src[j]):
          i = j + 1
          while i < n and isDigitChar(src[i]):
            inc i
      result.add Token(kind: tkNumber, value: src[start ..< i])
      continue

    if isIdentStart(ch):
      let start = i
      while i < n and isIdentPart(src[i]):
        inc i
      result.add Token(kind: tkIdent, value: src[start ..< i])
      continue

    case ch
    of '+', '-', '*', '/', '^':
      result.add Token(kind: tkOp, value: $ch)
      inc i
    of '(':
      result.add Token(kind: tkLParen, value: "(")
      inc i
    of ')':
      result.add Token(kind: tkRParen, value: ")")
      inc i
    of '!':
      result.add Token(kind: tkBang, value: "!")
      inc i
    of '%':
      result.add Token(kind: tkPercent, value: "%")
      inc i
    else:
      fail("syntax")

  result.add Token(kind: tkEof, value: "")

# ---------------------------------------------------------------------------
# Math helpers
# ---------------------------------------------------------------------------

proc factorial(x: float): float =
  if classify(x) in {fcNan, fcInf, fcNegInf}:
    fail("overflow")
  if x < 0.0 or x != floor(x):
    fail("domain")
  if x > 170.0:
    fail("overflow")
  var acc = 1.0
  var k = 2
  let n = int(x)
  while k <= n:
    acc *= float(k)
    inc k
  finite(acc)

proc power(base, exponent: float): float =
  if exponent == 0.0:
    return 1.0 # Includes 0^0 = 1 per spec.
  if base == 0.0:
    if exponent < 0.0:
      fail("domain")
    return 0.0
  if base < 0.0 and exponent != floor(exponent):
    fail("domain")
  finite(pow(base, exponent))

proc asinhCalc(x: float): float =
  if x == 0.0:
    return 0.0
  if x < 0.0:
    return -ln(-x + sqrt(x * x + 1.0))
  ln(x + sqrt(x * x + 1.0))

proc acoshCalc(x: float): float =
  if x < 1.0:
    fail("domain")
  ln(x + sqrt(x * x - 1.0))

proc atanhCalc(x: float): float =
  if x <= -1.0 or x >= 1.0:
    fail("domain")
  if x == 0.0:
    return 0.0
  0.5 * ln((1.0 + x) / (1.0 - x))

proc callFunction(name: string, x: float, deg: bool): float =
  case name
  of "sqrt":
    if x < 0.0:
      fail("domain")
    result = finite(sqrt(x))
  of "cbrt":
    result = finite(cCbrt(x))
  of "abs":
    result = finite(abs(x))
  of "ln":
    if x <= 0.0:
      fail("domain")
    result = finite(ln(x))
  of "log":
    if x <= 0.0:
      fail("domain")
    result = finite(log10(x))
  of "log2":
    if x <= 0.0:
      fail("domain")
    result = finite(log2(x))
  of "exp":
    result = finite(exp(x))
  of "sin":
    let rad = if deg: x * Pi / 180.0 else: x
    result = finite(sin(rad))
  of "cos":
    let rad = if deg: x * Pi / 180.0 else: x
    result = finite(cos(rad))
  of "tan":
    let rad = if deg: x * Pi / 180.0 else: x
    result = finite(tan(rad))
  of "asin":
    if x < -1.0 or x > 1.0:
      fail("domain")
    var r = arcsin(x)
    if deg:
      r = r * 180.0 / Pi
    result = finite(r)
  of "acos":
    if x < -1.0 or x > 1.0:
      fail("domain")
    var r = arccos(x)
    if deg:
      r = r * 180.0 / Pi
    result = finite(r)
  of "atan":
    var r = arctan(x)
    if deg:
      r = r * 180.0 / Pi
    result = finite(r)
  of "sinh":
    result = finite(sinh(x))
  of "cosh":
    result = finite(cosh(x))
  of "tanh":
    result = finite(tanh(x))
  of "asinh":
    result = finite(asinhCalc(x))
  of "acosh":
    if x < 1.0:
      fail("domain")
    result = finite(acoshCalc(x))
  of "atanh":
    if x <= -1.0 or x >= 1.0:
      fail("domain")
    result = finite(atanhCalc(x))
  of "floor":
    result = finite(floor(x))
  of "ceil":
    result = finite(ceil(x))
  of "round":
    # Halves away from zero.
    if x >= 0.0:
      result = finite(floor(x + 0.5))
    else:
      result = finite(ceil(x - 0.5))
  else:
    fail("syntax")

# ---------------------------------------------------------------------------
# Parser / evaluator
# ---------------------------------------------------------------------------

type
  Parser = ref object
    tokens: seq[Token]
    pos: int
    ans: float
    deg: bool

proc parseAdd(p: Parser): float
proc parseMul(p: Parser): float
proc parseUnary(p: Parser): float
proc parsePower(p: Parser): float
proc parsePostfix(p: Parser): float
proc parsePrimary(p: Parser): float

proc peek(p: Parser): Token {.inline.} =
  p.tokens[p.pos]

proc advance(p: Parser): Token {.inline.} =
  result = p.tokens[p.pos]
  inc p.pos

proc parseAdd(p: Parser): float =
  result = parseMul(p)
  while true:
    let tok = p.peek
    if tok.kind == tkOp and tok.value in ["+", "-"]:
      discard p.advance
      let rhs = parseMul(p)
      if tok.value == "+":
        result = finite(result + rhs)
      else:
        result = finite(result - rhs)
    else:
      break

proc parseMul(p: Parser): float =
  result = parseUnary(p)
  while true:
    let tok = p.peek
    if tok.kind == tkOp and tok.value in ["*", "/"]:
      discard p.advance
      let rhs = parseUnary(p)
      if tok.value == "*":
        result = finite(result * rhs)
      else:
        if rhs == 0.0:
          fail("division by zero")
        result = finite(result / rhs)
    elif tok.kind == tkIdent and tok.value == "mod":
      discard p.advance
      let rhs = parseUnary(p)
      if rhs == 0.0:
        fail("division by zero")
      result = finite(cFmod(result, rhs))
    elif tok.kind == tkLParen or (tok.kind == tkIdent and tok.value != "mod"):
      # Implicit multiplication.
      let rhs = parseUnary(p)
      result = finite(result * rhs)
    else:
      break

proc parseUnary(p: Parser): float =
  let tok = p.peek
  if tok.kind == tkOp and tok.value in ["+", "-"]:
    discard p.advance
    let value = parseUnary(p)
    if tok.value == "-":
      result = finite(-value)
    else:
      result = value
  else:
    result = parsePower(p)

proc parsePower(p: Parser): float =
  let base = parsePostfix(p)
  let tok = p.peek
  if tok.kind == tkOp and tok.value == "^":
    discard p.advance
    let exponent = parseUnary(p)
    result = power(base, exponent)
  else:
    result = base

proc parsePostfix(p: Parser): float =
  result = parsePrimary(p)
  while true:
    let tok = p.peek
    if tok.kind == tkBang:
      discard p.advance
      result = factorial(result)
    elif tok.kind == tkPercent:
      discard p.advance
      result = finite(result / 100.0)
    else:
      break

proc parsePrimary(p: Parser): float =
  let tok = p.peek
  case tok.kind
  of tkNumber:
    discard p.advance
    result = finite(cStrtod(tok.value.cstring, nil))
  of tkLParen:
    discard p.advance
    result = parseAdd(p)
    if p.peek.kind != tkRParen:
      fail("syntax")
    discard p.advance
  of tkIdent:
    let name = tok.value
    if name == "ans":
      discard p.advance
      result = finite(p.ans)
    elif isConstant(name):
      discard p.advance
      result = constantValue(name)
    elif isFunction(name):
      discard p.advance
      if p.peek.kind != tkLParen:
        fail("syntax")
      discard p.advance
      let arg = parseAdd(p)
      if p.peek.kind != tkRParen:
        fail("syntax")
      discard p.advance
      result = callFunction(name, arg, p.deg)
    else:
      fail("syntax")
  else:
    fail("syntax")

proc evaluate(expr: string, ans: float = 0.0, deg: bool = false): float =
  let tokens = tokenize(expr)
  let p = Parser(tokens: tokens, pos: 0, ans: ans, deg: deg)
  if p.peek.kind == tkEof:
    fail("syntax")
  result = parseAdd(p)
  if p.peek.kind != tkEof:
    fail("syntax")
  result = finite(result)

# ---------------------------------------------------------------------------
# Output formatting
# ---------------------------------------------------------------------------

proc formatNumber(value: float): string =
  if value == 0.0:
    return "0" # Normalizes negative zero as well.
  result = $value

# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

proc runStdin(deg: bool, ans: float): int =
  var degMode = deg
  var ansValue = ans
  var line: string
  while true:
    try:
      if not stdin.readLine(line):
        break
    except IOError:
      break # Unavailable/closed stdin is treated like EOF.
    let trimmed = line.strip
    if trimmed.len == 0:
      break
    if trimmed.startsWith("#"):
      let parts = trimmed.splitWhitespace
      let directive = parts[0].toLowerAscii
      if directive == "#deg":
        degMode = true
      elif directive == "#rad":
        degMode = false
      elif directive == "#ans" and parts.len >= 2:
        try:
          ansValue = parseFloat(parts[1])
        except ValueError:
          discard
      continue
    try:
      let value = evaluate(trimmed, ansValue, degMode)
      stdout.write(formatNumber(value) & "\n")
      stdout.flushFile()
      ansValue = value
    except CalcError as err:
      stdout.write("Error: " & err.kind & "\n")
      stdout.flushFile()
  result = 0

proc main(): int =
  var deg = false
  var ans = 0.0
  var positional: seq[string] = @[]
  let args = commandLineParams()
  var i = 0
  try:
    while i < args.len:
      let arg = args[i]
      if arg == "--deg":
        deg = true
      elif arg == "--rad":
        deg = false
      elif arg == "--ans":
        if i + 1 >= args.len:
          fail("syntax")
        inc i
        try:
          ans = parseFloat(args[i])
        except ValueError:
          fail("syntax")
      elif arg == "--help" or arg == "-h":
        echo "Usage: calc [--deg|--rad] [--ans N] <expr>"
        return 0
      else:
        positional.add(arg)
      inc i
  except CalcError as err:
    stderr.write("Error: " & err.kind & "\n")
    return 1

  if positional.len == 0:
    return runStdin(deg, ans)

  let expr = positional.join(" ")
  try:
    let value = evaluate(expr, ans, deg)
    stdout.write(formatNumber(value) & "\n")
  except CalcError as err:
    stderr.write("Error: " & err.kind & "\n")
    return 1
  result = 0

when isMainModule:
  quit(main())
