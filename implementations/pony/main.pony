use "format"

class val Token
  let kind: String
  let value: String

  new val create(kind': String, value': String) =>
    kind = kind'
    value = value'

primitive Calc
  fun is_digit(b: U8): Bool =>
    (b >= '0') and (b <= '9')

  fun is_alpha(b: U8): Bool =>
    ((b >= 'a') and (b <= 'z')) or ((b >= 'A') and (b <= 'Z')) or (b == '_')

  fun is_alnum(b: U8): Bool =>
    is_digit(b) or is_alpha(b)

  fun is_space(b: U8): Bool =>
    (b == 0x20) or (b == 0x09) or (b == 0x0D) or (b == 0x0A) or
      (b == 0x0C) or (b == 0x0B)

  fun byte_at(s: String, i: USize): U8 =>
    try s(i)? else U8(0) end

  fun strip_ws(s: String): String =>
    var start: USize = 0
    var stop: USize = s.size()
    while (start < stop) and is_space(byte_at(s, start)) do
      start = start + 1
    end
    while (stop > start) and is_space(byte_at(s, stop - 1)) do
      stop = stop - 1
    end
    s.substring(start.isize(), stop.isize())

  fun is_function(name: String): Bool =>
    (name == "sqrt") or (name == "cbrt") or (name == "abs") or
    (name == "ln") or (name == "log") or (name == "log2") or (name == "exp") or
    (name == "sin") or (name == "cos") or (name == "tan") or
    (name == "asin") or (name == "acos") or (name == "atan") or
    (name == "sinh") or (name == "cosh") or (name == "tanh") or
    (name == "asinh") or (name == "acosh") or (name == "atanh") or
    (name == "floor") or (name == "ceil") or (name == "round")

  fun tokenize(src: String, out: Array[Token val]): String =>
    var i: USize = 0
    let n = src.size()
    while i < n do
      let c = byte_at(src, i)
      if is_space(c) then
        i = i + 1
      elseif is_digit(c) or (((c == '.') and ((i + 1) < n)) and is_digit(byte_at(src, i + 1))) then
        let start = i
        while (i < n) and is_digit(byte_at(src, i)) do
          i = i + 1
        end
        if (i < n) and (byte_at(src, i) == '.') then
          i = i + 1
          while (i < n) and is_digit(byte_at(src, i)) do
            i = i + 1
          end
        end
        if (i < n) and ((byte_at(src, i) == 'e') or (byte_at(src, i) == 'E')) then
          var j = i + 1
          if (j < n) and ((byte_at(src, j) == '+') or (byte_at(src, j) == '-')) then
            j = j + 1
          end
          if (j < n) and is_digit(byte_at(src, j)) then
            i = j + 1
            while (i < n) and is_digit(byte_at(src, i)) do
              i = i + 1
            end
          end
        end
        out.push(Token("NUMBER", src.substring(start.isize(), i.isize())))
      elseif is_alpha(c) then
        let start = i
        while (i < n) and is_alnum(byte_at(src, i)) do
          i = i + 1
        end
        out.push(Token("IDENT", src.substring(start.isize(), i.isize())))
      elseif (c == '+') or (c == '-') or (c == '*') or (c == '/') or (c == '^') then
        out.push(Token("OP", src.substring(i.isize(), (i + 1).isize())))
        i = i + 1
      elseif c == '(' then
        out.push(Token("LPAREN", "("))
        i = i + 1
      elseif c == ')' then
        out.push(Token("RPAREN", ")"))
        i = i + 1
      elseif c == '!' then
        out.push(Token("BANG", "!"))
        i = i + 1
      elseif c == '%' then
        out.push(Token("PERCENT", "%"))
        i = i + 1
      else
        return "syntax"
      end
    end
    out.push(Token("EOF", ""))
    ""

  fun evaluate(expr: String, ans: F64, deg: Bool): (F64, String) =>
    let tokens = Array[Token val]
    let tok_err = tokenize(expr, tokens)
    if tok_err != "" then
      return (0.0, tok_err)
    end
    let parser = Parser(tokens, ans, deg)
    let value = parser.parse()
    (value, parser.errorKind)

  fun format_number(x: F64): String =>
    if x == 0.0 then
      "0"
    else
      Format.float[F64](x, FormatGeneral, PrefixDefault, 17)
    end

