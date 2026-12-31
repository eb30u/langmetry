module Polycalc.Calc

open System
open System.Globalization

/// The four error kinds defined by the Polycalc spec.
type ErrorKind =
    | Syntax
    | DivisionByZero
    | Domain
    | Overflow

exception CalcException of ErrorKind

let errorKindText =
    function
    | Syntax -> "syntax"
    | DivisionByZero -> "division by zero"
    | Domain -> "domain"
    | Overflow -> "overflow"

type TokenKind =
    | Number of float
    | Ident of string
    | Plus
    | Minus
    | Star
    | Slash
    | Caret
    | Bang
    | Percent
    | LParen
    | RParen
    | Eof

type Expr =
    | Literal of float
    | Constant of string
    | Unary of char * Expr
    | Binary of string * Expr * Expr
    | Postfix of char * Expr
    | Call of string * Expr

type EvalContext =
    { Deg: bool
      Ans: float }

let private constants = set [ "pi"; "e"; "tau"; "phi"; "ans" ]

let private functions =
    set
        [ "sqrt"; "cbrt"; "abs"; "ln"; "log"; "log2"; "exp"
          "sin"; "cos"; "tan"; "asin"; "acos"; "atan"
          "sinh"; "cosh"; "tanh"; "asinh"; "acosh"; "atanh"
          "floor"; "ceil"; "round" ]

// ---------------------------------------------------------------------------
// Tokenizer
// ---------------------------------------------------------------------------

