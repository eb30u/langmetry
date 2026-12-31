# Polycalc engineering calculator - Windows PowerShell 5.1 implementation.
# Tokenizer + recursive-descent parser/evaluator.

$script:Tokens = $null
$script:Pos = 0
$script:Ans = 0.0
$script:Deg = $false

$script:FunctionNames = @(
    'sqrt', 'cbrt', 'abs', 'ln', 'log', 'log2', 'exp',
    'sin', 'cos', 'tan', 'asin', 'acos', 'atan',
    'sinh', 'cosh', 'tanh', 'asinh', 'acosh', 'atanh',
    'floor', 'ceil', 'round'
)

$script:Invariant = [System.Globalization.CultureInfo]::InvariantCulture
$script:FloatStyle = [System.Globalization.NumberStyles]::Float

function Fail([string]$kind) {
    throw ("CALCERR:" + $kind)
}

function Get-ErrorKind($record) {
    $msg = ""
    if ($null -ne $record -and $null -ne $record.Exception) {
        $msg = [string]$record.Exception.Message
    }
    if ($msg.StartsWith("CALCERR:")) {
        return $msg.Substring(8)
    }
    return "syntax"
}

function Check-Finite([double]$x) {
    if ([double]::IsNaN($x) -or [double]::IsInfinity($x)) {
        Fail "overflow"
    }
    return $x
}

# ---------------------------------------------------------------------------
# Tokenizer
# ---------------------------------------------------------------------------

function Get-Tokens([string]$src) {
    $tokens = New-Object System.Collections.ArrayList
    $i = 0
    $n = $src.Length

    while ($i -lt $n) {
        $ch = $src[$i]
        $code = [int]$ch

        # Whitespace: space, tab, CR, LF, form feed, vertical tab
        if ($code -eq 32 -or $code -eq 9 -or $code -eq 13 -or $code -eq 10 -or $code -eq 12 -or $code -eq 11) {
            $i = $i + 1
            continue
        }

        # Number: digits with optional fraction and optional exponent.
        $nextIsDigit = $false
        if (($i + 1) -lt $n) {
            $nc = [int]$src[$i + 1]
            if ($nc -ge 48 -and $nc -le 57) { $nextIsDigit = $true }
        }
        if (($code -ge 48 -and $code -le 57) -or ($code -eq 46 -and $nextIsDigit)) {
            $start = $i
            while ($i -lt $n) {
                $c = [int]$src[$i]
                if ($c -ge 48 -and $c -le 57) { $i = $i + 1 } else { break }
            }
            if ($i -lt $n -and $src[$i] -eq '.') {
                $i = $i + 1
                while ($i -lt $n) {
                    $c = [int]$src[$i]
                    if ($c -ge 48 -and $c -le 57) { $i = $i + 1 } else { break }
                }
            }
            # Exponent only when e/E is followed by optional sign and at least one digit.
            if ($i -lt $n -and ($src[$i] -eq 'e' -or $src[$i] -eq 'E')) {
                $j = $i + 1
                if ($j -lt $n -and ($src[$j] -eq '+' -or $src[$j] -eq '-')) {
                    $j = $j + 1
                }
                if ($j -lt $n) {
                    $dc = [int]$src[$j]
                    if ($dc -ge 48 -and $dc -le 57) {
                        $i = $j + 1
                        while ($i -lt $n) {
                            $c = [int]$src[$i]
                            if ($c -ge 48 -and $c -le 57) { $i = $i + 1 } else { break }
                        }
                    }
                }
            }
            $text = $src.Substring($start, $i - $start)
            [void]$tokens.Add(@{ Kind = 'NUMBER'; Value = $text })
            continue
        }

        if ([char]::IsLetter($ch) -or $ch -eq '_') {
            $start = $i
            $i = $i + 1
            while ($i -lt $n) {
                $c = $src[$i]
                if ([char]::IsLetterOrDigit($c) -or $c -eq '_') { $i = $i + 1 } else { break }
            }
            $text = $src.Substring($start, $i - $start)
            [void]$tokens.Add(@{ Kind = 'IDENT'; Value = $text })
            continue
        }

        if ($ch -eq '+' -or $ch -eq '-' -or $ch -eq '*' -or $ch -eq '/' -or $ch -eq '^') {
            [void]$tokens.Add(@{ Kind = 'OP'; Value = [string]$ch })
            $i = $i + 1
            continue
        }
        if ($ch -eq '(') {
            [void]$tokens.Add(@{ Kind = 'LPAREN'; Value = '(' })
            $i = $i + 1
            continue
        }
        if ($ch -eq ')') {
            [void]$tokens.Add(@{ Kind = 'RPAREN'; Value = ')' })
            $i = $i + 1
            continue
        }
        if ($ch -eq '!') {
            [void]$tokens.Add(@{ Kind = 'BANG'; Value = '!' })
            $i = $i + 1
            continue
        }
        if ($ch -eq '%') {
            [void]$tokens.Add(@{ Kind = 'PERCENT'; Value = '%' })
            $i = $i + 1
            continue
        }

        Fail "syntax"
    }

    [void]$tokens.Add(@{ Kind = 'EOF'; Value = '' })
    $script:Tokens = $tokens
}

