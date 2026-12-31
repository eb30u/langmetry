//> using scala 3.3.6

import java.io.{BufferedReader, InputStreamReader}
import java.lang.{Double as JDouble, Math}
import scala.collection.mutable.ArrayBuffer
import scala.util.control.NoStackTrace

/** Polycalc engineering calculator — stdlib-only Scala 3 implementation. */
object Calc:

  private final class CalcError(val kind: String)
      extends RuntimeException(kind)
      with NoStackTrace

  private def fail(kind: String): Nothing = throw new CalcError(kind)

  private def finite(value: Double): Double =
    if JDouble.isFinite(value) then value else fail("overflow")

  // -------------------------------------------------------------------------
  // Tokenizer
  // -------------------------------------------------------------------------

  private enum TokenKind:
    case Number, Ident, Op, LParen, RParen, Bang, Percent, Eof

  private final case class Token(kind: TokenKind, text: String)

  private def isDigit(ch: Char): Boolean = ch >= '0' && ch <= '9'

  private def isIdentStart(ch: Char): Boolean =
    Character.isLetter(ch) || ch == '_'

  private def isIdentPart(ch: Char): Boolean =
    Character.isLetterOrDigit(ch) || ch == '_'

  private def isSpace(ch: Char): Boolean =
    ch == ' ' || ch == '\t' || ch == '\r' || ch == '\n' || ch == '\f' || ch == '\u000B'

  private def tokenize(src: String): Vector[Token] =
    val tokens = ArrayBuffer.empty[Token]
    val n = src.length
    var i = 0
    while i < n do
      val ch = src.charAt(i)
      if isSpace(ch) then
        i += 1
      else if isDigit(ch) || (ch == '.' && i + 1 < n && isDigit(src.charAt(i + 1))) then
        val start = i
        while i < n && isDigit(src.charAt(i)) do i += 1
        if i < n && src.charAt(i) == '.' then
          i += 1
          while i < n && isDigit(src.charAt(i)) do i += 1
        // `e`/`E` starts an exponent only when followed by an optional sign
        // and at least one digit; otherwise the number ends before the `e`.
        if i < n && (src.charAt(i) == 'e' || src.charAt(i) == 'E') then
          var j = i + 1
          if j < n && (src.charAt(j) == '+' || src.charAt(j) == '-') then j += 1
          if j < n && isDigit(src.charAt(j)) then
            i = j + 1
            while i < n && isDigit(src.charAt(i)) do i += 1
        tokens += Token(TokenKind.Number, src.substring(start, i))
      else if isIdentStart(ch) then
        val start = i
        while i < n && isIdentPart(src.charAt(i)) do i += 1
        tokens += Token(TokenKind.Ident, src.substring(start, i))
      else
        ch match
          case '+' | '-' | '*' | '/' | '^' =>
            tokens += Token(TokenKind.Op, ch.toString)
            i += 1
          case '(' =>
            tokens += Token(TokenKind.LParen, "(")
            i += 1
          case ')' =>
            tokens += Token(TokenKind.RParen, ")")
            i += 1
          case '!' =>
            tokens += Token(TokenKind.Bang, "!")
            i += 1
          case '%' =>
            tokens += Token(TokenKind.Percent, "%")
            i += 1
          case _ =>
            fail("syntax")
    tokens += Token(TokenKind.Eof, "")
    tokens.toVector

  // -------------------------------------------------------------------------
  // Constants, functions, operators
  // -------------------------------------------------------------------------

  private val Constants: Map[String, Double] = Map(
    "pi" -> Math.PI,
    "e" -> Math.E,
    "tau" -> 2.0 * Math.PI,
    "phi" -> (1.0 + Math.sqrt(5.0)) / 2.0
  )

  private val Functions: Set[String] = Set(
    "sqrt", "cbrt", "abs", "ln", "log", "log2", "exp",
    "sin", "cos", "tan", "asin", "acos", "atan",
    "sinh", "cosh", "tanh", "asinh", "acosh", "atanh",
    "floor", "ceil", "round"
  )

  private def factorial(x: Double): Double =
    if !JDouble.isFinite(x) then fail("overflow")
    else if x < 0.0 || x != Math.floor(x) then fail("domain")
    else if x > 170.0 then fail("overflow")
    else
      var result = 1.0
      var k = 2
      while k <= x.toInt do
        result *= k
        k += 1
      finite(result)

  private def power(base: Double, exponent: Double): Double =
    if base == 0.0 && exponent < 0.0 then fail("domain")
    else if base < 0.0 && exponent != Math.floor(exponent) then fail("domain")
    else
      val result = Math.pow(base, exponent)
      if JDouble.isNaN(result) then fail("domain")
      else finite(result)

  private def evaluateFunction(name: String, x: Double, deg: Boolean): Double =
    name match
      case "sqrt" =>
        if x < 0.0 then fail("domain") else finite(Math.sqrt(x))
      case "cbrt" =>
        finite(Math.cbrt(x))
      case "abs" =>
        finite(Math.abs(x))
      case "ln" =>
        if x <= 0.0 then fail("domain") else finite(Math.log(x))
      case "log" =>
        if x <= 0.0 then fail("domain") else finite(Math.log10(x))
      case "log2" =>
        if x <= 0.0 then fail("domain") else finite(Math.log(x) / Math.log(2.0))
      case "exp" =>
        finite(Math.exp(x))
      case "sin" =>
        finite(Math.sin(if deg then Math.toRadians(x) else x))
      case "cos" =>
        finite(Math.cos(if deg then Math.toRadians(x) else x))
      case "tan" =>
        finite(Math.tan(if deg then Math.toRadians(x) else x))
      case "asin" =>
        if x < -1.0 || x > 1.0 then fail("domain")
        else finite(if deg then Math.toDegrees(Math.asin(x)) else Math.asin(x))
      case "acos" =>
        if x < -1.0 || x > 1.0 then fail("domain")
        else finite(if deg then Math.toDegrees(Math.acos(x)) else Math.acos(x))
      case "atan" =>
        finite(if deg then Math.toDegrees(Math.atan(x)) else Math.atan(x))
      case "sinh" =>
        finite(Math.sinh(x))
      case "cosh" =>
        finite(Math.cosh(x))
      case "tanh" =>
        finite(Math.tanh(x))
      case "asinh" =>
        finite(Math.copySign(Math.log(Math.abs(x) + Math.hypot(x, 1.0)), x))
      case "acosh" =>
        if x < 1.0 then fail("domain")
        else finite(Math.log(x + Math.sqrt(x - 1.0) * Math.sqrt(x + 1.0)))
      case "atanh" =>
        if x <= -1.0 || x >= 1.0 then fail("domain")
        else finite(0.5 * Math.log((1.0 + x) / (1.0 - x)))
      case "floor" =>
        finite(Math.floor(x))
      case "ceil" =>
        finite(Math.ceil(x))
      case "round" =>
        if x >= 0.0 then finite(Math.floor(x + 0.5))
        else finite(Math.ceil(x - 0.5))
      case _ =>
        fail("syntax")

  // -------------------------------------------------------------------------
  // Recursive-descent parser and evaluator
  // -------------------------------------------------------------------------

  private final class Parser(tokens: Vector[Token], ans: Double, deg: Boolean):
    private var pos = 0

    private def peek: Token = tokens(pos)

    private def advance(): Token =
      val tok = tokens(pos)
      pos += 1
      tok

    private def peekOp(op: String): Boolean =
      val tok = peek
      tok.kind == TokenKind.Op && tok.text == op

    def parse(): Double =
      if peek.kind == TokenKind.Eof then fail("syntax")
      val value = parseAdd()
      if peek.kind != TokenKind.Eof then fail("syntax")
      finite(value)

    private def parseAdd(): Double =
      var value = parseMul()
      while peekOp("+") || peekOp("-") do
        val op = advance().text
        val rhs = parseMul()
        value = finite(if op == "+" then value + rhs else value - rhs)
      value

    private def parseMul(): Double =
      var value = parseUnary()
      var continue = true
      while continue do
        val tok = peek
        if tok.kind == TokenKind.Op && (tok.text == "*" || tok.text == "/") then
          advance()
          val rhs = parseUnary()
          value =
            if tok.text == "*" then finite(value * rhs)
            else if rhs == 0.0 then fail("division by zero")
            else finite(value / rhs)
        else if tok.kind == TokenKind.Ident && tok.text == "mod" then
          advance()
          val rhs = parseUnary()
          if rhs == 0.0 then fail("division by zero")
          value = finite(value % rhs)
        else if tok.kind == TokenKind.LParen ||
            (tok.kind == TokenKind.Ident && tok.text != "mod")
        then
          // Implicit multiplication: `*`-like binding.
          val rhs = parseUnary()
          value = finite(value * rhs)
        else
          continue = false
      value

    private def parseUnary(): Double =
      val tok = peek
      if tok.kind == TokenKind.Op && (tok.text == "+" || tok.text == "-") then
        advance()
        val value = parseUnary()
        if tok.text == "-" then finite(-value) else value
      else
        parsePower()

    private def parsePower(): Double =
      val base = parsePostfix()
      if peekOp("^") then
        advance()
        power(base, parseUnary())
      else
        base

    private def parsePostfix(): Double =
      var value = parsePrimary()
      var continue = true
      while continue do
        peek.kind match
          case TokenKind.Bang =>
            advance()
            value = factorial(value)
          case TokenKind.Percent =>
            advance()
            value = finite(value / 100.0)
          case _ =>
            continue = false
      value

    private def parsePrimary(): Double =
      val tok = peek
      tok.kind match
        case TokenKind.Number =>
          advance()
          val value =
            try JDouble.parseDouble(tok.text)
            catch case _: NumberFormatException => fail("syntax")
          finite(value)
        case TokenKind.LParen =>
          advance()
          val value = parseAdd()
          if peek.kind != TokenKind.RParen then fail("syntax")
          advance()
          value
        case TokenKind.Ident =>
          val name = tok.text
          if name == "ans" then
            advance()
            finite(ans)
          else if Constants.contains(name) then
            advance()
            Constants(name)
          else if Functions.contains(name) then
            advance()
            if peek.kind != TokenKind.LParen then fail("syntax")
            advance()
            val arg = parseAdd()
            if peek.kind != TokenKind.RParen then fail("syntax")
            advance()
            evaluateFunction(name, arg, deg)
          else
            fail("syntax")
        case _ =>
          fail("syntax")

  private def evaluate(expr: String, ans: Double, deg: Boolean): Double =
    val value = new Parser(tokenize(expr), ans, deg).parse()
    if value == 0.0 then 0.0 else value

  private def formatNumber(value: Double): String =
    if value == 0.0 then "0" else JDouble.toString(value)

  // -------------------------------------------------------------------------
  // CLI
  // -------------------------------------------------------------------------

  private def runStdin(deg: Boolean, initialAns: Double): Int =
    var degrees = deg
    var ans = initialAns
    val reader = new BufferedReader(new InputStreamReader(System.in))
    var done = false
    var raw = reader.readLine()
    while !done && raw != null do
      val line = raw.trim
      if line.isEmpty then
        done = true
      else if line.startsWith("#") then
        val parts = line.split("\\s+")
        parts(0).toLowerCase match
          case "#deg" =>
            degrees = true
          case "#rad" =>
            degrees = false
          case "#ans" if parts.length >= 2 =>
            try
              val parsed = JDouble.parseDouble(parts(1))
              if JDouble.isFinite(parsed) then ans = parsed
            catch case _: NumberFormatException => ()
          case _ => ()
      else
        try
          val result = evaluate(line, ans, degrees)
          println(formatNumber(result))
          ans = result
        catch case exc: CalcError => println(s"Error: ${exc.kind}")
        System.out.flush()
      if !done then raw = reader.readLine()
    System.out.flush()
    0

  private def runCli(argv: Array[String]): Int =
    var deg = false
    var ans = 0.0
    val positional = ArrayBuffer.empty[String]
    var i = 0
    var argError: Option[String] = None
    var helpRequested = false
    while i < argv.length && argError.isEmpty && !helpRequested do
      argv(i) match
        case "--deg" =>
          deg = true
        case "--rad" =>
          deg = false
        case "--ans" =>
          if i + 1 >= argv.length then
            argError = Some("syntax")
          else
            i += 1
            try
              val parsed = JDouble.parseDouble(argv(i))
              if JDouble.isFinite(parsed) then ans = parsed
              else argError = Some("syntax")
            catch case _: NumberFormatException => argError = Some("syntax")
        case "--help" | "-h" =>
          helpRequested = true
        case arg =>
          positional += arg
      i += 1

    if helpRequested then
      println("Usage: java -jar calc.jar [--deg|--rad] [--ans N] <expr>")
      System.out.flush()
      0
    else
      argError match
        case Some(kind) =>
          System.err.println(s"Error: $kind")
          System.err.flush()
          1
        case None =>
          if positional.isEmpty then runStdin(deg, ans)
          else
            val expr = positional.mkString(" ")
            try
              val result = evaluate(expr, ans, deg)
              println(formatNumber(result))
              System.out.flush()
              0
            catch
              case exc: CalcError =>
                System.err.println(s"Error: ${exc.kind}")
                System.err.flush()
                1

  def main(args: Array[String]): Unit =
    val code = runCli(args)
    System.out.flush()
    System.err.flush()
    if code != 0 then System.exit(code)