let tokenize (input: string) : TokenKind list =
    let tokens = ResizeArray<TokenKind>()
    let n = input.Length
    let mutable i = 0

    let isDigit c = c >= '0' && c <= '9'
    let isLetter c = (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z')

    while i < n do
        let c = input.[i]

        if Char.IsWhiteSpace c then
            i <- i + 1
        elif isDigit c || (c = '.' && i + 1 < n && isDigit input.[i + 1]) then
            let start = i

            while i < n && isDigit input.[i] do
                i <- i + 1

            if i < n && input.[i] = '.' then
                i <- i + 1

                while i < n && isDigit input.[i] do
                    i <- i + 1

            // `e`/`E` starts an exponent only when followed by an optional
            // sign and at least one digit; otherwise it is the constant `e`.
            if i < n && (input.[i] = 'e' || input.[i] = 'E') then
                let mutable j = i + 1

                if j < n && (input.[j] = '+' || input.[j] = '-') then
                    j <- j + 1

                if j < n && isDigit input.[j] then
                    i <- j

                    while i < n && isDigit input.[i] do
                        i <- i + 1

            let text = input.Substring(start, i - start)
            let mutable value = 0.0

            if Double.TryParse(text, NumberStyles.Float, CultureInfo.InvariantCulture, &value) then
                tokens.Add(Number value)
            else
                raise (CalcException Syntax)
        elif isLetter c then
            let start = i
            i <- i + 1

            while i < n && (isLetter input.[i] || isDigit input.[i]) do
                i <- i + 1

            tokens.Add(Ident(input.Substring(start, i - start)))
        else
            match c with
            | '+' ->
                tokens.Add Plus
                i <- i + 1
            | '-' ->
                tokens.Add Minus
                i <- i + 1
            | '*' ->
                tokens.Add Star
                i <- i + 1
            | '/' ->
                tokens.Add Slash
                i <- i + 1
            | '^' ->
                tokens.Add Caret
                i <- i + 1
            | '!' ->
                tokens.Add Bang
                i <- i + 1
            | '%' ->
                tokens.Add Percent
                i <- i + 1
            | '(' ->
                tokens.Add LParen
                i <- i + 1
            | ')' ->
                tokens.Add RParen
                i <- i + 1
            | _ -> raise (CalcException Syntax)

    tokens.Add Eof
    List.ofSeq tokens

// ---------------------------------------------------------------------------
// Recursive-descent parser
// ---------------------------------------------------------------------------

let parse (tokens: TokenKind list) : Expr =
    let tokens = List.toArray tokens
    let mutable pos = 0

    let cur () = tokens.[pos]
    let advance () = pos <- pos + 1
    let syntax () : 'a = raise (CalcException Syntax)

    let isImplicitStart =
        function
        | LParen -> true
        | Ident name -> Set.contains name constants || Set.contains name functions
        | _ -> false

    let rec parseExpr () =
        let left = parseTerm ()
        parseExprRest left

    and parseExprRest left =
        match cur () with
        | Plus ->
            advance ()
            parseExprRest (Binary("+", left, parseTerm ()))
        | Minus ->
            advance ()
            parseExprRest (Binary("-", left, parseTerm ()))
        | _ -> left

    and parseTerm () =
        let left = parseUnary ()
        parseTermRest left

    and parseTermRest left =
        match cur () with
        | Star ->
            advance ()
            parseTermRest (Binary("*", left, parseUnary ()))
        | Slash ->
            advance ()
            parseTermRest (Binary("/", left, parseUnary ()))
        | Ident "mod" ->
            advance ()
            parseTermRest (Binary("mod", left, parseUnary ()))
        | tok when isImplicitStart tok -> parseTermRest (Binary("*", left, parseUnary ()))
        | _ -> left

    and parseUnary () =
        match cur () with
        | Plus ->
            advance ()
            Unary('+', parseUnary ())
        | Minus ->
            advance ()
            Unary('-', parseUnary ())
        | _ -> parsePower ()

    and parsePower () =
        let left = parsePostfix ()

        match cur () with
        | Caret ->
            advance ()
            Binary("^", left, parseUnary ())
        | _ -> left

    and parsePostfix () = parsePostfixRest (parsePrimary ())

    and parsePostfixRest node =
        match cur () with
        | Bang ->
            advance ()
            parsePostfixRest (Postfix('!', node))
        | Percent ->
            advance ()
            parsePostfixRest (Postfix('%', node))
        | _ -> node

    and parsePrimary () =
        match cur () with
        | Number v ->
            advance ()
            Literal v
        | LParen ->
            advance ()
            let inner = parseExpr ()

            match cur () with
            | RParen ->
                advance ()
                inner
            | _ -> syntax ()
        | Ident name when Set.contains name constants ->
            advance ()
            Constant name
        | Ident name when Set.contains name functions ->
            advance ()

            match cur () with
            | LParen ->
                advance ()
                let arg = parseExpr ()

                match cur () with
                | RParen ->
                    advance ()
                    Call(name, arg)
                | _ -> syntax ()
            | _ -> syntax ()
        | _ -> syntax ()

    match cur () with
    | Eof -> syntax ()
    | _ -> ()

    let expr = parseExpr ()

    match cur () with
    | Eof -> expr
    | _ -> syntax ()

// ---------------------------------------------------------------------------
// Evaluator
// ---------------------------------------------------------------------------

/// Reject NaN/Infinity as overflow and normalize negative zero to zero.
let private check (v: float) : float =
    if Double.IsNaN v || Double.IsInfinity v then
        raise (CalcException Overflow)
    elif v = 0.0 then
        0.0
    else
        v

let private constantValue (ctx: EvalContext) =
    function
    | "pi" -> Math.PI
    | "e" -> Math.E
    | "tau" -> Math.Tau
    | "phi" -> (1.0 + Math.Sqrt 5.0) / 2.0
    | "ans" -> ctx.Ans
    | _ -> raise (CalcException Syntax)

let private toRadians (ctx: EvalContext) (v: float) =
    if ctx.Deg then v * Math.PI / 180.0 else v

let private fromRadians (ctx: EvalContext) (v: float) =
    if ctx.Deg then v * 180.0 / Math.PI else v

let private evalBinary (op: string) (a: float) (b: float) : float =
    match op with
    | "+" -> check (a + b)
    | "-" -> check (a - b)
    | "*" -> check (a * b)
    | "/" ->
        if b = 0.0 then
            raise (CalcException DivisionByZero)

        check (a / b)
    | "mod" ->
        if b = 0.0 then
            raise (CalcException DivisionByZero)

        // Floating-point remainder with the sign of the dividend (fmod).
        check (a % b)
    | "^" ->
        if a = 0.0 && b = 0.0 then
            1.0
        elif a = 0.0 && b < 0.0 then
            raise (CalcException Domain)
        elif a < 0.0 && Math.Floor b <> b then
            raise (CalcException Domain)
        else
            check (Math.Pow(a, b))
    | _ -> raise (CalcException Syntax)

let private evalFactorial (v: float) : float =
    if v < 0.0 || v <> Math.Floor v then
        raise (CalcException Domain)
    elif v > 170.0 then
        raise (CalcException Overflow)
    else
        let n = int v
        let mutable result = 1.0

        for k in 2 .. n do
            result <- result * float k

        check result

let private evalCall (ctx: EvalContext) (name: string) (v: float) : float =
    match name with
    | "sqrt" ->
        if v < 0.0 then
            raise (CalcException Domain)

        check (Math.Sqrt v)
    | "cbrt" -> check (Math.Cbrt v)
    | "abs" -> check (Math.Abs v)
    | "ln" ->
        if v <= 0.0 then
            raise (CalcException Domain)

        check (Math.Log v)
    | "log" ->
        if v <= 0.0 then
            raise (CalcException Domain)

        check (Math.Log10 v)
    | "log2" ->
        if v <= 0.0 then
            raise (CalcException Domain)

        check (Math.Log2 v)
    | "exp" -> check (Math.Exp v)
    | "sin" -> check (Math.Sin(toRadians ctx v))
    | "cos" -> check (Math.Cos(toRadians ctx v))
    | "tan" -> check (Math.Tan(toRadians ctx v))
    | "asin" ->
        if v < -1.0 || v > 1.0 then
            raise (CalcException Domain)

        check (fromRadians ctx (Math.Asin v))
    | "acos" ->
        if v < -1.0 || v > 1.0 then
            raise (CalcException Domain)

        check (fromRadians ctx (Math.Acos v))
    | "atan" -> check (fromRadians ctx (Math.Atan v))
    | "sinh" -> check (Math.Sinh v)
    | "cosh" -> check (Math.Cosh v)
    | "tanh" -> check (Math.Tanh v)
    | "asinh" -> check (Math.Asinh v)
    | "acosh" ->
        if v < 1.0 then
            raise (CalcException Domain)

        check (Math.Acosh v)
    | "atanh" ->
        if v <= -1.0 || v >= 1.0 then
            raise (CalcException Domain)

        check (Math.Atanh v)
    | "floor" -> check (Math.Floor v)
    | "ceil" -> check (Math.Ceiling v)
    | "round" -> check (Math.Round(v, MidpointRounding.AwayFromZero))
    | _ -> raise (CalcException Syntax)

let rec private eval (ctx: EvalContext) (expr: Expr) : float =
    match expr with
    | Literal v -> check v
    | Constant name -> constantValue ctx name
    | Unary('-', child) -> check (-(eval ctx child))
    | Unary(_, child) -> eval ctx child
    | Binary(op, left, right) ->
        let a = eval ctx left
        let b = eval ctx right
        evalBinary op a b
    | Postfix('%', child) -> check (eval ctx child / 100.0)
    | Postfix('!', child) -> evalFactorial (eval ctx child)
    | Postfix(_, child) -> eval ctx child
    | Call(name, arg) -> evalCall ctx name (eval ctx arg)

let evaluate (expr: string) (deg: bool) (ans: float) : float =
    let ast = expr |> tokenize |> parse
    let ctx = { Deg = deg; Ans = ans }
    check (eval ctx ast)

// ---------------------------------------------------------------------------
// Formatting and CLI
// ---------------------------------------------------------------------------

let formatNumber (v: float) : string =
    if v = 0.0 then
        "0"
    else
        v.ToString("R", CultureInfo.InvariantCulture)

let private tryParseNumber (s: string) : float option =
    let mutable value = 0.0

    if Double.TryParse(s, NumberStyles.Float, CultureInfo.InvariantCulture, &value) then
        Some value
    else
        None

let private runStdin (initialDeg: bool) (initialAns: float) : int =
    let mutable deg = initialDeg
    let mutable ans = initialAns

    let processLine (trimmed: string) =
        if trimmed.StartsWith("#", StringComparison.Ordinal) then
            let parts = trimmed.Split((null: char[]), StringSplitOptions.RemoveEmptyEntries)

            if parts.Length > 0 then
                match parts.[0] with
                | "#deg" -> deg <- true
                | "#rad" -> deg <- false
                | "#ans" when parts.Length >= 2 ->
                    match tryParseNumber parts.[1] with
                    | Some v -> ans <- v
                    | None -> ()
                | _ -> ()
        else
            try
                let result = evaluate trimmed deg ans
                Console.WriteLine(formatNumber result)
                ans <- result
            with CalcException kind ->
                Console.WriteLine("Error: " + errorKindText kind)

    let rec loop () =
        match Console.In.ReadLine() with
        | null -> ()
        | line ->
            let trimmed = line.Trim()

            if trimmed.Length > 0 then
                processLine trimmed
                loop ()

    loop ()
    0

[<EntryPoint>]
let main (args: string[]) : int =
    let mutable deg = false
    let mutable ans = 0.0
    let mutable expr = None
    let mutable showHelp = false
    let mutable i = 0
    let mutable badArgs = false

    while i < args.Length && not badArgs do
        match args.[i] with
        | "--deg" ->
            deg <- true
            i <- i + 1
        | "--rad" ->
            deg <- false
            i <- i + 1
        | "--ans" ->
            if i + 1 >= args.Length then
                badArgs <- true
            else
                match tryParseNumber args.[i + 1] with
                | Some v ->
                    ans <- v
                    i <- i + 2
                | None -> badArgs <- true
        | "--help"
        | "-h" ->
            showHelp <- true
            i <- i + 1
        | arg ->
            if expr.IsSome then
                badArgs <- true
            else
                expr <- Some arg
                i <- i + 1

    if badArgs then
        eprintfn "Error: syntax"
        1
    elif showHelp && expr.IsNone then
        printfn "Usage: calc [--deg] [--rad] [--ans N] [expr]"
        0
    else
        match expr with
        | None -> runStdin deg ans
        | Some e ->
            try
                let result = evaluate e deg ans
                printfn "%s" (formatNumber result)
                0
            with CalcException kind ->
                eprintfn "Error: %s" (errorKindText kind)
                1
