Option Explicit

' Force invariant English (US) number formatting for CDbl/CStr.
SetLocale "en-US"

' ---------------------------------------------------------------------------
' Token kinds
' ---------------------------------------------------------------------------
Const K_NUMBER = "NUMBER"
Const K_IDENT = "IDENT"
Const K_OP = "OP"
Const K_LPAREN = "LPAREN"
Const K_RPAREN = "RPAREN"
Const K_BANG = "BANG"
Const K_PERCENT = "PERCENT"
Const K_EOF = "EOF"

' ---------------------------------------------------------------------------
' Global state
' ---------------------------------------------------------------------------
Dim gTokKind()
Dim gTokText()
Dim gTokCount
Dim gPos
Dim gErr
Dim gDeg
Dim gAns

Dim gPi, gE, gTau, gPhi, gLn2, gLn10

' ---------------------------------------------------------------------------
' Initialization
' ---------------------------------------------------------------------------
Sub InitConstants()
    gPi = 3.141592653589793
    gE = 2.718281828459045
    gTau = 6.283185307179586
    gPhi = 1.618033988749895
    gLn2 = 0.6931471805599453
    gLn10 = 2.302585092994046
End Sub

' ---------------------------------------------------------------------------
' Character helpers
' ---------------------------------------------------------------------------
Function CharCodeAt(s, pos)
    If pos < 1 Or pos > Len(s) Then
        CharCodeAt = -1
    Else
        CharCodeAt = AscW(Mid(s, pos, 1))
    End If
End Function

Function IsDigitCode(c)
    IsDigitCode = (c >= 48 And c <= 57)
End Function

Function IsIdentStartCode(c)
    IsIdentStartCode = ((c >= 65 And c <= 90) Or (c >= 97 And c <= 122) Or c = 95 Or c >= 128)
End Function

Function IsIdentPartCode(c)
    IsIdentPartCode = (IsIdentStartCode(c) Or IsDigitCode(c))
End Function

Function IsWhitespaceCode(c)
    IsWhitespaceCode = (c = 32 Or c = 9 Or c = 10 Or c = 11 Or c = 12 Or c = 13)
End Function

Function TrimWS(s)
    Dim n, first, last
    n = Len(s)
    first = 1
    Do While first <= n
        If Not IsWhitespaceCode(CharCodeAt(s, first)) Then Exit Do
        first = first + 1
    Loop
    last = n
    Do While last >= first
        If Not IsWhitespaceCode(CharCodeAt(s, last)) Then Exit Do
        last = last - 1
    Loop
    If last < first Then
        TrimWS = ""
    Else
        TrimWS = Mid(s, first, last - first + 1)
    End If
End Function

Function FirstWord(s)
    Dim n, i
    n = Len(s)
    i = 1
    Do While i <= n
        If IsWhitespaceCode(CharCodeAt(s, i)) Then Exit Do
        i = i + 1
    Loop
    FirstWord = Mid(s, 1, i - 1)
End Function

' ---------------------------------------------------------------------------
' Error helpers
' ---------------------------------------------------------------------------
Sub SetRuntimeError(errNum)
    If gErr <> "" Then Exit Sub
    Select Case errNum
        Case 11
            gErr = "division by zero"
        Case 6
            gErr = "overflow"
        Case 5
            gErr = "domain"
        Case Else
            gErr = "domain"
    End Select
    Err.Clear
End Sub

' ---------------------------------------------------------------------------
' Tokenizer
' ---------------------------------------------------------------------------
Sub AddToken(kind, text)
    gTokKind(gTokCount) = kind
    gTokText(gTokCount) = text
    gTokCount = gTokCount + 1
End Sub

