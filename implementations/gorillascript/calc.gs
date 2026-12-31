// calc.gs - independent scientific calculator in GorillaScript.
// Hand-written tokenizer, recursive-descent parser, and evaluator.

let fs = require("fs")

let isAsciiWhitespaceCode(code)
  return code == 32 or code == 9 or code == 10 or code == 13 or code == 12 or code == 11

let isDigitCode(code)
  return code >= 48 and code <= 57

let isLetterCode(code)
  return (code >= 65 and code <= 90) or (code >= 97 and code <= 122)

let isIdentStartCode(code)
  return isLetterCode(code) or code == 95

let isIdentPartCode(code)
  return isLetterCode(code) or isDigitCode(code) or code == 95

let isSymbolChar(ch)
  return ch == "+" or ch == "-" or ch == "*" or ch == "/" or ch == "^" or ch == "!" or ch == "%" or ch == "(" or ch == ")"

let exponentDigitsIndex(input, length, index)
  let after = index + 1
  if after < length and (input.charAt(after) == "+" or input.charAt(after) == "-")
    return after + 1
  return after

let scanNumber(input, state)
  let start = state.index
  while state.index < state.length and isDigitCode(input.charCodeAt(state.index))
    state.index := state.index + 1
  if state.index < state.length and input.charAt(state.index) == "."
    state.index := state.index + 1
    while state.index < state.length and isDigitCode(input.charCodeAt(state.index))
      state.index := state.index + 1
  if state.index < state.length and (input.charAt(state.index) == "e" or input.charAt(state.index) == "E")
    let digitsAt = exponentDigitsIndex(input, state.length, state.index)
    if digitsAt < state.length and isDigitCode(input.charCodeAt(digitsAt))
      state.index := digitsAt
      while state.index < state.length and isDigitCode(input.charCodeAt(state.index))
        state.index := state.index + 1
  return Number(input.substring(start, state.index))

let tokenize(input)
  let state = { index: 0, length: input.length, tokens: [] }
  while state.index < state.length
    let code = input.charCodeAt(state.index)
    let ch = input.charAt(state.index)
    if isAsciiWhitespaceCode(code)
      state.index := state.index + 1
    else if isDigitCode(code)
      state.tokens.push({ kind: "number", value: scanNumber(input, state) })
    else if code == 46 and state.index + 1 < state.length and isDigitCode(input.charCodeAt(state.index + 1))
      state.tokens.push({ kind: "number", value: scanNumber(input, state) })
    else if isIdentStartCode(code)
      let start = state.index
      state.index := state.index + 1
      while state.index < state.length and isIdentPartCode(input.charCodeAt(state.index))
        state.index := state.index + 1
      state.tokens.push({ kind: "name", value: input.substring(start, state.index) })
    else if isSymbolChar(ch)
      state.tokens.push({ kind: "symbol", value: ch })
      state.index := state.index + 1
    else
      return { ok: false, error: "syntax" }
  state.tokens.push({ kind: "end", value: "" })
  return { ok: true, tokens: state.tokens }

let isConstantName(name)
  return name == "pi" or name == "e" or name == "tau" or name == "phi" or name == "ans"

let isFunctionName(name)
  return name == "sqrt" or name == "cbrt" or name == "abs" or name == "ln" or name == "log" or name == "log2" or name == "exp" or name == "sin" or name == "cos" or name == "tan" or name == "asin" or name == "acos" or name == "atan" or name == "sinh" or name == "cosh" or name == "tanh" or name == "asinh" or name == "acosh" or name == "atanh" or name == "floor" or name == "ceil" or name == "round"

let peekToken(state)
  return state.tokens[state.index]

let advanceToken(state)
  let token = state.tokens[state.index]
  state.index := state.index + 1
  return token

let startsImplicitFactor(token)
  if token.kind == "symbol" and token.value == "("
    return true
  if token.kind == "name" and (isConstantName(token.value) or isFunctionName(token.value))
    return true
  return false