class Parser
  let tokens: Array[Token val]
  var pos: USize
  var ans: F64
  var deg: Bool
  var errorKind: String

  new create(tokens': Array[Token val], ans': F64, deg': Bool) =>
    tokens = tokens'
    pos = 0
    ans = ans'
    deg = deg'
    errorKind = ""

  fun ref fail(kind: String): F64 =>
    if errorKind == "" then
      errorKind = kind
    end
    0.0

  fun ref finite(x: F64): F64 =>
    if not x.finite() then
      return fail("overflow")
    end
    x

  fun ref peekKind(): String =>
    try (tokens(pos)?).kind else "EOF" end

  fun ref peekValue(): String =>
    try (tokens(pos)?).value else "" end

  fun ref advance() =>
    if pos < tokens.size() then
      pos = pos + 1
    end

  fun ref parse(): F64 =>
    if peekKind() == "EOF" then
      return fail("syntax")
    end
    let value = parseAdd()
    if errorKind != "" then
      return 0.0
    end
    if peekKind() != "EOF" then
      return fail("syntax")
    end
    finite(value)

  fun ref parseAdd(): F64 =>
    var value = parseMul()
    while (errorKind == "") and (peekKind() == "OP") and
      ((peekValue() == "+") or (peekValue() == "-"))
    do
      let op = peekValue()
      advance()
      let rhs = parseMul()
      if errorKind != "" then
        return 0.0
      end
      if op == "+" then
        value = finite(value + rhs)
      else
        value = finite(value - rhs)
      end
    end
    value

  fun ref parseMul(): F64 =>
    var value = parseUnary()
    while errorKind == "" do
      let k = peekKind()
      let v = peekValue()
      if (k == "OP") and ((v == "*") or (v == "/")) then
        advance()
        let rhs = parseUnary()
        if errorKind != "" then
          return 0.0
        end
        if v == "*" then
          value = finite(value * rhs)
        else
          if rhs == 0.0 then
            return fail("division by zero")
          end
          value = finite(value / rhs)
        end
      elseif (k == "IDENT") and (v == "mod") then
        advance()
        let rhs = parseUnary()
        if errorKind != "" then
          return 0.0
        end
        if rhs == 0.0 then
          return fail("division by zero")
        end
        value = finite(value % rhs)
      elseif (k == "LPAREN") or ((k == "IDENT") and (v != "mod")) then
        let rhs = parseUnary()
        if errorKind != "" then
          return 0.0
        end
        value = finite(value * rhs)
      else
        break
      end
    end
    value

  fun ref parseUnary(): F64 =>
    let k = peekKind()
    let v = peekValue()
    if (k == "OP") and ((v == "+") or (v == "-")) then
      advance()
      let inner = parseUnary()
      if errorKind != "" then
        return 0.0
      end
      if v == "-" then
        finite(-inner)
      else
        inner
      end
    else
      parsePower()
    end

  fun ref parsePower(): F64 =>
    let base = parsePostfix()
    if errorKind != "" then
      return 0.0
    end
    if (peekKind() == "OP") and (peekValue() == "^") then
      advance()
      let exponent = parseUnary()
      if errorKind != "" then
        return 0.0
      end
      return power(base, exponent)
    end
    base

  fun ref parsePostfix(): F64 =>
    var value = parsePrimary()
    while (errorKind == "") and
      ((peekKind() == "BANG") or (peekKind() == "PERCENT"))
    do
      let k = peekKind()
      advance()
      if k == "BANG" then
        value = factorial(value)
      else
        value = finite(value / 100.0)
      end
    end
    value

  fun ref parsePrimary(): F64 =>
    let k = peekKind()
    let name = peekValue()
    if k == "NUMBER" then
      advance()
      return parseNumberText(name)
    end
    if k == "LPAREN" then
      advance()
      let value = parseAdd()
      if errorKind != "" then
        return 0.0
      end
      if peekKind() != "RPAREN" then
        return fail("syntax")
      end
      advance()
      return value
    end
    if k == "IDENT" then
      if name == "ans" then
        advance()
        return finite(ans)
      end
      if name == "pi" then
        advance()
        return 3.141592653589793
      end
      if name == "e" then
        advance()
        return 2.718281828459045
      end
      if name == "tau" then
        advance()
        return 6.283185307179586
      end
      if name == "phi" then
        advance()
        return 1.618033988749895
      end
      if Calc.is_function(name) then
        advance()
        if peekKind() != "LPAREN" then
          return fail("syntax")
        end
        advance()
        let arg = parseAdd()
        if errorKind != "" then
          return 0.0
        end
        if peekKind() != "RPAREN" then
          return fail("syntax")
        end
        advance()
        return call(name, arg)
      end
    end
    fail("syntax")

  fun ref parseNumberText(text: String): F64 =>
    try
      let v = text.f64()?
      finite(v)
    else
      fail("overflow")
    end

  fun ref factorial(x: F64): F64 =>
    if not x.finite() then
      return fail("overflow")
    end
    if (x < 0.0) or (x != x.floor()) then
      return fail("domain")
    end
    if x > 170.0 then
      return fail("overflow")
    end
    var result: F64 = 1.0
    var k: F64 = 2.0
    while k <= x do
      result = result * k
      k = k + 1.0
    end
    finite(result)

  fun ref power(base: F64, exponent: F64): F64 =>
    if exponent == 0.0 then
      return 1.0
    end
    if base == 0.0 then
      if exponent < 0.0 then
        return fail("domain")
      end
      return 0.0
    end
    if base < 0.0 then
      if exponent.trunc() != exponent then
        return fail("domain")
      end
    end
    finite(base.pow(exponent))

  fun ref call(name: String, x: F64): F64 =>
    if not x.finite() then
      return fail("overflow")
    end
    let pi: F64 = 3.141592653589793
    let deg2rad: F64 = pi / 180.0
    let rad2deg: F64 = 180.0 / pi
    if name == "sqrt" then
      if x < 0.0 then return fail("domain") end
      return finite(x.sqrt())
    end
    if name == "cbrt" then return finite(x.cbrt()) end
    if name == "abs" then return finite(x.abs()) end
    if name == "ln" then
      if x <= 0.0 then return fail("domain") end
      return finite(x.log())
    end
    if name == "log" then
      if x <= 0.0 then return fail("domain") end
      return finite(x.log10())
    end
    if name == "log2" then
      if x <= 0.0 then return fail("domain") end
      return finite(x.log2())
    end
    if name == "exp" then return finite(x.exp()) end
    if name == "sin" then
      let r = if deg then x * deg2rad else x end
      return finite(r.sin())
    end
    if name == "cos" then
      let r = if deg then x * deg2rad else x end
      return finite(r.cos())
    end
    if name == "tan" then
      let r = if deg then x * deg2rad else x end
      return finite(r.tan())
    end
    if name == "asin" then
      if (x < -1.0) or (x > 1.0) then return fail("domain") end
      let r = x.asin()
      return finite(if deg then r * rad2deg else r end)
    end
    if name == "acos" then
      if (x < -1.0) or (x > 1.0) then return fail("domain") end
      let r = x.acos()
      return finite(if deg then r * rad2deg else r end)
    end
    if name == "atan" then
      let r = x.atan()
      return finite(if deg then r * rad2deg else r end)
    end
    if name == "sinh" then return finite(x.sinh()) end
    if name == "cosh" then return finite(x.cosh()) end
    if name == "tanh" then return finite(x.tanh()) end
    if name == "asinh" then return finite(x.asinh()) end
    if name == "acosh" then
      if x < 1.0 then return fail("domain") end
      return finite(x.acosh())
    end
    if name == "atanh" then
      if (x <= -1.0) or (x >= 1.0) then return fail("domain") end
      return finite(x.atanh())
    end
    if name == "floor" then return finite(x.floor()) end
    if name == "ceil" then return finite(x.ceil()) end
    if name == "round" then return finite(x.round()) end
    fail("syntax")

class StdinHandler is InputNotify
  let env: Env
  var deg: Bool
  var ans: F64
  var buf: String
  var done: Bool

  new create(env': Env, deg': Bool, ans': F64) =>
    env = env'
    deg = deg'
    ans = ans'
    buf = ""
    done = false

  fun ref apply(data: Array[U8] iso) =>
    if done then
      return
    end
    buf = buf + String.from_iso_array(consume data)
    var keep_going = true
    var idx: USize = 0
    var line_start: USize = 0
    let n = buf.size()
    while keep_going and (idx < n) do
      if Calc.byte_at(buf, idx) == 0x0A then
        keep_going = process_line(buf.substring(line_start.isize(), idx.isize()))
        line_start = idx + 1
      end
      idx = idx + 1
    end
    buf = buf.substring(line_start.isize(), n.isize())
    env.out.flush()
    if not keep_going then
      finish()
    end

  fun ref dispose() =>
    if done then
      return
    end
    if Calc.strip_ws(buf) != "" then
      process_line(buf)
    end
    buf = ""
    finish()

  fun ref finish() =>
    if not done then
      done = true
      env.out.flush()
      env.input.dispose()
      env.exitcode(0)
    end

  fun ref process_line(raw_line: String): Bool =>
    let line = Calc.strip_ws(raw_line)
    if line == "" then
      return false
    end
    if Calc.byte_at(line, 0) == '#' then
      var sp: USize = 0
      while (sp < line.size()) and (not Calc.is_space(Calc.byte_at(line, sp))) do
        sp = sp + 1
      end
      let directive = line.substring(0, sp.isize()).lower()
      if directive == "#deg" then
        deg = true
      elseif directive == "#rad" then
        deg = false
      elseif directive == "#ans" then
        var p2 = sp
        while (p2 < line.size()) and Calc.is_space(Calc.byte_at(line, p2)) do
          p2 = p2 + 1
        end
        var e2 = p2
        while (e2 < line.size()) and (not Calc.is_space(Calc.byte_at(line, e2))) do
          e2 = e2 + 1
        end
        if e2 > p2 then
          let num_text = line.substring(p2.isize(), e2.isize())
          try
            ans = num_text.f64()?
          end
        end
      end
      return true
    end
    (let value, let kind) = Calc.evaluate(line, ans, deg)
    if kind != "" then
      env.out.print("Error: " + kind)
    else
      env.out.print(Calc.format_number(value))
      ans = value
    end
    true

actor Main
  new create(env: Env) =>
    var deg = false
    var ans: F64 = 0.0
    let pos_args = Array[String]
    var cli_err = ""
    var i: USize = 1
    while i < env.args.size() do
      let arg = try env.args(i)? else "" end
      if arg == "--deg" then
        deg = true
      elseif arg == "--rad" then
        deg = false
      elseif arg == "--ans" then
        i = i + 1
        if i >= env.args.size() then
          cli_err = "syntax"
          break
        end
        let raw_val = try env.args(i)? else "" end
        try
          ans = Calc.strip_ws(raw_val).f64()?
        else
          cli_err = "syntax"
          break
        end
      elseif (arg == "--help") or (arg == "-h") then
        env.out.print("Usage: pony [--deg] [--rad] [--ans N] <expr>")
        env.out.flush()
        env.exitcode(0)
        return
      else
        pos_args.push(arg)
      end
      i = i + 1
    end

    if cli_err != "" then
      env.err.print("Error: " + cli_err)
      env.err.flush()
      env.exitcode(1)
      return
    end

    if pos_args.size() == 0 then
      env.input(recover StdinHandler(env, deg, ans) end, 65536)
      return
    end

    var expr = ""
    var j: USize = 0
    while j < pos_args.size() do
      let part = try pos_args(j)? else "" end
      if j > 0 then
        expr = expr + " "
      end
      expr = expr + part
      j = j + 1
    end

    (let value, let kind) = Calc.evaluate(expr, ans, deg)
    if kind != "" then
      env.err.print("Error: " + kind)
      env.err.flush()
      env.exitcode(1)
    else
      env.out.print(Calc.format_number(value))
      env.out.flush()
      env.exitcode(0)
    end
