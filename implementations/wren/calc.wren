// Polycalc engineering calculator — stdlib-only Wren (wren-cli 0.4) implementation.
//
// Expression evaluator with a hand-written tokenizer and recursive-descent
// parser. Errors are raised internally with Fiber.abort and caught at the
// top level with Fiber.try.

import "io" for Stdin, Stdout
import "os" for Process

// Internal protocol used by the calc.cmd / calc.sh launchers, which supply
// the process-level stderr output and exit status that wren-cli 0.4 does not
// expose to scripts.
var ERROR_MARKER = "#ERR#"
var INTERNAL_FLAG = "--__wrapped"

class Token {
  construct new(kind, value) {
    _kind = kind
    _value = value
  }

  kind { _kind }
  value { _value }

  toString { "%(_kind):%(_value)" }
}

class Constants {
  static pi { Num.pi }
  static e { 1.exp }
  static tau { Num.pi * 2 }
  static phi { (1 + 5.sqrt) / 2 }
  static ln2 { 2.log }
  static ln10 { 10.log }
  static degToRad { Num.pi / 180 }
  static radToDeg { 180 / Num.pi }

  static lookup(name) {
    if (name == "pi") return Constants.pi
    if (name == "e") return Constants.e
    if (name == "tau") return Constants.tau
    if (name == "phi") return Constants.phi
    return null
  }

  static functions {
    return {
      "sqrt": true, "cbrt": true, "abs": true, "ln": true, "log": true,
      "log2": true, "exp": true, "sin": true, "cos": true, "tan": true,
      "asin": true, "acos": true, "atan": true, "sinh": true, "cosh": true,
      "tanh": true, "asinh": true, "acosh": true, "atanh": true,
      "floor": true, "ceil": true, "round": true
    }
  }
}

class EvalResult {
  construct new(ok, value, error) {
    _ok = ok
    _value = value
    _error = error
  }

  static success(value) { EvalResult.new(true, value, null) }
  static failure(error) { EvalResult.new(false, 0, error) }

  ok { _ok }
  value { _value }
  error { _error }
}

class Lexer {
  static isDigitChar(ch) {
    var byte = ch.bytes[0]
    return byte >= 48 && byte <= 57
  }

  static isAlphaChar(ch) {
    var byte = ch.bytes[0]
    return (byte >= 65 && byte <= 90) || (byte >= 97 && byte <= 122) || byte == 95
  }

  static isAlnumChar(ch) {
    return Lexer.isAlphaChar(ch) || Lexer.isDigitChar(ch)
  }

  static isSpaceChar(ch) {
    var byte = ch.bytes[0]
    return byte == 32 || byte == 9 || byte == 10 || byte == 13 ||
           byte == 11 || byte == 12
  }

  static tokenize(source) {
    var tokens = []
    var i = 0
    var length = source.count

    while (i < length) {
      var ch = source[i]

      if (Lexer.isSpaceChar(ch)) {
        i = i + 1
      } else if (Lexer.isDigitChar(ch) ||
                 (ch == "." && i + 1 < length && Lexer.isDigitChar(source[i + 1]))) {
        var start = i
        while (i < length && Lexer.isDigitChar(source[i])) {
          i = i + 1
        }
        if (i < length && source[i] == ".") {
          i = i + 1
          while (i < length && Lexer.isDigitChar(source[i])) {
            i = i + 1
          }
        }

        // An exponent starts only when e/E is followed by an optional sign
        // and at least one digit. Otherwise the number ends before e/E.
        if (i < length && (source[i] == "e" || source[i] == "E")) {
          var j = i + 1
          if (j < length && (source[j] == "+" || source[j] == "-")) {
            j = j + 1
          }
          if (j < length && Lexer.isDigitChar(source[j])) {
            i = j + 1
            while (i < length && Lexer.isDigitChar(source[i])) {
              i = i + 1
            }
          }
        }

        tokens.add(Token.new("NUMBER", source[start...i]))
      } else if (Lexer.isAlphaChar(ch)) {
        var start = i
        while (i < length && Lexer.isAlnumChar(source[i])) {
          i = i + 1
        }
        tokens.add(Token.new("IDENT", source[start...i]))
      } else if (ch == "+" || ch == "-" || ch == "*" || ch == "/" || ch == "^") {
        tokens.add(Token.new("OP", ch))
        i = i + 1
      } else if (ch == "(") {
        tokens.add(Token.new("LPAREN", ch))
        i = i + 1
      } else if (ch == ")") {
        tokens.add(Token.new("RPAREN", ch))
        i = i + 1
      } else if (ch == "!") {
        tokens.add(Token.new("BANG", ch))
        i = i + 1
      } else if (ch == "\%") {
        tokens.add(Token.new("PERCENT", ch))
        i = i + 1
      } else {
        Fiber.abort("syntax")
      }
    }

    tokens.add(Token.new("EOF", ""))
    return tokens
  }
}

