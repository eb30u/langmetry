#lang "fb"
'' Polycalc engineering calculator -- FreeBASIC implementation.
'' Standard library only: hand-written tokenizer, recursive-descent parser,
'' and double-precision math. Build with: fbc -O 2 calc.bas

Declare Function ParseAdd() As Double
Declare Function ParseMul() As Double
Declare Function ParseUnary() As Double
Declare Function ParsePower() As Double
Declare Function ParsePostfix() As Double
Declare Function ParsePrimary() As Double

Declare Function GetStdHandle Lib "kernel32" Alias "GetStdHandle" (ByVal nStdHandle As Long) As Any Ptr
Declare Function WriteFile Lib "kernel32" Alias "WriteFile" (ByVal hFile As Any Ptr, ByVal lpBuffer As Const Any Ptr, ByVal nNumberOfBytesToWrite As Long, ByRef lpNumberOfBytesWritten As Long, ByVal lpOverlapped As Any Ptr) As Long
Declare Function fflush CDecl Alias "fflush" (ByVal stream As Any Ptr) As Long
Declare Function __acrt_iob_func CDecl Alias "__acrt_iob_func" (ByVal idx As ULong) As Any Ptr
Declare Function fgets CDecl Alias "fgets" (ByVal buf As ZString Ptr, ByVal n As Long, ByVal stream As Any Ptr) As ZString Ptr

'' ---------------------------------------------------------------------------
'' Constants and error kinds
'' ---------------------------------------------------------------------------

Const CONST_PI As Double = 3.14159265358979323846
Const CONST_E As Double = 2.71828182845904523536
Const CONST_TAU As Double = 6.28318530717958647692
Const CONST_PHI As Double = 1.61803398874989484820
Const DEG_TO_RAD As Double = CONST_PI / 180.0
Const RAD_TO_DEG As Double = 180.0 / CONST_PI
Const LN2 As Double = 0.69314718055994530942
Const LN10 As Double = 2.30258509299404568402
Const DBL_MAX As Double = 1.7976931348623157E+308

Const ERR_NONE As Integer = 0
Const ERR_SYNTAX As Integer = 1
Const ERR_DIVZERO As Integer = 2
Const ERR_DOMAIN As Integer = 3
Const ERR_OVERFLOW As Integer = 4

Const TK_NUMBER As Integer = 1
Const TK_IDENT As Integer = 2
Const TK_OP As Integer = 3
Const TK_LPAREN As Integer = 4
Const TK_RPAREN As Integer = 5
Const TK_BANG As Integer = 6
Const TK_PERCENT As Integer = 7
Const TK_EOF As Integer = 8

Type Token
    kind As Integer
    text As String
    num As Double
End Type

Dim Shared As Token g_tokens(Any)
Dim Shared As Integer g_ntok = 0
Dim Shared As Integer g_pos = 0
Dim Shared As Integer g_err = ERR_NONE
Dim Shared As Double g_ans = 0.0
Dim Shared As Boolean g_deg = False

'' ---------------------------------------------------------------------------
'' Error handling and numeric helpers
'' ---------------------------------------------------------------------------

Sub Fail(ByVal kind As Integer)
    If g_err = ERR_NONE Then g_err = kind
End Sub

Function ErrorText(ByVal kind As Integer) As String
    Select Case kind
    Case ERR_DIVZERO
        Return "division by zero"
    Case ERR_DOMAIN
        Return "domain"
    Case ERR_OVERFLOW
        Return "overflow"
    Case Else
        Return "syntax"
    End Select
End Function

Function Finite(ByVal x As Double) As Double
    If x <> x Then
        Fail(ERR_OVERFLOW)
        Return 0.0
    End If
    If x > DBL_MAX OrElse x < -DBL_MAX Then
        Fail(ERR_OVERFLOW)
        Return 0.0
    End If
    If x = 0.0 Then x = 0.0
    Return x
End Function

Function IsOddInteger(ByVal x As Double) As Boolean
    '' x is already known to be an integral value.
    Return Int(x / 2.0) <> x / 2.0
End Function