let parsePrimary(state)
  let token = peekToken(state)
  if token.kind == "number"
    advanceToken(state)
    return { kind: "number", value: token.value }
  if token.kind == "symbol" and token.value == "("
    advanceToken(state)
    let node = parseAdditive(state)
    if node == null
      return null
    let parenCloseToken = peekToken(state)
    if parenCloseToken.kind == "symbol" and parenCloseToken.value == ")"
      advanceToken(state)
      return node
    return null
  if token.kind == "name"
    let name = token.value
    if isConstantName(name)
      advanceToken(state)
      return { kind: "constant", name: name }
    if isFunctionName(name)
      advanceToken(state)
      let openToken = peekToken(state)
      if openToken.kind == "symbol" and openToken.value == "("
        advanceToken(state)
        let arg = parseAdditive(state)
        if arg == null
          return null
        let callCloseToken = peekToken(state)
        if callCloseToken.kind == "symbol" and callCloseToken.value == ")"
          advanceToken(state)
          return { kind: "call", name: name, arg: arg }
        return null
      return null
    return null
  return null

let parsePostfixRest(state, node)
  let token = peekToken(state)
  if token.kind == "symbol" and (token.value == "!" or token.value == "%")
    advanceToken(state)
    return parsePostfixRest(state, { kind: "postfix", op: token.value, expr: node })
  return node

let parsePostfix(state)
  let node = parsePrimary(state)
  if node == null
    return null
  return parsePostfixRest(state, node)

let parsePower(state)
  let left = parsePostfix(state)
  if left == null
    return null
  let token = peekToken(state)
  if token.kind == "symbol" and token.value == "^"
    advanceToken(state)
    let right = parseUnary(state)
    if right == null
      return null
    return { kind: "binary", op: "^", left: left, right: right }
  return left

let parseUnary(state)
  let token = peekToken(state)
  if token.kind == "symbol" and (token.value == "+" or token.value == "-")
    advanceToken(state)
    let operand = parseUnary(state)
    if operand == null
      return null
    return { kind: "unary", op: token.value, expr: operand }
  return parsePower(state)

let parseMultiplicativeRest(state, left)
  let token = peekToken(state)
  if token.kind == "symbol" and (token.value == "*" or token.value == "/")
    advanceToken(state)
    let rightMul = parseUnary(state)
    if rightMul == null
      return null
    return parseMultiplicativeRest(state, { kind: "binary", op: token.value, left: left, right: rightMul })
  if token.kind == "name" and token.value == "mod"
    advanceToken(state)
    let rightMod = parseUnary(state)
    if rightMod == null
      return null
    return parseMultiplicativeRest(state, { kind: "binary", op: "mod", left: left, right: rightMod })
  if startsImplicitFactor(token)
    let rightImplicit = parseUnary(state)
    if rightImplicit == null
      return null
    return parseMultiplicativeRest(state, { kind: "binary", op: "*", left: left, right: rightImplicit })
  return left

let parseMultiplicative(state)
  let left = parseUnary(state)
  if left == null
    return null
  return parseMultiplicativeRest(state, left)

let parseAdditiveRest(state, left)
  let token = peekToken(state)
  if token.kind == "symbol" and (token.value == "+" or token.value == "-")
    advanceToken(state)
    let right = parseMultiplicative(state)
    if right == null
      return null
    return parseAdditiveRest(state, { kind: "binary", op: token.value, left: left, right: right })
  return left

let parseAdditive(state)
  let left = parseMultiplicative(state)
  if left == null
    return null
  return parseAdditiveRest(state, left)

let parseInput(input)
  let tokenResult = tokenize(input)
  if not tokenResult.ok
    return { ok: false, error: "syntax" }
  let state = { tokens: tokenResult.tokens, index: 0 }
  let ast = parseAdditive(state)
  if ast == null
    return { ok: false, error: "syntax" }
  let endToken = peekToken(state)
  if endToken.kind != "end"
    return { ok: false, error: "syntax" }
  return { ok: true, ast: ast }

let finiteResult(value)
  if value != value
    return { ok: false, error: "domain" }
  if value == Infinity or value == -Infinity
    return { ok: false, error: "overflow" }
  if value == 0
    return { ok: true, value: 0 }
  return { ok: true, value: value }

