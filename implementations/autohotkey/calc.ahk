#Requires AutoHotkey v2.0
#SingleInstance Off

; Polycalc engineering calculator - AutoHotkey v2 implementation.
; Stdlib only: hand-written tokenizer, recursive-descent parser, float math.


RunMain() {
    deg := false
    ans := 0.0
    positional := []
    args := A_Args
    i := 1

    try {
        while i <= args.Length {
            arg := args[i]
            if arg == "--deg" {
                deg := true
            } else if arg == "--rad" {
                deg := false
            } else if arg == "--ans" {
                if i + 1 > args.Length {
                    Fail("syntax")
                }
                i += 1
                ans := ParseAnsArgument(args[i])
            } else if arg == "--help" || arg == "-h" {
                FileAppend("Usage: AutoHotkey64.exe calc.ahk [--deg] [--rad] [--ans N] [expr]`n", "*")
                ExitApp(0)
            } else {
                positional.Push(arg)
            }
            i += 1
        }
    } catch as e {
        WriteError(e)
    }

    if positional.Length == 0 {
        RunStdin(deg, ans)
        ExitApp(0)
    }

    expr := ""
    for idx, part in positional {
        if idx > 1 {
            expr .= " "
        }
        expr .= part
    }

    try {
        result := Evaluate(expr, ans, deg)
    } catch as e {
        WriteError(e)
    }
    FileAppend(FormatNumber(result) . "`n", "*")
    ExitApp(0)
}


RunStdin(deg, ans) {
    stdin := FileOpen("*", "r")
    while !stdin.AtEOF {
        raw := stdin.ReadLine()
        line := Trim(raw, " `t`r`n")
        if line == "" {
            break
        }
        if SubStr(line, 1, 1) == "#" {
            parts := []
            normalized := StrReplace(line, "`t", " ")
            for token in StrSplit(normalized, " ") {
                if token != "" {
                    parts.Push(token)
                }
            }
            directive := StrLower(parts[1])
            if directive == "#deg" {
                deg := true
            } else if directive == "#rad" {
                deg := false
            } else if directive == "#ans" && parts.Length >= 2 {
                if IsNumber(parts[2]) {
                    value := Number(parts[2]) + 0.0
                    if IsFiniteNumber(value) {
                        ans := value
                    }
                }
            }
            continue
        }
        try {
            result := Evaluate(line, ans, deg)
            FileAppend(FormatNumber(result) . "`n", "*")
            ans := result
        } catch as e {
            FileAppend("Error: " . ErrorKind(e) . "`n", "*")
        }
    }
    stdin.Close()
}


ParseAnsArgument(text) {
    if !IsNumber(text) {
        Fail("syntax")
    }
    value := Number(text) + 0.0
    if !IsFiniteNumber(value) {
        Fail("overflow")
    }
    return value
}


Evaluate(expr, ans, deg) {
    tokens := Tokenize(expr)
    p := Parser(tokens, ans, deg)
    result := p.Parse()
    if result == 0 {
        return 0.0
    }
    return result
}


FormatNumber(value) {
    if value == 0 {
        return "0"
    }
    return Format("{:.17g}", value)
}


; ---------------------------------------------------------------------------
; Error helpers
; ---------------------------------------------------------------------------

Fail(kind) {
    throw Error("CALC:" . kind)
}


ErrorKind(e) {
    msg := e.Message
    if SubStr(msg, 1, 5) == "CALC:" {
        return SubStr(msg, 6)
    }
    if InStr(msg, "zero") {
        return "division by zero"
    }
    return "domain"
}


WriteError(e) {
    FileAppend("Error: " . ErrorKind(e) . "`n", "**")
    ExitApp(1)
}


IsFiniteNumber(x) {
    if x != x {
        return false
    }
    return x <= 1.7976931348623157e308 && x >= -1.7976931348623157e308
}


CheckFinite(x) {
    if !IsFiniteNumber(x) {
        Fail("overflow")
    }
    return x
}


; ---------------------------------------------------------------------------
; Tokenizer
; ---------------------------------------------------------------------------

IsDigitChar(ch) {
    code := Ord(ch)
    return code >= 48 && code <= 57
}


IsAlphaChar(ch) {
    code := Ord(ch)
    return (code >= 65 && code <= 90) || (code >= 97 && code <= 122)
}


IsAlphaNumChar(ch) {
    code := Ord(ch)
    return (code >= 48 && code <= 57)
        || (code >= 65 && code <= 90)
        || (code >= 97 && code <= 122)
        || code == 95
}