Function SafePow(ByVal b As Double, ByVal exponent As Double) As Double
    If g_err <> ERR_NONE Then Return 0.0
    If exponent = 0.0 Then Return 1.0
    If b = 0.0 Then
        If exponent < 0.0 Then
            Fail(ERR_DOMAIN)
            Return 0.0
        End If
        Return 0.0
    End If
    If b < 0.0 Then
        If exponent <> Int(exponent) Then
            Fail(ERR_DOMAIN)
            Return 0.0
        End If
        Dim As Double mag = SafePow(-b, exponent)
        If g_err <> ERR_NONE Then Return 0.0
        If IsOddInteger(exponent) Then mag = -mag
        Return mag
    End If
    Return Finite(b ^ exponent)
End Function

Function Factorial(ByVal x As Double) As Double
    If g_err <> ERR_NONE Then Return 0.0
    If x < 0.0 OrElse x <> Int(x) Then
        Fail(ERR_DOMAIN)
        Return 0.0
    End If
    If x > 170.0 Then
        Fail(ERR_OVERFLOW)
        Return 0.0
    End If
    Dim As Double r = 1.0
    Dim As Integer n = CInt(x)
    For i As Integer = 2 To n
        r = r * CDbl(i)
    Next
    Return Finite(r)
End Function

Function ModChecked(ByVal a As Double, ByVal b As Double) As Double
    If g_err <> ERR_NONE Then Return 0.0
    If b = 0.0 Then
        Fail(ERR_DIVZERO)
        Return 0.0
    End If
    If Abs(a) < Abs(b) Then Return Finite(a)
    Dim As Double q = a / b
    If q <> q OrElse Abs(q) > DBL_MAX Then
        Fail(ERR_OVERFLOW)
        Return 0.0
    End If
    Return Finite(a - b * Fix(q))
End Function

Function CbrtD(ByVal x As Double) As Double
    If x = 0.0 Then Return 0.0
    Dim As Double r = Exp(Log(Abs(x)) / 3.0)
    If x < 0.0 Then r = -r
    Return r
End Function

Function SinhD(ByVal x As Double) As Double
    Return (Exp(x) - Exp(-x)) / 2.0
End Function

Function CoshD(ByVal x As Double) As Double
    Return (Exp(x) + Exp(-x)) / 2.0
End Function

Function TanhD(ByVal x As Double) As Double
    If x > 20.0 Then Return 1.0
    If x < -20.0 Then Return -1.0
    Return (Exp(x) - Exp(-x)) / (Exp(x) + Exp(-x))
End Function

Function AsinhD(ByVal x As Double) As Double
    If x < 0.0 Then Return -AsinhD(-x)
    If x > 1.0E+8 Then Return Log(x) + LN2
    Return Log(x + Sqr(x * x + 1.0))
End Function

Function AcoshD(ByVal x As Double) As Double
    If x > 1.0E+8 Then Return Log(x) + LN2
    Return Log(x + Sqr(x * x - 1.0))
End Function

Function AtanhD(ByVal x As Double) As Double
    Return 0.5 * Log((1.0 + x) / (1.0 - x))
End Function

'' ---------------------------------------------------------------------------
'' Character helpers
'' ---------------------------------------------------------------------------

Function CodeAt(ByVal s As String, ByVal index As Integer) As Integer
    Return Asc(Mid(s, index + 1, 1))
End Function

Function IsDigitCode(ByVal c As Integer) As Boolean
    Return c >= 48 AndAlso c <= 57
End Function

Function IsAlphaCode(ByVal c As Integer) As Boolean
    Return (c >= 65 AndAlso c <= 90) OrElse (c >= 97 AndAlso c <= 122)
End Function

Function IsIdentCode(ByVal c As Integer) As Boolean
    Return IsAlphaCode(c) OrElse IsDigitCode(c) OrElse c = 95
End Function

Function IsSpaceCode(ByVal c As Integer) As Boolean
    Return c = 32 OrElse (c >= 9 AndAlso c <= 13)
End Function

