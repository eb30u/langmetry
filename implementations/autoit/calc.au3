; Polycalc engineering calculator — AutoIt v3 implementation.
; Standard library only; hand-written tokenizer and recursive-descent parser.

Opt("MustDeclareVars", 1)

Global Const $PI = 3.141592653589793
Global Const $EULER = 2.718281828459045
Global Const $TAU = 6.283185307179586
Global Const $PHI = 1.618033988749895
Global Const $LN2 = 0.6931471805599453
Global Const $LN10 = 2.302585092994046
Global Const $FUNCTION_NAMES = " sqrt cbrt abs ln log log2 exp sin cos tan asin acos atan sinh cosh tanh asinh acosh atanh floor ceil round "
Global Const $CONSTANT_NAMES = " pi e tau phi "

Global $gErr = ""
Global $gAns = 0.0
Global $gDeg = False
Global $gPos = 0
Global $gTokCount = 0
Global $gTokKind[1]
Global $gTokVal[1]

; ---------------------------------------------------------------------------
; Errors and numeric helpers
; ---------------------------------------------------------------------------

Func Fail($kind)
	If $gErr == "" Then $gErr = $kind
EndFunc

Func IsFinite($x)
	If $x <> $x Then Return False
	Local $s = String($x)
	If StringInStr($s, "inf") > 0 Or StringInStr($s, "nan") > 0 Then Return False
	Return True
EndFunc

Func EnsureFinite($x)
	If Not IsFinite($x) Then
		Fail("overflow")
		Return 0.0
	EndIf
	Return $x
EndFunc

Func IsDigitChar($c)
	If $c == "" Then Return False
	Local $a = Asc($c)
	Return $a >= 48 And $a <= 57
EndFunc

Func IsAlphaChar($c)
	If $c == "" Then Return False
	Local $a = Asc($c)
	Return ($a >= 65 And $a <= 90) Or ($a >= 97 And $a <= 122)
EndFunc

Func IsIdentStart($c)
	Return IsAlphaChar($c) Or $c == "_"
EndFunc

Func IsIdentChar($c)
	Return IsAlphaChar($c) Or IsDigitChar($c) Or $c == "_"
EndFunc

Func IsNumberText($text)
	Local $s = StringStripWS($text, 3)
	If $s == "" Then Return False
	Return StringRegExp($s, "^[+-]?(\d+(\.\d*)?|\.\d+)([eE][+-]?\d+)?$") = 1
EndFunc

; ---------------------------------------------------------------------------
; Tokenizer
; ---------------------------------------------------------------------------

Func AddToken($kind, $value)
	ReDim $gTokKind[$gTokCount + 1]
	ReDim $gTokVal[$gTokCount + 1]
	$gTokKind[$gTokCount] = $kind
	$gTokVal[$gTokCount] = $value
	$gTokCount += 1
EndFunc