Sub Tokenize(src)
    Dim n, i, startPos, c, ch, ch2, j

    n = Len(src)
    ReDim gTokKind(n + 2)
    ReDim gTokText(n + 2)
    gTokCount = 0

    i = 1
    Do While i <= n
        c = CharCodeAt(src, i)
        ch = Mid(src, i, 1)

        If IsWhitespaceCode(c) Then
            i = i + 1
        ElseIf IsDigitCode(c) Or (ch = "." And IsDigitCode(CharCodeAt(src, i + 1))) Then
            ' Number: digits, optional fractional part, optional exponent.
            startPos = i
            Do While IsDigitCode(CharCodeAt(src, i))
                i = i + 1
            Loop
            If CharCodeAt(src, i) = 46 Then
                i = i + 1
                Do While IsDigitCode(CharCodeAt(src, i))
                    i = i + 1
                Loop
            End If
            If i <= n Then
                ch = Mid(src, i, 1)
                If ch = "e" Or ch = "E" Then
                    j = i + 1
                    If j <= n Then
                        ch2 = Mid(src, j, 1)
                        If ch2 = "+" Or ch2 = "-" Then j = j + 1
                    End If
                    If IsDigitCode(CharCodeAt(src, j)) Then
                        i = j + 1
                        Do While IsDigitCode(CharCodeAt(src, i))
                            i = i + 1
                        Loop
                    End If
                End If
            End If
            AddToken K_NUMBER, Mid(src, startPos, i - startPos)
        ElseIf IsIdentStartCode(c) Then
            startPos = i
            i = i + 1
            Do While IsIdentPartCode(CharCodeAt(src, i))
                i = i + 1
            Loop
            AddToken K_IDENT, Mid(src, startPos, i - startPos)
        ElseIf ch = "+" Or ch = "-" Or ch = "*" Or ch = "/" Or ch = "^" Then
            AddToken K_OP, ch
            i = i + 1
        ElseIf ch = "(" Then
            AddToken K_LPAREN, ch
            i = i + 1
        ElseIf ch = ")" Then
            AddToken K_RPAREN, ch
            i = i + 1
        ElseIf ch = "!" Then
            AddToken K_BANG, ch
            i = i + 1
        ElseIf ch = "%" Then
            AddToken K_PERCENT, ch
            i = i + 1
        Else
            gErr = "syntax"
            Exit Sub
        End If
    Loop

    AddToken K_EOF, ""
End Sub

' ---------------------------------------------------------------------------
' Safe arithmetic (maps VBScript runtime errors to calculator errors)
' ---------------------------------------------------------------------------
Function SafeAdd(a, b)
    On Error Resume Next
    Err.Clear
    SafeAdd = a + b
    If Err.Number <> 0 Then SetRuntimeError Err.Number
End Function

Function SafeSub(a, b)
    On Error Resume Next
    Err.Clear
    SafeSub = a - b
    If Err.Number <> 0 Then SetRuntimeError Err.Number
End Function

Function SafeMul(a, b)
    On Error Resume Next
    Err.Clear
    SafeMul = a * b
    If Err.Number <> 0 Then SetRuntimeError Err.Number
End Function

Function SafeDiv(a, b)
    If b = 0 Then
        gErr = "division by zero"
        Exit Function
    End If
    On Error Resume Next
    Err.Clear
    SafeDiv = a / b
    If Err.Number <> 0 Then SetRuntimeError Err.Number
End Function

Function SafeMod(a, b)
    Dim q, qInt, prod

    If b = 0 Then
        gErr = "division by zero"
        Exit Function
    End If
    q = SafeDiv(a, b)
    If gErr <> "" Then Exit Function
    If Abs(q) >= 4503599627370496 Then
        qInt = q
    Else
        qInt = Fix(q)
    End If
    prod = SafeMul(b, qInt)
    If gErr <> "" Then Exit Function
    SafeMod = SafeSub(a, prod)
End Function

Function IsIntegerNumber(x)
    If Abs(x) >= 4503599627370496 Then
        IsIntegerNumber = True
    Else
        IsIntegerNumber = (x = Fix(x))
    End If
End Function

Function IsOddInteger(x)
    IsOddInteger = ((x - 2 * Fix(x / 2)) <> 0)
End Function