# ---------------------------------------------------------------------------
# Evaluation helpers
# ---------------------------------------------------------------------------

function Invoke-Factorial([double]$x) {
    if ($x -lt 0.0 -or $x -ne [Math]::Floor($x)) {
        Fail "domain"
    }
    if ($x -gt 170.0) {
        Fail "overflow"
    }
    $n = [int]$x
    $r = 1.0
    $k = 2
    while ($k -le $n) {
        $r = $r * $k
        if ([double]::IsNaN($r) -or [double]::IsInfinity($r)) {
            Fail "overflow"
        }
        $k = $k + 1
    }
    return $r
}

function Invoke-Power([double]$base, [double]$exp) {
    if ($base -eq 0.0 -and $exp -lt 0.0) {
        Fail "domain"
    }
    if ($base -lt 0.0) {
        if ($exp -ne [Math]::Floor($exp)) {
            Fail "domain"
        }
    }
    $r = [Math]::Pow($base, $exp)
    if ([double]::IsNaN($r)) {
        Fail "domain"
    }
    $v = Check-Finite $r
    return $v
}

function Invoke-Function([string]$name, [double]$x) {
    $pi = [Math]::PI

    if ($name -eq 'sqrt') {
        if ($x -lt 0.0) { Fail "domain" }
        $r = [Math]::Sqrt($x)
        $v = Check-Finite $r
        return $v
    }
    if ($name -eq 'cbrt') {
        if ($x -eq 0.0) { return 0.0 }
        $ax = [Math]::Abs($x)
        $r = [Math]::Pow($ax, 1.0 / 3.0)
        if ($x -lt 0.0) { $r = -$r }
        $v = Check-Finite $r
        return $v
    }
    if ($name -eq 'abs') {
        $r = [Math]::Abs($x)
        $v = Check-Finite $r
        return $v
    }
    if ($name -eq 'ln') {
        if ($x -le 0.0) { Fail "domain" }
        $r = [Math]::Log($x)
        $v = Check-Finite $r
        return $v
    }
    if ($name -eq 'log') {
        if ($x -le 0.0) { Fail "domain" }
        $r = [Math]::Log10($x)
        $v = Check-Finite $r
        return $v
    }
    if ($name -eq 'log2') {
        if ($x -le 0.0) { Fail "domain" }
        $r = [Math]::Log($x, 2.0)
        $v = Check-Finite $r
        return $v
    }
    if ($name -eq 'exp') {
        $r = [Math]::Exp($x)
        $v = Check-Finite $r
        return $v
    }
    if ($name -eq 'sin' -or $name -eq 'cos' -or $name -eq 'tan') {
        $rad = $x
        if ($script:Deg) { $rad = $x * $pi / 180.0 }
        if ($name -eq 'sin') { $r = [Math]::Sin($rad) }
        elseif ($name -eq 'cos') { $r = [Math]::Cos($rad) }
        else { $r = [Math]::Tan($rad) }
        $v = Check-Finite $r
        return $v
    }
    if ($name -eq 'asin' -or $name -eq 'acos' -or $name -eq 'atan') {
        if ($name -ne 'atan') {
            if ($x -lt -1.0 -or $x -gt 1.0) { Fail "domain" }
        }
        if ($name -eq 'asin') { $r = [Math]::Asin($x) }
        elseif ($name -eq 'acos') { $r = [Math]::Acos($x) }
        else { $r = [Math]::Atan($x) }
        if ($script:Deg) { $r = $r * 180.0 / $pi }
        $v = Check-Finite $r
        return $v
    }
    if ($name -eq 'sinh') {
        $r = [Math]::Sinh($x)
        $v = Check-Finite $r
        return $v
    }
    if ($name -eq 'cosh') {
        $r = [Math]::Cosh($x)
        $v = Check-Finite $r
        return $v
    }
    if ($name -eq 'tanh') {
        $r = [Math]::Tanh($x)
        $v = Check-Finite $r
        return $v
    }
    if ($name -eq 'asinh') {
        if ($x -eq 0.0) { return 0.0 }
        $ax = [Math]::Abs($x)
        if ($ax -gt 1e150) {
            $r = [Math]::Log(2.0 * $ax)
        } else {
            $r = [Math]::Log($ax + [Math]::Sqrt($ax * $ax + 1.0))
        }
        if ($x -lt 0.0) { $r = -$r }
        $v = Check-Finite $r
        return $v
    }
    if ($name -eq 'acosh') {
        if ($x -lt 1.0) { Fail "domain" }
        if ($x -gt 1e150) {
            $r = [Math]::Log(2.0 * $x)
        } else {
            $r = [Math]::Log($x + [Math]::Sqrt($x * $x - 1.0))
        }
        $v = Check-Finite $r
        return $v
    }
    if ($name -eq 'atanh') {
        if ($x -le -1.0 -or $x -ge 1.0) { Fail "domain" }
        $r = 0.5 * [Math]::Log((1.0 + $x) / (1.0 - $x))
        $v = Check-Finite $r
        return $v
    }
    if ($name -eq 'floor') {
        $r = [Math]::Floor($x)
        $v = Check-Finite $r
        return $v
    }
    if ($name -eq 'ceil') {
        $r = [Math]::Ceiling($x)
        $v = Check-Finite $r
        return $v
    }
    if ($name -eq 'round') {
        if ($x -ge 0.0) {
            $r = [Math]::Floor($x + 0.5)
        } else {
            $r = [Math]::Ceiling($x - 0.5)
        }
        $v = Check-Finite $r
        return $v
    }

    Fail "syntax"
}