Tokenize(src) {
    tokens := []
    i := 1
    n := StrLen(src)

    while i <= n {
        ch := SubStr(src, i, 1)
        code := Ord(ch)

        ; Whitespace: space, tab, LF, CR, FF, VT
        if code == 32 || code == 9 || code == 10 || code == 13 || code == 12 || code == 11 {
            i += 1
            continue
        }

        ; Number: digits with optional fraction and optional exponent.
        if IsDigitChar(ch) || (ch == "." && i < n && IsDigitChar(SubStr(src, i + 1, 1))) {
            start := i
            while i <= n && IsDigitChar(SubStr(src, i, 1)) {
                i += 1
            }
            if i <= n && SubStr(src, i, 1) == "." {
                i += 1
                while i <= n && IsDigitChar(SubStr(src, i, 1)) {
                    i += 1
                }
            }
            ; e/E starts an exponent only when followed by optional sign and digit.
            if i <= n && (SubStr(src, i, 1) == "e" || SubStr(src, i, 1) == "E") {
                j := i + 1
                if j <= n {
                    signChar := SubStr(src, j, 1)
                    if signChar == "+" || signChar == "-" {
                        j += 1
                    }
                }
                if j <= n && IsDigitChar(SubStr(src, j, 1)) {
                    i := j + 1
                    while i <= n && IsDigitChar(SubStr(src, i, 1)) {
                        i += 1
                    }
                }
            }
            tokens.Push(["NUM", SubStr(src, start, i - start)])
            continue
        }

        ; Identifier: ASCII letter or underscore, then alphanumerics/underscore.
        if IsAlphaChar(ch) || ch == "_" {
            start := i
            while i <= n && IsAlphaNumChar(SubStr(src, i, 1)) {
                i += 1
            }
            tokens.Push(["ID", SubStr(src, start, i - start)])
            continue
        }

        if ch == "+" || ch == "-" || ch == "*" || ch == "/" || ch == "^" {
            tokens.Push(["OP", ch])
            i += 1
            continue
        }
        if ch == "(" {
            tokens.Push(["LP", ch])
            i += 1
            continue
        }
        if ch == ")" {
            tokens.Push(["RP", ch])
            i += 1
            continue
        }
        if ch == "!" {
            tokens.Push(["BANG", ch])
            i += 1
            continue
        }
        if ch == "%" {
            tokens.Push(["PCT", ch])
            i += 1
            continue
        }

        Fail("syntax")
    }

    tokens.Push(["EOF", ""])
    return tokens
}


; ---------------------------------------------------------------------------
; Parser / evaluator
; ---------------------------------------------------------------------------

class Parser {
    __New(tokens, ans, deg) {
        this.tokens := tokens
        this.pos := 1
        this.ans := ans
        this.deg := deg
    }

    Peek() {
        return this.tokens[this.pos]
    }

    Advance() {
        tok := this.tokens[this.pos]
        this.pos += 1
        return tok
    }

    Parse() {
        if this.Peek()[1] == "EOF" {
            Fail("syntax")
        }
        value := this.ParseAdd()
        if this.Peek()[1] != "EOF" {
            Fail("syntax")
        }
        return CheckFinite(value)
    }

    ParseAdd() {
        value := this.ParseMul()
        while true {
            tok := this.Peek()
            if tok[1] == "OP" && (tok[2] == "+" || tok[2] == "-") {
                op := tok[2]
                this.Advance()
                rhs := this.ParseMul()
                if op == "+" {
                    value := CheckFinite(value + rhs)
                } else {
                    value := CheckFinite(value - rhs)
                }
            } else {
                break
            }
        }
        return value
    }

    ParseMul() {
        value := this.ParseUnary()
        while true {
            tok := this.Peek()
            kind := tok[1]
            text := tok[2]
            if kind == "OP" && (text == "*" || text == "/") {
                this.Advance()
                rhs := this.ParseUnary()
                if text == "*" {
                    value := CheckFinite(value * rhs)
                } else {
                    if rhs == 0 {
                        Fail("division by zero")
                    }
                    value := CheckFinite(value / rhs)
                }
            } else if kind == "ID" && text == "mod" {
                this.Advance()
                rhs := this.ParseUnary()
                if rhs == 0 {
                    Fail("division by zero")
                }
                value := CheckFinite(Mod(value, rhs))
            } else if kind == "LP" || (kind == "ID" && text != "mod") {
                ; Implicit multiplication.
                rhs := this.ParseUnary()
                value := CheckFinite(value * rhs)
            } else {
                break
            }
        }
        return value
    }

    ParseUnary() {
        tok := this.Peek()
        if tok[1] == "OP" && (tok[2] == "+" || tok[2] == "-") {
            op := tok[2]
            this.Advance()
            value := this.ParseUnary()
            if op == "-" {
                return -value
            }
            return value
        }
        return this.ParsePower()
    }