Function TrimWs(ByVal s As String) As String
    Dim As Integer n = Len(s)
    Dim As Integer a = 0
    Dim As Integer b = n - 1
    While a <= b AndAlso IsSpaceCode(CodeAt(s, a))
        a += 1
    Wend
    While b >= a AndAlso IsSpaceCode(CodeAt(s, b))
        b -= 1
    Wend
    If b < a Then Return ""
    Return Mid(s, a + 1, b - a + 1)
End Function

'' ---------------------------------------------------------------------------
'' Tokenizer
'' ---------------------------------------------------------------------------

Sub Tokenize(ByVal src As String)
    Dim As Integer n = Len(src)
    Dim As Integer i = 0
    Dim As Integer start = 0
    Dim As Integer j = 0
    Dim As String ch = ""
    Dim As Integer code = 0
    Dim As Boolean isNumberStart = False

    g_ntok = 0
    ReDim g_tokens(0 To n + 1)

    While i < n
        code = CodeAt(src, i)
        If IsSpaceCode(code) Then
            i += 1
            Continue While
        End If

        isNumberStart = IsDigitCode(code)
        If Not isNumberStart Then
            If code = 46 Then
                If i + 1 < n Then
                    If IsDigitCode(CodeAt(src, i + 1)) Then isNumberStart = True
                End If
            End If
        End If
        If isNumberStart Then
            start = i
            While i < n AndAlso IsDigitCode(CodeAt(src, i))
                i += 1
            Wend
            If i < n AndAlso CodeAt(src, i) = 46 Then
                i += 1
                While i < n AndAlso IsDigitCode(CodeAt(src, i))
                    i += 1
                Wend
            End If
            '' Exponent only if e/E is followed by optional sign and a digit.
            If i < n AndAlso (CodeAt(src, i) = 101 OrElse CodeAt(src, i) = 69) Then
                j = i + 1
                If j < n AndAlso (CodeAt(src, j) = 43 OrElse CodeAt(src, j) = 45) Then j += 1
                If j < n AndAlso IsDigitCode(CodeAt(src, j)) Then
                    i = j + 1
                    While i < n AndAlso IsDigitCode(CodeAt(src, i))
                        i += 1
                    Wend
                End If
            End If
            ch = Mid(src, start + 1, i - start)
            g_tokens(g_ntok).kind = TK_NUMBER
            g_tokens(g_ntok).text = ch
            g_tokens(g_ntok).num = Val(ch)
            g_ntok += 1
            Continue While
        End If

        If IsAlphaCode(code) OrElse code = 95 Then
            start = i
            While i < n AndAlso IsIdentCode(CodeAt(src, i))
                i += 1
            Wend
            g_tokens(g_ntok).kind = TK_IDENT
            g_tokens(g_ntok).text = Mid(src, start + 1, i - start)
            g_tokens(g_ntok).num = 0.0
            g_ntok += 1
            Continue While
        End If

        ch = Mid(src, i + 1, 1)
        If code = 43 OrElse code = 45 OrElse code = 42 OrElse code = 47 OrElse code = 94 Then
            g_tokens(g_ntok).kind = TK_OP
            g_tokens(g_ntok).text = ch
            g_tokens(g_ntok).num = 0.0
            g_ntok += 1
            i += 1
            Continue While
        End If
        If code = 40 Then
            g_tokens(g_ntok).kind = TK_LPAREN
            g_tokens(g_ntok).text = ch
            g_tokens(g_ntok).num = 0.0
            g_ntok += 1
            i += 1
            Continue While
        End If
        If code = 41 Then
            g_tokens(g_ntok).kind = TK_RPAREN
            g_tokens(g_ntok).text = ch
            g_tokens(g_ntok).num = 0.0
            g_ntok += 1
            i += 1
            Continue While
        End If
        If code = 33 Then
            g_tokens(g_ntok).kind = TK_BANG
            g_tokens(g_ntok).text = ch
            g_tokens(g_ntok).num = 0.0
            g_ntok += 1
            i += 1
            Continue While
        End If
        If code = 37 Then
            g_tokens(g_ntok).kind = TK_PERCENT
            g_tokens(g_ntok).text = ch
            g_tokens(g_ntok).num = 0.0
            g_ntok += 1
            i += 1
            Continue While
        End If

        Fail(ERR_SYNTAX)
        Exit Sub
    Wend

    g_tokens(g_ntok).kind = TK_EOF
    g_tokens(g_ntok).text = ""
    g_tokens(g_ntok).num = 0.0
    g_ntok += 1
