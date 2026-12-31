#!/usr/bin/env ruby
# frozen_string_literal: true

# Polycalc engineering calculator — stdlib-only Ruby implementation.

module Polycalc
  CONSTANTS = {
    'pi' => Math::PI,
    'e' => Math::E,
    'tau' => Math::PI * 2.0,
    'phi' => (1.0 + Math.sqrt(5.0)) / 2.0
  }.freeze

  FUNCTIONS = %w[
    sqrt cbrt abs ln log log2 exp
    sin cos tan asin acos atan
    sinh cosh tanh asinh acosh atanh
    floor ceil round
  ].freeze

  Token = Struct.new(:kind, :value)

  # Raised for every user-facing calculator error.
  class CalcError < StandardError
    attr_reader :kind

    def initialize(kind)
      super(kind)
      @kind = kind
    end
  end

  module_function

  def fail_calc(kind)
    raise CalcError, kind
  end

  def finite(value)
    fail_calc('overflow') unless value.finite?
    value
  end

  # ---------------------------------------------------------------------------
  # Tokenizer
  # ---------------------------------------------------------------------------

  def digit?(char)
    char.match?(/[0-9]/)
  end

  def letter?(char)
    char.match?(/[A-Za-z]/)
  end

  def alnum?(char)
    char.match?(/[A-Za-z0-9]/)
  end

  def whitespace?(char)
    char == ' ' || char == "\t" || char == "\r" || char == "\n" ||
      char == "\f" || char == "\v"
  end

  def tokenize(src)
    tokens = []
    i = 0
    n = src.length
    while i < n
      ch = src[i]
      if whitespace?(ch)
        i += 1
        next
      end
      if digit?(ch) || (ch == '.' && i + 1 < n && digit?(src[i + 1]))
        start = i
        i += 1 while i < n && digit?(src[i])
        if i < n && src[i] == '.'
          i += 1
          i += 1 while i < n && digit?(src[i])
        end
        # An exponent starts only when e/E is followed by an optional sign and
        # at least one digit; otherwise the number ends before e (2e = 2 * e).
        if i < n && (src[i] == 'e' || src[i] == 'E')
          j = i + 1
          j += 1 if j < n && (src[j] == '+' || src[j] == '-')
          if j < n && digit?(src[j])
            i = j + 1
            i += 1 while i < n && digit?(src[i])
          end
        end
        tokens << Token.new(:number, src[start...i])
        next
      end
      if letter?(ch) || ch == '_'
        start = i
        i += 1 while i < n && (alnum?(src[i]) || src[i] == '_')
        tokens << Token.new(:ident, src[start...i])
        next
      end
      case ch
      when '+', '-', '*', '/', '^'
        tokens << Token.new(:op, ch)
      when '('
        tokens << Token.new(:lparen, ch)
      when ')'
        tokens << Token.new(:rparen, ch)
      when '!'
        tokens << Token.new(:bang, ch)
      when '%'
        tokens << Token.new(:percent, ch)
      else
        fail_calc('syntax')
      end
      i += 1
    end
    tokens << Token.new(:eof, '')
    tokens
  end

  # ---------------------------------------------------------------------------
  # Math helpers
  # ---------------------------------------------------------------------------

  def cbrt(x)
    return Math.cbrt(x) if Math.respond_to?(:cbrt)

    x.negative? ? -((-x)**(1.0 / 3.0)) : x**(1.0 / 3.0)
  end

  def log10(x)
    Math.respond_to?(:log10) ? Math.log10(x) : Math.log(x) / Math.log(10.0)
  end

  def log2(x)
    Math.respond_to?(:log2) ? Math.log2(x) : Math.log(x) / Math.log(2.0)
  end

  def factorial(x)
    fail_calc('overflow') unless x.finite?
    fail_calc('domain') if x.negative? || x != x.floor
    fail_calc('overflow') if x > 170.0

    n = x.to_i
    result = 1.0
    2.upto(n) { |k| result *= k }
    finite(result)
  end

  def power(base, exponent)
    fail_calc('domain') if base.zero? && exponent.negative?
    fail_calc('domain') if base.negative? && exponent != exponent.floor

    result =
      begin
        base**exponent
      rescue ZeroDivisionError
        fail_calc('division by zero')
      rescue RangeError
        fail_calc('overflow')
      end
    fail_calc('domain') if result.is_a?(Complex)
    finite(result)
  end

  def modulo(dividend, divisor)
    dividend.remainder(divisor)
  rescue RangeError
    fail_calc('domain')
  rescue ZeroDivisionError
    fail_calc('division by zero')
  end

  def round_half_away(x)
    if x >= 0
      (x + 0.5).floor.to_f
    else
      -(((-x) + 0.5).floor.to_f)
    end
  end

  # ---------------------------------------------------------------------------
  # Parser / evaluator
  # ---------------------------------------------------------------------------

  class Parser
    include Polycalc

    def initialize(tokens, ans, deg)
      @tokens = tokens
      @pos = 0
      @ans = ans
      @deg = deg
    end

    def parse
      fail_calc('syntax') if peek.kind == :eof
      value = parse_add
      fail_calc('syntax') unless peek.kind == :eof
      finite(value)
    end

    private

    def peek
      @tokens[@pos]
    end

    def advance
      tok = @tokens[@pos]
      @pos += 1
      tok
    end

    def parse_add
      value = parse_mul
      while peek.kind == :op && (peek.value == '+' || peek.value == '-')
        op = advance.value
        rhs = parse_mul
        value = finite(op == '+' ? value + rhs : value - rhs)
      end
      value
    end

    def parse_mul
      value = parse_unary
      loop do
        tok = peek
        if tok.kind == :op && (tok.value == '*' || tok.value == '/')
          op = advance.value
          rhs = parse_unary
          if op == '*'
            value = finite(value * rhs)
          else
            fail_calc('division by zero') if rhs.zero?
            value = finite(value / rhs)
          end
        elsif tok.kind == :ident && tok.value == 'mod'
          advance
          rhs = parse_unary
          fail_calc('division by zero') if rhs.zero?
          value = finite(modulo(value, rhs))
        elsif tok.kind == :lparen || (tok.kind == :ident && tok.value != 'mod')
          rhs = parse_unary
          value = finite(value * rhs)
        else
          break
        end
      end
      value
    end

    def parse_unary
      tok = peek
      if tok.kind == :op && (tok.value == '+' || tok.value == '-')
        advance
        value = parse_unary
        return tok.value == '-' ? finite(-value) : value
      end
      parse_power
    end

    def parse_power
      base = parse_postfix
      tok = peek
      if tok.kind == :op && tok.value == '^'
        advance
        exponent = parse_unary
        return power(base, exponent)
      end
      base
    end

    def parse_postfix
      value = parse_primary
      loop do
        tok = peek
        if tok.kind == :bang
          advance
          value = factorial(value)
        elsif tok.kind == :percent
          advance
          value = finite(value / 100.0)
        else
          break
        end
      end
      value
    end

    def parse_primary
      tok = peek
      case tok.kind
      when :number
        advance
        finite(tok.value.to_f)
      when :lparen
        advance
        value = parse_add
        fail_calc('syntax') unless peek.kind == :rparen
        advance
        value
      when :ident
        parse_ident(tok)
      else
        fail_calc('syntax')
      end
    end

    def parse_ident(tok)
      name = tok.value
      if name == 'ans'
        advance
        return finite(@ans)
      end
      if CONSTANTS.key?(name)
        advance
        return CONSTANTS[name]
      end
      fail_calc('syntax') unless FUNCTIONS.include?(name)

      advance
      fail_calc('syntax') unless peek.kind == :lparen
      advance
      arg = parse_add
      fail_calc('syntax') unless peek.kind == :rparen
      advance
      call_function(name, arg)
    end

    def call_function(name, x)
      deg = @deg
      result =
        case name
        when 'sqrt'
          fail_calc('domain') if x.negative?
          Math.sqrt(x)
        when 'cbrt' then cbrt(x)
        when 'abs' then x.abs
        when 'ln'
          fail_calc('domain') if x <= 0
          Math.log(x)
        when 'log'
          fail_calc('domain') if x <= 0
          log10(x)
        when 'log2'
          fail_calc('domain') if x <= 0
          log2(x)
        when 'exp' then Math.exp(x)
        when 'sin' then Math.sin(deg ? x * (Math::PI / 180.0) : x)
        when 'cos' then Math.cos(deg ? x * (Math::PI / 180.0) : x)
        when 'tan' then Math.tan(deg ? x * (Math::PI / 180.0) : x)
        when 'asin'
          fail_calc('domain') if x < -1.0 || x > 1.0
          deg ? Math.asin(x) * (180.0 / Math::PI) : Math.asin(x)
        when 'acos'
          fail_calc('domain') if x < -1.0 || x > 1.0
          deg ? Math.acos(x) * (180.0 / Math::PI) : Math.acos(x)
        when 'atan'
          deg ? Math.atan(x) * (180.0 / Math::PI) : Math.atan(x)
        when 'sinh' then Math.sinh(x)
        when 'cosh' then Math.cosh(x)
        when 'tanh' then Math.tanh(x)
        when 'asinh' then Math.asinh(x)
        when 'acosh'
          fail_calc('domain') if x < 1.0
          Math.acosh(x)
        when 'atanh'
          fail_calc('domain') if x <= -1.0 || x >= 1.0
          Math.atanh(x)
        when 'floor' then x.floor.to_f
        when 'ceil' then x.ceil.to_f
        when 'round' then round_half_away(x)
        end
      finite(result)
    rescue Math::DomainError
      fail_calc('domain')
    rescue RangeError
      fail_calc('overflow')
    rescue ZeroDivisionError
      fail_calc('division by zero')
    end
  end

  # ---------------------------------------------------------------------------
  # Evaluation and formatting
  # ---------------------------------------------------------------------------

  def evaluate(expr, ans: 0.0, deg: false)
    tokens = tokenize(expr)
    Parser.new(tokens, ans, deg).parse
  end

  def format_number(value)
    return '0' if value.zero?
    return value.to_i.to_s if value.abs < 1e16 && value == value.floor

    value.to_s
  end

  # ---------------------------------------------------------------------------
  # CLI
  # ---------------------------------------------------------------------------

  def run_stdin(deg, ans)
    $stdin.each_line do |raw|
      line = raw.strip
      break if line.empty?

      if line.start_with?('#')
        parts = line.split
        case parts[0].downcase
        when '#deg' then deg = true
        when '#rad' then deg = false
        when '#ans'
          if parts.length >= 2
            begin
              ans = Float(parts[1])
            rescue ArgumentError
              # Ignore a malformed #ans payload.
            end
          end
        end
        next
      end

      begin
        result = evaluate(line, ans: ans, deg: deg)
        $stdout.puts format_number(result)
        ans = result
      rescue CalcError => e
        $stdout.puts "Error: #{e.kind}"
      end
      $stdout.flush
    end
    0
  end

  def main(argv)
    deg = false
    ans = 0.0
    positional = []
    i = 0
    begin
      while i < argv.length
        arg = argv[i]
        case arg
        when '--deg'
          deg = true
        when '--rad'
          deg = false
        when '--ans'
          fail_calc('syntax') if i + 1 >= argv.length
          i += 1
          begin
            ans = Float(argv[i])
          rescue ArgumentError
            fail_calc('syntax')
          end
        when '--help', '-h'
          puts 'Usage: calc.rb [--deg] [--ans N] <expr>'
          return 0
        else
          positional << arg
        end
        i += 1
      end
    rescue CalcError => e
      $stderr.puts "Error: #{e.kind}"
      return 1
    end

    return run_stdin(deg, ans) if positional.empty?

    expr = positional.join(' ')
    begin
      result = evaluate(expr, ans: ans, deg: deg)
    rescue CalcError => e
      $stderr.puts "Error: #{e.kind}"
      return 1
    end
    $stdout.puts format_number(result)
    0
  end
end

if __FILE__ == $PROGRAM_NAME
  exit Polycalc.main(ARGV)
end