Function SafePow(base, exponent)
    Dim odd, mag

    If exponent = 0 Then
        ' Includes 0^0 = 1.
        SafePow = 1
        Exit Function
    End If
    If base = 0 Then
        If exponent < 0 Then
            gErr = "domain"
        Else
            SafePow = 0
        End If
        Exit Function
    End If
    If base < 0 Then
        If Not IsIntegerNumber(exponent) Then
            gErr = "domain"
            Exit Function
        End If
        odd = IsOddInteger(exponent)
        mag = SafePow(-base, exponent)
        If gErr <> "" Then Exit Function
        If odd Then
            SafePow = -mag
        Else
            SafePow = mag
        End If
        Exit Function
    End If
    On Error Resume Next
    Err.Clear
    SafePow = base ^ exponent
    If Err.Number <> 0 Then SetRuntimeError Err.Number
End Function

Function SafeFactorial(x)
    Dim n, k, result

    If x < 0 Or Not IsIntegerNumber(x) Then
        gErr = "domain"
        Exit Function
    End If
    If x > 170 Then
        gErr = "overflow"
        Exit Function
    End If
    n = CLng(x)
    result = 1
    For k = 2 To n
        result = SafeMul(result, CDbl(k))
        If gErr <> "" Then Exit Function
    Next
    SafeFactorial = result
End Function

' ---------------------------------------------------------------------------
' Math functions
' ---------------------------------------------------------------------------
Function SafeExp(x)
    On Error Resume Next
    Err.Clear
    SafeExp = Exp(x)
    If Err.Number <> 0 Then SetRuntimeError Err.Number
End Function

Function SafeLog(x)
    On Error Resume Next
    Err.Clear
    SafeLog = Log(x)
    If Err.Number <> 0 Then SetRuntimeError Err.Number
End Function

Function SafeCbrt(x)
    If x = 0 Then
        SafeCbrt = 0
        Exit Function
    End If
    If x < 0 Then
        SafeCbrt = -CbrtPositive(-x)
    Else
        SafeCbrt = CbrtPositive(x)
    End If
End Function

Function CbrtPositive(x)
    Dim y, i

    On Error Resume Next
    Err.Clear
    y = Exp(Log(x) / 3)
    If Err.Number <> 0 Then
        SetRuntimeError Err.Number
        Exit Function
    End If
    For i = 1 To 2
        y = (2 * y + x / (y * y)) / 3
        If Err.Number <> 0 Then
            SetRuntimeError Err.Number
            Exit Function
        End If
    Next
    CbrtPositive = y
End Function

Function FnSin(x)
    Dim rad
    If gDeg Then
        rad = x * (gPi / 180)
    Else
        rad = x
    End If
    On Error Resume Next
    Err.Clear
    FnSin = Sin(rad)
    If Err.Number <> 0 Then SetRuntimeError Err.Number
End Function

Function FnCos(x)
    Dim rad
    If gDeg Then
        rad = x * (gPi / 180)
    Else
        rad = x
    End If
    On Error Resume Next
    Err.Clear
    FnCos = Cos(rad)
    If Err.Number <> 0 Then SetRuntimeError Err.Number
End Function

Function FnTan(x)
    Dim rad
    If gDeg Then
        rad = x * (gPi / 180)
    Else
        rad = x
    End If
    On Error Resume Next
    Err.Clear
    FnTan = Tan(rad)
    If Err.Number <> 0 Then SetRuntimeError Err.Number
End Function

Function AsinCore(x)
    If x = 1 Then
        AsinCore = gPi / 2
    ElseIf x = -1 Then
        AsinCore = -gPi / 2
    Else
        AsinCore = Atn(x / Sqr(1 - x * x))
    End If
End Function

Function FnAsin(x)
    Dim r
    If x < -1 Or x > 1 Then
        gErr = "domain"
        Exit Function
    End If
    r = AsinCore(x)
    If gDeg Then r = r * (180 / gPi)
    FnAsin = r
End Function

Function FnAcos(x)
    Dim r
    If x < -1 Or x > 1 Then
        gErr = "domain"
        Exit Function
    End If
    r = gPi / 2 - AsinCore(x)
    If gDeg Then r = r * (180 / gPi)
    FnAcos = r
End Function

Function FnAtan(x)
    Dim r
    r = Atn(x)
    If gDeg Then r = r * (180 / gPi)
    FnAtan = r
