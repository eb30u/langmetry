//// Polycalc engineering calculator — Gleam implementation.
////
//// A hand-written tokenizer and recursive-descent parser/evaluator for the
//// Polycalc expression language. The evaluator is pure Gleam; a tiny
//// JavaScript FFI module provides process I/O and floating-point math
//// primitives from the JavaScript standard library.

import gleam/float
import gleam/int
import gleam/io
import gleam/list
import gleam/string

// ---------------------------------------------------------------------------
// JavaScript FFI
// ---------------------------------------------------------------------------

@external(javascript, "./calc_ffi.mjs", "argv")
fn argv() -> List(String)

@external(javascript, "./calc_ffi.mjs", "read_stdin")
fn read_stdin() -> String

@external(javascript, "./calc_ffi.mjs", "set_exit_code")
fn set_exit_code(code: Int) -> Nil

@external(javascript, "./calc_ffi.mjs", "parse_number")
fn parse_number(text: String) -> Float

@external(javascript, "./calc_ffi.mjs", "is_finite")
fn is_finite(x: Float) -> Bool

@external(javascript, "./calc_ffi.mjs", "is_nan")
fn is_nan(x: Float) -> Bool

@external(javascript, "./calc_ffi.mjs", "pow")
fn js_pow(base: Float, exponent: Float) -> Float

@external(javascript, "./calc_ffi.mjs", "fmod")
fn js_fmod(dividend: Float, divisor: Float) -> Float

@external(javascript, "./calc_ffi.mjs", "sqrt")
fn js_sqrt(x: Float) -> Float

@external(javascript, "./calc_ffi.mjs", "cbrt")
fn js_cbrt(x: Float) -> Float

@external(javascript, "./calc_ffi.mjs", "log")
fn js_log(x: Float) -> Float

@external(javascript, "./calc_ffi.mjs", "log10")
fn js_log10(x: Float) -> Float

@external(javascript, "./calc_ffi.mjs", "log2")
fn js_log2(x: Float) -> Float

@external(javascript, "./calc_ffi.mjs", "exp")
fn js_exp(x: Float) -> Float

@external(javascript, "./calc_ffi.mjs", "sin")
fn js_sin(x: Float) -> Float

@external(javascript, "./calc_ffi.mjs", "cos")
fn js_cos(x: Float) -> Float

@external(javascript, "./calc_ffi.mjs", "tan")
fn js_tan(x: Float) -> Float

@external(javascript, "./calc_ffi.mjs", "asin")
fn js_asin(x: Float) -> Float

@external(javascript, "./calc_ffi.mjs", "acos")
fn js_acos(x: Float) -> Float

@external(javascript, "./calc_ffi.mjs", "atan")
fn js_atan(x: Float) -> Float

@external(javascript, "./calc_ffi.mjs", "sinh")
fn js_sinh(x: Float) -> Float

@external(javascript, "./calc_ffi.mjs", "cosh")
fn js_cosh(x: Float) -> Float

@external(javascript, "./calc_ffi.mjs", "tanh")
fn js_tanh(x: Float) -> Float

@external(javascript, "./calc_ffi.mjs", "asinh")
fn js_asinh(x: Float) -> Float

@external(javascript, "./calc_ffi.mjs", "acosh")
fn js_acosh(x: Float) -> Float

@external(javascript, "./calc_ffi.mjs", "atanh")
fn js_atanh(x: Float) -> Float

// ---------------------------------------------------------------------------
// Constants and errors
// ---------------------------------------------------------------------------

const pi: Float = 3.141592653589793

const e: Float = 2.718281828459045

const tau: Float = 6.283185307179586

const phi: Float = 1.618033988749895

pub type CalcError {
  SyntaxError
  DivisionByZero
  DomainError
  OverflowError
}

pub fn error_message(error: CalcError) -> String {
  case error {
    SyntaxError -> "Error: syntax"
    DivisionByZero -> "Error: division by zero"
    DomainError -> "Error: domain"
    OverflowError -> "Error: overflow"
  }
}

