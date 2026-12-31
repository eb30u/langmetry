module calc

import std/os/env
import std/num/float64
import std/core/exn

// ---------------------------------------------------------------------------
// Minimal C runtime bindings (math, string formatting, byte I/O, exit).
// All tokenizing, parsing, and evaluation logic is written in Koka below.
// ---------------------------------------------------------------------------

extern c-getchar() : int
  c inline "kk_integer_from_int32((int32_t)getchar(), kk_context())"

extern c-putline(s : string, err : bool) : ()
  c inline "({ const char* p = kk_string_cbuf_borrow(#1, NULL, kk_context()); FILE* f = (#2 ? stderr : stdout); fwrite(p, 1, strlen(p), f); fputc(10, f); fflush(f); kk_Unit; })"

extern c-format(x : float64) : string
  c inline "({ char buf_calc_[64]; snprintf(buf_calc_, sizeof(buf_calc_), \"%.17g\", #1); kk_string_alloc_from_utf8(buf_calc_, kk_context()); })"

extern c-exit-err() : ()
  c inline "(exit(1), kk_Unit)"

extern c-strtod(s : string) : float64
  c inline "strtod(kk_string_cbuf_borrow(#1, NULL, kk_context()), NULL)"

// Parse a complete C-locale float string; returns NaN if not a valid float.
extern c-parse-num(s : string) : float64
  c inline "({ char* end_c_; const char* s_c_ = kk_string_cbuf_borrow(#1, NULL, kk_context()); double v_c_ = strtod(s_c_, &end_c_); (end_c_ == s_c_ || *end_c_ != 0) ? NAN : v_c_; })"

extern c-fmod(a : float64, b : float64) : float64
  c inline "fmod(#1, #2)"

extern has-prefix(s : string, pre : string) : bool
  c "kk_string_starts_with"

// ---------------------------------------------------------------------------
// Tokens and tokenizer
// ---------------------------------------------------------------------------

type tok
  TNum(s : string)
  TIdent(s : string)
  TOp(c : char)
  TLParen
  TRParen
  TBang
  TPercent
  TEOF

fun is-ws(c : char) : exn bool
  val i = c.int
  i == 32 || i == 9 || i == 10 || i == 13 || i == 11 || i == 12