End Function

Function FnSinh(x)
    Dim ep, em
    ep = SafeExp(x)
    If gErr <> "" Then Exit Function
    em = SafeExp(-x)
    If gErr <> "" Then Exit Function
    FnSinh = (ep - em) / 2
End Function

Function FnCosh(x)
    Dim ep, em
    ep = SafeExp(x)
    If gErr <> "" Then Exit Function
    em = SafeExp(-x)
    If gErr <> "" Then Exit Function
    FnCosh = (ep + em) / 2
End Function

Function FnTanh(x)
    Dim a, e, t
    a = Abs(x)
    If a > 20 Then
        t = 1
    Else
        e = SafeExp(-2 * a)
        If gErr <> "" Then Exit Function
        t = (1 - e) / (1 + e)
    End If
    If x < 0 Then t = -t
    FnTanh = t
End Function

Function FnAsinh(x)
    Dim neg, a, r
    If x = 0 Then
        FnAsinh = 0
        Exit Function
    End If
    neg = (x < 0)
    If neg Then
        a = -x
    Else
        a = x
    End If
    If a > 1E+150 Then
        r = Log(a) + gLn2
    Else
        r = Log(a + Sqr(a * a + 1))
    End If
    If neg Then r = -r
    FnAsinh = r
End Function

Function FnAcosh(x)
    If x < 1 Then
        gErr = "domain"
        Exit Function
    End If
    If x = 1 Then
        FnAcosh = 0
        Exit Function
    End If
    FnAcosh = 2 * Log(Sqr((x + 1) / 2) + Sqr((x - 1) / 2))
End Function

Function FnAtanh(x)
    If x <= -1 Or x >= 1 Then
        gErr = "domain"
        Exit Function
    End If
    If x = 0 Then
        FnAtanh = 0
        Exit Function
    End If
    FnAtanh = 0.5 * Log((1 + x) / (1 - x))
End Function

Function FnFloor(x)
    If Abs(x) >= 4503599627370496 Then
        FnFloor = x
    Else
        FnFloor = Int(x)
    End If
End Function

Function FnCeil(x)
    If Abs(x) >= 4503599627370496 Then
        FnCeil = x
    Else
        FnCeil = -Int(-x)
    End If
End Function

Function FnRound(x)
    Dim t, frac
    If Abs(x) >= 4503599627370496 Then
        FnRound = x
        Exit Function
    End If
    If x >= 0 Then
        t = Fix(x)
        frac = x - t
        If frac >= 0.5 Then t = t + 1
    Else
        t = Fix(x)
        frac = t - x
        If frac >= 0.5 Then t = t - 1
    End If
    FnRound = t
End Function

' ---------------------------------------------------------------------------
' Function dispatch
' ---------------------------------------------------------------------------
Function IsFunction(name)
    Select Case name
        Case "sqrt", "cbrt", "abs", "ln", "log", "log2", "exp", _
             "sin", "cos", "tan", "asin", "acos", "atan", _
             "sinh", "cosh", "tanh", "asinh", "acosh", "atanh", _
             "floor", "ceil", "round"
            IsFunction = True
        Case Else
            IsFunction = False
    End Select
End Function