class Parser {
  construct new(tokens, ans, deg) {
    _tokens = tokens
    _pos = 0
    _ans = ans
    _deg = deg
    _functions = Constants.functions
  }

  peek { _tokens[_pos] }

  advance() {
    var token = _tokens[_pos]
    _pos = _pos + 1
    return token
  }

  parse() {
    if (peek.kind == "EOF") Fiber.abort("syntax")
    var value = parseAdd()
    if (peek.kind != "EOF") Fiber.abort("syntax")
    return Calculator.finite(value)
  }

  parseAdd() {
    var value = parseMul()
    while (peek.kind == "OP" && (peek.value == "+" || peek.value == "-")) {
      var op = advance().value
      var rhs = parseMul()
      if (op == "+") {
        value = Calculator.finite(value + rhs)
      } else {
        value = Calculator.finite(value - rhs)
      }
    }
    return value
  }

  parseMul() {
    var value = parseUnary()
    while (true) {
      var token = peek
      if (token.kind == "OP" && (token.value == "*" || token.value == "/")) {
        var op = advance().value
        var rhs = parseUnary()
        if (op == "*") {
          value = Calculator.finite(value * rhs)
        } else {
          if (rhs == 0) Fiber.abort("division by zero")
          value = Calculator.finite(value / rhs)
        }
      } else if (token.kind == "IDENT" && token.value == "mod") {
        advance()
        var rhs = parseUnary()
        if (rhs == 0) Fiber.abort("division by zero")
        value = Calculator.finite(value % rhs)
      } else if (token.kind == "LPAREN" ||
                 (token.kind == "IDENT" && token.value != "mod")) {
        // Implicit multiplication.
        var rhs = parseUnary()
        value = Calculator.finite(value * rhs)
      } else {
        break
      }
    }
    return value
  }

  parseUnary() {
    var token = peek
    if (token.kind == "OP" && (token.value == "+" || token.value == "-")) {
      advance()
      var value = parseUnary()
      if (token.value == "-") return Calculator.finite(-value)
      return value
    }
    return parsePower()
  }

  parsePower() {
    var base = parsePostfix()
    var token = peek
    if (token.kind == "OP" && token.value == "^") {
      advance()
      var exponent = parseUnary()
      return Calculator.power(base, exponent)
    }
    return base
  }

  parsePostfix() {
    var value = parsePrimary()
    while (true) {
      var token = peek
      if (token.kind == "BANG") {
        advance()
        value = Calculator.factorial(value)
      } else if (token.kind == "PERCENT") {
        advance()
        value = Calculator.finite(value / 100)
      } else {
        break
      }
    }
    return value
  }

  parsePrimary() {
    var token = peek

    if (token.kind == "NUMBER") {
      advance()
      return Calculator.parseNumber(token.value)
    }

    if (token.kind == "LPAREN") {
      advance()
      var value = parseAdd()
      if (peek.kind != "RPAREN") Fiber.abort("syntax")
      advance()
      return value
    }

    if (token.kind == "IDENT") {
      var name = token.value

      if (name == "ans") {
        advance()
        return Calculator.finite(_ans)
      }

      var constant = Constants.lookup(name)
      if (constant != null) {
        advance()
        return Calculator.finite(constant)
      }

      if (_functions.containsKey(name)) {
        advance()
        if (peek.kind != "LPAREN") Fiber.abort("syntax")
        advance()
        var argument = parseAdd()
        if (peek.kind != "RPAREN") Fiber.abort("syntax")
        advance()
        return Calculator.call(name, argument, _deg)
      }

      Fiber.abort("syntax")
    }

    Fiber.abort("syntax")
  }
}

class Calculator {
  static finite(value) {
    if (value.isNan || value.isInfinity) Fiber.abort("overflow")
    if (value == 0) return 0
    return value
  }

  static parseNumber(text) {
    var fiber = Fiber.new { Num.fromString(text) }
    var value = fiber.try()
    if (fiber.error != null) Fiber.abort("overflow")
    if (value == null) Fiber.abort("syntax")
    return Calculator.finite(value)
  }

  static parseNumberOrNull(text) {
    var fiber = Fiber.new { Num.fromString(text) }
    var value = fiber.try()
    if (fiber.error != null) return null
    return value
  }