fun is-id-start(c : char) : exn bool
  (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || c == '_'

fun is-id-char(c : char) : exn bool
  is-id-start(c) || c.is-digit

fun skip-digits(cs : vector<char>, i : int, n : int) : <exn,div> int
  if i < n && cs[i].is-digit then skip-digits(cs, i + 1, n) else i

fun skip-id-chars(cs : vector<char>, i : int, n : int) : <exn,div> int
  if i < n && is-id-char(cs[i]) then skip-id-chars(cs, i + 1, n) else i

fun exp-end(cs : vector<char>, j : int, n : int) : <exn,div> int
  if j < n && (cs[j] == 'e' || cs[j] == 'E') then
    val k = if j + 1 < n && (cs[j + 1] == '+' || cs[j + 1] == '-') then j + 2 else j + 1
    if k < n && cs[k].is-digit then skip-digits(cs, k + 1, n) else j
  else
    j

fun sub-string(cs : vector<char>, a : int, b : int) : total string
  cs.list.drop(a).take(b - a).listchar/string

fun tokenize(src : string) : <exn,div> list<tok>
  val cs = src.vector
  val n = cs.length
  fun loop(i : int, acc : list<tok>) : <exn,div> list<tok>
    if i >= n then (Cons(TEOF, acc)).reverse
    else
      val c = cs[i]
      if is-ws(c) then loop(i + 1, acc)
      elif c.is-digit || (c == '.' && i + 1 < n && cs[i + 1].is-digit) then
        val j1 = skip-digits(cs, i, n)
        val j2 = if j1 < n && cs[j1] == '.' then skip-digits(cs, j1 + 1, n) else j1
        val j = exp-end(cs, j2, n)
        loop(j, Cons(TNum(sub-string(cs, i, j)), acc))
      elif is-id-start(c) then
        val j = skip-id-chars(cs, i, n)
        loop(j, Cons(TIdent(sub-string(cs, i, j)), acc))
      elif c == '+' || c == '-' || c == '*' || c == '/' || c == '^' then
        loop(i + 1, Cons(TOp(c), acc))
      elif c == '(' then loop(i + 1, Cons(TLParen, acc))
      elif c == ')' then loop(i + 1, Cons(TRParen, acc))
      elif c == '!' then loop(i + 1, Cons(TBang, acc))
      elif c == '%' then loop(i + 1, Cons(TPercent, acc))
      else throw("syntax")
  loop(0, Nil)

// ---------------------------------------------------------------------------
// Numeric helpers
// ---------------------------------------------------------------------------

fun finite(x : float64) : exn float64
  if x.is-finite then x else throw("overflow")

fun fact-int(i : int, acc : int) : <exn,div> int
  if i <= 1 then acc else fact-int(i - 1, acc * i)

fun factorial(x : float64) : <exn,div> float64
  if !x.is-finite then throw("overflow")
  elif x < 0.0 || x != x.truncate then throw("domain")
  elif x > 170.0 then throw("overflow")
  else finite(fact-int(x.int, 1).float64)

fun power(base : float64, exponent : float64) : exn float64
  if exponent == 0.0 then 1.0
  elif base == 0.0 then
    if exponent < 0.0 then throw("domain") else 0.0
  elif base < 0.0 && exponent != exponent.truncate then throw("domain")
  else finite(pow(base, exponent))

fun is-fn-name(name : string) : exn bool
  match name
    "sqrt"  -> True
    "cbrt"  -> True
    "abs"   -> True
    "ln"    -> True
    "log"   -> True
    "log2"  -> True
    "exp"   -> True
    "sin"   -> True
    "cos"   -> True
    "tan"   -> True
    "asin"  -> True
    "acos"  -> True
    "atan"  -> True
    "sinh"  -> True
    "cosh"  -> True
    "tanh"  -> True
    "asinh" -> True
    "acosh" -> True
    "atanh" -> True
    "floor" -> True
    "ceil"  -> True
    "round" -> True
    _       -> False

fun round-away(x : float64) : float64
  if x >= 0.0 then floor(x + 0.5) else ceiling(x - 0.5)

fun call-fn(name : string, x : float64, deg : bool) : exn float64
  val pi-v = 3.1415926535897932384626433832795
  if name == "sqrt" then
    if x < 0.0 then throw("domain") else finite(sqrt(x))
  elif name == "cbrt" then finite(cbrt(x))
  elif name == "abs" then finite(abs(x))
  elif name == "ln" then
    if x <= 0.0 then throw("domain") else finite(ln(x))
  elif name == "log" then
    if x <= 0.0 then throw("domain") else finite(log10(x))
  elif name == "log2" then
    if x <= 0.0 then throw("domain") else finite(log2(x))
  elif name == "exp" then finite(exp(x))
  elif name == "sin" || name == "cos" || name == "tan" then
    val r = if deg then x * (pi-v / 180.0) else x
    val v = if name == "sin" then sin(r) elif name == "cos" then cos(r) else tan(r)
    finite(v)
  elif name == "asin" || name == "acos" then
    if x < -1.0 || x > 1.0 then throw("domain")
    else
      val r = if name == "asin" then asin(x) else acos(x)
      finite(if deg then r * (180.0 / pi-v) else r)
  elif name == "atan" then
    val r = atan(x)
    finite(if deg then r * (180.0 / pi-v) else r)
  elif name == "sinh" then finite(sinh(x))
  elif name == "cosh" then finite(cosh(x))
  elif name == "tanh" then finite(tanh(x))
  elif name == "asinh" then finite(asinh(x))
  elif name == "acosh" then
    if x < 1.0 then throw("domain") else finite(acosh(x))
  elif name == "atanh" then
    if x <= -1.0 || x >= 1.0 then throw("domain") else finite(atanh(x))
  elif name == "floor" then finite(floor(x))
  elif name == "ceil" then finite(ceiling(x))
  elif name == "round" then finite(round-away(x))
  else throw("syntax")

// ---------------------------------------------------------------------------
// Recursive-descent parser / evaluator
// Token stream is a vector with explicit position threading; peek is total.
// ---------------------------------------------------------------------------

fun peek-at(toks : vector<tok>, pos : int) : exn tok
  if pos >= 0 && pos < toks.length then toks[pos] else TEOF

fun advance-at(toks : vector<tok>, pos : int) : exn (tok, int)
  val t = peek-at(toks, pos)
  if pos < toks.length then (t, pos + 1) else (t, pos)

fun parse-add(toks : vector<tok>, pos : int, ans : float64, deg : bool) : <exn,div> (float64, int)
  val (v0, p0) = parse-mul(toks, pos, ans, deg)
  fun loop(acc : float64, p : int) : <exn,div> (float64, int)
    match peek-at(toks, p)
      TOp(op) ->
        if op == '+' || op == '-' then
          val (_, p1) = advance-at(toks, p)
          val (rhs, p2) = parse-mul(toks, p1, ans, deg)
          val next = if op == '+' then finite(acc + rhs) else finite(acc - rhs)
          loop(next, p2)
        else (acc, p)
      _ -> (acc, p)
  loop(v0, p0)

fun parse-mul(toks : vector<tok>, pos : int, ans : float64, deg : bool) : <exn,div> (float64, int)
  val (v0, p0) = parse-unary(toks, pos, ans, deg)
  fun loop(acc : float64, p : int) : <exn,div> (float64, int)
    val t = peek-at(toks, p)
    match t
      TOp(op) ->
        if op == '*' || op == '/' then
          val (_, p1) = advance-at(toks, p)
          val (rhs, p2) = parse-unary(toks, p1, ans, deg)
          if op == '*' then loop(finite(acc * rhs), p2)
          else
            if rhs == 0.0 then throw("division by zero")
            else loop(finite(acc / rhs), p2)
        else (acc, p)
      TIdent(name) ->
        if name == "mod" then
          val (_, p1) = advance-at(toks, p)
          val (rhs, p2) = parse-unary(toks, p1, ans, deg)
          if rhs == 0.0 then throw("division by zero")
          else loop(finite(c-fmod(acc, rhs)), p2)
        else
          val (rhs, p2) = parse-unary(toks, p, ans, deg)
          loop(finite(acc * rhs), p2)
      TLParen ->
        val (rhs, p2) = parse-unary(toks, p, ans, deg)
        loop(finite(acc * rhs), p2)
      _ -> (acc, p)
  loop(v0, p0)

fun parse-unary(toks : vector<tok>, pos : int, ans : float64, deg : bool) : <exn,div> (float64, int)
  match peek-at(toks, pos)
    TOp(op) ->
      if op == '+' || op == '-' then
        val (_, p1) = advance-at(toks, pos)
        val (v, p2) = parse-unary(toks, p1, ans, deg)
        if op == '-' then (finite(~v), p2) else (finite(v), p2)
      else parse-power(toks, pos, ans, deg)
    _ -> parse-power(toks, pos, ans, deg)

fun parse-power(toks : vector<tok>, pos : int, ans : float64, deg : bool) : <exn,div> (float64, int)
  val (base, p1) = parse-postfix(toks, pos, ans, deg)
  match peek-at(toks, p1)
    TOp('^') ->
      val (_, p2) = advance-at(toks, p1)
      val (exponent, p3) = parse-unary(toks, p2, ans, deg)
      (power(base, exponent), p3)
    _ -> (base, p1)

fun parse-postfix(toks : vector<tok>, pos : int, ans : float64, deg : bool) : <exn,div> (float64, int)
  val (v0, p0) = parse-primary(toks, pos, ans, deg)
  fun loop(acc : float64, p : int) : <exn,div> (float64, int)
    match peek-at(toks, p)
      TBang -> loop(factorial(acc), p + 1)
      TPercent -> loop(finite(acc / 100.0), p + 1)
      _ -> (acc, p)
  loop(v0, p0)

fun parse-primary(toks : vector<tok>, pos : int, ans : float64, deg : bool) : <exn,div> (float64, int)
  val (t, p1) = advance-at(toks, pos)
  match t
    TNum(s) -> (finite(c-strtod(s)), p1)
    TLParen ->
      val (v, p2) = parse-add(toks, p1, ans, deg)
      match peek-at(toks, p2)
        TRParen -> (v, p2 + 1)
        _ -> throw("syntax")
    TIdent(name) ->
      if name == "ans" then (finite(ans), p1)
      elif name == "pi" then (3.1415926535897932384626433832795, p1)
      elif name == "e" then (2.7182818284590452353602874713527, p1)
      elif name == "tau" then (6.283185307179586476925286766559, p1)
      elif name == "phi" then ((1.0 + sqrt(5.0)) / 2.0, p1)
      elif is-fn-name(name) then
        match peek-at(toks, p1)
          TLParen ->
            val (arg, p3) = parse-add(toks, p1 + 1, ans, deg)
            match peek-at(toks, p3)
              TRParen -> (call-fn(name, arg, deg), p3 + 1)
              _ -> throw("syntax")
          _ -> throw("syntax")
      else throw("syntax")
    _ -> throw("syntax")

// ---------------------------------------------------------------------------
// Public evaluation / formatting
// ---------------------------------------------------------------------------

fun valid-kind(k : string) : bool
  k == "syntax" || k == "division by zero" || k == "domain" || k == "overflow"

// Returns (success, value, formatted-or-kind)
fun evaluate-safe(src : string, ans : float64, deg : bool) : div (bool, float64, string)
  fun on-err(ex : exception) : (bool, float64, string)
    val k = if valid-kind(ex.message) then ex.message else "syntax"
    (False, 0.0, k)
  fun run() : <exn,div> (bool, float64, string)
    val toks = tokenize(src).vector
    match peek-at(toks, 0)
      TEOF -> throw("syntax")
      _ -> ()
    val (v, p) = parse-add(toks, 0, ans, deg)
    match peek-at(toks, p)
      TEOF -> ()
      _ -> throw("syntax")
    val fv = finite(v)
    val out = if fv == 0.0 then "0" else c-format(fv)
    (True, fv, out)
  try(on-err, run)

// ---------------------------------------------------------------------------
// CLI and stdin modes
// ---------------------------------------------------------------------------

fun run-stdin(deg0 : bool, ans0 : float64) : div ()
  var deg := deg0
  var ans := ans0
  fun loop()
    match read-line()
      Nothing -> ()
      Just(lnstr) ->
        val line = lnstr.trim
        if line == "" then ()
        elif has-prefix(line, "#") then
          val low = line.to-lower
          if low == "#deg" || has-prefix(low, "#deg ") then deg := True
          elif low == "#rad" || has-prefix(low, "#rad ") then deg := False
          elif low == "#ans" || has-prefix(low, "#ans ") || has-prefix(low, "#ans\t") then
            val v = c-parse-num(line.list.drop(4).listchar/string.trim)
            if !v.is-nan then ans := v
          loop()
        else
          val (ok, v, text) = evaluate-safe(line, ans, deg)
          c-putline(if ok then text else "Error: " ++ text, False)
          if ok then ans := v
          loop()
  loop()

fun read-line() : div maybe<string>
  fun loop(acc : list<char>) : div maybe<string>
    val c = c-getchar()
    if c == -1 then
      if acc.is-empty then Nothing else Just(acc.reverse.listchar/string)
    elif c == 10 then
      Just(acc.reverse.listchar/string)
    else
      loop(Cons(c.char, acc))
  loop(Nil)

fun join-space(xs : list<string>) : string
  match xs
    Nil -> ""
    Cons(x, Nil) -> x
    Cons(x, xx) -> x ++ " " ++ join-space(xx)

fun main()
  val args = get-args()
  var deg := False
  var ans := 0.0
  var bad-flag := False
  var positional : list<string> := Nil
  fun parse-args(xs : list<string>)
    match xs
      Nil -> ()
      Cons(a, xx) ->
        if a == "--deg" then
          deg := True
          parse-args(xx)
        elif a == "--rad" then
          deg := False
          parse-args(xx)
        elif a == "--ans" then
          match xx
            Cons(vs, rest) ->
              val v = c-parse-num(vs)
              if v.is-nan then bad-flag := True else ans := v
              parse-args(rest)
            Nil -> bad-flag := True
        else
          positional := Cons(a, positional)
          parse-args(xx)
  parse-args(args)
  if bad-flag then
    c-putline("Error: syntax", True)
    c-exit-err()
  else
    val pos-list = positional.reverse
    if pos-list.is-empty then
      run-stdin(deg, ans)
    else
      val expr = join-space(pos-list)
      val (ok, _, text) = evaluate-safe(expr, ans, deg)
      if ok then
        c-putline(text, False)
      else
        c-putline("Error: " ++ text, True)
        c-exit-err()