Func Tokenize($src)
	Local $i = 1
	Local $n = StringLen($src)
	Local $ch = ""
	Local $start = 0
	Local $j = 0

	While $i <= $n
		$ch = StringMid($src, $i, 1)
		If $ch == " " Or $ch == @TAB Or $ch == @CR Or $ch == @LF Or $ch == Chr(12) Or $ch == Chr(11) Then
			$i += 1
			ContinueLoop
		EndIf

		If IsDigitChar($ch) Or ($ch == "." And $i < $n And IsDigitChar(StringMid($src, $i + 1, 1))) Then
			$start = $i
			While $i <= $n And IsDigitChar(StringMid($src, $i, 1))
				$i += 1
			WEnd
			If $i <= $n And StringMid($src, $i, 1) == "." Then
				$i += 1
				While $i <= $n And IsDigitChar(StringMid($src, $i, 1))
					$i += 1
				WEnd
			EndIf
			; e/E starts an exponent only when followed by an optional sign and a digit.
			If $i <= $n And (StringMid($src, $i, 1) == "e" Or StringMid($src, $i, 1) == "E") Then
				$j = $i + 1
				If $j <= $n And (StringMid($src, $j, 1) == "+" Or StringMid($src, $j, 1) == "-") Then
					$j += 1
				EndIf
				If $j <= $n And IsDigitChar(StringMid($src, $j, 1)) Then
					$i = $j + 1
					While $i <= $n And IsDigitChar(StringMid($src, $i, 1))
						$i += 1
					WEnd
				EndIf
			EndIf
			AddToken("NUMBER", StringMid($src, $start, $i - $start))
			ContinueLoop
		EndIf

		If IsIdentStart($ch) Then
			$start = $i
			$i += 1
			While $i <= $n And IsIdentChar(StringMid($src, $i, 1))
				$i += 1
			WEnd
			AddToken("IDENT", StringMid($src, $start, $i - $start))
			ContinueLoop
		EndIf

		If $ch == "+" Or $ch == "-" Or $ch == "*" Or $ch == "/" Or $ch == "^" Then
			AddToken("OP", $ch)
			$i += 1
			ContinueLoop
		EndIf

		If $ch == "(" Then
			AddToken("LPAREN", $ch)
			$i += 1
			ContinueLoop
		EndIf

		If $ch == ")" Then
			AddToken("RPAREN", $ch)
			$i += 1
			ContinueLoop
		EndIf

		If $ch == "!" Then
			AddToken("BANG", $ch)
			$i += 1
			ContinueLoop
		EndIf

		If $ch == "%" Then
			AddToken("PERCENT", $ch)
			$i += 1
			ContinueLoop
		EndIf

		Fail("syntax")
		Return
	WEnd

	AddToken("EOF", "")
EndFunc

; ---------------------------------------------------------------------------
; Numeric operations
; ---------------------------------------------------------------------------

Func CalcFactorial($x)
	If Not IsFinite($x) Then
		Fail("overflow")
		Return 0.0
	EndIf
	If $x < 0 Or Floor($x) <> $x Then
		Fail("domain")
		Return 0.0
	EndIf
	If $x > 170 Then
		Fail("overflow")
		Return 0.0
	EndIf

	Local $n = Int($x)
	Local $result = 1.0
	Local $i = 2
	While $i <= $n
		$result *= $i
		$i += 1
	WEnd
	Return EnsureFinite($result)
EndFunc

Func CalcPower($base, $exponent)
	If Not IsFinite($base) Or Not IsFinite($exponent) Then
		Fail("overflow")
		Return 0.0
	EndIf
	If $base = 0 And $exponent = 0 Then Return 1.0
	If $base = 0 And $exponent < 0 Then
		Fail("domain")
		Return 0.0
	EndIf
	If $base < 0 And Floor($exponent) <> $exponent Then
		Fail("domain")
		Return 0.0
	EndIf
	Local $result = $base ^ $exponent
	Return EnsureFinite($result)
EndFunc

Func CalcTanh($x)
	If $x > 20.0 Then Return 1.0
	If $x < -20.0 Then Return -1.0
	Local $ex = Exp($x)
	Local $einv = 1.0 / $ex
	Return ($ex - $einv) / ($ex + $einv)
EndFunc

Func CalcAsinh($x)
	If $x < 0.0 Then Return -CalcAsinh(-$x)
	If $x > 100000000.0 Then Return Log($x) + $LN2
	Return Log($x + Sqrt($x * $x + 1.0))
EndFunc

Func CalcAcosh($x)
	If $x > 100000000.0 Then Return Log($x) + $LN2
	Return Log($x + Sqrt(($x - 1.0) * ($x + 1.0)))
EndFunc

Func CalcAtanh($x)
	Return 0.5 * Log((1.0 + $x) / (1.0 - $x))
EndFunc

Func CalcRound($x)
	If $x >= 0.0 Then
		Local $f = Floor($x)
		If $x - $f >= 0.5 Then Return $f + 1.0
		Return $f
	Else
		Local $c = Ceiling($x)
		If $c - $x >= 0.5 Then Return $c - 1.0
		Return $c
	EndIf
EndFunc

Func IsFunction($name)
	Return StringInStr($FUNCTION_NAMES, " " & $name & " ", 1) > 0
EndFunc

Func IsConstant($name)
	Return StringInStr($CONSTANT_NAMES, " " & $name & " ", 1) > 0
EndFunc

Func ConstantValue($name)
	Switch $name
		Case "pi"
			Return $PI
		Case "e"
			Return $EULER
		Case "tau"
			Return $TAU
		Case "phi"
			Return $PHI
	EndSwitch
	Return 0.0