let factorialLoop(current, limit, acc)
  if current > limit
    return { ok: true, value: acc }
  return factorialLoop(current + 1, limit, acc * current)

let factorialValue(value)
  if value < 0 or Math.floor(value) != value
    return { ok: false, error: "domain" }
  if value > 170
    return { ok: false, error: "overflow" }
  return factorialLoop(2, value, 1)

let powerValue(base, exponent)
  if base == 0
    if exponent < 0
      return { ok: false, error: "domain" }
    if exponent == 0
      return { ok: true, value: 1 }
  if base < 0 and Math.floor(exponent) != exponent
    return { ok: false, error: "domain" }
  return finiteResult(Math.pow(base, exponent))

let fromRadians(value, mode)
  if mode == "deg"
    return value * 180 / Math.PI
  return value

let normalizeDegrees(value)
  let remainder = value % 360
  if remainder == 0
    return 0
  if remainder < 0
    let adjusted = remainder + 360
    if adjusted == 360
      return 0
    return adjusted
  return remainder

let roundHalfAway(value)
  if value >= 0
    return Math.floor(value + 0.5)
  return Math.ceil(value - 0.5)

let sineValue(value, mode)
  if mode == "deg"
    let degrees = normalizeDegrees(value)
    if degrees == 0 or degrees == 180
      return { ok: true, value: 0 }
    if degrees == 90
      return { ok: true, value: 1 }
    if degrees == 270
      return { ok: true, value: -1 }
    return finiteResult(Math.sin(degrees * Math.PI / 180))
  return finiteResult(Math.sin(value))

let cosineValue(value, mode)
  if mode == "deg"
    let degrees = normalizeDegrees(value)
    if degrees == 0
      return { ok: true, value: 1 }
    if degrees == 90 or degrees == 270
      return { ok: true, value: 0 }
    if degrees == 180
      return { ok: true, value: -1 }
    return finiteResult(Math.cos(degrees * Math.PI / 180))
  return finiteResult(Math.cos(value))

let tangentValue(value, mode)
  if mode == "deg"
    let degrees = normalizeDegrees(value)
    if degrees == 90 or degrees == 270
      return { ok: false, error: "domain" }
    if degrees == 0 or degrees == 180
      return { ok: true, value: 0 }
    return finiteResult(Math.tan(degrees * Math.PI / 180))
  if value == 0
    return { ok: true, value: 0 }
  let halfPi = Math.PI / 2
  let quotient = value / halfPi
  if Math.abs(quotient) <= 1000000000000000 and Math.floor(quotient) == quotient and (quotient % 2) != 0
    return { ok: false, error: "domain" }
  return finiteResult(Math.tan(value))

let asinValue(value, mode)
  if value < -1 or value > 1
    return { ok: false, error: "domain" }
  if mode == "deg"
    if value == 1
      return { ok: true, value: 90 }
    if value == -1
      return { ok: true, value: -90 }
    if value == 0
      return { ok: true, value: 0 }
  return finiteResult(fromRadians(Math.asin(value), mode))

let acosValue(value, mode)
  if value < -1 or value > 1
    return { ok: false, error: "domain" }
  if mode == "deg"
    if value == 1
      return { ok: true, value: 0 }
    if value == 0
      return { ok: true, value: 90 }
    if value == -1
      return { ok: true, value: 180 }
  return finiteResult(fromRadians(Math.acos(value), mode))

let atanValue(value, mode)
  if mode == "deg"
    if value == 0
      return { ok: true, value: 0 }
    if value == 1
      return { ok: true, value: 45 }
    if value == -1
      return { ok: true, value: -45 }
  return finiteResult(fromRadians(Math.atan(value), mode))