End Sub

'' ---------------------------------------------------------------------------
'' Function table
'' ---------------------------------------------------------------------------

Function IsFunction(ByVal fname As String) As Boolean
    Select Case fname
    Case "sqrt", "cbrt", "abs", "ln", "log", "log2", "exp", _
         "sin", "cos", "tan", "asin", "acos", "atan", _
         "sinh", "cosh", "tanh", "asinh", "acosh", "atanh", _
         "floor", "ceil", "round"
        Return True
    Case Else
        Return False
    End Select
End Function

Function CallFunction(ByVal fname As String, ByVal x As Double) As Double
    Dim As Double r = 0.0
    Dim As Double rad = 0.0

    If g_err <> ERR_NONE Then Return 0.0

    Select Case fname
    Case "sqrt"
        If x < 0.0 Then
            Fail(ERR_DOMAIN)
            Return 0.0
        End If
        r = Sqr(x)
    Case "cbrt"
        r = CbrtD(x)
    Case "abs"
        r = Abs(x)
    Case "ln"
        If x <= 0.0 Then
            Fail(ERR_DOMAIN)
            Return 0.0
        End If
        r = Log(x)
    Case "log"
        If x <= 0.0 Then
            Fail(ERR_DOMAIN)
            Return 0.0
        End If
        r = Log(x) / LN10
    Case "log2"
        If x <= 0.0 Then
            Fail(ERR_DOMAIN)
            Return 0.0
        End If
        r = Log(x) / LN2
    Case "exp"
        r = Exp(x)
    Case "sin"
        rad = x
        If g_deg Then rad = x * DEG_TO_RAD
        r = Sin(rad)
    Case "cos"
        rad = x
        If g_deg Then rad = x * DEG_TO_RAD
        r = Cos(rad)
    Case "tan"
        rad = x
        If g_deg Then rad = x * DEG_TO_RAD
        r = Tan(rad)
    Case "asin"
        If x < -1.0 OrElse x > 1.0 Then
            Fail(ERR_DOMAIN)
            Return 0.0
        End If
        r = Asin(x)
        If g_deg Then r = r * RAD_TO_DEG
    Case "acos"
        If x < -1.0 OrElse x > 1.0 Then
            Fail(ERR_DOMAIN)
            Return 0.0
        End If
        r = Acos(x)
        If g_deg Then r = r * RAD_TO_DEG
    Case "atan"
        r = Atn(x)
        If g_deg Then r = r * RAD_TO_DEG
    Case "sinh"
        r = SinhD(x)
    Case "cosh"
        r = CoshD(x)
    Case "tanh"
        r = TanhD(x)
    Case "asinh"
        r = AsinhD(x)
    Case "acosh"
        If x < 1.0 Then
            Fail(ERR_DOMAIN)
            Return 0.0
        End If
        r = AcoshD(x)
    Case "atanh"
        If x <= -1.0 OrElse x >= 1.0 Then
            Fail(ERR_DOMAIN)
            Return 0.0
        End If
        r = AtanhD(x)
    Case "floor"
        r = Int(x)
    Case "ceil"
        r = -Int(-x)
    Case "round"
        If x >= 0.0 Then
            r = Int(x + 0.5)
        Else
            r = -Int(-x + 0.5)
        End If
    Case Else
        Fail(ERR_SYNTAX)
        Return 0.0
    End Select

    If g_err <> ERR_NONE Then Return 0.0
    Return Finite(r)
End Function

'' ---------------------------------------------------------------------------
'' Recursive-descent parser / evaluator
'' ---------------------------------------------------------------------------