EndFunc

Func CallFunction($name, $x)
	Local $result = 0.0
	Local $rad = 0.0

	Switch $name
		Case "sqrt"
			If $x < 0 Then
				Fail("domain")
				Return 0.0
			EndIf
			$result = Sqrt($x)
		Case "cbrt"
			If $x < 0 Then
				$result = -((- $x) ^ (1.0 / 3.0))
			Else
				$result = $x ^ (1.0 / 3.0)
			EndIf
		Case "abs"
			$result = Abs($x)
		Case "ln"
			If $x <= 0 Then
				Fail("domain")
				Return 0.0
			EndIf
			$result = Log($x)
		Case "log"
			If $x <= 0 Then
				Fail("domain")
				Return 0.0
			EndIf
			$result = Log($x) / $LN10
		Case "log2"
			If $x <= 0 Then
				Fail("domain")
				Return 0.0
			EndIf
			$result = Log($x) / $LN2
		Case "exp"
			$result = Exp($x)
		Case "sin"
			$rad = $x
			If $gDeg Then $rad = $x * $PI / 180.0
			$result = Sin($rad)
		Case "cos"
			$rad = $x
			If $gDeg Then $rad = $x * $PI / 180.0
			$result = Cos($rad)
		Case "tan"
			$rad = $x
			If $gDeg Then $rad = $x * $PI / 180.0
			$result = Tan($rad)
		Case "asin"
			If $x < -1.0 Or $x > 1.0 Then
				Fail("domain")
				Return 0.0
			EndIf
			$result = ASin($x)
			If $gDeg Then $result = $result * 180.0 / $PI
		Case "acos"
			If $x < -1.0 Or $x > 1.0 Then
				Fail("domain")
				Return 0.0
			EndIf
			$result = ACos($x)
			If $gDeg Then $result = $result * 180.0 / $PI
		Case "atan"
			$result = ATan($x)
			If $gDeg Then $result = $result * 180.0 / $PI
		Case "sinh"
			$result = (Exp($x) - Exp(-$x)) / 2.0
		Case "cosh"
			$result = (Exp($x) + Exp(-$x)) / 2.0
		Case "tanh"
			$result = CalcTanh($x)
		Case "asinh"
			$result = CalcAsinh($x)
		Case "acosh"
			If $x < 1.0 Then
				Fail("domain")
				Return 0.0
			EndIf
			$result = CalcAcosh($x)
		Case "atanh"
			If $x <= -1.0 Or $x >= 1.0 Then
				Fail("domain")
				Return 0.0
			EndIf
			$result = CalcAtanh($x)
		Case "floor"
			$result = Floor($x)
		Case "ceil"
			$result = Ceiling($x)
		Case "round"
			$result = CalcRound($x)
		Case Else
			Fail("syntax")
			Return 0.0
	EndSwitch

	If $gErr <> "" Then Return 0.0
	Return EnsureFinite($result)
EndFunc

; ---------------------------------------------------------------------------
; Recursive-descent parser / evaluator
; ---------------------------------------------------------------------------

Func ParseExpression()
	If $gTokKind[$gPos] == "EOF" Then
		Fail("syntax")
		Return 0.0
	EndIf
	Local $value = ParseAdd()
	If $gErr <> "" Then Return 0.0
	If $gTokKind[$gPos] <> "EOF" Then
		Fail("syntax")
		Return 0.0
	EndIf
	Return EnsureFinite($value)
EndFunc

Func ParseAdd()
	Local $value = ParseMul()
	If $gErr <> "" Then Return 0.0

	While $gTokKind[$gPos] == "OP" And ($gTokVal[$gPos] == "+" Or $gTokVal[$gPos] == "-")
		Local $op = $gTokVal[$gPos]
		$gPos += 1
		Local $rhs = ParseMul()
		If $gErr <> "" Then Return 0.0
		If $op == "+" Then
			$value = $value + $rhs
		Else
			$value = $value - $rhs
		EndIf
		If Not IsFinite($value) Then
			Fail("overflow")
			Return 0.0
		EndIf
	WEnd
	Return $value
EndFunc