    ParsePower() {
        base := this.ParsePostfix()
        tok := this.Peek()
        if tok[1] == "OP" && tok[2] == "^" {
            this.Advance()
            exponent := this.ParseUnary()
            return Power(base, exponent)
        }
        return base
    }

    ParsePostfix() {
        value := this.ParsePrimary()
        while true {
            tok := this.Peek()
            if tok[1] == "BANG" {
                this.Advance()
                value := Factorial(value)
            } else if tok[1] == "PCT" {
                this.Advance()
                value := CheckFinite(value / 100.0)
            } else {
                break
            }
        }
        return value
    }

    ParsePrimary() {
        static constants := Map(
            "pi", 3.141592653589793,
            "e", 2.718281828459045,
            "tau", 6.283185307179586,
            "phi", 1.618033988749895
        )
        static functions := Map(
            "sqrt", true, "cbrt", true, "abs", true, "ln", true,
            "log", true, "log2", true, "exp", true, "sin", true,
            "cos", true, "tan", true, "asin", true, "acos", true,
            "atan", true, "sinh", true, "cosh", true, "tanh", true,
            "asinh", true, "acosh", true, "atanh", true, "floor", true,
            "ceil", true, "round", true
        )

        tok := this.Peek()
        kind := tok[1]
        text := tok[2]

        if kind == "NUM" {
            this.Advance()
            try {
                ; A decimal point or exponent forces AHK's Number() to parse as
                ; a double; pure integer strings would otherwise wrap at 64 bits.
                if InStr(text, ".") || InStr(text, "e") || InStr(text, "E") {
                    num := Number(text) + 0.0
                } else {
                    num := Number(text . ".0") + 0.0
                }
            } catch as e {
                Fail("overflow")
            }
            return CheckFinite(num)
        }

        if kind == "LP" {
            this.Advance()
            value := this.ParseAdd()
            if this.Peek()[1] != "RP" {
                Fail("syntax")
            }
            this.Advance()
            return value
        }

        if kind == "ID" {
            name := text
            this.Advance()
            if name == "ans" {
                return CheckFinite(this.ans)
            }
            if constants.Has(name) {
                return constants[name]
            }
            if functions.Has(name) {
                if this.Peek()[1] != "LP" {
                    Fail("syntax")
                }
                this.Advance()
                arg := this.ParseAdd()
                if this.Peek()[1] != "RP" {
                    Fail("syntax")
                }
                this.Advance()
                return this.Call(name, arg)
            }
            Fail("syntax")
        }

        Fail("syntax")
    }

    Call(name, x) {
        if name == "sqrt" {
            if x < 0 {
                Fail("domain")
            }
            return CheckFinite(Sqrt(x))
        }
        if name == "cbrt" {
            return CheckFinite(CbrtValue(x))
        }
        if name == "abs" {
            return CheckFinite(Abs(x))
        }
        if name == "ln" {
            if x <= 0 {
                Fail("domain")
            }
            return CheckFinite(Ln(x))
        }
        if name == "log" {
            if x <= 0 {
                Fail("domain")
            }
            return CheckFinite(Log(x))
        }
        if name == "log2" {
            if x <= 0 {
                Fail("domain")
            }
            return CheckFinite(Ln(x) / 0.6931471805599453)
        }
        if name == "exp" {
            return CheckFinite(Exp(x))
        }
        if name == "sin" {
            rad := this.deg ? x * 0.017453292519943295 : x
            return CheckFinite(Sin(rad))
        }
        if name == "cos" {
            rad := this.deg ? x * 0.017453292519943295 : x
            return CheckFinite(Cos(rad))
        }
        if name == "tan" {
            rad := this.deg ? x * 0.017453292519943295 : x
            return CheckFinite(Tan(rad))
        }
        if name == "asin" {
            if x < -1 || x > 1 {
                Fail("domain")
            }
            result := ASin(x)
            if this.deg {
                result *= 57.29577951308232
            }
            return CheckFinite(result)
        }
        if name == "acos" {
            if x < -1 || x > 1 {
                Fail("domain")
            }
            result := ACos(x)
            if this.deg {
                result *= 57.29577951308232
            }
            return CheckFinite(result)
        }
        if name == "atan" {
            result := ATan(x)
            if this.deg {
                result *= 57.29577951308232
            }
            return CheckFinite(result)
        }
        if name == "sinh" {
            return CheckFinite(SinhValue(x))
        }
        if name == "cosh" {
            return CheckFinite(CoshValue(x))
        }
        if name == "tanh" {
            return CheckFinite(TanhValue(x))
        }
        if name == "asinh" {
            return CheckFinite(AsinhValue(x))
        }
        if name == "acosh" {
            return CheckFinite(AcoshValue(x))
        }
        if name == "atanh" {
            return CheckFinite(AtanhValue(x))
        }
        if name == "floor" {
            return CheckFinite(FloorValue(x))
        }
        if name == "ceil" {
            return CheckFinite(CeilValue(x))
        }
        if name == "round" {
            return CheckFinite(RoundAway(x))
        }
        Fail("syntax")
    }
}


