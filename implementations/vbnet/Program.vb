Option Strict On
Option Explicit On
Option Infer On

Imports System
Imports System.Collections.Generic
Imports System.Globalization
Imports System.IO

Namespace Polycalc

    Public Class CalcException
        Inherits Exception

        Public ReadOnly Property Kind As String

        Public Sub New(kind As String)
            MyBase.New(kind)
            Me.Kind = kind
        End Sub
    End Class

    Friend Enum TokType
        Number
        Ident
        Plus
        Minus
        Star
        Slash
        Caret
        Bang
        Percent
        LParen
        RParen
        Eof
    End Enum

    Friend Structure Token
        Public Type As TokType
        Public Text As String
        Public Value As Double

        Public Sub New(type As TokType, text As String, Optional value As Double = 0.0)
            Me.Type = type
            Me.Text = text
            Me.Value = value
        End Sub
    End Structure

    Friend NotInheritable Class Tokenizer
        Private Sub New()
        End Sub

        Private Shared Function IsDigit(c As Char) As Boolean
            Return c >= "0"c AndAlso c <= "9"c
        End Function

        Private Shared Function IsLetter(c As Char) As Boolean
            Return (c >= "a"c AndAlso c <= "z"c) OrElse (c >= "A"c AndAlso c <= "Z"c)
        End Function

        Public Shared Function Tokenize(s As String) As List(Of Token)
            Dim tokens As New List(Of Token)()
            Dim i As Integer = 0
            Dim n As Integer = s.Length

            While i < n
                Dim c As Char = s(i)

                If Char.IsWhiteSpace(c) Then
                    i += 1
                    Continue While
                End If

                If IsDigit(c) OrElse (c = "."c AndAlso i + 1 < n AndAlso IsDigit(s(i + 1))) Then
                    Dim start As Integer = i
                    While i < n AndAlso IsDigit(s(i))
                        i += 1
                    End While
                    If i < n AndAlso s(i) = "."c Then
                        i += 1
                        While i < n AndAlso IsDigit(s(i))
                            i += 1
                        End While
                    End If

                    ' An exponent begins only when followed by an optional sign and a digit.
                    ' Otherwise the number ends before e/E, which is then the constant e.
                    If i < n AndAlso (s(i) = "e"c OrElse s(i) = "E"c) Then
                        Dim j As Integer = i + 1
                        If j < n AndAlso (s(j) = "+"c OrElse s(j) = "-"c) Then
                            j += 1
                        End If
                        If j < n AndAlso IsDigit(s(j)) Then
                            i = j
                            While i < n AndAlso IsDigit(s(i))
                                i += 1
                            End While
                        End If
                    End If

                    Dim text As String = s.Substring(start, i - start)
                    Dim value As Double
                    If Not Double.TryParse(text, NumberStyles.Float, CultureInfo.InvariantCulture, value) Then
                        Throw New CalcException("syntax")
                    End If
                    tokens.Add(New Token(TokType.Number, text, value))
                    Continue While
                End If

                If IsLetter(c) Then
                    Dim start As Integer = i
                    i += 1
                    While i < n AndAlso (IsLetter(s(i)) OrElse IsDigit(s(i)))
                        i += 1
                    End While
                    tokens.Add(New Token(TokType.Ident, s.Substring(start, i - start)))
                    Continue While
                End If

                Select Case c
                    Case "+"c
                        tokens.Add(New Token(TokType.Plus, "+"))
                    Case "-"c
                        tokens.Add(New Token(TokType.Minus, "-"))
                    Case "*"c
                        tokens.Add(New Token(TokType.Star, "*"))
                    Case "/"c
                        tokens.Add(New Token(TokType.Slash, "/"))
                    Case "^"c
                        tokens.Add(New Token(TokType.Caret, "^"))
                    Case "!"c
                        tokens.Add(New Token(TokType.Bang, "!"))
                    Case "%"c
                        tokens.Add(New Token(TokType.Percent, "%"))
                    Case "("c
                        tokens.Add(New Token(TokType.LParen, "("))
                    Case ")"c
                        tokens.Add(New Token(TokType.RParen, ")"))
                    Case Else
                        Throw New CalcException("syntax")
                End Select
                i += 1
            End While

            tokens.Add(New Token(TokType.Eof, ""))
            Return tokens
        End Function
    End Class

    Friend NotInheritable Class EvalContext
        Public Property Deg As Boolean
        Public Property Ans As Double
    End Class

    Friend MustInherit Class Node
        Public MustOverride Function Eval(ctx As EvalContext) As Double
    End Class

    Friend NotInheritable Class NumberNode
        Inherits Node

        Private ReadOnly _value As Double

        Public Sub New(value As Double)
            _value = value
        End Sub

        Public Overrides Function Eval(ctx As EvalContext) As Double
            Return CalcMath.Check(_value)
        End Function
    End Class

    Friend NotInheritable Class ConstNode
        Inherits Node

        Private ReadOnly _name As String

        Public Sub New(name As String)
            _name = name
        End Sub

        Public Overrides Function Eval(ctx As EvalContext) As Double
            Select Case _name
                Case "pi"
                    Return Math.PI
                Case "e"
                    Return Math.E
                Case "tau"
                    Return Math.Tau
                Case "phi"
                    Return (1.0 + Math.Sqrt(5.0)) / 2.0
                Case "ans"
                    Return ctx.Ans
                Case Else
                    Throw New CalcException("syntax")
            End Select
        End Function
    End Class

    Friend NotInheritable Class UnaryNode
        Inherits Node

        Private ReadOnly _op As Char
        Private ReadOnly _child As Node

        Public Sub New(op As Char, child As Node)
            _op = op
            _child = child
        End Sub

        Public Overrides Function Eval(ctx As EvalContext) As Double
            Dim v As Double = _child.Eval(ctx)
            If _op = "-"c Then
                Return CalcMath.Check(-v)
            End If
            Return v
        End Function
    End Class

    Friend NotInheritable Class BinaryNode
        Inherits Node

        Private ReadOnly _op As String
        Private ReadOnly _left As Node
        Private ReadOnly _right As Node

        Public Sub New(op As String, left As Node, right As Node)
            _op = op
            _left = left
            _right = right
        End Sub

        Public Overrides Function Eval(ctx As EvalContext) As Double
            Dim a As Double = _left.Eval(ctx)
            Dim b As Double = _right.Eval(ctx)

            Select Case _op
                Case "+"
                    Return CalcMath.Check(a + b)
                Case "-"
                    Return CalcMath.Check(a - b)
                Case "*"
                    Return CalcMath.Check(a * b)
                Case "/"
                    If b = 0.0 Then
                        Throw New CalcException("division by zero")
                    End If
                    Return CalcMath.Check(a / b)
                Case "mod"
                    If b = 0.0 Then
                        Throw New CalcException("division by zero")
                    End If
                    Return CalcMath.Check(a Mod b)
                Case "^"
                    If a = 0.0 Then
                        If b = 0.0 Then
                            Return 1.0
                        End If
                        If b < 0.0 Then
                            Throw New CalcException("domain")
                        End If
                    End If
                    If a < 0.0 AndAlso Math.Floor(b) <> b Then
                        Throw New CalcException("domain")
                    End If
                    Return CalcMath.Check(Math.Pow(a, b))
                Case Else
                    Throw New CalcException("syntax")
            End Select
        End Function
    End Class

    Friend NotInheritable Class PostfixNode
        Inherits Node

        Private ReadOnly _op As Char
        Private ReadOnly _child As Node

        Public Sub New(op As Char, child As Node)
            _op = op
            _child = child
        End Sub

        Public Overrides Function Eval(ctx As EvalContext) As Double
            Dim v As Double = _child.Eval(ctx)

            If _op = "%"c Then
                Return CalcMath.Check(v / 100.0)
            End If

            ' Factorial
            If v < 0.0 OrElse v <> Math.Floor(v) Then
                Throw New CalcException("domain")
            End If
            If v > 170.0 Then
                Throw New CalcException("overflow")
            End If
            Dim result As Double = 1.0
            Dim n As Integer = CInt(v)
            For k As Integer = 2 To n
                result *= k
            Next
            Return CalcMath.Check(result)
        End Function
    End Class

    Friend NotInheritable Class FuncNode
        Inherits Node

        Private ReadOnly _name As String
        Private ReadOnly _arg As Node

        Public Sub New(name As String, arg As Node)
            _name = name
            _arg = arg
        End Sub

        Private Shared Function ToRad(v As Double, ctx As EvalContext) As Double
            If ctx.Deg Then
                Return v * Math.PI / 180.0
            End If
            Return v
        End Function

        Private Shared Function FromRad(v As Double, ctx As EvalContext) As Double
            If ctx.Deg Then
                Return v * 180.0 / Math.PI
            End If
            Return v
        End Function

        Public Overrides Function Eval(ctx As EvalContext) As Double
            Dim v As Double = _arg.Eval(ctx)

            Select Case _name
                Case "sqrt"
                    If v < 0.0 Then
                        Throw New CalcException("domain")
                    End If
                    Return CalcMath.Check(Math.Sqrt(v))
                Case "cbrt"
                    Return CalcMath.Check(Math.Cbrt(v))
                Case "abs"
                    Return CalcMath.Check(Math.Abs(v))
                Case "ln"
                    If v <= 0.0 Then
                        Throw New CalcException("domain")
                    End If
                    Return CalcMath.Check(Math.Log(v))
                Case "log"
                    If v <= 0.0 Then
                        Throw New CalcException("domain")
                    End If
                    Return CalcMath.Check(Math.Log10(v))
                Case "log2"
                    If v <= 0.0 Then
                        Throw New CalcException("domain")
                    End If
                    Return CalcMath.Check(Math.Log2(v))
                Case "exp"
                    Return CalcMath.Check(Math.Exp(v))
                Case "sin"
                    Return CalcMath.Check(Math.Sin(ToRad(v, ctx)))
                Case "cos"
                    Return CalcMath.Check(Math.Cos(ToRad(v, ctx)))
                Case "tan"
                    Return CalcMath.Check(Math.Tan(ToRad(v, ctx)))
                Case "asin"
                    If v < -1.0 OrElse v > 1.0 Then
                        Throw New CalcException("domain")
                    End If
                    Return CalcMath.Check(FromRad(Math.Asin(v), ctx))
                Case "acos"
                    If v < -1.0 OrElse v > 1.0 Then
                        Throw New CalcException("domain")
                    End If
                    Return CalcMath.Check(FromRad(Math.Acos(v), ctx))
                Case "atan"
                    Return CalcMath.Check(FromRad(Math.Atan(v), ctx))
                Case "sinh"
                    Return CalcMath.Check(Math.Sinh(v))
                Case "cosh"
                    Return CalcMath.Check(Math.Cosh(v))
                Case "tanh"
                    Return CalcMath.Check(Math.Tanh(v))
                Case "asinh"
                    Return CalcMath.Check(Math.Asinh(v))
                Case "acosh"
                    If v < 1.0 Then
                        Throw New CalcException("domain")
                    End If
                    Return CalcMath.Check(Math.Acosh(v))
                Case "atanh"
                    If v <= -1.0 OrElse v >= 1.0 Then
                        Throw New CalcException("domain")
                    End If
                    Return CalcMath.Check(Math.Atanh(v))
                Case "floor"
                    Return CalcMath.Check(Math.Floor(v))
                Case "ceil"
                    Return CalcMath.Check(Math.Ceiling(v))
                Case "round"
                    Return CalcMath.Check(Math.Round(v, MidpointRounding.AwayFromZero))
                Case Else
                    Throw New CalcException("syntax")
            End Select
        End Function
    End Class

    Friend NotInheritable Class Parser
        Private Shared ReadOnly ConstantNames As New HashSet(Of String) From {
            "pi", "e", "tau", "phi", "ans"
        }

        Private Shared ReadOnly FunctionNames As New HashSet(Of String) From {
            "sqrt", "cbrt", "abs", "ln", "log", "log2", "exp",
            "sin", "cos", "tan", "asin", "acos", "atan",
            "sinh", "cosh", "tanh", "asinh", "acosh", "atanh",
            "floor", "ceil", "round"
        }

        Private ReadOnly _tokens As List(Of Token)
        Private _pos As Integer

        Public Sub New(tokens As List(Of Token))
            _tokens = tokens
        End Sub

        Private ReadOnly Property Current As Token
            Get
                Return _tokens(_pos)
            End Get
        End Property

        Private Sub Advance()
            _pos += 1
        End Sub

        Private Shared Function SyntaxError() As CalcException
            Return New CalcException("syntax")
        End Function

        Private Shared Function IsImplicitStart(t As Token) As Boolean
            If t.Type = TokType.LParen Then
                Return True
            End If
            If t.Type = TokType.Ident Then
                If t.Text = "mod" Then
                    Return False
                End If
                Return ConstantNames.Contains(t.Text) OrElse FunctionNames.Contains(t.Text)
            End If
            Return False
        End Function

        Public Function Parse() As Node
            If Current.Type = TokType.Eof Then
                Throw SyntaxError()
            End If
            Dim expr As Node = ParseExpr()
            If Current.Type <> TokType.Eof Then
                Throw SyntaxError()
            End If
            Return expr
        End Function

        Private Function ParseExpr() As Node
            Dim left As Node = ParseTerm()
            While Current.Type = TokType.Plus OrElse Current.Type = TokType.Minus
                Dim op As String = If(Current.Type = TokType.Plus, "+", "-")
                Advance()
                Dim right As Node = ParseTerm()
                left = New BinaryNode(op, left, right)
            End While
            Return left
        End Function

        Private Function ParseTerm() As Node
            Dim left As Node = ParseUnary()
            While True
                If Current.Type = TokType.Star Then
                    Advance()
                    left = New BinaryNode("*", left, ParseUnary())
                ElseIf Current.Type = TokType.Slash Then
                    Advance()
                    left = New BinaryNode("/", left, ParseUnary())
                ElseIf Current.Type = TokType.Ident AndAlso Current.Text = "mod" Then
                    Advance()
                    left = New BinaryNode("mod", left, ParseUnary())
                ElseIf IsImplicitStart(Current) Then
                    left = New BinaryNode("*", left, ParseUnary())
                Else
                    Exit While
                End If
            End While
            Return left
        End Function

        Private Function ParseUnary() As Node
            If Current.Type = TokType.Plus Then
                Advance()
                Return New UnaryNode("+"c, ParseUnary())
            End If
            If Current.Type = TokType.Minus Then
                Advance()
                Return New UnaryNode("-"c, ParseUnary())
            End If
            Return ParsePower()
        End Function

        Private Function ParsePower() As Node
            Dim left As Node = ParsePostfix()
            If Current.Type = TokType.Caret Then
                Advance()
                Dim right As Node = ParseUnary()
                Return New BinaryNode("^", left, right)
            End If
            Return left
        End Function

        Private Function ParsePostfix() As Node
            Dim node As Node = ParsePrimary()
            While Current.Type = TokType.Bang OrElse Current.Type = TokType.Percent
                Dim op As Char = If(Current.Type = TokType.Bang, "!"c, "%"c)
                Advance()
                node = New PostfixNode(op, node)
            End While
            Return node
        End Function

        Private Function ParsePrimary() As Node
            If Current.Type = TokType.Number Then
                Dim v As Double = Current.Value
                Advance()
                Return New NumberNode(v)
            End If

            If Current.Type = TokType.LParen Then
                Advance()
                Dim inner As Node = ParseExpr()
                If Current.Type <> TokType.RParen Then
                    Throw SyntaxError()
                End If
                Advance()
                Return inner
            End If

            If Current.Type = TokType.Ident Then
                Dim name As String = Current.Text
                If ConstantNames.Contains(name) Then
                    Advance()
                    Return New ConstNode(name)
                End If
                If FunctionNames.Contains(name) Then
                    Advance()
                    If Current.Type <> TokType.LParen Then
                        Throw SyntaxError()
                    End If
                    Advance()
                    Dim arg As Node = ParseExpr()
                    If Current.Type <> TokType.RParen Then
                        Throw SyntaxError()
                    End If
                    Advance()
                    Return New FuncNode(name, arg)
                End If
                Throw SyntaxError()
            End If

            Throw SyntaxError()
        End Function
    End Class

    Friend NotInheritable Class CalcMath
        Private Sub New()
        End Sub

        Public Shared Function Check(v As Double) As Double
            If Double.IsNaN(v) OrElse Double.IsInfinity(v) Then
                Throw New CalcException("overflow")
            End If
            If v = 0.0 Then
                Return 0.0
            End If
            Return v
        End Function
    End Class

    Public Module Program

        Private Function Evaluate(expr As String, deg As Boolean, ans As Double) As Double
            Dim tokens As List(Of Token) = Tokenizer.Tokenize(expr)
            Dim parser As New Parser(tokens)
            Dim root As Node = parser.Parse()
            Dim ctx As New EvalContext With {.Deg = deg, .Ans = ans}
            Return CalcMath.Check(root.Eval(ctx))
        End Function

        Private Function FormatNumber(v As Double) As String
            If v = 0.0 Then
                Return "0"
            End If
            Return v.ToString("R", CultureInfo.InvariantCulture)
        End Function

        Private Function TryParseNumber(s As String, ByRef value As Double) As Boolean
            Return Double.TryParse(s, NumberStyles.Float, CultureInfo.InvariantCulture, value)
        End Function

        Private Function RunStdin(deg As Boolean, ans As Double) As Integer
            Dim line As String = Console.In.ReadLine()
            While line IsNot Nothing
                Dim trimmed As String = line.Trim()
                If trimmed.Length = 0 Then
                    Exit While
                End If

                If trimmed.StartsWith("#", StringComparison.Ordinal) Then
                    Dim parts As String() = trimmed.Split(New Char() {}, StringSplitOptions.RemoveEmptyEntries)
                    If parts.Length > 0 Then
                        Select Case parts(0)
                            Case "#deg"
                                deg = True
                            Case "#rad"
                                deg = False
                            Case "#ans"
                                Dim parsed As Double
                                If parts.Length >= 2 AndAlso TryParseNumber(parts(1), parsed) Then
                                    ans = parsed
                                End If
                        End Select
                    End If
                Else
                    Try
                        Dim result As Double = Evaluate(trimmed, deg, ans)
                        Console.WriteLine(FormatNumber(result))
                        ans = result
                    Catch ex As CalcException
                        Console.WriteLine("Error: " & ex.Kind)
                    End Try
                End If

                line = Console.In.ReadLine()
            End While
            Return 0
        End Function

        Public Function Main(args As String()) As Integer
            Dim deg As Boolean = False
            Dim ans As Double = 0.0
            Dim expr As String = Nothing
            Dim hasExpr As Boolean = False
            Dim showHelp As Boolean = False

            Dim i As Integer = 0
            While i < args.Length
                Dim a As String = args(i)
                If a = "--deg" Then
                    deg = True
                ElseIf a = "--rad" Then
                    deg = False
                ElseIf a = "--ans" Then
                    If i + 1 >= args.Length Then
                        Console.Error.WriteLine("Error: syntax")
                        Return 1
                    End If
                    i += 1
                    Dim parsed As Double
                    If Not TryParseNumber(args(i), parsed) Then
                        Console.Error.WriteLine("Error: syntax")
                        Return 1
                    End If
                    ans = parsed
                ElseIf a = "--help" OrElse a = "-h" Then
                    showHelp = True
                Else
                    If hasExpr Then
                        Console.Error.WriteLine("Error: syntax")
                        Return 1
                    End If
                    expr = a
                    hasExpr = True
                End If
                i += 1
            End While

            If showHelp AndAlso Not hasExpr Then
                Console.WriteLine("Usage: calc [--deg] [--rad] [--ans N] [expr]")
                Return 0
            End If

            If Not hasExpr Then
                Return RunStdin(deg, ans)
            End If

            Try
                Dim result As Double = Evaluate(expr, deg, ans)
                Console.WriteLine(FormatNumber(result))
                Return 0
            Catch ex As CalcException
                Console.Error.WriteLine("Error: " & ex.Kind)
                Return 1
            End Try
        End Function

    End Module

End Namespace