  static factorial(x) {
    if (x.isNan || x.isInfinity) Fiber.abort("overflow")
    if (x < 0 || !x.isInteger) Fiber.abort("domain")
    if (x > 170) Fiber.abort("overflow")

    var result = 1
    var i = 2
    while (i <= x) {
      result = result * i
      i = i + 1
    }
    return Calculator.finite(result)
  }

  static power(base, exponent) {
    if (base == 0 && exponent < 0) Fiber.abort("domain")
    if (base < 0 && !exponent.isInteger) Fiber.abort("domain")
    return Calculator.finite(base.pow(exponent))
  }

  static sinh(x) {
    if (x == 0) return 0
    var magnitude = x.abs
    if (magnitude > 700) {
      // exp(x) may overflow even where sinh(x) is still finite.
      var half = Calculator.finite((magnitude - Constants.ln2).exp)
      if (x < 0) return -half
      return half
    }
    var result = (x.exp - (-x).exp) / 2
    return Calculator.finite(result)
  }

  static cosh(x) {
    if (x == 0) return 1
    var magnitude = x.abs
    if (magnitude > 700) {
      return Calculator.finite((magnitude - Constants.ln2).exp)
    }
    var result = (x.exp + (-x).exp) / 2
    return Calculator.finite(result)
  }

  static tanh(x) {
    if (x == 0) return 0
    if (x > 20) return 1
    if (x < -20) return -1
    var e = (-2 * x.abs).exp
    var result = (1 - e) / (1 + e)
    if (x < 0) return -result
    return result
  }

  static asinh(x) {
    if (x == 0) return 0
    var magnitude = x.abs
    var result
    if (magnitude > 1e150) {
      result = magnitude.log + Constants.ln2
    } else {
      result = (magnitude + (magnitude * magnitude + 1).sqrt).log
    }
    result = Calculator.finite(result)
    if (x < 0) return -result
    return result
  }

  static acosh(x) {
    if (x < 1) Fiber.abort("domain")
    if (x == 1) return 0
    var result
    if (x > 1e150) {
      result = x.log + Constants.ln2
    } else {
      result = (x + (x * x - 1).sqrt).log
    }
    return Calculator.finite(result)
  }

  static atanh(x) {
    if (x <= -1 || x >= 1) Fiber.abort("domain")
    if (x == 0) return 0
    var result = 0.5 * ((1 + x).log - (1 - x).log)
    return Calculator.finite(result)
  }

  static call(name, x, deg) {
    if (name == "sqrt") {
      if (x < 0) Fiber.abort("domain")
      return Calculator.finite(x.sqrt)
    }
    if (name == "cbrt") return Calculator.finite(x.cbrt)
    if (name == "abs") return Calculator.finite(x.abs)

    if (name == "ln") {
      if (x <= 0) Fiber.abort("domain")
      return Calculator.finite(x.log)
    }
    if (name == "log") {
      if (x <= 0) Fiber.abort("domain")
      return Calculator.finite(x.log / Constants.ln10)
    }
    if (name == "log2") {
      if (x <= 0) Fiber.abort("domain")
      return Calculator.finite(x.log2)
    }
    if (name == "exp") return Calculator.finite(x.exp)

    if (name == "sin" || name == "cos" || name == "tan") {
      var radians = x
      if (deg) radians = x * Constants.degToRad
      if (name == "sin") return Calculator.finite(radians.sin)
      if (name == "cos") return Calculator.finite(radians.cos)
      return Calculator.finite(radians.tan)
    }

    if (name == "asin" || name == "acos" || name == "atan") {
      if ((name == "asin" || name == "acos") && (x < -1 || x > 1)) {
        Fiber.abort("domain")
      }
      var result
      if (name == "asin") {
        result = x.asin
      } else if (name == "acos") {
        result = x.acos
      } else {
        result = x.atan
      }
      if (deg) result = result * Constants.radToDeg
      return Calculator.finite(result)
    }

    if (name == "sinh") return Calculator.sinh(x)
    if (name == "cosh") return Calculator.cosh(x)
    if (name == "tanh") return Calculator.tanh(x)
    if (name == "asinh") return Calculator.asinh(x)
    if (name == "acosh") return Calculator.acosh(x)
    if (name == "atanh") return Calculator.atanh(x)

    if (name == "floor") return Calculator.finite(x.floor)
    if (name == "ceil") return Calculator.finite(x.ceil)
    if (name == "round") return Calculator.finite(x.round)

    Fiber.abort("syntax")
  }