Function ParseAdd() As Double
    Dim As Double value = ParseMul()
    Dim As Token Ptr t
    Dim As String op = ""
    Dim As Double rhs = 0.0

    If g_err <> ERR_NONE Then Return 0.0
    While g_err = ERR_NONE
        t = @g_tokens(g_pos)
        If t->kind = TK_OP AndAlso (t->text = "+" OrElse t->text = "-") Then
            op = t->text
            g_pos += 1
            rhs = ParseMul()
            If g_err <> ERR_NONE Then Return 0.0
            If op = "+" Then
                value = Finite(value + rhs)
            Else
                value = Finite(value - rhs)
            End If
            If g_err <> ERR_NONE Then Return 0.0
        Else
            Exit While
        End If
    Wend
    Return value
End Function

Function ParseMul() As Double
    Dim As Double value = ParseUnary()
    Dim As Token Ptr t
    Dim As String op = ""
    Dim As Double rhs = 0.0

    If g_err <> ERR_NONE Then Return 0.0
    While g_err = ERR_NONE
        t = @g_tokens(g_pos)
        If t->kind = TK_OP AndAlso (t->text = "*" OrElse t->text = "/") Then
            op = t->text
            g_pos += 1
            rhs = ParseUnary()
            If g_err <> ERR_NONE Then Return 0.0
            If op = "*" Then
                value = Finite(value * rhs)
            Else
                If rhs = 0.0 Then
                    Fail(ERR_DIVZERO)
                    Return 0.0
                End If
                value = Finite(value / rhs)
            End If
            If g_err <> ERR_NONE Then Return 0.0
        ElseIf t->kind = TK_IDENT AndAlso t->text = "mod" Then
            g_pos += 1
            rhs = ParseUnary()
            If g_err <> ERR_NONE Then Return 0.0
            value = ModChecked(value, rhs)
            If g_err <> ERR_NONE Then Return 0.0
        ElseIf t->kind = TK_LPAREN OrElse (t->kind = TK_IDENT AndAlso t->text <> "mod") Then
            '' Implicit multiplication.
            rhs = ParseUnary()
            If g_err <> ERR_NONE Then Return 0.0
            value = Finite(value * rhs)
            If g_err <> ERR_NONE Then Return 0.0
        Else
            Exit While
        End If
    Wend
    Return value
End Function

Function ParseUnary() As Double
    Dim As Token Ptr t = @g_tokens(g_pos)
    Dim As String op = ""
    Dim As Double value = 0.0

    If t->kind = TK_OP AndAlso (t->text = "+" OrElse t->text = "-") Then
        op = t->text
        g_pos += 1
        value = ParseUnary()
        If g_err <> ERR_NONE Then Return 0.0
        If op = "-" Then value = Finite(-value)
        Return value
    End If
    Return ParsePower()
End Function

Function ParsePower() As Double
    Dim As Double bs = ParsePostfix()
    Dim As Token Ptr t
    Dim As Double exponent = 0.0

    If g_err <> ERR_NONE Then Return 0.0
    t = @g_tokens(g_pos)
    If t->kind = TK_OP AndAlso t->text = "^" Then
        g_pos += 1
        exponent = ParseUnary()
        If g_err <> ERR_NONE Then Return 0.0
        Return SafePow(bs, exponent)
    End If
    Return bs
End Function

Function ParsePostfix() As Double
    Dim As Double value = ParsePrimary()
    Dim As Token Ptr t

    If g_err <> ERR_NONE Then Return 0.0
    While g_err = ERR_NONE
        t = @g_tokens(g_pos)
        If t->kind = TK_BANG Then
            g_pos += 1
            value = Factorial(value)
        ElseIf t->kind = TK_PERCENT Then
            g_pos += 1
            value = Finite(value / 100.0)
        Else
            Exit While
        End If
        If g_err <> ERR_NONE Then Return 0.0
    Wend
    Return value
End Function

