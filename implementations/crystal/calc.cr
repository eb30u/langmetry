# Polycalc expression evaluator in Crystal.
# Hand-written tokenizer and recursive-descent parser using double-precision math.

lib LibC
  fun fmod(x : Float64, y : Float64) : Float64
  fun strtod(nptr : UInt8*, endptr : UInt8**) : Float64
end

class CalcError < Exception
  getter kind : String

  def initialize(@kind : String)
    super(@kind)
  end
end

def fail_calc(kind : String) : NoReturn
  raise CalcError.new(kind)
end

def finite(x : Float64) : Float64
  fail_calc("overflow") unless x.finite?
  x
end

enum TokenKind
  Number
  Ident
  Op
  LParen
  RParen
  Bang
  Percent
  EOF
end

struct Token
  getter kind : TokenKind
  getter text : String

  def initialize(@kind : TokenKind, @text : String)
  end
end

module Calc
  PI    = Math::PI
  E     = Math::E
  TAU   = 2.0 * Math::PI
  PHI   = (1.0 + Math.sqrt(5.0)) / 2.0
  DEG2RAD = Math::PI / 180.0
  RAD2DEG = 180.0 / Math::PI

  FUNCTIONS = [
    "sqrt", "cbrt", "abs", "ln", "log", "log2", "exp",
    "sin", "cos", "tan", "asin", "acos", "atan",
    "sinh", "cosh", "tanh", "asinh", "acosh", "atanh",
    "floor", "ceil", "round",
  ]

  def self.digit?(b : UInt8) : Bool
    b >= 48_u8 && b <= 57_u8
  end

  def self.alpha?(b : UInt8) : Bool
    (b >= 65_u8 && b <= 90_u8) || (b >= 97_u8 && b <= 122_u8) || b == 95_u8
  end

  def self.alnum?(b : UInt8) : Bool
    digit?(b) || alpha?(b)
  end

  def self.space?(b : UInt8) : Bool
    b == 32_u8 || b == 9_u8 || b == 10_u8 || b == 13_u8 || b == 12_u8 || b == 11_u8
  end

  def self.tokenize(src : String) : Array(Token)
    tokens = Array(Token).new
    n = src.bytesize
    i = 0
    while i < n
      ch = src.byte_at(i)
      if space?(ch)
        i += 1
        next
      end
      if digit?(ch) || (ch == 46_u8 && i + 1 < n && digit?(src.byte_at(i + 1)))
        start = i
        while i < n && digit?(src.byte_at(i))
          i += 1
        end
        if i < n && src.byte_at(i) == 46_u8
          i += 1
          while i < n && digit?(src.byte_at(i))
            i += 1
          end
        end
        if i < n && (src.byte_at(i) == 101_u8 || src.byte_at(i) == 69_u8)
          j = i + 1
          if j < n && (src.byte_at(j) == 43_u8 || src.byte_at(j) == 45_u8)
            j += 1
          end
          if j < n && digit?(src.byte_at(j))
            i = j + 1
            while i < n && digit?(src.byte_at(i))
              i += 1
            end
          end
        end
        tokens << Token.new(TokenKind::Number, src.byte_slice(start, i - start))
        next
      end
      if alpha?(ch)
        start = i
        while i < n && alnum?(src.byte_at(i))
          i += 1
        end
        tokens << Token.new(TokenKind::Ident, src.byte_slice(start, i - start))
        next
      end
      case ch
      when 43_u8, 45_u8, 42_u8, 47_u8, 94_u8
        tokens << Token.new(TokenKind::Op, src.byte_slice(i, 1))
      when 40_u8
        tokens << Token.new(TokenKind::LParen, "(")
      when 41_u8
        tokens << Token.new(TokenKind::RParen, ")")
      when 33_u8
        tokens << Token.new(TokenKind::Bang, "!")
      when 37_u8
        tokens << Token.new(TokenKind::Percent, "%")
      else
        fail_calc("syntax")
      end
      i += 1
    end
    tokens << Token.new(TokenKind::EOF, "")
    tokens
  end

  def self.factorial(x : Float64) : Float64
    finite(x)
    fail_calc("domain") if x < 0.0 || x != x.floor
    fail_calc("overflow") if x > 170.0
    n = x.to_i
    result = 1.0
    k = 2
    while k <= n
      result *= k.to_f
      k += 1
    end
    finite(result)
  end

  def self.power(base : Float64, exponent : Float64) : Float64
    if base == 0.0
      fail_calc("domain") if exponent < 0.0
      return 1.0 if exponent == 0.0
      return 0.0
    end
    if base < 0.0 && exponent != exponent.floor
      fail_calc("domain")
    end
    result = begin
      base ** exponent
    rescue OverflowError
      fail_calc("overflow")
    end
    finite(result)
  end

  def self.evaluate(expr : String, ans : Float64 = 0.0, deg : Bool = false) : Float64
    parser = Parser.new(tokenize(expr), ans, deg)
    parser.parse
  end

  class Parser
    @tokens : Array(Token)
    @pos : Int32 = 0
    @ans : Float64
    @deg : Bool

    def initialize(@tokens, @ans, @deg)
    end

    def peek : Token
      @tokens[@pos]
    end

    def advance : Token
      tok = @tokens[@pos]
      @pos += 1
      tok
    end

    def parse : Float64
      fail_calc("syntax") if peek.kind == TokenKind::EOF
      value = parse_add
      fail_calc("syntax") unless peek.kind == TokenKind::EOF
      finite(value)
    end

    def parse_add : Float64
      value = parse_mul
      loop do
        tok = peek
        break unless tok.kind == TokenKind::Op && (tok.text == "+" || tok.text == "-")
        advance
        rhs = parse_mul
        value = finite(tok.text == "+" ? value + rhs : value - rhs)
      end
      value
    end

    def parse_mul : Float64
      value = parse_unary
      loop do
        tok = peek
        if tok.kind == TokenKind::Op && (tok.text == "*" || tok.text == "/")
          advance
          rhs = parse_unary
          if tok.text == "*"
            value = finite(value * rhs)
          else
            fail_calc("division by zero") if rhs == 0.0
            value = finite(value / rhs)
          end
        elsif tok.kind == TokenKind::Ident && tok.text == "mod"
          advance
          rhs = parse_unary
          fail_calc("division by zero") if rhs == 0.0
          value = finite(LibC.fmod(value, rhs))
        elsif tok.kind == TokenKind::LParen || (tok.kind == TokenKind::Ident && tok.text != "mod")
          rhs = parse_unary
          value = finite(value * rhs)
        else
          break
        end
      end
      value
    end

    def parse_unary : Float64
      tok = peek
      if tok.kind == TokenKind::Op && (tok.text == "+" || tok.text == "-")
        advance
        value = parse_unary
        return finite(tok.text == "-" ? -value : value)
      end
      parse_power
    end

    def parse_power : Float64
      base = parse_postfix
      tok = peek
      if tok.kind == TokenKind::Op && tok.text == "^"
        advance
        exponent = parse_unary
        return Calc.power(base, exponent)
      end
      base
    end

    def parse_postfix : Float64
      value = parse_primary
      loop do
        tok = peek
        if tok.kind == TokenKind::Bang
          advance
          value = Calc.factorial(value)
        elsif tok.kind == TokenKind::Percent
          advance
          value = finite(value / 100.0)
        else
          break
        end
      end
      value
    end

    def parse_primary : Float64
      tok = peek
      case tok.kind
      when TokenKind::Number
        advance
        # Token text is already validated by the tokenizer; strtod handles
        # overflow as Infinity (caught by finite) and underflow as 0.0.
        return finite(LibC.strtod(tok.text, nil))
      when TokenKind::LParen
        advance
        value = parse_add
        fail_calc("syntax") unless peek.kind == TokenKind::RParen
        advance
        return value
      when TokenKind::Ident
        name = tok.text
        if name == "ans"
          advance
          return finite(@ans)
        end
        case name
        when "pi"
          advance
          return PI
        when "e"
          advance
          return E
        when "tau"
          advance
          return TAU
        when "phi"
          advance
          return PHI
        end
        if FUNCTIONS.includes?(name)
          advance
          fail_calc("syntax") unless peek.kind == TokenKind::LParen
          advance
          arg = parse_add
          fail_calc("syntax") unless peek.kind == TokenKind::RParen
          advance
          return call_function(name, arg)
        end
        fail_calc("syntax")
      else
        fail_calc("syntax")
      end
    end

    def call_function(name : String, x : Float64) : Float64
      case name
      when "sqrt"
        fail_calc("domain") if x < 0.0
        finite(Math.sqrt(x))
      when "cbrt"
        finite(Math.cbrt(x))
      when "abs"
        finite(x.abs)
      when "ln"
        fail_calc("domain") if x <= 0.0
        finite(Math.log(x))
      when "log"
        fail_calc("domain") if x <= 0.0
        finite(Math.log10(x))
      when "log2"
        fail_calc("domain") if x <= 0.0
        finite(Math.log2(x))
      when "exp"
        finite(Math.exp(x))
      when "sin"
        finite(Math.sin(@deg ? x * DEG2RAD : x))
      when "cos"
        finite(Math.cos(@deg ? x * DEG2RAD : x))
      when "tan"
        finite(Math.tan(@deg ? x * DEG2RAD : x))
      when "asin"
        fail_calc("domain") if x < -1.0 || x > 1.0
        result = Math.asin(x)
        finite(@deg ? result * RAD2DEG : result)
      when "acos"
        fail_calc("domain") if x < -1.0 || x > 1.0
        result = Math.acos(x)
        finite(@deg ? result * RAD2DEG : result)
      when "atan"
        result = Math.atan(x)
        finite(@deg ? result * RAD2DEG : result)
      when "sinh"
        finite(Math.sinh(x))
      when "cosh"
        finite(Math.cosh(x))
      when "tanh"
        finite(Math.tanh(x))
      when "asinh"
        finite(Math.asinh(x))
      when "acosh"
        fail_calc("domain") if x < 1.0
        finite(Math.acosh(x))
      when "atanh"
        fail_calc("domain") if x <= -1.0 || x >= 1.0
        finite(Math.atanh(x))
      when "floor"
        finite(x.floor)
      when "ceil"
        finite(x.ceil)
      when "round"
        result = x >= 0.0 ? (x + 0.5).floor : (x - 0.5).ceil
        finite(result)
      else
        fail_calc("syntax")
      end
    end
  end

  def self.format_number(value : Float64) : String
    return "0" if value == 0.0
    value.to_s
  end

  def self.parse_ans(text : String) : Float64
    begin
      text.to_f
    rescue ArgumentError
      fail_calc("syntax")
    end
  end

  def self.run_stdin(deg : Bool, ans : Float64) : Int32
    while raw = STDIN.gets
      line = raw.strip
      break if line.empty?
      if line.starts_with?("#")
        parts = line.split
        directive = parts[0].downcase
        case directive
        when "#deg"
          deg = true
        when "#rad"
          deg = false
        when "#ans"
          if parts.size >= 2
            begin
              ans = parts[1].to_f
            rescue ArgumentError
            end
          end
        end
        next
      end
      begin
        result = evaluate(line, ans, deg)
        STDOUT.puts format_number(result)
        ans = result
      rescue ex : CalcError
        STDOUT.puts "Error: #{ex.kind}"
      rescue OverflowError
        STDOUT.puts "Error: overflow"
      end
      STDOUT.flush
    end
    0
  end

  def self.main(argv : Array(String)) : Int32
    deg = false
    ans = 0.0
    positional = Array(String).new
    begin
      i = 0
      while i < argv.size
        arg = argv[i]
        case arg
        when "--deg"
          deg = true
        when "--rad"
          deg = false
        when "--ans"
          fail_calc("syntax") if i + 1 >= argv.size
          i += 1
          ans = parse_ans(argv[i])
        when "--help", "-h"
          STDOUT.puts "Usage: calc [--deg|--rad] [--ans N] <expr>"
          return 0
        else
          positional << arg
        end
        i += 1
      end
    rescue ex : CalcError
      STDERR.puts "Error: #{ex.kind}"
      return 1
    end

    return run_stdin(deg, ans) if positional.empty?

    expr = positional.join(" ")
    begin
      result = evaluate(expr, ans, deg)
      STDOUT.puts format_number(result)
      return 0
    rescue ex : CalcError
      STDERR.puts "Error: #{ex.kind}"
      return 1
    rescue OverflowError
      STDERR.puts "Error: overflow"
      return 1
    end
  end
end

exit Calc.main(ARGV)