fn ensure_finite(value: Float) -> Result(Float, CalcError) {
  case is_finite(value) {
    True -> Ok(value)
    False -> Error(OverflowError)
  }
}

// ---------------------------------------------------------------------------
// Tokenizer
// ---------------------------------------------------------------------------

type Token {
  TNumber(String)
  TOp(String)
  TLParen
  TRParen
  TBang
  TPercent
  TIdent(String)
  TEof
}

fn is_digit(char: String) -> Bool {
  case char {
    "0" | "1" | "2" | "3" | "4" | "5" | "6" | "7" | "8" | "9" -> True
    _ -> False
  }
}

fn is_alpha(char: String) -> Bool {
  case char {
    "a"
    | "b"
    | "c"
    | "d"
    | "e"
    | "f"
    | "g"
    | "h"
    | "i"
    | "j"
    | "k"
    | "l"
    | "m"
    | "n"
    | "o"
    | "p"
    | "q"
    | "r"
    | "s"
    | "t"
    | "u"
    | "v"
    | "w"
    | "x"
    | "y"
    | "z"
    | "A"
    | "B"
    | "C"
    | "D"
    | "E"
    | "F"
    | "G"
    | "H"
    | "I"
    | "J"
    | "K"
    | "L"
    | "M"
    | "N"
    | "O"
    | "P"
    | "Q"
    | "R"
    | "S"
    | "T"
    | "U"
    | "V"
    | "W"
    | "X"
    | "Y"
    | "Z" -> True
    _ -> False
  }
}

fn is_ident_start(char: String) -> Bool {
  is_alpha(char) || char == "_"
}

fn is_ident_char(char: String) -> Bool {
  is_alpha(char) || is_digit(char) || char == "_"
}

fn is_space(char: String) -> Bool {
  char == " "
  || char == "\t"
  || char == "\n"
  || char == "\r"
  || char == "\u{000B}"
  || char == "\u{000C}"
}

fn is_exponent_marker(char: String) -> Bool {
  char == "e" || char == "E"
}

fn take_while(
  chars: List(String),
  predicate: fn(String) -> Bool,
) -> #(List(String), List(String)) {
  case chars {
    [char, ..rest] ->
      case predicate(char) {
        True -> {
          let #(taken, remaining) = take_while(rest, predicate)
          #([char, ..taken], remaining)
        }
        False -> #([], chars)
      }
    [] -> #([], [])
  }
}

fn starts_with_digit(chars: List(String)) -> Bool {
  case chars {
    [char, ..] -> is_digit(char)
    [] -> False
  }
}

fn lex_number(chars: List(String)) -> #(Token, List(String)) {
  let #(integer_part, rest1) = take_while(chars, is_digit)

  let #(fraction_part, rest2) = case rest1 {
    [".", ..rest] -> {
      let #(digits, remaining) = take_while(rest, is_digit)
      #([".", ..digits], remaining)
    }
    _ -> #([], rest1)
  }

  // `e`/`E` only starts an exponent when followed by an optional sign and at
  // least one digit. Otherwise the number ends and `e` is the constant.
  let #(exponent_part, rest3) = case rest2 {
    [marker, ..rest] ->
      case is_exponent_marker(marker) {
        True -> {
          let #(sign, after_sign) = case rest {
            ["+", ..sign_rest] -> #(["+"], sign_rest)
            ["-", ..sign_rest] -> #(["-"], sign_rest)
            _ -> #([], rest)
          }
          let #(digits, after_digits) = take_while(after_sign, is_digit)
          case digits {
            [] -> #([], rest2)
            _ -> #([marker, ..list.append(sign, digits)], after_digits)
          }
        }
        False -> #([], rest2)
      }
    [] -> #([], rest2)
  }

  let text =
    string.concat(list.append(
      integer_part,
      list.append(fraction_part, exponent_part),
    ))
  #(TNumber(text), rest3)
}

fn lex_ident(chars: List(String)) -> #(String, List(String)) {
  let #(taken, rest) = take_while(chars, is_ident_char)
  #(string.concat(taken), rest)
}