# ---------------------------------------------------------------------------
# Parser
# ---------------------------------------------------------------------------

function Parse-Add {
    $value = Parse-Mul
    while ($true) {
        $tok = $script:Tokens[$script:Pos]
        if ($tok.Kind -eq 'OP' -and ($tok.Value -eq '+' -or $tok.Value -eq '-')) {
            $op = $tok.Value
            $script:Pos = $script:Pos + 1
            $rhs = Parse-Mul
            if ($op -eq '+') {
                $value = Check-Finite ($value + $rhs)
            } else {
                $value = Check-Finite ($value - $rhs)
            }
        } else {
            break
        }
    }
    return $value
}

function Parse-Mul {
    $value = Parse-Unary
    while ($true) {
        $tok = $script:Tokens[$script:Pos]
        if ($tok.Kind -eq 'OP' -and ($tok.Value -eq '*' -or $tok.Value -eq '/')) {
            $op = $tok.Value
            $script:Pos = $script:Pos + 1
            $rhs = Parse-Unary
            if ($op -eq '*') {
                $value = Check-Finite ($value * $rhs)
            } else {
                if ($rhs -eq 0.0) { Fail "division by zero" }
                $value = Check-Finite ($value / $rhs)
            }
        } elseif ($tok.Kind -eq 'IDENT' -and $tok.Value -eq 'mod') {
            $script:Pos = $script:Pos + 1
            $rhs = Parse-Unary
            if ($rhs -eq 0.0) { Fail "division by zero" }
            $r = $value % $rhs
            if ([double]::IsNaN($r)) { Fail "domain" }
            $value = Check-Finite $r
        } elseif ($tok.Kind -eq 'LPAREN' -or ($tok.Kind -eq 'IDENT' -and $tok.Value -ne 'mod')) {
            # Implicit multiplication
            $rhs = Parse-Unary
            $value = Check-Finite ($value * $rhs)
        } else {
            break
        }
    }
    return $value
}