let applyFunction(name, value, mode)
  if name == "sqrt"
    if value < 0
      return { ok: false, error: "domain" }
    return finiteResult(Math.sqrt(value))
  if name == "cbrt"
    return finiteResult(Math.cbrt(value))
  if name == "abs"
    return finiteResult(Math.abs(value))
  if name == "ln"
    if value <= 0
      return { ok: false, error: "domain" }
    return finiteResult(Math.log(value))
  if name == "log"
    if value <= 0
      return { ok: false, error: "domain" }
    return finiteResult(Math.log10(value))
  if name == "log2"
    if value <= 0
      return { ok: false, error: "domain" }
    return finiteResult(Math.log2(value))
  if name == "exp"
    return finiteResult(Math.exp(value))
  if name == "sin"
    return sineValue(value, mode)
  if name == "cos"
    return cosineValue(value, mode)
  if name == "tan"
    return tangentValue(value, mode)
  if name == "asin"
    return asinValue(value, mode)
  if name == "acos"
    return acosValue(value, mode)
  if name == "atan"
    return atanValue(value, mode)
  if name == "sinh"
    return finiteResult(Math.sinh(value))
  if name == "cosh"
    return finiteResult(Math.cosh(value))
  if name == "tanh"
    return finiteResult(Math.tanh(value))
  if name == "asinh"
    return finiteResult(Math.asinh(value))
  if name == "acosh"
    if value < 1
      return { ok: false, error: "domain" }
    return finiteResult(Math.acosh(value))
  if name == "atanh"
    if value <= -1 or value >= 1
      return { ok: false, error: "domain" }
    return finiteResult(Math.atanh(value))
  if name == "floor"
    return finiteResult(Math.floor(value))
  if name == "ceil"
    return finiteResult(Math.ceil(value))
  if name == "round"
    return finiteResult(roundHalfAway(value))
  return { ok: false, error: "syntax" }

let evaluateNode(node, context)
  let kind = node.kind
  if kind == "number"
    return finiteResult(node.value)
  if kind == "constant"
    if node.name == "pi"
      return { ok: true, value: Math.PI }
    if node.name == "e"
      return { ok: true, value: Math.E }
    if node.name == "tau"
      return { ok: true, value: Math.PI * 2 }
    if node.name == "phi"
      return { ok: true, value: (1 + Math.sqrt(5)) / 2 }
    if node.name == "ans"
      return { ok: true, value: context.ans }
    return { ok: false, error: "syntax" }
  if kind == "unary"
    let unaryOperand = evaluateNode(node.expr, context)
    if not unaryOperand.ok
      return unaryOperand
    if node.op == "+"
      return finiteResult(unaryOperand.value)
    return finiteResult(-unaryOperand.value)
  if kind == "postfix"
    let postfixOperand = evaluateNode(node.expr, context)
    if not postfixOperand.ok
      return postfixOperand
    if node.op == "%"
      return finiteResult(postfixOperand.value / 100)
    return factorialValue(postfixOperand.value)
  if kind == "binary"
    let left = evaluateNode(node.left, context)
    if not left.ok
      return left
    let right = evaluateNode(node.right, context)
    if not right.ok
      return right
    if node.op == "+"
      return finiteResult(left.value + right.value)
    if node.op == "-"
      return finiteResult(left.value - right.value)
    if node.op == "*"
      return finiteResult(left.value * right.value)
    if node.op == "/"
      if right.value == 0
        return { ok: false, error: "division by zero" }
      return finiteResult(left.value / right.value)
    if node.op == "mod"
      if right.value == 0
        return { ok: false, error: "division by zero" }
      return finiteResult(left.value % right.value)
    if node.op == "^"
      return powerValue(left.value, right.value)
    return { ok: false, error: "syntax" }
  if kind == "call"
    let arg = evaluateNode(node.arg, context)
    if not arg.ok
      return arg
    return applyFunction(node.name, arg.value, context.mode)
  return { ok: false, error: "syntax" }

let trimAscii(text)
  let state = { left: 0, right: text.length }
  while state.left < state.right and isAsciiWhitespaceCode(text.charCodeAt(state.left))
    state.left := state.left + 1
  while state.right > state.left and isAsciiWhitespaceCode(text.charCodeAt(state.right - 1))
    state.right := state.right - 1
  return text.substring(state.left, state.right)