Function CallFunction(name, x)
    Dim r, t

    Select Case name
        Case "sqrt"
            If x < 0 Then
                gErr = "domain"
                Exit Function
            End If
            r = Sqr(x)
        Case "cbrt"
            r = SafeCbrt(x)
            If gErr <> "" Then Exit Function
        Case "abs"
            r = Abs(x)
        Case "ln"
            If x <= 0 Then
                gErr = "domain"
                Exit Function
            End If
            r = SafeLog(x)
            If gErr <> "" Then Exit Function
        Case "log"
            If x <= 0 Then
                gErr = "domain"
                Exit Function
            End If
            t = SafeLog(x)
            If gErr <> "" Then Exit Function
            r = t / gLn10
        Case "log2"
            If x <= 0 Then
                gErr = "domain"
                Exit Function
            End If
            t = SafeLog(x)
            If gErr <> "" Then Exit Function
            r = t / gLn2
        Case "exp"
            r = SafeExp(x)
            If gErr <> "" Then Exit Function
        Case "sin"
            r = FnSin(x)
            If gErr <> "" Then Exit Function
        Case "cos"
            r = FnCos(x)
            If gErr <> "" Then Exit Function
        Case "tan"
            r = FnTan(x)
            If gErr <> "" Then Exit Function
        Case "asin"
            r = FnAsin(x)
            If gErr <> "" Then Exit Function
        Case "acos"
            r = FnAcos(x)
            If gErr <> "" Then Exit Function
        Case "atan"
            r = FnAtan(x)
            If gErr <> "" Then Exit Function
        Case "sinh"
            r = FnSinh(x)
            If gErr <> "" Then Exit Function
        Case "cosh"
            r = FnCosh(x)
            If gErr <> "" Then Exit Function
        Case "tanh"
            r = FnTanh(x)
            If gErr <> "" Then Exit Function
        Case "asinh"
            r = FnAsinh(x)
            If gErr <> "" Then Exit Function
        Case "acosh"
            r = FnAcosh(x)
            If gErr <> "" Then Exit Function
        Case "atanh"
            r = FnAtanh(x)
            If gErr <> "" Then Exit Function
        Case "floor"
            r = FnFloor(x)
        Case "ceil"
            r = FnCeil(x)
        Case "round"
            r = FnRound(x)
        Case Else
            gErr = "syntax"
            Exit Function
    End Select

    CallFunction = r
End Function

' ---------------------------------------------------------------------------
' Constants
' ---------------------------------------------------------------------------
Function IsConstant(name)
    IsConstant = (name = "pi" Or name = "e" Or name = "tau" Or name = "phi")
End Function

Function ConstantValue(name)
    Select Case name
        Case "pi"
            ConstantValue = gPi
        Case "e"
            ConstantValue = gE
        Case "tau"
            ConstantValue = gTau
        Case "phi"
            ConstantValue = gPhi
    End Select
End Function

' ---------------------------------------------------------------------------
' Recursive-descent parser / evaluator
' ---------------------------------------------------------------------------
Function ParseNumber(text)
    On Error Resume Next
    Err.Clear
    ParseNumber = CDbl(text)
    If Err.Number <> 0 Then SetRuntimeError Err.Number
End Function

Function ParseAdd()
    Dim value, op, rhs

    value = ParseMul()
    If gErr <> "" Then Exit Function
    Do While gPos < gTokCount
        If gTokKind(gPos) = K_OP And (gTokText(gPos) = "+" Or gTokText(gPos) = "-") Then
            op = gTokText(gPos)
            gPos = gPos + 1
            rhs = ParseMul()
            If gErr <> "" Then Exit Function
            If op = "+" Then
                value = SafeAdd(value, rhs)
            Else
                value = SafeSub(value, rhs)
            End If
            If gErr <> "" Then Exit Function
        Else
            Exit Do
        End If
    Loop
    ParseAdd = value
End Function

Function ParseMul()
    Dim value, kind, text, rhs

    value = ParseUnary()
    If gErr <> "" Then Exit Function
    Do While gPos < gTokCount
        kind = gTokKind(gPos)
        text = gTokText(gPos)
        If kind = K_OP And (text = "*" Or text = "/") Then
            gPos = gPos + 1
            rhs = ParseUnary()
            If gErr <> "" Then Exit Function
            If text = "*" Then
                value = SafeMul(value, rhs)
            Else
                value = SafeDiv(value, rhs)
            End If
            If gErr <> "" Then Exit Function
        ElseIf kind = K_IDENT And text = "mod" Then
            gPos = gPos + 1
            rhs = ParseUnary()
            If gErr <> "" Then Exit Function
            value = SafeMod(value, rhs)
            If gErr <> "" Then Exit Function
        ElseIf kind = K_LPAREN Or (kind = K_IDENT And text <> "mod") Then
            ' Implicit multiplication.
            rhs = ParseUnary()
            If gErr <> "" Then Exit Function
            value = SafeMul(value, rhs)
            If gErr <> "" Then Exit Function
        Else
            Exit Do
        End If
    Loop
    ParseMul = value