; ---------------------------------------------------------------------------
; Numeric operations
; ---------------------------------------------------------------------------

IsIntegerValue(x) {
    if Abs(x) >= 4503599627370496.0 {
        return true
    }
    return x == Floor(x)
}


Power(base, exponent) {
    if exponent == 0 {
        ; Includes 0^0 = 1.
        return 1.0
    }
    if base == 0 {
        if exponent < 0 {
            Fail("domain")
        }
        return 0.0
    }
    if base < 0 {
        if !IsIntegerValue(exponent) {
            Fail("domain")
        }
        odd := Mod(exponent, 2.0) != 0
        magnitude := ((-base) + 0.0) ** (exponent + 0.0)
        if odd {
            return CheckFinite(-magnitude)
        }
        return CheckFinite(magnitude)
    }
    return CheckFinite((base + 0.0) ** (exponent + 0.0))
}


Factorial(x) {
    if x < 0 || !IsIntegerValue(x) {
        Fail("domain")
    }
    if x > 170 {
        Fail("overflow")
    }
    n := Integer(x)
    result := 1.0
    k := 2
    while k <= n {
        result *= k
        k += 1
    }
    return CheckFinite(result)
}


CbrtValue(x) {
    if x == 0 {
        return 0.0
    }
    negative := x < 0
    a := Abs(x)
    y := a ** (1.0 / 3.0)
    Loop 4 {
        y := (2.0 * y + a / (y * y)) / 3.0
    }
    if negative {
        return -y
    }
    return y
}


SinhValue(x) {
    if x == 0 {
        return 0.0
    }
    ax := Abs(x)
    if ax > 710.4758600739439 {
        Fail("overflow")
    }
    if ax < 0.00001 {
        result := ax + ax * ax * ax / 6.0
    } else if ax > 700.0 {
        result := Exp(ax - 0.6931471805599453)
    } else {
        ex := Exp(ax)
        result := (ex - 1.0 / ex) / 2.0
    }
    if x < 0 {
        return -result
    }
    return result
}


CoshValue(x) {
    ax := Abs(x)
    if ax > 710.4758600739439 {
        Fail("overflow")
    }
    if ax > 700.0 {
        return Exp(ax - 0.6931471805599453)
    }
    ex := Exp(ax)
    return (ex + 1.0 / ex) / 2.0
}


TanhValue(x) {
    if x > 20.0 {
        return 1.0
    }
    if x < -20.0 {
        return -1.0
    }
    e := Exp(-2.0 * x)
    return (1.0 - e) / (1.0 + e)
}


AsinhValue(x) {
    if x == 0 {
        return 0.0
    }
    ax := Abs(x)
    if ax < 0.00000001 {
        return x
    }
    if ax > 1.0e150 {
        result := 0.6931471805599453 + Ln(ax)
    } else {
        result := Ln(ax + Sqrt(ax * ax + 1.0))
    }
    if x < 0 {
        return -result
    }
    return result
}


AcoshValue(x) {
    if x < 1.0 {
        Fail("domain")
    }
    if x == 1.0 {
        return 0.0
    }
    if x > 1.0e150 {
        return 0.6931471805599453 + Ln(x)
    }
    a := Sqrt((x + 1.0) / 2.0)
    b := Sqrt((x - 1.0) / 2.0)
    return 2.0 * Ln(a + b)
}


AtanhValue(x) {
    if x <= -1.0 || x >= 1.0 {
        Fail("domain")
    }
    if x == 0 {
        return 0.0
    }
    if Abs(x) < 0.00000001 {
        return x
    }
    return 0.5 * Ln((1.0 + x) / (1.0 - x))
}


FloorValue(x) {
    if Abs(x) >= 4503599627370496.0 {
        return x + 0.0
    }
    return Floor(x) + 0.0
}


CeilValue(x) {
    if Abs(x) >= 4503599627370496.0 {
        return x + 0.0
    }
    return Ceil(x) + 0.0
}


RoundAway(x) {
    if Abs(x) >= 4503599627370496.0 {
        return x + 0.0
    }
    if x >= 0 {
        whole := Floor(x)
        if x - whole >= 0.5 {
            return whole + 1.0
        }
        return whole + 0.0
    }
    whole := Floor(-x)
    if -x - whole >= 0.5 {
        return -(whole + 1.0)
    }
    return -(whole + 0.0)
}


RunMain()