Func ParseMul()
	Local $value = ParseUnary()
	If $gErr <> "" Then Return 0.0

	While True
		Local $kind = $gTokKind[$gPos]
		Local $val = $gTokVal[$gPos]

		If $kind == "OP" And ($val == "*" Or $val == "/") Then
			$gPos += 1
			Local $rhs = ParseUnary()
			If $gErr <> "" Then Return 0.0
			If $val == "*" Then
				$value = $value * $rhs
			Else
				If $rhs = 0 Then
					Fail("division by zero")
					Return 0.0
				EndIf
				$value = $value / $rhs
			EndIf
			If Not IsFinite($value) Then
				Fail("overflow")
				Return 0.0
			EndIf
		ElseIf $kind == "IDENT" And $val == "mod" Then
			$gPos += 1
			Local $rhs = ParseUnary()
			If $gErr <> "" Then Return 0.0
			If $rhs = 0 Then
				Fail("division by zero")
				Return 0.0
			EndIf
			$value = Mod($value, $rhs)
			If Not IsFinite($value) Then
				Fail("overflow")
				Return 0.0
			EndIf
		ElseIf $kind == "LPAREN" Or ($kind == "IDENT" And $val <> "mod") Then
			; Implicit multiplication.
			Local $rhs = ParseUnary()
			If $gErr <> "" Then Return 0.0
			$value = $value * $rhs
			If Not IsFinite($value) Then
				Fail("overflow")
				Return 0.0
			EndIf
		Else
			ExitLoop
		EndIf
	WEnd
	Return $value
EndFunc

Func ParseUnary()
	If $gTokKind[$gPos] == "OP" And ($gTokVal[$gPos] == "+" Or $gTokVal[$gPos] == "-") Then
		Local $op = $gTokVal[$gPos]
		$gPos += 1
		Local $value = ParseUnary()
		If $gErr <> "" Then Return 0.0
		If $op == "-" Then $value = -$value
		Return EnsureFinite($value)
	EndIf
	Return ParsePower()
EndFunc

Func ParsePower()
	Local $base = ParsePostfix()
	If $gErr <> "" Then Return 0.0
	If $gTokKind[$gPos] == "OP" And $gTokVal[$gPos] == "^" Then
		$gPos += 1
		Local $exponent = ParseUnary()
		If $gErr <> "" Then Return 0.0
		Return CalcPower($base, $exponent)
	EndIf
	Return $base
EndFunc

Func ParsePostfix()
	Local $value = ParsePrimary()
	If $gErr <> "" Then Return 0.0

	While True
		If $gTokKind[$gPos] == "BANG" Then
			$gPos += 1
			$value = CalcFactorial($value)
			If $gErr <> "" Then Return 0.0
		ElseIf $gTokKind[$gPos] == "PERCENT" Then
			$gPos += 1
			$value = $value / 100.0
			If Not IsFinite($value) Then
				Fail("overflow")
				Return 0.0
			EndIf
		Else
			ExitLoop
		EndIf
	WEnd
	Return $value
EndFunc

Func ParsePrimary()
	Local $kind = $gTokKind[$gPos]

	If $kind == "NUMBER" Then
		Local $text = $gTokVal[$gPos]
		$gPos += 1
		Local $num = Number($text)
		If Not IsFinite($num) Then
			Fail("overflow")
			Return 0.0
		EndIf
		Return $num
	EndIf

	If $kind == "LPAREN" Then
		$gPos += 1
		Local $value = ParseAdd()
		If $gErr <> "" Then Return 0.0
		If $gTokKind[$gPos] <> "RPAREN" Then
			Fail("syntax")
			Return 0.0
		EndIf
		$gPos += 1
		Return $value
	EndIf

	If $kind == "IDENT" Then
		Local $name = $gTokVal[$gPos]
		If $name == "ans" Then
			$gPos += 1
			Return EnsureFinite($gAns)
		EndIf
		If IsConstant($name) Then
			$gPos += 1
			Return ConstantValue($name)
		EndIf
		If IsFunction($name) Then
			$gPos += 1
			If $gTokKind[$gPos] <> "LPAREN" Then
				Fail("syntax")
				Return 0.0
			EndIf
			$gPos += 1
			Local $arg = ParseAdd()
			If $gErr <> "" Then Return 0.0
			If $gTokKind[$gPos] <> "RPAREN" Then
				Fail("syntax")
				Return 0.0
			EndIf
			$gPos += 1
			Return CallFunction($name, $arg)
		EndIf
		Fail("syntax")
		Return 0.0
	EndIf

	Fail("syntax")
	Return 0.0