End Function

Function ParseUnary()
    Dim kind, text, value

    kind = gTokKind(gPos)
    text = gTokText(gPos)
    If kind = K_OP And (text = "+" Or text = "-") Then
        gPos = gPos + 1
        value = ParseUnary()
        If gErr <> "" Then Exit Function
        If text = "-" Then
            ParseUnary = -value
        Else
            ParseUnary = value
        End If
    Else
        ParseUnary = ParsePower()
    End If
End Function

Function ParsePower()
    Dim base, kind, text, exponent

    base = ParsePostfix()
    If gErr <> "" Then Exit Function
    If gPos < gTokCount Then
        kind = gTokKind(gPos)
        text = gTokText(gPos)
        If kind = K_OP And text = "^" Then
            gPos = gPos + 1
            exponent = ParseUnary()
            If gErr <> "" Then Exit Function
            base = SafePow(base, exponent)
            If gErr <> "" Then Exit Function
        End If
    End If
    ParsePower = base
End Function

Function ParsePostfix()
    Dim value, kind

    value = ParsePrimary()
    If gErr <> "" Then Exit Function
    Do While gPos < gTokCount
        kind = gTokKind(gPos)
        If kind = K_BANG Then
            gPos = gPos + 1
            value = SafeFactorial(value)
            If gErr <> "" Then Exit Function
        ElseIf kind = K_PERCENT Then
            gPos = gPos + 1
            value = SafeDiv(value, 100)
            If gErr <> "" Then Exit Function
        Else
            Exit Do
        End If
    Loop
    ParsePostfix = value
End Function

Function ParsePrimary()
    Dim kind, text, value, name, arg

    kind = gTokKind(gPos)
    text = gTokText(gPos)
    If kind = K_NUMBER Then
        gPos = gPos + 1
        ParsePrimary = ParseNumber(text)
        If gErr <> "" Then Exit Function
    ElseIf kind = K_LPAREN Then
        gPos = gPos + 1
        value = ParseAdd()
        If gErr <> "" Then Exit Function
        If gTokKind(gPos) <> K_RPAREN Then
            gErr = "syntax"
            Exit Function
        End If
        gPos = gPos + 1
        ParsePrimary = value
    ElseIf kind = K_IDENT Then
        name = text
        If name = "ans" Then
            gPos = gPos + 1
            ParsePrimary = gAns
        ElseIf IsConstant(name) Then
            gPos = gPos + 1
            ParsePrimary = ConstantValue(name)
        ElseIf IsFunction(name) Then
            gPos = gPos + 1
            If gTokKind(gPos) <> K_LPAREN Then
                gErr = "syntax"
                Exit Function
            End If
            gPos = gPos + 1
            arg = ParseAdd()
            If gErr <> "" Then Exit Function
            If gTokKind(gPos) <> K_RPAREN Then
                gErr = "syntax"
                Exit Function
            End If
            gPos = gPos + 1
            value = CallFunction(name, arg)
            If gErr <> "" Then Exit Function
            ParsePrimary = value
        Else
            gErr = "syntax"
            Exit Function
        End If
    Else
        gErr = "syntax"
        Exit Function
    End If
End Function

Function EvaluateExpression(expr, ansValue, degMode)
    Dim result

    On Error Resume Next
    gErr = ""
    Err.Clear
    gAns = ansValue
    gDeg = degMode
    gPos = 0

    Tokenize expr
    If gErr <> "" Then Exit Function
    If Err.Number <> 0 Then
        gErr = "syntax"
        Err.Clear
        Exit Function
    End If
    If gTokKind(0) = K_EOF Then
        gErr = "syntax"
        Exit Function
    End If

    result = ParseAdd()
    If gErr <> "" Then Exit Function
    If Err.Number <> 0 Then
        SetRuntimeError Err.Number
        Exit Function
    End If
    If gTokKind(gPos) <> K_EOF Then
        gErr = "syntax"
        Exit Function
    End If

    EvaluateExpression = result