  static evaluate(expression, ans, deg) {
    var fiber = Fiber.new {
      var parser = Parser.new(Lexer.tokenize(expression), ans, deg)
      return parser.parse()
    }
    var value = fiber.try()

    if (fiber.error != null) {
      var kind = fiber.error.toString
      if (kind != "syntax" && kind != "division by zero" &&
          kind != "domain" && kind != "overflow") {
        kind = "overflow"
      }
      return EvalResult.failure(kind)
    }

    return EvalResult.success(value)
  }
}

class Cli {
  static formatNumber(value) {
    if (value == 0) return "0"
    return value.toString
  }

  static trimWhitespace(text) {
    var start = 0
    var end = text.count
    while (start < end && Lexer.isSpaceChar(text[start])) {
      start = start + 1
    }
    while (end > start && Lexer.isSpaceChar(text[end - 1])) {
      end = end - 1
    }
    return text[start...end]
  }

  static splitWhitespace(text) {
    var parts = []
    var current = ""
    for (i in 0...text.count) {
      var ch = text[i]
      if (Lexer.isSpaceChar(ch)) {
        if (current != "") {
          parts.add(current)
          current = ""
        }
      } else {
        current = current + ch
      }
    }
    if (current != "") parts.add(current)
    return parts
  }

  static equalsIgnoreCase(a, b) {
    if (a.count != b.count) return false
    for (i in 0...a.count) {
      var ca = a[i].bytes[0]
      var cb = b[i].bytes[0]
      if (ca >= 65 && ca <= 90) ca = ca + 32
      if (cb >= 65 && cb <= 90) cb = cb + 32
      if (ca != cb) return false
    }
    return true
  }

  static readLine() {
    var fiber = Fiber.new { Stdin.readLine() }
    var line = fiber.try()
    if (fiber.error != null) return null
    return line
  }

  static reportSingleShotError(wrapped, kind) {
    if (wrapped) {
      System.print(ERROR_MARKER + "Error: " + kind)
      Stdout.flush()
      return 0
    }
    // Unwrapped direct wren-cli invocation cannot set exit status 1, but it
    // can still send the error line to stderr via the runtime error reporter.
    Fiber.abort("Error: " + kind)
    return 0
  }

  static runStdin(deg, ans) {
    while (true) {
      var raw = Cli.readLine()
      if (raw == null) break
      var line = Cli.trimWhitespace(raw)
      if (line == "") break

      if (line.startsWith("#")) {
        var parts = Cli.splitWhitespace(line)
        var directive = parts[0]
        if (Cli.equalsIgnoreCase(directive, "#deg")) {
          deg = true
        } else if (Cli.equalsIgnoreCase(directive, "#rad")) {
          deg = false
        } else if (Cli.equalsIgnoreCase(directive, "#ans") && parts.count >= 2) {
          var parsed = Calculator.parseNumberOrNull(parts[1])
          if (parsed != null) ans = parsed
        }
      } else {
        var result = Calculator.evaluate(line, ans, deg)
        if (result.ok) {
          System.print(Cli.formatNumber(result.value))
          ans = result.value
        } else {
          System.print("Error: " + result.error)
        }
        Stdout.flush()
      }
    }
    return 0
  }

  static run(argv) {
    var wrapped = false
    var deg = false
    var ans = 0
    var positional = []
    var i = 0

    while (i < argv.count) {
      var arg = argv[i]
      if (arg == INTERNAL_FLAG) {
        wrapped = true
      } else if (arg == "--deg") {
        deg = true
      } else if (arg == "--rad") {
        deg = false
      } else if (arg == "--ans") {
        if (i + 1 >= argv.count) {
          return Cli.reportSingleShotError(wrapped, "syntax")
        }
        i = i + 1
        var parsed = Calculator.parseNumberOrNull(argv[i])
        if (parsed == null) {
          return Cli.reportSingleShotError(wrapped, "syntax")
        }
        ans = parsed
      } else if (arg == "--help" || arg == "-h") {
        System.print("Usage: calc.wren [--deg] [--rad] [--ans N] <expr>")
        return 0
      } else {
        positional.add(arg)
      }
      i = i + 1
    }

    if (positional.isEmpty) return Cli.runStdin(deg, ans)

    var expression = positional.join(" ")
    var result = Calculator.evaluate(expression, ans, deg)
    if (!result.ok) return Cli.reportSingleShotError(wrapped, result.error)

    System.print(Cli.formatNumber(result.value))
    Stdout.flush()
    return 0
  }
}

Cli.run(Process.arguments)