EndFunc

Func Evaluate($expr, $ans, $deg)
	$gErr = ""
	$gAns = $ans
	$gDeg = $deg
	$gPos = 0
	$gTokCount = 0
	ReDim $gTokKind[1]
	ReDim $gTokVal[1]
	Tokenize($expr)
	If $gErr <> "" Then Return 0.0
	Return ParseExpression()
EndFunc

Func FormatNumber($value)
	If $value = 0 Then Return "0"
	Local $text = StringFormat("%.17g", $value)
	Return StringReplace($text, ",", ".")
EndFunc

; ---------------------------------------------------------------------------
; CLI
; ---------------------------------------------------------------------------

Func RunStdin($deg, $ans)
	Local $input = ConsoleRead()
	; Normalize CRLF / CR line endings so no empty element appears between CR and LF.
	$input = StringReplace($input, @CRLF, @LF)
	$input = StringReplace($input, @CR, @LF)
	Local $lines = StringSplit($input, @LF)
	Local $idx = 0
	Local $line = ""
	Local $norm = ""
	Local $parts[1]
	Local $directive = ""
	Local $value = 0.0
	Local $result = 0.0

	For $idx = 1 To $lines[0]
		$line = StringStripWS($lines[$idx], 3)
		If $line == "" Then ExitLoop

		If StringLeft($line, 1) == "#" Then
			$norm = StringRegExpReplace($line, "\s+", " ")
			$parts = StringSplit($norm, " ")
			$directive = StringLower($parts[1])
			If $directive == "#deg" Then
				$deg = True
			ElseIf $directive == "#rad" Then
				$deg = False
			ElseIf $directive == "#ans" And $parts[0] >= 2 Then
				If IsNumberText($parts[2]) Then
					$ans = Number($parts[2])
				EndIf
			EndIf
		Else
			$result = Evaluate($line, $ans, $deg)
			If $gErr <> "" Then
				ConsoleWrite("Error: " & $gErr & @CRLF)
				$gErr = ""
			Else
				If $result = 0 Then $result = 0.0
				ConsoleWrite(FormatNumber($result) & @CRLF)
				$ans = $result
			EndIf
		EndIf
	Next
	Return 0
EndFunc

Func Main()
	Local $deg = False
	Local $ans = 0.0
	Local $hasExpr = False
	Local $expr = ""
	Local $arg = ""
	Local $text = ""
	Local $i = 1

	While $i <= $CmdLine[0]
		$arg = $CmdLine[$i]
		If $arg == "--deg" Then
			$deg = True
		ElseIf $arg == "--rad" Then
			$deg = False
		ElseIf $arg == "--ans" Then
			If $i >= $CmdLine[0] Then
				ConsoleWriteError("Error: syntax" & @CRLF)
				Return 1
			EndIf
			$i += 1
			$text = $CmdLine[$i]
			If Not IsNumberText($text) Then
				ConsoleWriteError("Error: syntax" & @CRLF)
				Return 1
			EndIf
			$ans = Number(StringStripWS($text, 3))
		ElseIf $arg == "--help" Or $arg == "-h" Then
			ConsoleWrite("Usage: calc.au3 [--deg|--rad] [--ans N] <expr>" & @CRLF)
			Return 0
		Else
			If $hasExpr Then
				$expr &= " " & $arg
			Else
				$expr = $arg
				$hasExpr = True
			EndIf
		EndIf
		$i += 1
	WEnd

	If Not $hasExpr Then Return RunStdin($deg, $ans)

	Local $result = Evaluate($expr, $ans, $deg)
	If $gErr <> "" Then
		ConsoleWriteError("Error: " & $gErr & @CRLF)
		Return 1
	EndIf
	If $result = 0 Then $result = 0.0
	ConsoleWrite(FormatNumber($result) & @CRLF)
	Return 0
EndFunc

Local $exitCode = Main()
Exit $exitCode
