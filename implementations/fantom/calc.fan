// Scientific calculator in Fantom JVM 1.0.84 (only std `sys` pod, no external dependencies).
// Build/run directly: fan calc.fan [--deg] [--ans <number>] "<expression>"   (or fan calc.fan)
// Stdin mode (no expression arg): one expression per line; blank line or EOF exits 0.
// Exit codes: 0 on success/stdin session, 1 on single-expression error (errors on stderr).
const class CalcErr : Err { new make(Str msg) : super(msg) {} }
class Token
{
  new make(Int k, Str t, Float n) { kind = k; text = t; num = n }
  Int kind; Str text; Float num
}
class Calc
{
  static const Int tEof := 0
  static const Int tNum := 1
  static const Int tPlus := 2
  static const Int tMinus := 3
  static const Int tStar := 4
  static const Int tSlash := 5
  static const Int tPow := 6
  static const Int tLParen := 7
  static const Int tRParen := 8
  static const Int tBang := 9
  static const Int tPct := 10
  static const Int tMod := 11
  static const Int tConst := 12
  static const Int tFunc := 13
  static const Float piVal := 3.141592653589793f
  static const Float ln2 := 0.6931471805599453f
  static const Float two52 := 4503599627370496.0f
  Bool deg := false
  Float ans := 0.0f
  Token[] tokens := Token[,]
  Int pos := 0
  static Void main(Str[] args) { Calc().run(args) }
  Void run(Str[] args)
  {
    Str? expr := null
    i := 0
    while (i < args.size)
    {
      a := args[i]
      if (a == "--deg") { deg = true; i++ }
      else if (a == "--ans")
      {
        if (i + 1 >= args.size) failCli("Error: syntax")
        try { ans = parseNumStrict(args[i + 1]) } catch (CalcErr e) { failCli(e.msg) }
        i += 2
      }
      else
      {
        if (expr != null) failCli("Error: syntax")
        expr = a; i++
      }
    }
    if (expr != null)
    {
      try { Env.cur.out.printLine(evaluate(expr, false)) }
      catch (CalcErr e) { failCli(e.msg) }
      catch (Err e) { failCli("Error: syntax") }
      Env.cur.out.flush()
      return
    }
    while (true)
    {
      line := Env.cur.in.readLine()
      if (line == null) break
      if (asciiTrim(line).isEmpty) break
      try { out := evaluate(line, true); if (out != null) Env.cur.out.printLine(out) }
      catch (CalcErr e) { Env.cur.out.printLine(e.msg) }
      catch (Err e) { Env.cur.out.printLine("Error: syntax") }
      Env.cur.out.flush()
    }
    Env.cur.out.flush()
  }
  Void failCli(Str msg)
  {
    Env.cur.err.printLine(msg)
    Env.cur.err.flush()
    Env.cur.out.flush()
    Env.cur.exit(1)
  }
  Bool isSpace(Int c) { return c == 32 || c == 9 || c == 10 || c == 13 || c == 11 || c == 12 }
  Bool isAlpha(Int c) { return (c >= 97 && c <= 122) || (c >= 65 && c <= 90) }
  Bool isDigit(Int c) { return c >= 48 && c <= 57 }
  Str asciiTrim(Str s)
  {
    a := 0; b := s.size
    while (a < b && isSpace(s[a])) a++
    while (b > a && isSpace(s[b - 1])) b--
    if (a >= b) return ""
    return s[a..<b]
  }
  Int scanNumber(Str s, Int start, Bool allowSign)
  {
    n := s.size; i := start
    if (allowSign && i < n && (s[i] == 43 || s[i] == 45)) i++
    d1 := 0; d2 := 0
    while (i < n && isDigit(s[i])) { i++; d1++ }
    if (i < n && s[i] == 46)
    {
      i++
      while (i < n && isDigit(s[i])) { i++; d2++ }
    }
    if (d1 == 0 && d2 == 0) throw CalcErr("Error: syntax")
    if (i < n && (s[i] == 101 || s[i] == 69))
    {
      j := i + 1
      if (j < n && (s[j] == 43 || s[j] == 45)) j++
      k := j
      while (k < n && isDigit(s[k])) k++
      if (k > j) i = k
    }
    return i
  }
  Float parseNumStrict(Str s)
  {
    v := Float.fromStr(asciiTrim(s), false)
    if (v == null) throw CalcErr("Error: syntax")
    return checkFinite(v)
  }
  Bool isFunc(Str w)
  {
    return w == "sqrt" || w == "cbrt" || w == "abs" || w == "ln" || w == "log" || w == "log2" ||
      w == "exp" || w == "sin" || w == "cos" || w == "tan" || w == "asin" || w == "acos" || w == "atan" ||
      w == "sinh" || w == "cosh" || w == "tanh" || w == "asinh" || w == "acosh" || w == "atanh" ||
      w == "floor" || w == "ceil" || w == "round"
  }
  Token[] tokenize(Str s)
  {
    t := Token[,]; n := s.size; i := 0
    while (i < n)
    {
      c := s[i]
      if (isSpace(c)) { i++; continue }
      if (isDigit(c) || c == 46)
      {
        end := scanNumber(s, i, false)
        t.add(Token(tNum, "", parseNumStrict(s[i..<end]))); i = end
        continue
      }
      if (isAlpha(c))
      {
        start := i
        while (i < n && (isAlpha(s[i]) || isDigit(s[i]))) i++
        w := s[start..<i]
        if (w == "mod") t.add(Token(tMod, w, 0f))
      else if (w == "pi" || w == "e" || w == "tau" || w == "phi" || w == "ans") t.add(Token(tConst, w, 0f))
      else if (isFunc(w)) t.add(Token(tFunc, w, 0f))
      else throw CalcErr("Error: syntax")
        continue
      }
      kind := -1
      if (c == 43) kind = tPlus
      else if (c == 45) kind = tMinus
      else if (c == 42) kind = tStar
      else if (c == 47) kind = tSlash
      else if (c == 94) kind = tPow
      else if (c == 40) kind = tLParen
      else if (c == 41) kind = tRParen
      else if (c == 33) kind = tBang
      else if (c == 37) kind = tPct
      if (kind < 0) throw CalcErr("Error: syntax")
      t.add(Token(kind, "", 0f)); i++
    }
    t.add(Token(tEof, "", 0f))
    return t
  }
  Token peek() { return tokens[pos] }
  Token next() { t := tokens[pos]; if (pos < tokens.size - 1) pos++; return t }
  Void expect(Int k) { if (peek.kind != k) throw CalcErr("Error: syntax"); next() }
  Str? evaluate(Str s, Bool emptyOk)
  {
    line := asciiTrim(s)
    if (emptyOk && line.startsWith("#"))
    {
      if (line == "#deg") deg = true
      else if (line == "#rad") deg = false
      else if (line.startsWith("#ans") && line.size > 4 && isSpace(line[4]))
      {
        value := asciiTrim(line[4..-1])
        if (value.isEmpty || scanNumber(value, 0, true) != value.size) throw CalcErr("Error: syntax")
        ans = parseNumStrict(value)
      }
      else throw CalcErr("Error: syntax")
      return null
    }
    tokens = tokenize(s); pos = 0
    if (peek.kind == tEof) { if (emptyOk) return null; throw CalcErr("Error: syntax") }
    v := checkFinite(parseAdd())
    if (peek.kind != tEof) throw CalcErr("Error: syntax")
    ans = v
    return formatNum(v)
  }
  Float parseAdd()
  {
    left := parseMul()
    while (peek.kind == tPlus || peek.kind == tMinus)
    {
      op := next().kind; r := parseMul()
      left = checkFinite(op == tPlus ? left + r : left - r)
    }
    return left
  }
  Float parseMul()
  {
    left := parseUnary()
    while (true)
    {
      k := peek.kind
      if (k == tStar) { next(); left = checkFinite(left * parseUnary()) }
      else if (k == tSlash) { next(); r := parseUnary(); if (r == 0f) throw CalcErr("Error: division by zero"); left = checkFinite(left / r) }
      else if (k == tMod) { next(); r := parseUnary(); if (r == 0f) throw CalcErr("Error: division by zero"); left = checkFinite(left % r) }
      else if (k == tConst || k == tFunc || k == tLParen) left = checkFinite(left * parseUnary())
      else break
    }
    return left
  }
  Float parseUnary()
  {
    if (peek.kind == tPlus) { next(); return parseUnary() }
    if (peek.kind == tMinus) { next(); return -parseUnary() }
    return parsePower()
  }
  Float parsePower()
  {
    b := parsePostfix()
    if (peek.kind == tPow) { next(); return powerVal(b, parseUnary()) }
    return b
  }
  Float parsePostfix()
  {
    v := parseAtom()
    while (peek.kind == tBang || peek.kind == tPct)
    {
      if (next().kind == tBang) v = factorial(v)
      else v = v / 100f
    }
    return v
  }
  Float parseAtom()
  {
    t := peek
    if (t.kind == tNum) { next(); return t.num }
    if (t.kind == tConst)
    {
      next()
      if (t.text == "pi") return piVal
      if (t.text == "e") return 2.718281828459045f
      if (t.text == "tau") return 6.283185307179586f
      if (t.text == "phi") return 1.618033988749895f
      return ans
    }
    if (t.kind == tFunc) { name := next().text; expect(tLParen); arg := parseAdd(); expect(tRParen); return applyFunc(name, arg) }
    if (t.kind == tLParen) { next(); v := parseAdd(); expect(tRParen); return v }
    throw CalcErr("Error: syntax")
  }
  Float checkFinite(Float x) { if (x.isNaN || x == Float.posInf || x == Float.negInf) throw CalcErr("Error: overflow"); return x }
  Float floorVal(Float x)
  {
    if (x >= two52 || x <= -two52) return x
    i := x.toInt; f := i.toFloat()
    return x < f ? (i - 1).toFloat : f
  }
  Float ceilVal(Float x)
  {
    if (x >= two52 || x <= -two52) return x
    i := x.toInt; f := i.toFloat()
    return x > f ? (i + 1).toFloat : f
  }
  Float roundVal(Float x)
  {
    if (x >= two52 || x <= -two52) return x
    i := x.toInt; f := i.toFloat(); frac := x - f
    if (frac >= 0.5f) return (i + 1).toFloat
    if (frac <= -0.5f) return (i - 1).toFloat
    return f
  }
  Float factorial(Float x)
  {
    if (x < 0f || x != floorVal(x)) throw CalcErr("Error: domain")
    if (x > 170f) throw CalcErr("Error: overflow")
    n := x.toInt; r := 1f
    for (i:=2;i<=n;i++) r = r * i.toFloat
    return checkFinite(r)
  }
  Float powerVal(Float a, Float b)
  {
    if (a == 0f) { if (b < 0f) throw CalcErr("Error: domain"); return b == 0f ? 1f : 0f }
    if (a < 0f && b != floorVal(b)) throw CalcErr("Error: domain")
    return checkFinite(a.pow(b))
  }
  Float applyFunc(Str n, Float x)
  {
    r := 0f
    if (n == "sqrt") { if (x < 0f) throw CalcErr("Error: domain"); r = x.sqrt }
      else if (n == "cbrt")
    {
      a := x.abs(); c := a.pow(1f / 3f)
      if (c != 0f) c = (2f * c + a / (c * c)) / 3f
      if (c != 0f) c = (2f * c + a / (c * c)) / 3f
      r = x < 0f ? -c : c
    }
      else if (n == "abs") r = x.abs
      else if (n == "ln") { if (x <= 0f) throw CalcErr("Error: domain"); r = x.log }
      else if (n == "log") { if (x <= 0f) throw CalcErr("Error: domain"); r = x.log10 }
      else if (n == "log2") { if (x <= 0f) throw CalcErr("Error: domain"); r = x.log / ln2 }
      else if (n == "exp") r = x.exp
      else if (n == "sin") r = (deg ? x * piVal / 180f : x).sin
      else if (n == "cos") r = (deg ? x * piVal / 180f : x).cos
      else if (n == "tan") r = (deg ? x * piVal / 180f : x).tan
      else if (n == "asin") { if (x < -1f || x > 1f) throw CalcErr("Error: domain"); r = x.asin; if (deg) r = r * 180f / piVal }
      else if (n == "acos") { if (x < -1f || x > 1f) throw CalcErr("Error: domain"); r = x.acos; if (deg) r = r * 180f / piVal }
      else if (n == "atan") { r = x.atan; if (deg) r = r * 180f / piVal }
      else if (n == "sinh") r = x.sinh
      else if (n == "cosh") r = x.cosh
      else if (n == "tanh") r = x.tanh
      else if (n == "asinh")
    {
      a := x.abs(); v := a > 1e100f ? a.log + ln2 : (a + (a * a + 1f).sqrt).log
      r = x < 0f ? -v : v
    }
      else if (n == "acosh") { if (x < 1f) throw CalcErr("Error: domain"); r = x > 1e100f ? x.log + ln2 : (x + ((x - 1f) * (x + 1f)).sqrt).log }
      else if (n == "atanh") { if (x <= -1f || x >= 1f) throw CalcErr("Error: domain"); r = 0.5f * ((1f + x) / (1f - x)).log }
      else if (n == "floor") r = floorVal(x)
      else if (n == "ceil") r = ceilVal(x)
      else if (n == "round") r = roundVal(x)
      else throw CalcErr("Error: syntax")
    return checkFinite(r)
  }
  Str formatNum(Float v) { return v == 0f ? "0" : v.toStr }
}
