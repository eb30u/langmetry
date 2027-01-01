# Runs calc.exe against a set of expressions and checks the output.

$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot

if (-not (Test-Path '.\calc.exe')) { & .\build.ps1 }

$cases = @(
    @{ In = '2+3';                         Out = '5' }
    @{ In = '10-4*2';                      Out = '2' }
    @{ In = '(1+2)*3';                     Out = '9' }
    @{ In = '100/7';                       Out = '14' }
    @{ In = '-7/2';                        Out = '-3' }
    @{ In = '-5 + 10';                     Out = '5' }
    @{ In = '-(3+4)';                      Out = '-7' }
    @{ In = '2*(3+4)-5/2';                 Out = '12' }
    @{ In = '--5';                         Out = '5' }
    @{ In = '+7';                          Out = '7' }
    @{ In = '  8 * ( 2 + 3 ) ';            Out = '40' }
    @{ In = '9223372036854775807';         Out = '9223372036854775807' }
    @{ In = '-9223372036854775808';        Out = '-9223372036854775808' }
    @{ In = '(-9223372036854775808)/1';    Out = '-9223372036854775808' }
    @{ In = '9223372036854775807+1';       Out = 'Error: overflow' }
    @{ In = '(-9223372036854775808)/-1';   Out = 'Error: overflow' }
    @{ In = '-(-9223372036854775808)';     Out = 'Error: overflow' }
    @{ In = '9223372036854775808';         Out = 'Error: overflow' }
    @{ In = '1/0';                         Out = 'Error: division by zero' }
    @{ In = '1+';                          Out = 'Error: syntax' }
    @{ In = 'abc';                         Out = 'Error: syntax' }
    @{ In = '(1+2';                        Out = 'Error: syntax' }
    @{ In = '2 3';                         Out = 'Error: syntax' }
)

$failed = 0
foreach ($c in $cases) {
    $out = (($c.In + "`r`n") | .\calc.exe) -join "`n"
    # Output is "> <result>" per line, ending with a bare "> " prompt.
    $got = (($out -replace '> ', '') -replace "`r", '').Trim()
    if ($got -ne $c.Out) {
        Write-Host "FAIL: '$($c.In)' -> got '$got', expected '$($c.Out)'"
        $failed++
    }
}

# An empty line must exit cleanly with code 0.
$out = ("2+2`r`n`r`n5+5`r`n" | .\calc.exe) -join "`n"
if ((($out -replace '> ', '') -replace "`r", '').Trim() -ne '4') {
    Write-Host "FAIL: empty line did not stop evaluation (got '$out')"
    $failed++
}
if ($LASTEXITCODE -ne 0) {
    Write-Host "FAIL: exit code $LASTEXITCODE"
    $failed++
}

if ($failed -eq 0) {
    Write-Host "All $($cases.Count + 2) checks passed."
} else {
    Write-Host "$failed check(s) failed."
    exit 1
}
