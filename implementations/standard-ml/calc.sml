(* Polycalc engineering calculator in Standard ML (Poly/ML 5.7.1).
 * Hand-written tokenizer and recursive-descent parser over 64-bit reals.
 * Expects polyCliArgs : string list to be bound before loading this file.
 *)

structure Polycalc =
struct

exception CalcError of string

fun fail kind = raise CalcError kind

val piVal : real = 3.14159265358979323846
val eVal : real = 2.71828182845904523536
val ln2Val : real = 0.69314718055994530942
val ln10Val : real = 2.30258509299404568402

fun eqR (a : real, b : real) = Real.compare (a, b) = EQUAL
fun neqR (a : real, b : real) = Real.compare (a, b) <> EQUAL

fun finite (x : real) : real =
    if Real.isFinite x then x else fail "overflow"

fun exitWith (status : OS.Process.status) : unit =
    (OS.Process.exit status : unit)

fun exitSuccess () = exitWith OS.Process.success
fun exitFailure () = exitWith OS.Process.failure

(* ------------------------------------------------------------------------ *)
(* Tokenizer                                                                 *)
(* ------------------------------------------------------------------------ *)

datatype token =
    TNum of string
  | TId of string
  | TOp of string
  | TLParen
  | TRParen
  | TBang
  | TPercent
  | TEOF

fun isDigit c = c >= #"0" andalso c <= #"9"