let parseNumericArgument(text)
  let tokenResult = tokenize(text)
  if not tokenResult.ok
    return { ok: false, error: "syntax" }
  let toks = tokenResult.tokens
  if toks.length == 2 and toks[0].kind == "number"
    return finiteResult(toks[0].value)
  if toks.length == 3 and toks[0].kind == "symbol" and (toks[0].value == "+" or toks[0].value == "-") and toks[1].kind == "number"
    if toks[0].value == "-"
      return finiteResult(-toks[1].value)
    return finiteResult(toks[1].value)
  return { ok: false, error: "syntax" }

let parseDirective(trimmed, context)
  if trimmed == "#deg"
    context.mode := "deg"
    return { ok: true, silent: true }
  if trimmed == "#rad"
    context.mode := "rad"
    return { ok: true, silent: true }
  if trimmed.length > 4 and trimmed.substring(0, 4) == "#ans" and isAsciiWhitespaceCode(trimmed.charCodeAt(4))
    let rest = trimAscii(trimmed.substring(4))
    let numeric = parseNumericArgument(rest)
    if not numeric.ok
      return { ok: false, error: numeric.error }
    context.ans := numeric.value
    return { ok: true, silent: true }
  return { ok: false, error: "syntax" }

let evaluateExpressionText(text, context)
  let parsed = parseInput(text)
  if not parsed.ok
    return { ok: false, error: parsed.error }
  return evaluateNode(parsed.ast, context)

let handleInputLine(line, context, stopOnBlank)
  let trimmed = trimAscii(line)
  if trimmed.length == 0
    if stopOnBlank
      return { stop: true }
    return { ok: false, error: "syntax" }
  if trimmed.charAt(0) == "#"
    let directive = parseDirective(trimmed, context)
    if directive.ok
      return { ok: true, silent: true }
    return { ok: false, error: directive.error }
  return evaluateExpressionText(trimmed, context)

let formatNumber(value)
  if value == 0
    return "0"
  return value.toString()

let errorText(error)
  return "Error: " & error

let modeFromFlag(deg)
  if deg
    return "deg"
  return "rad"

let parseCli(args)
  let state = { index: 0, deg: false, ans: 0, hasExpression: false, expression: "" }
  while state.index < args.length
    let arg = args[state.index]
    if arg == "--deg"
      state.deg := true
      state.index := state.index + 1
    else if arg == "--rad"
      state.deg := false
      state.index := state.index + 1
    else if arg == "--ans"
      if state.index + 1 >= args.length
        return { ok: false, error: "syntax" }
      let numeric = parseNumericArgument(args[state.index + 1])
      if not numeric.ok
        return { ok: false, error: numeric.error }
      state.ans := numeric.value
      state.index := state.index + 2
    else
      if state.hasExpression
        return { ok: false, error: "syntax" }
      state.expression := arg
      state.hasExpression := true
      state.index := state.index + 1
  return { ok: true, mode: modeFromFlag(state.deg), ans: state.ans, hasExpression: state.hasExpression, expression: state.expression }

let runSingle(payload)
  let context = { mode: payload.mode, ans: payload.ans }
  let result = handleInputLine(payload.expression, context, false)
  if result.silent
    return
  if result.ok
    process.stdout.write(formatNumber(result.value) & "\n")
  else
    process.stderr.write(errorText(result.error) & "\n")
    process["exitCode"] := 1

let runBatch(payload)
  let context = { mode: payload.mode, ans: payload.ans }
  let input = fs.readFileSync(0, "utf8")
  let lines = input.split("\n")
  let state = { index: 0, stopped: false }
  while state.index < lines.length and not state.stopped
    let result = handleInputLine(lines[state.index], context, true)
    if result.stop
      state.stopped := true
    else if result.silent
      state.index := state.index + 1
    else if result.ok
      context.ans := result.value
      process.stdout.write(formatNumber(result.value) & "\n")
      state.index := state.index + 1
    else
      process.stdout.write(errorText(result.error) & "\n")
      state.index := state.index + 1

let main()
  let args = process.argv.slice(2)
  let cli = parseCli(args)
  if not cli.ok
    process.stderr.write(errorText(cli.error) & "\n")
    process["exitCode"] := 1
    return
  if cli.hasExpression
    runSingle(cli)
  else
    runBatch(cli)

main()
