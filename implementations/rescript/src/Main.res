// Polycalc engineering calculator - ReScript implementation.
// Hand-written tokenizer, recursive-descent parser and evaluator.
// Only floating-point primitives and JSON I/O are borrowed from JavaScript.

// ---------------------------------------------------------------------------
// Minimal JavaScript bindings (I/O, floating-point Math primitives)
// ---------------------------------------------------------------------------

type request = {
  args: array<string>,
  stdin: string,
}

type response = {
  stdout: string,
  stderr: string,
  exit: int,
}

let jsonParseRequest: string => request = %raw(`function(s) { return JSON.parse(s); }`)
let jsonStringifyResponse: response => string = %raw(`function(r) { return JSON.stringify(r); }`)

let strLength: string => int = %raw(`function(s) { return s.length; }`)
let strCharAt: (string, int) => string = %raw(`function(s, i) { return s.charAt(i); }`)
let strSubstring: (string, int, int) => string = %raw(`function(s, a, b) { return s.substring(a, b); }`)
let strTrim: string => string = %raw(`function(s) { return s.trim(); }`)
let strLower: string => string = %raw(`function(s) { return s.toLowerCase(); }`)
let strSplitLines: string => array<string> = %raw(`function(s) { return s.split(/\r\n|\n|\r/); }`)
let strSplitWs: string => array<string> = %raw(`function(s) {
  var t = s.trim();
  return t === '' ? [] : t.split(/\s+/);
}`)
let strJoinSpace: array<string> => string = %raw(`function(a) { return a.join(' '); }`)
let strStartsWithHash: string => bool = %raw(`function(s) { return s.charAt(0) === '#'; }`)

let isFiniteNum: float => bool = %raw(`function(x) { return Number.isFinite(x); }`)
let isNanNum: float => bool = %raw(`function(x) { return Number.isNaN(x); }`)
let isIntegerNum: float => bool = %raw(`function(x) { return Number.isInteger(x); }`)
let parseNumberToken: string => float = %raw(`function(s) { return Number(s); }`)
let fmod: (float, float) => float = %raw(`function(a, b) { return a % b; }`)
let numToString: float => string = %raw(`function(x) { return String(x); }`)
let arrGet: (array<'a>, int) => 'a = %raw(`function(a, i) { return a[i]; }`)

// Python-style strict float parsing for --ans / #ans values.
let pyFloat: string => float = %raw(`function(s) {
  if (typeof s !== 'string') return NaN;
  var t = s.trim();
  if (t === '') return NaN;
  if (!/^[+-]?(?:(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?|inf(?:inity)?|nan)$/i.test(t)) return NaN;
  return Number(t);
}`)

@scope("Math") @val external mAbs: float => float = "abs"
@scope("Math") @val external mSqrt: float => float = "sqrt"
@scope("Math") @val external mCbrt: float => float = "cbrt"
@scope("Math") @val external mLog: float => float = "log"
@scope("Math") @val external mLog10: float => float = "log10"
@scope("Math") @val external mLog2: float => float = "log2"
@scope("Math") @val external mExp: float => float = "exp"
@scope("Math") @val external mSin: float => float = "sin"
@scope("Math") @val external mCos: float => float = "cos"
@scope("Math") @val external mTan: float => float = "tan"
@scope("Math") @val external mAsin: float => float = "asin"
@scope("Math") @val external mAcos: float => float = "acos"
@scope("Math") @val external mAtan: float => float = "atan"
@scope("Math") @val external mSinh: float => float = "sinh"
@scope("Math") @val external mCosh: float => float = "cosh"
@scope("Math") @val external mTanh: float => float = "tanh"
@scope("Math") @val external mAsinh: float => float = "asinh"
@scope("Math") @val external mAcosh: float => float = "acosh"
@scope("Math") @val external mAtanh: float => float = "atanh"
@scope("Math") @val external mFloor: float => float = "floor"
@scope("Math") @val external mCeil: float => float = "ceil"
@scope("Math") @val external mPow: (float, float) => float = "pow"
@scope("Math") @val external mPI: float = "PI"
@scope("Math") @val external mE: float = "E"

let tau = 6.283185307179586
let phi = (1.0 +. mSqrt(5.0)) /. 2.0
let degToRad = mPI /. 180.0
let radToDeg = 180.0 /. mPI

// Simple mutable cell.
type cell<'a> = {
  mutable contents: 'a,
}