fun isAlpha c =
    (c >= #"a" andalso c <= #"z") orelse (c >= #"A" andalso c <= #"Z")

fun isIdentStart c = isAlpha c orelse c = #"_"
fun isIdentChar c = isIdentStart c orelse isDigit c

fun isSpace c =
    c = #" " orelse c = #"\t" orelse c = #"\r" orelse c = #"\n"
    orelse c = #"\f" orelse c = #"\v"

fun tokenize src =
    let
        val n = size src

        fun scanNumber i =
            let
                fun digits j =
                    if j < n andalso isDigit (String.sub (src, j)) then digits (j + 1)
                    else j
                val j1 = digits i
                val j2 =
                    if j1 < n andalso String.sub (src, j1) = #"."
                    then digits (j1 + 1)
                    else j1
                val fin =
                    if j2 < n andalso (String.sub (src, j2) = #"e" orelse String.sub (src, j2) = #"E") then
                        let
                            val k0 = j2 + 1
                            val k =
                                if k0 < n andalso (String.sub (src, k0) = #"+" orelse String.sub (src, k0) = #"-")
                                then k0 + 1 else k0
                        in
                            if k < n andalso isDigit (String.sub (src, k))
                            then digits k
                            else j2
                        end
                    else j2
            in
                (fin, TNum (String.substring (src, i, fin - i)))
            end

        fun scanIdent i =
            let
                fun idEnd j =
                    if j < n andalso isIdentChar (String.sub (src, j)) then idEnd (j + 1)
                    else j
                val j = idEnd i
            in
                (j, TId (String.substring (src, i, j - i)))
            end

        fun loop i acc =
            if i >= n then rev (TEOF :: acc)
            else
                let
                    val c = String.sub (src, i)
                in
                    if isSpace c then loop (i + 1) acc
                    else if isDigit c orelse (c = #"." andalso i + 1 < n andalso isDigit (String.sub (src, i + 1))) then
                        let val (j, t) = scanNumber i in loop j (t :: acc) end
                    else if isIdentStart c then
                        let val (j, t) = scanIdent i in loop j (t :: acc) end
                    else if c = #"+" orelse c = #"-" orelse c = #"*" orelse c = #"/" orelse c = #"^" then
                        loop (i + 1) (TOp (String.str c) :: acc)
                    else if c = #"(" then loop (i + 1) (TLParen :: acc)
                    else if c = #")" then loop (i + 1) (TRParen :: acc)
                    else if c = #"!" then loop (i + 1) (TBang :: acc)
                    else if c = #"%" then loop (i + 1) (TPercent :: acc)
                    else fail "syntax"
                end
    in
        Vector.fromList (loop 0 [])
    end

(* ------------------------------------------------------------------------ *)
(* Math helpers                                                              *)
(* ------------------------------------------------------------------------ *)

fun floorReal x : real = Real.realFloor x
fun ceilReal x : real = Real.realCeil x

fun factorial (x : real) : real =
    if not (Real.isFinite x) then fail "overflow"
    else if x < 0.0 orelse neqR (x, floorReal x) then fail "domain"
    else if x > 170.0 then fail "overflow"
    else
        let
            val n = Real.floor x
            fun prod i acc = if i > n then acc else prod (i + 1) (finite (acc * Real.fromInt i))
        in
            prod 1 1.0
        end

fun isOddInteger (e : real) =
    eqR (e - 2.0 * floorReal (e / 2.0), 1.0)

fun power (b : real, e : real) : real =
    if eqR (e, 0.0) then 1.0
    else if eqR (b, 0.0) then (if e < 0.0 then fail "domain" else 0.0)
    else if b < 0.0 andalso neqR (e, floorReal e) then fail "domain"
    else
        let
            val mag =
                ((Math.pow (Real.abs b, e)) handle Overflow => fail "overflow" | Domain => fail "domain")
            val neg = b < 0.0 andalso isOddInteger e
        in
            finite (if neg then ~mag else mag)
        end

fun cbrt (x : real) : real =
    if eqR (x, 0.0) then 0.0
    else
        let
            val ax = Real.abs x
            val r = Math.pow (ax, 1.0 / 3.0) handle Overflow => fail "overflow"
        in
            finite (if x < 0.0 then ~r else r)
        end

fun fmod (x : real, y : real) : real =
    if eqR (y, 0.0) then fail "division by zero"
    else
        let
            val r = Real.rem (x, y) handle _ => fail "domain"
        in
            finite r
        end

fun asinhPos (ax : real) : real =
    if ax > 1.0e150 then Math.ln ax + ln2Val
    else Math.ln (ax + Math.sqrt (ax * ax + 1.0))

fun asinh (x : real) : real =
    if Real.abs x < 0.00001 then finite (x * (1.0 - x * x / 6.0))
    else if x < 0.0 then finite (~(asinhPos (~x)))
    else finite (asinhPos x)

fun acosh (x : real) : real =
    if x < 1.0 then fail "domain"
    else if x > 1.0e150 then finite (Math.ln x + ln2Val)
    else finite (Math.ln (x + Math.sqrt (x - 1.0) * Math.sqrt (x + 1.0)))

fun atanh (x : real) : real =
    if x <= ~1.0 orelse x >= 1.0 then fail "domain"
    else if Real.abs x < 0.00001 then finite (x * (1.0 + x * x / 3.0))
    else finite (0.5 * Math.ln ((1.0 + x) / (1.0 - x)))

fun roundHalfAway (x : real) : real =
    if x >= 0.0 then floorReal (x + 0.5) else ceilReal (x - 0.5)

val constants = [("pi", piVal), ("e", eVal), ("tau", 2.0 * piVal), ("phi", (1.0 + Math.sqrt 5.0) / 2.0)]
val functions = [
    "sqrt", "cbrt", "abs", "ln", "log", "log2", "exp",
    "sin", "cos", "tan", "asin", "acos", "atan",
    "sinh", "cosh", "tanh", "asinh", "acosh", "atanh",
    "floor", "ceil", "round"
]

fun lookupConst name =
    case List.find (fn (k, _) => k = name) constants of
        SOME (_, v) => SOME v
      | NONE => NONE

fun isFunction name = List.exists (fn f => f = name) functions

fun callFn (name : string, x : real, deg : bool) : real =
    let
        val rad = x * (piVal / 180.0)
        val toDeg = 180.0 / piVal

        fun checked f =
            finite (f () handle Overflow => fail "overflow"
                              | Domain => fail "domain"
                              | Div => fail "division by zero")

        fun lnPos v = if v <= 0.0 then fail "domain" else checked (fn () => Math.ln v)
    in
        if name = "sqrt" then (if x < 0.0 then fail "domain" else checked (fn () => Math.sqrt x))
        else if name = "cbrt" then cbrt x
        else if name = "abs" then finite (Real.abs x)
        else if name = "ln" then lnPos x
        else if name = "log" then (if x <= 0.0 then fail "domain" else checked (fn () => Math.ln x / ln10Val))
        else if name = "log2" then (if x <= 0.0 then fail "domain" else checked (fn () => Math.ln x / ln2Val))
        else if name = "exp" then checked (fn () => Math.exp x)
        else if name = "sin" then checked (fn () => Math.sin (if deg then rad else x))
        else if name = "cos" then checked (fn () => Math.cos (if deg then rad else x))
        else if name = "tan" then checked (fn () => Math.tan (if deg then rad else x))
        else if name = "asin" then
            (if x < ~1.0 orelse x > 1.0 then fail "domain"
             else checked (fn () => let val r = Math.asin x in if deg then r * toDeg else r end))
        else if name = "acos" then
            (if x < ~1.0 orelse x > 1.0 then fail "domain"
             else checked (fn () => let val r = Math.acos x in if deg then r * toDeg else r end))
        else if name = "atan" then
            checked (fn () => let val r = Math.atan x in if deg then r * toDeg else r end)
        else if name = "sinh" then checked (fn () => Math.sinh x)
        else if name = "cosh" then checked (fn () => Math.cosh x)
        else if name = "tanh" then checked (fn () => Math.tanh x)
        else if name = "asinh" then asinh x
        else if name = "acosh" then acosh x
        else if name = "atanh" then atanh x
        else if name = "floor" then finite (floorReal x)
        else if name = "ceil" then finite (ceilReal x)
        else if name = "round" then finite (roundHalfAway x)
        else fail "syntax"
    end

(* ------------------------------------------------------------------------ *)
(* Recursive-descent parser / evaluator                                      *)
(* ------------------------------------------------------------------------ *)

type parser = { toks : token vector, pos : int ref, ans : real, deg : bool }

fun peek (p : parser) = Vector.sub (#toks p, !(#pos p))

fun advance (p : parser) =
    let val t = Vector.sub (#toks p, !(#pos p)) in (#pos p) := !(#pos p) + 1; t end

fun parseAdd (p : parser) : real =
    let
        fun loop value =
            (case peek p of
                TOp "+" => (advance p; loop (finite (value + parseMul p)))
              | TOp "-" => (advance p; loop (finite (value - parseMul p)))
              | _ => value)
    in
        loop (parseMul p)
    end

and parseMul (p : parser) : real =
    let
        fun loop value =
            (case peek p of
                TOp "*" => (advance p; loop (finite (value * parseUnary p)))
              | TOp "/" =>
                    (advance p;
                     let val rhs = parseUnary p in
                         if eqR (rhs, 0.0) then fail "division by zero"
                         else loop (finite (value / rhs))
                     end)
              | TId "mod" =>
                    (advance p;
                     let val rhs = parseUnary p in
                         loop (fmod (value, rhs))
                     end)
              | TLParen => loop (finite (value * parseUnary p))
              | TId _ => loop (finite (value * parseUnary p))
              | _ => value)
    in
        loop (parseUnary p)
    end

and parseUnary (p : parser) : real =
    (case peek p of
        TOp "+" => (advance p; finite (parseUnary p))
      | TOp "-" => (advance p; finite (~(parseUnary p)))
      | _ => parsePower p)

and parsePower (p : parser) : real =
    let val base = parsePostfix p in
        (case peek p of
            TOp "^" => (advance p; power (base, parseUnary p))
          | _ => base)
    end

and parsePostfix (p : parser) : real =
    let
        fun loop value =
            (case peek p of
                TBang => (advance p; loop (factorial value))
              | TPercent => (advance p; loop (finite (value / 100.0)))
              | _ => value)
    in
        loop (parsePrimary p)
    end

and parsePrimary (p : parser) : real =
    case advance p of
        TNum s =>
            (case Real.fromString s of
                SOME v => finite v
              | NONE => fail "overflow")
      | TLParen =>
            let
                val value = parseAdd p
            in
                (case advance p of
                    TRParen => value
                  | _ => fail "syntax")
            end
      | TId name =>
            if name = "ans" then finite (#ans p)
            else
                (case lookupConst name of
                    SOME v => v
                  | NONE =>
                        if isFunction name then
                            let val _ =
                                (case advance p of
                                    TLParen => ()
                                  | _ => fail "syntax")
                                val arg = parseAdd p
                            in
                                (case advance p of
                                    TRParen => ()
                                  | _ => fail "syntax");
                                callFn (name, arg, #deg p)
                            end
                        else fail "syntax")
      | _ => fail "syntax"

fun evaluate (expr, ans, deg) =
    let
        val toks = tokenize expr
        val p : parser = { toks = toks, pos = ref 0, ans = ans, deg = deg }
        val () =
            case peek p of
                TEOF => fail "syntax"
              | _ => ()
        val value = parseAdd p
    in
        case peek p of
            TEOF => finite value
          | _ => fail "syntax"
    end

(* ------------------------------------------------------------------------ *)
(* Formatting and CLI                                                        *)
(* ------------------------------------------------------------------------ *)

fun replaceTilde s =
    String.translate (fn #"~" => "-" | c => String.str c) s

fun formatNumber (value : real) =
    if eqR (value, 0.0) then "0"
    else replaceTilde (Real.fmt (StringCvt.GEN (SOME 16)) value)

fun parseStrictReal s =
    let
        fun fromNum lit =
            case Real.fromString lit of
                SOME v => if Real.isFinite v then SOME v else NONE
              | NONE => NONE
    in
        (case Vector.foldr (op ::) [] (tokenize s) of
            [TOp "-", TNum num, TEOF] => fromNum ("~" ^ num)
          | [TOp "+", TNum num, TEOF] => fromNum num
          | [TNum num, TEOF] => fromNum num
          | _ => NONE)
        handle _ => NONE
    end

fun trimString (s : string) : string =
    let
        fun dropLead l = case l of c :: r => if isSpace c then dropLead r else l | [] => []
    in
        String.implode (List.rev (dropLead (List.rev (dropLead (String.explode s)))))
    end

fun splitWords s =
    let
        val cs = String.explode s
        fun isWs c = isSpace c
        fun skipWs l = case l of c :: rest => if isWs c then skipWs rest else l | [] => []
        fun takeWord l =
            let
                fun acc a r = case r of
                    c :: rest => if isWs c then (rev a, r) else acc (c :: a) rest
                  | [] => (rev a, [])
            in acc [] l end
        fun go l acc =
            case skipWs l of
                [] => rev acc
              | r => let val (w, rest) = takeWord r in go rest (String.implode w :: acc) end
    in
        go cs []
    end

fun writeOut s =
    (TextIO.output (TextIO.stdOut, s); TextIO.flushOut TextIO.stdOut)

fun writeErr s =
    (TextIO.output (TextIO.stdErr, s); TextIO.flushOut TextIO.stdErr)

fun reportErr kind = writeErr ("Error: " ^ kind ^ "\n")

fun safeEvaluate (expr, ans, deg) : real option * string option =
    ((SOME (evaluate (expr, ans, deg)), NONE)
     handle CalcError k => (NONE, SOME k)
          | Overflow => (NONE, SOME "overflow")
          | Domain => (NONE, SOME "domain")
          | Div => (NONE, SOME "division by zero"))

fun runStdin (deg0, ans0) =
    let
        fun loop (deg, ans) =
            case TextIO.inputLine TextIO.stdIn of
                NONE => exitSuccess ()
              | SOME raw =>
                    let
                        val line = trimString raw
                    in
                        if line = "" then exitSuccess ()
                        else if String.sub (line, 0) = #"#" then
                            let
                                val parts = splitWords line
                                val nextAns =
                                    case parts of
                                        d :: rest =>
                                            if d = "#deg" orelse d = "#rad" then ans
                                            else if d = "#ans" then
                                                (case rest of
                                                    v :: _ =>
                                                        (case parseStrictReal v of
                                                            SOME x => x
                                                          | NONE => ans)
                                                  | [] => ans)
                                            else ans
                                      | [] => ans
                                val nextDeg =
                                    case parts of
                                        d :: _ => if d = "#deg" then true else if d = "#rad" then false else deg
                                      | [] => deg
                            in
                                loop (nextDeg, nextAns)
                            end
                        else
                            let
                                val (resOpt, errOpt) = safeEvaluate (line, ans, deg)
                            in
                                case (resOpt, errOpt) of
                                    (SOME v, _) => (writeOut (formatNumber v ^ "\n"); loop (deg, v))
                                  | (_, SOME k) => (writeOut ("Error: " ^ k ^ "\n"); loop (deg, ans))
                                  | _ => (writeOut "Error: syntax\n"; loop (deg, ans))
                            end
                    end
    in
        loop (deg0, ans0)
    end

fun runCli (args : string list) =
    let
        fun parseFlags (rest, deg, ans, posRev) =
            case rest of
                [] => (deg, ans, rev posRev)
              | a :: tail =>
                    if a = "--deg" then parseFlags (tail, true, ans, posRev)
                    else if a = "--rad" then parseFlags (tail, false, ans, posRev)
                    else if a = "--ans" then
                        (case tail of
                            v :: tail2 =>
                                (case parseStrictReal v of
                                    SOME x => parseFlags (tail2, deg, x, posRev)
                                  | NONE => fail "syntax")
                          | [] => fail "syntax")
                    else parseFlags (tail, deg, ans, a :: posRev)
    in
        let
            val (deg, ans, pos) = parseFlags (args, false, 0.0, [])
        in
            if List.null pos then runStdin (deg, ans)
            else
                let
                    val expr = String.concatWith " " pos
                    val (resOpt, errOpt) = safeEvaluate (expr, ans, deg)
                in
                    case (resOpt, errOpt) of
                        (SOME v, _) => (writeOut (formatNumber v ^ "\n"); exitSuccess ())
                      | (_, SOME k) => (reportErr k; exitFailure ())
                      | _ => (reportErr "syntax"; exitFailure ())
                end
        end
        handle CalcError k => (reportErr k; exitFailure ())
             | Overflow => (reportErr "overflow"; exitFailure ())
             | Domain => (reportErr "domain"; exitFailure ())
    end

end

val () = Polycalc.runCli polyCliArgs;