Function ParsePrimary() As Double
    Dim As Token Ptr t = @g_tokens(g_pos)
    Dim As String fname = ""
    Dim As Double value = 0.0
    Dim As Double arg = 0.0

    If t->kind = TK_NUMBER Then
        value = t->num
        g_pos += 1
        Return Finite(value)
    End If

    If t->kind = TK_LPAREN Then
        g_pos += 1
        value = ParseAdd()
        If g_err <> ERR_NONE Then Return 0.0
        If g_tokens(g_pos).kind <> TK_RPAREN Then
            Fail(ERR_SYNTAX)
            Return 0.0
        End If
        g_pos += 1
        Return value
    End If

    If t->kind = TK_IDENT Then
        fname = t->text
        If fname = "ans" Then
            g_pos += 1
            Return Finite(g_ans)
        End If
        If fname = "pi" Then
            g_pos += 1
            Return CONST_PI
        End If
        If fname = "e" Then
            g_pos += 1
            Return CONST_E
        End If
        If fname = "tau" Then
            g_pos += 1
            Return CONST_TAU
        End If
        If fname = "phi" Then
            g_pos += 1
            Return CONST_PHI
        End If
        If IsFunction(fname) Then
            g_pos += 1
            If g_tokens(g_pos).kind <> TK_LPAREN Then
                Fail(ERR_SYNTAX)
                Return 0.0
            End If
            g_pos += 1
            arg = ParseAdd()
            If g_err <> ERR_NONE Then Return 0.0
            If g_tokens(g_pos).kind <> TK_RPAREN Then
                Fail(ERR_SYNTAX)
                Return 0.0
            End If
            g_pos += 1
            Return CallFunction(fname, arg)
        End If
        Fail(ERR_SYNTAX)
        Return 0.0
    End If

    Fail(ERR_SYNTAX)
    Return 0.0
End Function

Function Evaluate(ByVal expr As String, ByVal ans As Double, ByVal deg As Boolean, ByRef result As Double) As Integer
    Dim As Double value = 0.0

    g_err = ERR_NONE
    g_ans = ans
    g_deg = deg
    g_pos = 0

    Tokenize(expr)
    If g_err <> ERR_NONE Then Return g_err

    If g_tokens(0).kind = TK_EOF Then
        g_err = ERR_SYNTAX
        Return g_err
    End If

    value = ParseAdd()
    If g_err = ERR_NONE Then
        If g_tokens(g_pos).kind <> TK_EOF Then
            g_err = ERR_SYNTAX
        Else
            value = Finite(value)
        End If
    End If

    If g_err = ERR_NONE Then result = value
    Return g_err
End Function

'' ---------------------------------------------------------------------------
'' Formatting and CLI helpers
'' ---------------------------------------------------------------------------

Function FormatNumber(ByVal value As Double) As String
    If value = 0.0 Then Return "0"
    Return Trim(Str(value))
End Function

Function ParseNumberArg(ByVal text As String, ByRef value As Double) As Boolean
    Dim As String s = TrimWs(text)
    Dim As Integer n = Len(s)
    Dim As Integer i = 0
    Dim As Integer digits = 0
    Dim As Integer expDigits = 0
    Dim As Integer code = 0

    If n = 0 Then Return False
    code = CodeAt(s, i)
    If code = 43 OrElse code = 45 Then i += 1
    While i < n AndAlso IsDigitCode(CodeAt(s, i))
        i += 1
        digits += 1
    Wend
    If i < n AndAlso CodeAt(s, i) = 46 Then
        i += 1
        While i < n AndAlso IsDigitCode(CodeAt(s, i))
            i += 1
            digits += 1
        Wend
    End If
    If digits = 0 Then Return False
    If i < n AndAlso (CodeAt(s, i) = 101 OrElse CodeAt(s, i) = 69) Then
        i += 1
        If i < n AndAlso (CodeAt(s, i) = 43 OrElse CodeAt(s, i) = 45) Then i += 1
        While i < n AndAlso IsDigitCode(CodeAt(s, i))
            i += 1
            expDigits += 1
        Wend
        If expDigits = 0 Then Return False
    End If
    If i <> n Then Return False
    value = Val(s)
    Return True
End Function

Sub WriteStderr(ByVal msg As String)
    Dim As Any Ptr h = GetStdHandle(-12)
    Dim As Long written = 0
    Dim As String s = msg + Chr(10)
    WriteFile(h, StrPtr(s), Len(s), written, 0)
End Sub

