# Thin launcher for calc.wren.
#
# wren-cli 0.4 has no script-level API for writing stderr or choosing the
# process exit status (runtime errors exit 70). This wrapper runs calc.wren
# and translates its internal single-shot error marker into stderr plus exit
# code 1. It also terminates stdin with blank lines so calc.wren stops before
# a wren-cli 0.4 EOF readLine edge case.

$ErrorActionPreference = 'Stop'

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$wrenScript = Join-Path $scriptDir 'calc.wren'
$arguments = @($args)

# Decide whether an expression argument is present (otherwise stdin mode).
$hasExpression = $false
$index = 0
while ($index -lt $arguments.Count) {
  $arg = [string]$arguments[$index]
  if ($arg -ieq '--deg' -or $arg -ieq '--rad') {
    $index += 1
  } elseif ($arg -ieq '--help' -or $arg -ieq '-h') {
    $hasExpression = $true
    break
  } elseif ($arg -ieq '--ans') {
    if ($index + 1 -ge $arguments.Count) {
      $hasExpression = $true
      break
    }
    [double]$parsedAns = 0.0
    $ansText = [string]$arguments[$index + 1]
    if (-not [double]::TryParse($ansText,
        [System.Globalization.NumberStyles]::Float,
        [System.Globalization.CultureInfo]::InvariantCulture,
        [ref]$parsedAns)) {
      $hasExpression = $true
      break
    }
    $index += 2
  } else {
    $hasExpression = $true
    break
  }
}

if (-not $hasExpression) {
  $stdinText = [Console]::In.ReadToEnd()
  ($stdinText + "`n`n") | & wren_cli $wrenScript --__wrapped @arguments
  exit $LASTEXITCODE
}

# Collect positional arguments to detect an explicit empty expression, which
# Windows PowerShell 5.1 would otherwise drop when invoking a native command.
$positional = @()
$index = 0
while ($index -lt $arguments.Count) {
  $arg = [string]$arguments[$index]
  if ($arg -ieq '--deg' -or $arg -ieq '--rad' -or $arg -ieq '--help' -or $arg -ieq '-h') {
    $index += 1
  } elseif ($arg -ieq '--ans') {
    $index += 2
  } else {
    $positional += $arg
    $index += 1
  }
}
if ($positional.Count -gt 0 -and (($positional -join ' ') -eq '')) {
  [Console]::Error.WriteLine('Error: syntax')
  exit 1
}

$output = & wren_cli $wrenScript --__wrapped @arguments
$code = $LASTEXITCODE

if ($code -ne 0) {
  if ($null -ne $output) {
    $output | ForEach-Object { Write-Output $_ }
  }
  exit $code
}

if ($output -is [array]) {
  $first = [string]$output[0]
} elseif ($null -ne $output) {
  $first = [string]$output
} else {
  $first = ''
}

if ($first.StartsWith('#ERR#')) {
  [Console]::Error.WriteLine($first.Substring(5))
  exit 1
}

if ($null -ne $output) {
  $output | ForEach-Object { Write-Output $_ }
}
exit 0