function Parse-Unary {
    $tok = $script:Tokens[$script:Pos]
    if ($tok.Kind -eq 'OP' -and ($tok.Value -eq '+' -or $tok.Value -eq '-')) {
        $op = $tok.Value
        $script:Pos = $script:Pos + 1
        $value = Parse-Unary
        if ($op -eq '-') {
            $v = Check-Finite (-$value)
            return $v
        }
        return $value
    }
    return Parse-Power
}

function Parse-Power {
    $base = Parse-Postfix
    $tok = $script:Tokens[$script:Pos]
    if ($tok.Kind -eq 'OP' -and $tok.Value -eq '^') {
        $script:Pos = $script:Pos + 1
        $exp = Parse-Unary
        $v = Invoke-Power $base $exp
        return $v
    }
    return $base
}

function Parse-Postfix {
    $value = Parse-Primary
    while ($true) {
        $tok = $script:Tokens[$script:Pos]
        if ($tok.Kind -eq 'BANG') {
            $script:Pos = $script:Pos + 1
            $value = Invoke-Factorial $value
        } elseif ($tok.Kind -eq 'PERCENT') {
            $script:Pos = $script:Pos + 1
            $value = Check-Finite ($value / 100.0)
        } else {
            break
        }
    }
    return $value
}

function Parse-Primary {
    $tok = $script:Tokens[$script:Pos]

    if ($tok.Kind -eq 'NUMBER') {
        $script:Pos = $script:Pos + 1
        $parsed = 0.0
        try {
            $parsed = [double]::Parse($tok.Value, $script:FloatStyle, $script:Invariant)
        } catch [System.OverflowException] {
            Fail "overflow"
        } catch {
            Fail "syntax"
        }
        $v = Check-Finite $parsed
        return $v
    }

    if ($tok.Kind -eq 'LPAREN') {
        $script:Pos = $script:Pos + 1
        $value = Parse-Add
        $close = $script:Tokens[$script:Pos]
        if ($close.Kind -ne 'RPAREN') { Fail "syntax" }
        $script:Pos = $script:Pos + 1
        return $value
    }

    if ($tok.Kind -eq 'IDENT') {
        $name = $tok.Value
        if ($name -ceq 'ans') {
            $script:Pos = $script:Pos + 1
            $v = Check-Finite ([double]$script:Ans)
            return $v
        }
        if ($name -ceq 'pi') {
            $script:Pos = $script:Pos + 1
            return [Math]::PI
        }
        if ($name -ceq 'e') {
            $script:Pos = $script:Pos + 1
            return [Math]::E
        }
        if ($name -ceq 'tau') {
            $script:Pos = $script:Pos + 1
            return (2.0 * [Math]::PI)
        }
        if ($name -ceq 'phi') {
            $script:Pos = $script:Pos + 1
            return ((1.0 + [Math]::Sqrt(5.0)) / 2.0)
        }
        if ($script:FunctionNames -ccontains $name) {
            $script:Pos = $script:Pos + 1
            $open = $script:Tokens[$script:Pos]
            if ($open.Kind -ne 'LPAREN') { Fail "syntax" }
            $script:Pos = $script:Pos + 1
            $arg = Parse-Add
            $close = $script:Tokens[$script:Pos]
            if ($close.Kind -ne 'RPAREN') { Fail "syntax" }
            $script:Pos = $script:Pos + 1
            $v = Invoke-Function $name $arg
            return $v
        }
        Fail "syntax"
    }

    Fail "syntax"
}