Sub HandleDirective(ByVal srcLine As String, ByRef deg As Boolean, ByRef ans As Double)
    Dim As Integer n = Len(srcLine)
    Dim As Integer i = 0
    Dim As Integer j = 0
    Dim As String directive = ""
    Dim As String rest = ""
    Dim As String numText = ""
    Dim As Double value = 0.0

    While i < n AndAlso Not IsSpaceCode(CodeAt(srcLine, i))
        i += 1
    Wend
    directive = LCase(Mid(srcLine, 1, i))
    rest = TrimWs(Mid(srcLine, i + 1))

    If directive = "#deg" Then
        deg = True
    ElseIf directive = "#rad" Then
        deg = False
    ElseIf directive = "#ans" Then
        j = 0
        While j < Len(rest) AndAlso Not IsSpaceCode(CodeAt(rest, j))
            j += 1
        Wend
        numText = Left(rest, j)
        If ParseNumberArg(numText, value) Then ans = value
    End If
End Sub

Sub RunStdin(ByVal deg As Boolean, ByVal ans As Double)
    Dim As String rawLine = ""
    Dim As String srcLine = ""
    Dim As String chunk = ""
    Dim As Double result = 0.0
    Dim As Integer status = ERR_NONE
    Dim As ZString * 4096 buf
    Dim As Any Ptr stdinStream = __acrt_iob_func(0)
    Dim As ZString Ptr r = 0
    Dim As Boolean atEof = False

    While Not atEof
        rawLine = ""
        Do
            r = fgets(@buf, 4096, stdinStream)
            If r = 0 Then
                atEof = True
                Exit Do
            End If
            chunk = *r
            rawLine = rawLine + chunk
            If Len(chunk) > 0 Then
                If Right(chunk, 1) = Chr(10) Then Exit Do
            End If
        Loop
        If Len(rawLine) = 0 AndAlso atEof Then Exit While

        srcLine = TrimWs(rawLine)
        If Len(srcLine) = 0 Then Exit While
        If Left(srcLine, 1) = "#" Then
            HandleDirective(srcLine, deg, ans)
        Else
            status = Evaluate(srcLine, ans, deg, result)
            If status <> ERR_NONE Then
                Print "Error: " + ErrorText(status)
            Else
                Print FormatNumber(result)
                ans = result
            End If
            fflush(0)
        End If
    Wend
End Sub

'' ---------------------------------------------------------------------------
'' Main
'' ---------------------------------------------------------------------------

Dim As Integer argc = __FB_ARGC__
Dim As Boolean deg = False
Dim As Double ans = 0.0
Dim As Double result = 0.0
Dim As Integer npos = 0
Dim As Integer argErr = ERR_NONE
Dim As Boolean wantHelp = False
Dim As String expr = ""
Dim As String arg = ""
Dim As Double parsed = 0.0
Dim As Integer status = ERR_NONE
Dim As Integer i = 1

While i < argc
    arg = *__FB_ARGV__[i]
    If arg = "--deg" Then
        deg = True
    ElseIf arg = "--rad" Then
        deg = False
    ElseIf arg = "--ans" Then
        If i + 1 >= argc Then
            argErr = ERR_SYNTAX
            Exit While
        End If
        i += 1
        If Not ParseNumberArg(*__FB_ARGV__[i], parsed) Then
            argErr = ERR_SYNTAX
            Exit While
        End If
        ans = parsed
    ElseIf arg = "--help" OrElse arg = "-h" Then
        wantHelp = True
    Else
        If npos > 0 Then expr = expr + " "
        expr = expr + arg
        npos += 1
    End If
    i += 1
Wend

If argErr <> ERR_NONE Then
    WriteStderr("Error: " + ErrorText(argErr))
    End 1
End If

If wantHelp Then
    Print "Usage: calc [--deg] [--rad] [--ans N] <expr>"
    End 0
End If

If npos = 0 Then
    RunStdin(deg, ans)
    End 0
End If

status = Evaluate(expr, ans, deg, result)
If status <> ERR_NONE Then
    WriteStderr("Error: " + ErrorText(status))
    End 1
End If

Print FormatNumber(result)
End 0