End Function

' ---------------------------------------------------------------------------
' Formatting / CLI helpers
' ---------------------------------------------------------------------------
Function FormatResult(v)
    Dim s
    If v = 0 Then
        FormatResult = "0"
        Exit Function
    End If
    s = CStr(v)
    s = Replace(s, ",", ".")
    FormatResult = s
End Function

Function TryParseNumber(s)
    On Error Resume Next
    Err.Clear
    gErr = ""
    TryParseNumber = CDbl(s)
    If Err.Number <> 0 Then
        gErr = "syntax"
        Err.Clear
    End If
End Function

Function ParseCliNumber(s)
    On Error Resume Next
    Err.Clear
    gErr = ""
    ParseCliNumber = CDbl(s)
    If Err.Number <> 0 Then
        If Err.Number = 6 Then
            gErr = "overflow"
        Else
            gErr = "syntax"
        End If
        Err.Clear
    End If
End Function

' ---------------------------------------------------------------------------
' Stdin mode
' ---------------------------------------------------------------------------
Sub RunStdin(degMode, ansValue)
    Dim line, directive, rest, pos, word, result

    gDeg = degMode
    gAns = ansValue

    Do While Not WScript.StdIn.AtEndOfStream
        line = TrimWS(WScript.StdIn.ReadLine())
        If line = "" Then Exit Do

        If Left(line, 1) = "#" Then
            pos = 2
            Do While pos <= Len(line)
                If IsWhitespaceCode(CharCodeAt(line, pos)) Then Exit Do
                pos = pos + 1
            Loop
            directive = LCase(Mid(line, 1, pos - 1))
            If pos <= Len(line) Then
                rest = TrimWS(Mid(line, pos))
            Else
                rest = ""
            End If
            Select Case directive
                Case "#deg"
                    gDeg = True
                Case "#rad"
                    gDeg = False
                Case "#ans"
                    If rest <> "" Then
                        word = FirstWord(rest)
                        result = TryParseNumber(word)
                        If gErr = "" Then gAns = result
                        gErr = ""
                    End If
            End Select
        Else
            result = EvaluateExpression(line, gAns, gDeg)
            If gErr <> "" Then
                WScript.StdOut.WriteLine "Error: " & gErr
            Else
                WScript.StdOut.WriteLine FormatResult(result)
                gAns = result
            End If
        End If
    Loop
End Sub

' ---------------------------------------------------------------------------
' Main entry point
' ---------------------------------------------------------------------------
Sub Main()
    Dim i, arg, degMode, ansValue, haveExpr, exprText, result

    InitConstants
    degMode = False
    ansValue = 0
    haveExpr = False
    exprText = ""
    i = 0

    Do While i < WScript.Arguments.Count
        arg = WScript.Arguments(i)
        If arg = "--deg" Then
            degMode = True
        ElseIf arg = "--rad" Then
            degMode = False
        ElseIf arg = "--ans" Then
            If i + 1 >= WScript.Arguments.Count Then
                WScript.StdErr.WriteLine "Error: syntax"
                WScript.Quit 1
            End If
            i = i + 1
            ansValue = ParseCliNumber(WScript.Arguments(i))
            If gErr <> "" Then
                WScript.StdErr.WriteLine "Error: " & gErr
                WScript.Quit 1
            End If
        ElseIf arg = "--help" Or arg = "-h" Then
            WScript.StdOut.WriteLine "Usage: cscript //nologo //B calc.vbs [--deg] [--rad] [--ans N] [expr]"
            Exit Sub
        Else
            If haveExpr Then
                exprText = exprText & " " & arg
            Else
                exprText = arg
                haveExpr = True
            End If
        End If
        i = i + 1
    Loop

    If Not haveExpr Then
        RunStdin degMode, ansValue
        Exit Sub
    End If

    result = EvaluateExpression(exprText, ansValue, degMode)
    If gErr <> "" Then
        WScript.StdErr.WriteLine "Error: " & gErr
        WScript.Quit 1
    End If
    WScript.StdOut.WriteLine FormatResult(result)
End Sub

Main