function Invoke-Evaluate([string]$expr, [double]$ans, [bool]$deg) {
    $script:Ans = $ans
    $script:Deg = $deg
    Get-Tokens $expr
    $script:Pos = 0
    $first = $script:Tokens[0]
    if ($first.Kind -eq 'EOF') { Fail "syntax" }
    $value = Parse-Add
    $last = $script:Tokens[$script:Pos]
    if ($last.Kind -ne 'EOF') { Fail "syntax" }
    $v = Check-Finite $value
    return $v
}

# ---------------------------------------------------------------------------
# Formatting / CLI
# ---------------------------------------------------------------------------

function Format-Number([double]$value) {
    if ($value -eq 0.0) { return "0" }
    return $value.ToString("G17", $script:Invariant)
}

function Convert-AnsValue([string]$text) {
    $val = 0.0
    try {
        $val = [double]::Parse($text, $script:FloatStyle, $script:Invariant)
    } catch {
        Fail "syntax"
    }
    if ([double]::IsNaN($val) -or [double]::IsInfinity($val)) {
        Fail "overflow"
    }
    return $val
}

function Invoke-StdinMode([bool]$deg, [double]$ans) {
    while ($true) {
        $line = [Console]::In.ReadLine()
        if ($null -eq $line) { break }
        $line = $line.Trim()
        if ($line -eq '') { break }

        if ($line.StartsWith('#')) {
            $body = $line.Substring(1).Trim()
            $parts = @($body -split '\s+')
            $directive = $parts[0].ToLowerInvariant()
            if ($directive -eq 'deg') {
                $deg = $true
            } elseif ($directive -eq 'rad') {
                $deg = $false
            } elseif ($directive -eq 'ans' -and $parts.Length -ge 2) {
                try {
                    $ans = Convert-AnsValue $parts[1]
                } catch {
                    # Ignore invalid #ans directives.
                }
            }
            continue
        }

        try {
            $result = Invoke-Evaluate $line $ans $deg
            $ans = $result
            [Console]::Out.WriteLine((Format-Number $result))
        } catch {
            $kind = Get-ErrorKind $_
            [Console]::Out.WriteLine(("Error: " + $kind))
        }
        [Console]::Out.Flush()
    }
    return 0
}

# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

$deg = $false
$ans = 0.0
$positional = New-Object System.Collections.ArrayList
$showHelp = $false

$rawArgs = @($args)
$i = 0
while ($i -lt $rawArgs.Count) {
    $arg = [string]$rawArgs[$i]
    if ($arg -eq '--deg') {
        $deg = $true
    } elseif ($arg -eq '--rad') {
        $deg = $false
    } elseif ($arg -eq '--ans') {
        if (($i + 1) -ge $rawArgs.Count) {
            [Console]::Error.WriteLine("Error: syntax")
            exit 1
        }
        $i = $i + 1
        try {
            $ans = Convert-AnsValue ([string]$rawArgs[$i])
        } catch {
            $kind = Get-ErrorKind $_
            [Console]::Error.WriteLine(("Error: " + $kind))
            exit 1
        }
    } elseif ($arg -eq '--help' -or $arg -eq '-h') {
        $showHelp = $true
    } else {
        [void]$positional.Add($arg)
    }
    $i = $i + 1
}

if ($showHelp -and $positional.Count -eq 0) {
    [Console]::Out.WriteLine('Usage: calc.ps1 [--deg] [--ans N] "<expr>"')
    exit 0
}

if ($positional.Count -eq 0) {
    $code = Invoke-StdinMode $deg $ans
    exit $code
}

$expr = [string]::Join(' ', $positional.ToArray())
try {
    $result = Invoke-Evaluate $expr $ans $deg
} catch {
    $kind = Get-ErrorKind $_
    [Console]::Error.WriteLine(("Error: " + $kind))
    exit 1
}

[Console]::Out.WriteLine((Format-Number $result))
exit 0