fn lex_symbol(char: String) -> Result(Token, CalcError) {
  case char {
    "+" | "-" | "*" | "/" | "^" -> Ok(TOp(char))
    "(" -> Ok(TLParen)
    ")" -> Ok(TRParen)
    "!" -> Ok(TBang)
    "%" -> Ok(TPercent)
    _ -> Error(SyntaxError)
  }
}

fn skip_spaces(chars: List(String)) -> List(String) {
  case chars {
    [char, ..rest] ->
      case is_space(char) {
        True -> skip_spaces(rest)
        False -> chars
      }
    [] -> []
  }
}

fn next_token(
  chars: List(String),
) -> Result(#(Token, List(String)), CalcError) {
  case chars {
    [] -> Error(SyntaxError)
    [char, ..rest] ->
      case is_digit(char) || { char == "." && starts_with_digit(rest) } {
        True -> {
          let #(token, remaining) = lex_number(chars)
          Ok(#(token, remaining))
        }
        False ->
          case is_ident_start(char) {
            True -> {
              let #(name, remaining) = lex_ident(chars)
              Ok(#(TIdent(name), remaining))
            }
            False ->
              case lex_symbol(char) {
                Ok(token) -> Ok(#(token, rest))
                Error(error) -> Error(error)
              }
          }
      }
  }
}

fn do_tokenize(
  chars: List(String),
  acc: List(Token),
) -> Result(List(Token), CalcError) {
  case skip_spaces(chars) {
    [] -> Ok(list.reverse([TEof, ..acc]))
    remaining ->
      case next_token(remaining) {
        Error(error) -> Error(error)
        Ok(#(token, rest)) -> do_tokenize(rest, [token, ..acc])
      }
  }
}

fn tokenize(source: String) -> Result(List(Token), CalcError) {
  do_tokenize(string.to_graphemes(source), [])
}

// ---------------------------------------------------------------------------
// Numeric operations
// ---------------------------------------------------------------------------

fn factorial(x: Float) -> Result(Float, CalcError) {
  case x <. 0.0 || x != float.floor(x) {
    True -> Error(DomainError)
    False ->
      case x >. 170.0 {
        True -> Error(OverflowError)
        False -> {
          let n = float.truncate(x)
          ensure_finite(factorial_loop(2, n, 1.0))
        }
      }
  }
}

fn factorial_loop(index: Int, limit: Int, acc: Float) -> Float {
  case index > limit {
    True -> acc
    False -> factorial_loop(index + 1, limit, acc *. int.to_float(index))
  }
}

fn power(base: Float, exponent: Float) -> Result(Float, CalcError) {
  case base == 0.0 {
    True ->
      case exponent == 0.0 {
        // 0^0 = 1 by specification.
        True -> Ok(1.0)
        False ->
          case exponent <. 0.0 {
            True -> Error(DomainError)
            False -> Ok(0.0)
          }
      }
    False ->
      case base <. 0.0 && exponent != float.floor(exponent) {
        True -> Error(DomainError)
        False -> ensure_finite(js_pow(base, exponent))
      }
  }
}

fn round_half_away(x: Float) -> Float {
  case x >=. 0.0 {
    True -> float.floor(x +. 0.5)
    False -> float.ceiling(x -. 0.5)
  }
}

fn to_radians(x: Float, deg: Bool) -> Float {
  case deg {
    True -> x *. pi /. 180.0
    False -> x
  }
}

fn from_radians(x: Float, deg: Bool) -> Float {
  case deg {
    True -> x *. 180.0 /. pi
    False -> x
  }
}

fn is_function(name: String) -> Bool {
  case name {
    "sqrt"
    | "cbrt"
    | "abs"
    | "ln"
    | "log"
    | "log2"
    | "exp"
    | "sin"
    | "cos"
    | "tan"
    | "asin"
    | "acos"
    | "atan"
    | "sinh"
    | "cosh"
    | "tanh"
    | "asinh"
    | "acosh"
    | "atanh"
    | "floor"
    | "ceil"
    | "round" -> True
    _ -> False
  }
}

fn call_function(
  name: String,
  x: Float,
  deg: Bool,
) -> Result(Float, CalcError) {
  case name {
    "sqrt" ->
      case x <. 0.0 {
        True -> Error(DomainError)
        False -> ensure_finite(js_sqrt(x))
      }
    "cbrt" -> ensure_finite(js_cbrt(x))
    "abs" -> ensure_finite(float.absolute_value(x))
    "ln" ->
      case x <=. 0.0 {
        True -> Error(DomainError)
        False -> ensure_finite(js_log(x))
      }
    "log" ->
      case x <=. 0.0 {
        True -> Error(DomainError)
        False -> ensure_finite(js_log10(x))
      }
    "log2" ->
      case x <=. 0.0 {
        True -> Error(DomainError)
        False -> ensure_finite(js_log2(x))
      }
    "exp" -> ensure_finite(js_exp(x))
    "sin" -> ensure_finite(js_sin(to_radians(x, deg)))
    "cos" -> ensure_finite(js_cos(to_radians(x, deg)))
    "tan" -> ensure_finite(js_tan(to_radians(x, deg)))
    "asin" ->
      case x <. -1.0 || x >. 1.0 {
        True -> Error(DomainError)
        False -> ensure_finite(from_radians(js_asin(x), deg))
      }
    "acos" ->
      case x <. -1.0 || x >. 1.0 {
        True -> Error(DomainError)
        False -> ensure_finite(from_radians(js_acos(x), deg))
      }
    "atan" -> ensure_finite(from_radians(js_atan(x), deg))
    "sinh" -> ensure_finite(js_sinh(x))
    "cosh" -> ensure_finite(js_cosh(x))
    "tanh" -> ensure_finite(js_tanh(x))
    "asinh" -> ensure_finite(js_asinh(x))
    "acosh" ->
      case x <. 1.0 {
        True -> Error(DomainError)
        False -> ensure_finite(js_acosh(x))
      }
    "atanh" ->
      case x <=. -1.0 || x >=. 1.0 {
        True -> Error(DomainError)
        False -> ensure_finite(js_atanh(x))
      }
    "floor" -> ensure_finite(float.floor(x))
    "ceil" -> ensure_finite(float.ceiling(x))
    "round" -> ensure_finite(round_half_away(x))
    _ -> Error(SyntaxError)
  }
}

// ---------------------------------------------------------------------------
// Parser / evaluator
//
// Every parse function receives the remaining token stream and returns the
// computed value together with the unconsumed tokens, threading parser state
// functionally.
// ---------------------------------------------------------------------------

fn parse(
  tokens: List(Token),
  ans: Float,
  deg: Bool,
) -> Result(Float, CalcError) {
  case tokens {
    [TEof] -> Error(SyntaxError)
    _ ->
      case parse_add(tokens, ans, deg) {
        Error(error) -> Error(error)
        Ok(#(value, rest)) ->
          case rest {
            [TEof] -> ensure_finite(value)
            _ -> Error(SyntaxError)
          }
      }
  }
}

fn parse_add(
  tokens: List(Token),
  ans: Float,
  deg: Bool,
) -> Result(#(Float, List(Token)), CalcError) {
  case parse_mul(tokens, ans, deg) {
    Error(error) -> Error(error)
    Ok(#(value, rest)) -> parse_add_loop(value, rest, ans, deg)
  }
}

fn parse_add_loop(
  value: Float,
  tokens: List(Token),
  ans: Float,
  deg: Bool,
) -> Result(#(Float, List(Token)), CalcError) {
  case tokens {
    [TOp("+"), ..rest] ->
      case parse_mul(rest, ans, deg) {
        Error(error) -> Error(error)
        Ok(#(rhs, rest2)) ->
          case ensure_finite(value +. rhs) {
            Error(error) -> Error(error)
            Ok(next) -> parse_add_loop(next, rest2, ans, deg)
          }
      }
    [TOp("-"), ..rest] ->
      case parse_mul(rest, ans, deg) {
        Error(error) -> Error(error)
        Ok(#(rhs, rest2)) ->
          case ensure_finite(value -. rhs) {
            Error(error) -> Error(error)
            Ok(next) -> parse_add_loop(next, rest2, ans, deg)
          }
      }
    _ -> Ok(#(value, tokens))
  }
}

fn parse_mul(
  tokens: List(Token),
  ans: Float,
  deg: Bool,
) -> Result(#(Float, List(Token)), CalcError) {
  case parse_unary(tokens, ans, deg) {
    Error(error) -> Error(error)
    Ok(#(value, rest)) -> parse_mul_loop(value, rest, ans, deg)
  }
}

fn parse_mul_loop(
  value: Float,
  tokens: List(Token),
  ans: Float,
  deg: Bool,
) -> Result(#(Float, List(Token)), CalcError) {
  case tokens {
    [TOp("*"), ..rest] -> apply_mul(value, rest, ans, deg)
    [TOp("/"), ..rest] -> apply_div(value, rest, ans, deg)
    [TIdent("mod"), ..rest] -> apply_mod(value, rest, ans, deg)
    // Implicit multiplication: number/constant/closing paren followed by a
    // constant, function, or opening paren.
    [TLParen, ..] | [TIdent(_), ..] ->
      apply_implicit_mul(value, tokens, ans, deg)
    _ -> Ok(#(value, tokens))
  }
}

fn apply_mul(
  value: Float,
  tokens: List(Token),
  ans: Float,
  deg: Bool,
) -> Result(#(Float, List(Token)), CalcError) {
  case parse_unary(tokens, ans, deg) {
    Error(error) -> Error(error)
    Ok(#(rhs, rest)) ->
      case ensure_finite(value *. rhs) {
        Error(error) -> Error(error)
        Ok(next) -> parse_mul_loop(next, rest, ans, deg)
      }
  }
}

fn apply_div(
  value: Float,
  tokens: List(Token),
  ans: Float,
  deg: Bool,
) -> Result(#(Float, List(Token)), CalcError) {
  case parse_unary(tokens, ans, deg) {
    Error(error) -> Error(error)
    Ok(#(rhs, rest)) ->
      case rhs == 0.0 {
        True -> Error(DivisionByZero)
        False ->
          case ensure_finite(value /. rhs) {
            Error(error) -> Error(error)
            Ok(next) -> parse_mul_loop(next, rest, ans, deg)
          }
      }
  }
}

fn apply_mod(
  value: Float,
  tokens: List(Token),
  ans: Float,
  deg: Bool,
) -> Result(#(Float, List(Token)), CalcError) {
  case parse_unary(tokens, ans, deg) {
    Error(error) -> Error(error)
    Ok(#(rhs, rest)) ->
      case rhs == 0.0 {
        True -> Error(DivisionByZero)
        False ->
          case ensure_finite(js_fmod(value, rhs)) {
            Error(error) -> Error(error)
            Ok(next) -> parse_mul_loop(next, rest, ans, deg)
          }
      }
  }
}

fn apply_implicit_mul(
  value: Float,
  tokens: List(Token),
  ans: Float,
  deg: Bool,
) -> Result(#(Float, List(Token)), CalcError) {
  case parse_unary(tokens, ans, deg) {
    Error(error) -> Error(error)
    Ok(#(rhs, rest)) ->
      case ensure_finite(value *. rhs) {
        Error(error) -> Error(error)
        Ok(next) -> parse_mul_loop(next, rest, ans, deg)
      }
  }
}

fn parse_unary(
  tokens: List(Token),
  ans: Float,
  deg: Bool,
) -> Result(#(Float, List(Token)), CalcError) {
  case tokens {
    [TOp("+"), ..rest] -> parse_unary(rest, ans, deg)
    [TOp("-"), ..rest] ->
      case parse_unary(rest, ans, deg) {
        Error(error) -> Error(error)
        Ok(#(value, rest2)) ->
          case ensure_finite(float.negate(value)) {
            Error(error) -> Error(error)
            Ok(next) -> Ok(#(next, rest2))
          }
      }
    _ -> parse_power(tokens, ans, deg)
  }
}

fn parse_power(
  tokens: List(Token),
  ans: Float,
  deg: Bool,
) -> Result(#(Float, List(Token)), CalcError) {
  case parse_postfix(tokens, ans, deg) {
    Error(error) -> Error(error)
    Ok(#(base, rest)) ->
      case rest {
        // Right-associative: the exponent is parsed as a unary expression,
        // which recursively allows `^` and leading unary signs.
        [TOp("^"), ..rest2] ->
          case parse_unary(rest2, ans, deg) {
            Error(error) -> Error(error)
            Ok(#(exponent, rest3)) ->
              case power(base, exponent) {
                Error(error) -> Error(error)
                Ok(value) -> Ok(#(value, rest3))
              }
          }
        _ -> Ok(#(base, rest))
      }
  }
}

fn parse_postfix(
  tokens: List(Token),
  ans: Float,
  deg: Bool,
) -> Result(#(Float, List(Token)), CalcError) {
  case parse_primary(tokens, ans, deg) {
    Error(error) -> Error(error)
    Ok(#(value, rest)) -> parse_postfix_loop(value, rest)
  }
}

fn parse_postfix_loop(
  value: Float,
  tokens: List(Token),
) -> Result(#(Float, List(Token)), CalcError) {
  case tokens {
    [TBang, ..rest] ->
      case factorial(value) {
        Error(error) -> Error(error)
        Ok(next) -> parse_postfix_loop(next, rest)
      }
    [TPercent, ..rest] ->
      case ensure_finite(value /. 100.0) {
        Error(error) -> Error(error)
        Ok(next) -> parse_postfix_loop(next, rest)
      }
    _ -> Ok(#(value, tokens))
  }
}

fn parse_primary(
  tokens: List(Token),
  ans: Float,
  deg: Bool,
) -> Result(#(Float, List(Token)), CalcError) {
  case tokens {
    [TNumber(text), ..rest] ->
      case ensure_finite(parse_number(text)) {
        Error(error) -> Error(error)
        Ok(value) -> Ok(#(value, rest))
      }
    [TLParen, ..rest] ->
      case parse_add(rest, ans, deg) {
        Error(error) -> Error(error)
        Ok(#(value, rest2)) ->
          case rest2 {
            [TRParen, ..rest3] -> Ok(#(value, rest3))
            _ -> Error(SyntaxError)
          }
      }
    [TIdent("ans"), ..rest] ->
      case ensure_finite(ans) {
        Error(error) -> Error(error)
        Ok(value) -> Ok(#(value, rest))
      }
    [TIdent("pi"), ..rest] -> Ok(#(pi, rest))
    [TIdent("e"), ..rest] -> Ok(#(e, rest))
    [TIdent("tau"), ..rest] -> Ok(#(tau, rest))
    [TIdent("phi"), ..rest] -> Ok(#(phi, rest))
    [TIdent(name), ..rest] ->
      case is_function(name) {
        True ->
          case rest {
            [TLParen, ..argument_tokens] ->
              case parse_add(argument_tokens, ans, deg) {
                Error(error) -> Error(error)
                Ok(#(argument, rest2)) ->
                  case rest2 {
                    [TRParen, ..rest3] ->
                      case call_function(name, argument, deg) {
                        Error(error) -> Error(error)
                        Ok(value) -> Ok(#(value, rest3))
                      }
                    _ -> Error(SyntaxError)
                  }
              }
            _ -> Error(SyntaxError)
          }
        False -> Error(SyntaxError)
      }
    _ -> Error(SyntaxError)
  }
}

pub fn evaluate(
  expression: String,
  ans: Float,
  deg: Bool,
) -> Result(Float, CalcError) {
  case tokenize(expression) {
    Error(error) -> Error(error)
    Ok(tokens) -> parse(tokens, ans, deg)
  }
}

// ---------------------------------------------------------------------------
// Formatting
// ---------------------------------------------------------------------------

pub fn format_number(value: Float) -> String {
  case value == 0.0 {
    // Also normalizes negative zero to "0".
    True -> "0"
    False -> float.to_string(value)
  }
}

// ---------------------------------------------------------------------------
// CLI
// ---------------------------------------------------------------------------

type CliAction {
  ShowHelp
  EvaluateSingle(expr: String, deg: Bool, ans: Float)
  ReadStdin(deg: Bool, ans: Float)
  CliError(error: CalcError)
}

fn parse_ans(text: String) -> Result(Float, CalcError) {
  let value = parse_number(text)
  case is_nan(value) {
    True -> Error(SyntaxError)
    False -> Ok(value)
  }
}

fn parse_cli(
  args: List(String),
  deg: Bool,
  ans: Float,
  positional: List(String),
) -> CliAction {
  case args {
    [] ->
      case positional {
        [] -> ReadStdin(deg, ans)
        _ ->
          EvaluateSingle(string.join(list.reverse(positional), " "), deg, ans)
      }
    ["--deg", ..rest] -> parse_cli(rest, True, ans, positional)
    ["--rad", ..rest] -> parse_cli(rest, False, ans, positional)
    ["--ans", ..rest] ->
      case rest {
        [value_text, ..rest2] ->
          case parse_ans(value_text) {
            Ok(value) -> parse_cli(rest2, deg, value, positional)
            Error(error) -> CliError(error)
          }
        [] -> CliError(SyntaxError)
      }
    ["--help", ..] | ["-h", ..] -> ShowHelp
    [arg, ..rest] -> parse_cli(rest, deg, ans, [arg, ..positional])
  }
}

fn run_stdin(deg: Bool, ans: Float) -> Nil {
  run_lines(string.split(read_stdin(), "\n"), deg, ans)
}

fn run_lines(lines: List(String), deg: Bool, ans: Float) -> Nil {
  case lines {
    [] -> Nil
    [raw, ..rest] -> {
      let line = string.trim(raw)
      case line {
        // A blank line ends the session.
        "" -> Nil
        _ ->
          case string.starts_with(line, "#") {
            True -> {
              let #(next_deg, next_ans) = apply_directive(line, deg, ans)
              run_lines(rest, next_deg, next_ans)
            }
            False -> {
              let next_ans = case evaluate(line, ans, deg) {
                Ok(value) -> {
                  io.println(format_number(value))
                  value
                }
                Error(error) -> {
                  io.println(error_message(error))
                  ans
                }
              }
              run_lines(rest, deg, next_ans)
            }
          }
      }
    }
  }
}

fn directive_parts(line: String) -> List(String) {
  line
  |> string.replace("\t", " ")
  |> string.split(" ")
  |> list.filter(fn(part) { part != "" })
}

fn apply_directive(line: String, deg: Bool, ans: Float) -> #(Bool, Float) {
  case directive_parts(line) {
    [] -> #(deg, ans)
    [name, ..rest] ->
      case string.lowercase(name) {
        "#deg" -> #(True, ans)
        "#rad" -> #(False, ans)
        "#ans" ->
          case rest {
            [value_text, ..] ->
              case parse_ans(value_text) {
                Ok(value) -> #(deg, value)
                Error(_) -> #(deg, ans)
              }
            [] -> #(deg, ans)
          }
        _ -> #(deg, ans)
      }
  }
}

pub fn main() -> Nil {
  let exit_code = case parse_cli(argv(), False, 0.0, []) {
    ShowHelp -> {
      io.println("Usage: calc [--deg|--rad] [--ans N] <expr>")
      0
    }
    ReadStdin(deg, ans) -> {
      run_stdin(deg, ans)
      0
    }
    EvaluateSingle(expression, deg, ans) ->
      case evaluate(expression, ans, deg) {
        Ok(value) -> {
          io.println(format_number(value))
          0
        }
        Error(error) -> {
          io.println_error(error_message(error))
          1
        }
      }
    CliError(error) -> {
      io.println_error(error_message(error))
      1
    }
  }
  set_exit_code(exit_code)
}