let cell = (v: 'a): cell<'a> => {contents: v}

// ---------------------------------------------------------------------------
// Errors
// First-error-wins state avoids JS runtime exception helpers, keeping the
// compiled module free of external runtime imports.
// ---------------------------------------------------------------------------

let errorState = cell("")

let fail = (kind: string): float => {
  if errorState.contents == "" {
    errorState.contents = kind
  }
  0.0
}

let finite = (x: float): float => {
  if !isFiniteNum(x) {
    fail("overflow")
  } else if errorState.contents != "" {
    0.0
  } else {
    x
  }
}

// ---------------------------------------------------------------------------
// Tokenizer
// ---------------------------------------------------------------------------

type tokKind = TNumber | TIdent | TOp | TLParen | TRParen | TBang | TPercent | TEof

type token = {
  kind: tokKind,
  value: string,
}

let isDigit = (ch: string): bool => ch >= "0" && ch <= "9"

let isAlpha = (ch: string): bool =>
  (ch >= "a" && ch <= "z") || (ch >= "A" && ch <= "Z") || ch == "_"

let isAlphaNum = (ch: string): bool => isAlpha(ch) || isDigit(ch)

let tokenize = (src: string): array<token> => {
  let tokens: array<token> = []
  let n = strLength(src)
  let i = cell(0)
  while i.contents < n && errorState.contents == "" {
    let ch = strCharAt(src, i.contents)
    if ch == " " || ch == "\t" || ch == "\r" || ch == "\n" || ch == "\f" || ch == "\v" {
      i.contents = i.contents + 1
    } else if isDigit(ch) || (ch == "." && i.contents + 1 < n && isDigit(strCharAt(src, i.contents + 1))) {
      let start = i.contents
      while i.contents < n && isDigit(strCharAt(src, i.contents)) {
        i.contents = i.contents + 1
      }
      if i.contents < n && strCharAt(src, i.contents) == "." {
        i.contents = i.contents + 1
        while i.contents < n && isDigit(strCharAt(src, i.contents)) {
          i.contents = i.contents + 1
        }
      }
      if i.contents < n && (strCharAt(src, i.contents) == "e" || strCharAt(src, i.contents) == "E") {
        let j = cell(i.contents + 1)
        if j.contents < n && (strCharAt(src, j.contents) == "+" || strCharAt(src, j.contents) == "-") {
          j.contents = j.contents + 1
        }
        if j.contents < n && isDigit(strCharAt(src, j.contents)) {
          i.contents = j.contents + 1
          while i.contents < n && isDigit(strCharAt(src, i.contents)) {
            i.contents = i.contents + 1
          }
        }
      }
      ignore(Array.push(tokens, {kind: TNumber, value: strSubstring(src, start, i.contents)}))
    } else if isAlpha(ch) {
      let start = i.contents
      while i.contents < n && isAlphaNum(strCharAt(src, i.contents)) {
        i.contents = i.contents + 1
      }
      ignore(Array.push(tokens, {kind: TIdent, value: strSubstring(src, start, i.contents)}))
    } else if ch == "+" || ch == "-" || ch == "*" || ch == "/" || ch == "^" {
      ignore(Array.push(tokens, {kind: TOp, value: ch}))
      i.contents = i.contents + 1
    } else if ch == "(" {
      ignore(Array.push(tokens, {kind: TLParen, value: ch}))
      i.contents = i.contents + 1
    } else if ch == ")" {
      ignore(Array.push(tokens, {kind: TRParen, value: ch}))
      i.contents = i.contents + 1
    } else if ch == "!" {
      ignore(Array.push(tokens, {kind: TBang, value: ch}))
      i.contents = i.contents + 1
    } else if ch == "%" {
      ignore(Array.push(tokens, {kind: TPercent, value: ch}))
      i.contents = i.contents + 1
    } else {
      ignore(fail("syntax"))
    }
  }
  ignore(Array.push(tokens, {kind: TEof, value: ""}))
  tokens
}

// ---------------------------------------------------------------------------
// Parser / evaluator
// ---------------------------------------------------------------------------

let isFunction = (name: string): bool => {
  switch name {
  | "sqrt" | "cbrt" | "abs" | "ln" | "log" | "log2" | "exp"
  | "sin" | "cos" | "tan" | "asin" | "acos" | "atan"
  | "sinh" | "cosh" | "tanh" | "asinh" | "acosh" | "atanh"
  | "floor" | "ceil" | "round" => true
  | _ => false
  }
}

let constantValue = (name: string): option<float> => {
  switch name {
  | "pi" => Some(mPI)
  | "e" => Some(mE)
  | "tau" => Some(tau)
  | "phi" => Some(phi)
  | _ => None
  }
}

let factorial = (x: float): float => {
  if !isFiniteNum(x) {
    fail("overflow")
  } else if x < 0.0 || x != mFloor(x) {
    fail("domain")
  } else if x > 170.0 {
    fail("overflow")
  } else {
    let result = cell(1.0)
    let k = cell(2.0)
    while k.contents <= x {
      result.contents = result.contents *. k.contents
      k.contents = k.contents +. 1.0
    }
    finite(result.contents)
  }
}

let power = (base: float, exponent: float): float => {
  if base == 0.0 && exponent < 0.0 {
    fail("domain")
  } else if base < 0.0 && !isIntegerNum(exponent) {
    fail("domain")
  } else {
    finite(mPow(base, exponent))
  }
}

let callFunction = (name: string, x: float, deg: bool): float => {
  switch name {
  | "sqrt" => if x < 0.0 { fail("domain") } else { finite(mSqrt(x)) }
  | "cbrt" => finite(mCbrt(x))
  | "abs" => finite(mAbs(x))
  | "ln" => if x <= 0.0 { fail("domain") } else { finite(mLog(x)) }
  | "log" => if x <= 0.0 { fail("domain") } else { finite(mLog10(x)) }
  | "log2" => if x <= 0.0 { fail("domain") } else { finite(mLog2(x)) }
  | "exp" => finite(mExp(x))
  | "sin" =>
    let rad = if deg { x *. degToRad } else { x }
    finite(mSin(rad))
  | "cos" =>
    let rad = if deg { x *. degToRad } else { x }
    finite(mCos(rad))
  | "tan" =>
    let rad = if deg { x *. degToRad } else { x }
    finite(mTan(rad))
  | "asin" =>
    if x < -1.0 || x > 1.0 {
      fail("domain")
    } else {
      let r = mAsin(x)
      finite(if deg { r *. radToDeg } else { r })
    }
  | "acos" =>
    if x < -1.0 || x > 1.0 {
      fail("domain")
    } else {
      let r = mAcos(x)
      finite(if deg { r *. radToDeg } else { r })
    }
  | "atan" =>
    let r = mAtan(x)
    finite(if deg { r *. radToDeg } else { r })
  | "sinh" => finite(mSinh(x))
  | "cosh" => finite(mCosh(x))
  | "tanh" => finite(mTanh(x))
  | "asinh" => finite(mAsinh(x))
  | "acosh" => if x < 1.0 { fail("domain") } else { finite(mAcosh(x)) }
  | "atanh" => if x <= -1.0 || x >= 1.0 { fail("domain") } else { finite(mAtanh(x)) }
  | "floor" => finite(mFloor(x))
  | "ceil" => finite(mCeil(x))
  | "round" =>
    if x >= 0.0 {
      finite(mFloor(x +. 0.5))
    } else {
      finite(mCeil(x -. 0.5))
    }
  | _ => fail("syntax")
  }
}

type parser = {
  tokens: array<token>,
  mutable pos: int,
  ans: float,
  deg: bool,
}

let peek = (p: parser): token => arrGet(p.tokens, p.pos)

let advance = (p: parser): token => {
  let tok = arrGet(p.tokens, p.pos)
  p.pos = p.pos + 1
  tok
}

let rec parseExpression = (p: parser): float => {
  switch peek(p).kind {
  | TEof => ignore(fail("syntax"))
  | _ => ()
  }
  let value = parseAdd(p)
  if errorState.contents == "" {
    switch peek(p).kind {
    | TEof => ()
    | _ => ignore(fail("syntax"))
    }
  }
  finite(value)
}

and parseAdd = (p: parser): float => {
  let value = cell(parseMul(p))
  let go = cell(true)
  while go.contents && errorState.contents == "" {
    let tok = peek(p)
    switch tok.kind {
    | TOp =>
      if tok.value == "+" || tok.value == "-" {
        ignore(advance(p))
        let rhs = parseMul(p)
        if tok.value == "+" {
          value.contents = finite(value.contents +. rhs)
        } else {
          value.contents = finite(value.contents -. rhs)
        }
      } else {
        go.contents = false
      }
    | _ => go.contents = false
    }
  }
  value.contents
}

and parseMul = (p: parser): float => {
  let value = cell(parseUnary(p))
  let go = cell(true)
  while go.contents && errorState.contents == "" {
    let tok = peek(p)
    switch tok.kind {
    | TOp =>
      if tok.value == "*" || tok.value == "/" {
        ignore(advance(p))
        let rhs = parseUnary(p)
        if tok.value == "*" {
          value.contents = finite(value.contents *. rhs)
        } else {
          if rhs == 0.0 && errorState.contents == "" {
            ignore(fail("division by zero"))
          }
          value.contents = finite(value.contents /. rhs)
        }
      } else {
        go.contents = false
      }
    | TIdent =>
      if tok.value == "mod" {
        ignore(advance(p))
        let rhs = parseUnary(p)
        if rhs == 0.0 && errorState.contents == "" {
          ignore(fail("division by zero"))
        }
        value.contents = finite(fmod(value.contents, rhs))
      } else {
        let rhs = parseUnary(p)
        value.contents = finite(value.contents *. rhs)
      }
    | TLParen =>
      let rhs = parseUnary(p)
      value.contents = finite(value.contents *. rhs)
    | _ => go.contents = false
    }
  }
  value.contents
}

and parseUnary = (p: parser): float => {
  let tok = peek(p)
  switch tok.kind {
  | TOp =>
    if tok.value == "+" || tok.value == "-" {
      ignore(advance(p))
      let value = parseUnary(p)
      if tok.value == "-" {
        finite(0.0 -. value)
      } else {
        value
      }
    } else {
      parsePower(p)
    }
  | _ => parsePower(p)
  }
}

and parsePower = (p: parser): float => {
  let base = parsePostfix(p)
  let tok = peek(p)
  switch tok.kind {
  | TOp =>
    if tok.value == "^" {
      ignore(advance(p))
      let exponent = parseUnary(p)
      power(base, exponent)
    } else {
      base
    }
  | _ => base
  }
}

and parsePostfix = (p: parser): float => {
  let value = cell(parsePrimary(p))
  let go = cell(true)
  while go.contents && errorState.contents == "" {
    let tok = peek(p)
    switch tok.kind {
    | TBang =>
      ignore(advance(p))
      value.contents = factorial(value.contents)
    | TPercent =>
      ignore(advance(p))
      value.contents = finite(value.contents /. 100.0)
    | _ => go.contents = false
    }
  }
  value.contents
}

and parsePrimary = (p: parser): float => {
  if errorState.contents != "" {
    0.0
  } else {
    let tok = peek(p)
    switch tok.kind {
    | TNumber =>
      ignore(advance(p))
      finite(parseNumberToken(tok.value))
    | TLParen =>
      ignore(advance(p))
      let value = parseAdd(p)
      switch peek(p).kind {
      | TRParen =>
        ignore(advance(p))
        value
      | _ => fail("syntax")
      }
    | TIdent =>
      let name = tok.value
      if name == "ans" {
        ignore(advance(p))
        finite(p.ans)
      } else {
        switch constantValue(name) {
        | Some(c) =>
          ignore(advance(p))
          finite(c)
        | None =>
          if isFunction(name) {
            ignore(advance(p))
            switch peek(p).kind {
            | TLParen =>
              ignore(advance(p))
              let arg = parseAdd(p)
              switch peek(p).kind {
              | TRParen =>
                ignore(advance(p))
                callFunction(name, arg, p.deg)
              | _ => fail("syntax")
              }
            | _ => fail("syntax")
            }
          } else {
            fail("syntax")
          }
        }
      }
    | _ => fail("syntax")
    }
  }
}

let evaluate = (expr: string, ans: float, deg: bool): result<float, string> => {
  errorState.contents = ""
  if !isFiniteNum(ans) {
    ignore(fail("overflow"))
  }
  let tokens = tokenize(expr)
  if errorState.contents != "" {
    Error(errorState.contents)
  } else {
    let p = {tokens: tokens, pos: 0, ans: ans, deg: deg}
    let value = parseExpression(p)
    if errorState.contents != "" {
      Error(errorState.contents)
    } else {
      Ok(value)
    }
  }
}

// ---------------------------------------------------------------------------
// Formatting and CLI
// ---------------------------------------------------------------------------

let formatNumber = (value: float): string => {
  if value == 0.0 {
    "0"
  } else {
    numToString(value)
  }
}

let runStdin = (deg0: bool, ans0: float, input: string): response => {
  let stdout = cell("")
  let deg = cell(deg0)
  let ans = cell(ans0)
  let lines = strSplitLines(input)
  let n = Array.length(lines)
  let idx = cell(0)
  let done = cell(false)
  while idx.contents < n && !done.contents {
    let line = strTrim(arrGet(lines, idx.contents))
    idx.contents = idx.contents + 1
    if line == "" {
      done.contents = true
    } else if strStartsWithHash(line) {
      let parts = strSplitWs(line)
      let directive = strLower(arrGet(parts, 0))
      if directive == "#deg" {
        deg.contents = true
      } else if directive == "#rad" {
        deg.contents = false
      } else if directive == "#ans" && Array.length(parts) >= 2 {
        let parsed = pyFloat(arrGet(parts, 1))
        if !isNanNum(parsed) {
          ans.contents = parsed
        }
      }
    } else {
      switch evaluate(line, ans.contents, deg.contents) {
      | Ok(result) =>
        stdout.contents = stdout.contents ++ formatNumber(result) ++ "\n"
        ans.contents = result
      | Error(kind) =>
        stdout.contents = stdout.contents ++ "Error: " ++ kind ++ "\n"
      }
    }
  }
  {stdout: stdout.contents, stderr: "", exit: 0}
}

let handle = (requestJson: string): string => {
  let req = jsonParseRequest(requestJson)
  let deg = cell(false)
  let ans = cell(0.0)
  let help = cell(false)
  let positional: array<string> = []
  let args = req.args
  let n = Array.length(args)
  let i = cell(0)
  errorState.contents = ""
  while i.contents < n {
    let arg = arrGet(args, i.contents)
    if arg == "--deg" {
      deg.contents = true
    } else if arg == "--rad" {
      deg.contents = false
    } else if arg == "--ans" {
      if i.contents + 1 >= n {
        ignore(fail("syntax"))
      } else {
        i.contents = i.contents + 1
        let parsed = pyFloat(arrGet(args, i.contents))
        if isNanNum(parsed) {
          ignore(fail("syntax"))
        } else {
          ans.contents = parsed
        }
      }
    } else if arg == "--help" || arg == "-h" {
      help.contents = true
    } else {
      ignore(Array.push(positional, arg))
    }
    i.contents = i.contents + 1
  }
  let response = if help.contents {
    {stdout: "Usage: node run.js [--deg] [--rad] [--ans N] <expr>\n", stderr: "", exit: 0}
  } else if errorState.contents != "" {
    {stdout: "", stderr: "Error: " ++ errorState.contents ++ "\n", exit: 1}
  } else if Array.length(positional) == 0 {
    runStdin(deg.contents, ans.contents, req.stdin)
  } else {
    let expr = strJoinSpace(positional)
    switch evaluate(expr, ans.contents, deg.contents) {
    | Ok(result) => {stdout: formatNumber(result) ++ "\n", stderr: "", exit: 0}
    | Error(kind) => {stdout: "", stderr: "Error: " ++ kind ++ "\n", exit: 1}
    }
  }
  jsonStringifyResponse(response)
}
