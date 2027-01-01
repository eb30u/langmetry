# Per-process Windows PATH launcher for original calculator manifests (no manifest/meta changes).
# Profiles: nushell, ring, umka (project .tools interpreters) and bash (Git Bash + Git usr/bin for awk,
# isolated to the Bash child process only). Never mutates global/user/machine env or the caller's PATH.
# Fails closed on wrong/unexpected executables, verifies child ambient PATH resolution via a probe
# process that inherits the exact launched PATH, and preserves child exit status.

[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [ValidateSet('nushell', 'ring', 'umka', 'bash')]
    [string]$Slug,

    [string]$RepoRoot = "",

    [string]$GitRoot = "",

    [string[]]$ExtraArgs = @(),

    [switch]$CheckOnly,

    [switch]$AsJson
)

$ErrorActionPreference = "Stop"

function Write-FailAndExit([string]$Message) {
    [Console]::Error.WriteLine("Error: " + $Message)
    exit 1
}

function ConvertTo-NativeQuotedArg([string]$s) {
    if ($null -eq $s) { return '""' }
    if ($s.Length -gt 0 -and $s.IndexOfAny([char[]]@(' ', "`t", '"')) -lt 0) { return $s }
    $sb = New-Object System.Text.StringBuilder
    [void]$sb.Append('"')
    $slashes = 0
    foreach ($ch in $s.ToCharArray()) {
        if ($ch -eq '\') {
            $slashes++
        } elseif ($ch -eq '"') {
            [void]$sb.Append(('\' * ($slashes * 2 + 1)))
            [void]$sb.Append('"')
            $slashes = 0
        } else {
            if ($slashes -gt 0) { [void]$sb.Append(('\' * $slashes)); $slashes = 0 }
            [void]$sb.Append($ch)
        }
    }
    if ($slashes -gt 0) { [void]$sb.Append(('\' * ($slashes * 2))) }
    [void]$sb.Append('"')
    return $sb.ToString()
}

function ConvertTo-NativeArgString([string[]]$ArgsList) {
    return (@($ArgsList | ForEach-Object { ConvertTo-NativeQuotedArg ([string]$_) }) -join ' ')
}

function Get-NormalizedFullPath([string]$PathValue) {
    return [System.IO.Path]::GetFullPath($PathValue).TrimEnd([System.IO.Path]::DirectorySeparatorChar)
}

function Assert-ValidPeExe([string]$ExePath, [string]$Label) {
    if (-not [System.IO.File]::Exists($ExePath)) {
        Write-FailAndExit "$Label executable not found: $ExePath"
    }
    try {
        $fi = New-Object System.IO.FileInfo($ExePath)
        if ($fi.Length -le 0) { Write-FailAndExit "$Label executable is empty: $ExePath" }
        $fs = [System.IO.File]::OpenRead($ExePath)
        try {
            $b0 = $fs.ReadByte()
            $b1 = $fs.ReadByte()
        } finally {
            $fs.Dispose()
        }
        if ($b0 -ne 0x4D -or $b1 -ne 0x5A) {
            Write-FailAndExit "$Label executable is not a valid PE binary (missing MZ header): $ExePath"
        }
    } catch {
        Write-FailAndExit "Cannot inspect $Label executable safely ($ExePath): $($_.Exception.Message)"
    }
}

function Resolve-OnPathString([string]$Token, [string]$PathString) {
    if ($Token -match '[\\/]') {
        $direct = Get-NormalizedFullPath $Token
        if ([System.IO.File]::Exists($direct)) { return $direct }
        return $null
    }
    $names = @($Token)
    if (-not $Token.EndsWith('.exe', [System.StringComparison]::OrdinalIgnoreCase)) {
        $names = @("$Token.exe", "$Token.com", "$Token.bat", "$Token.cmd")
    }
    foreach ($dir in ($PathString -split ';')) {
        $d = $dir.Trim().Trim('"')
        if (-not $d) { continue }
        foreach ($n in $names) {
            $candidate = Join-Path $d $n
            if ([System.IO.File]::Exists($candidate)) {
                try {
                    $fi = New-Object System.IO.FileInfo($candidate)
                    if ($fi.Length -gt 0) { return (Get-NormalizedFullPath $candidate) }
                } catch { continue }
            }
        }
    }
    return $null
}

# 1. Repo root and original manifest run command
if (-not $RepoRoot) {
    $RepoRoot = Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
}
$RepoRoot = Get-NormalizedFullPath $RepoRoot
$metaPath = Join-Path $RepoRoot ("implementations\" + $Slug + "\meta.json")
if (-not [System.IO.File]::Exists($metaPath)) { Write-FailAndExit "Original manifest not found: $metaPath" }
$meta = Get-Content -LiteralPath $metaPath -Raw | ConvertFrom-Json
if ($meta.slug -ne $Slug -or $null -eq $meta.run -or $meta.run.Count -lt 1) {
    Write-FailAndExit "Unexpected original manifest run metadata for $Slug"
}
$baseArgv = @($meta.run[0] | ForEach-Object { [string]$_ })
if ($baseArgv.Count -lt 2) { Write-FailAndExit "Original run[0] unexpectedly short for $Slug" }
$expectedRunToken = @{ nushell = 'nu'; ring = 'ring'; umka = 'umka'; bash = 'bash' }[$Slug]
if ($baseArgv[0] -ne $expectedRunToken) {
    Write-FailAndExit "Original run[0] token '$($baseArgv[0])' is not expected '$expectedRunToken'; refusing non-original manifest"
}

# 2. Profile-specific PATH prefix (Bash Git dirs isolated ONLY for bash)
$prefixDirs = @()
$expectedPaths = @{}
$childProbeTokens = @{}
if ($Slug -in @('nushell', 'ring', 'umka')) {
    $relDir = @{
        nushell = '.tools\v35\nushell'
        ring    = '.tools\v35\ring\ring\bin'
        umka    = '.tools\v35\umka-lang\umka_2.0_windows_msvc'
    }[$Slug]
    $exeName = @{ nushell = 'nu.exe'; ring = 'ring.exe'; umka = 'umka.exe' }[$Slug]
    $prefixDirs = @((Get-NormalizedFullPath (Join-Path $RepoRoot $relDir)))
    $expectedExe = Get-NormalizedFullPath (Join-Path $prefixDirs[0] $exeName)
    $expectedPaths['tool'] = $expectedExe
    $childProbeTokens['tool'] = $expectedRunToken
} else {
    $candRoots = @()
    if ($GitRoot) { $candRoots += $GitRoot }
    foreach ($k in @('ProgramFiles', 'ProgramFiles(x86)')) {
        $v = [Environment]::GetEnvironmentVariable($k)
        if ($v -and ($candRoots -notcontains $v)) { $candRoots += $v }
    }
    $sr = [Environment]::GetEnvironmentVariable('SystemRoot')
    if ($sr) {
        $drv = [System.IO.Path]::GetPathRoot($sr)
        if ($drv -and ($candRoots -notcontains $drv)) { $candRoots += $drv }
        $pfFallback = Join-Path $drv 'Program Files'
        if ($candRoots -notcontains $pfFallback) { $candRoots += $pfFallback }
    }
    $chosenGit = $null
    foreach ($cr in $candRoots) {
        if (-not $cr) { continue }
        $gb = Join-Path $cr 'Git\usr\bin\bash.exe'
        if ($GitRoot -and $cr -eq $GitRoot) {
            # Explicit -GitRoot: accept root containing usr/bin/bash.exe directly or under Git/
            if ([System.IO.File]::Exists((Join-Path $cr 'usr\bin\bash.exe'))) { $chosenGit = (Get-NormalizedFullPath $cr); break }
            if ([System.IO.File]::Exists($gb)) { $chosenGit = (Get-NormalizedFullPath (Join-Path $cr 'Git')); break }
        } elseif ([System.IO.File]::Exists($gb)) {
            $chosenGit = (Get-NormalizedFullPath (Join-Path $cr 'Git')); break
        } elseif ([System.IO.File]::Exists((Join-Path $cr 'usr\bin\bash.exe'))) {
            $chosenGit = (Get-NormalizedFullPath $cr); break
        }
    }
    if (-not $chosenGit) {
        if ($GitRoot) { Write-FailAndExit "Explicit -GitRoot does not contain usr/bin/bash.exe: $GitRoot" }
        Write-FailAndExit "Git Bash usr/bin/bash.exe not found in standard Git for Windows locations"
    }
    $usrBin = Get-NormalizedFullPath (Join-Path $chosenGit 'usr\bin')
    $binDir = Get-NormalizedFullPath (Join-Path $chosenGit 'bin')
    if (-not [System.IO.File]::Exists((Join-Path $usrBin 'bash.exe'))) { Write-FailAndExit "Git usr/bin/bash.exe missing in $chosenGit" }
    if (-not [System.IO.File]::Exists((Join-Path $usrBin 'awk.exe'))) { Write-FailAndExit "Git usr/bin/awk.exe missing in $chosenGit" }
    $prefixDirs = @($usrBin)
    if ([System.IO.Directory]::Exists($binDir)) { $prefixDirs += $binDir }
    $expectedPaths['bash'] = Get-NormalizedFullPath (Join-Path $usrBin 'bash.exe')
    $expectedPaths['awk'] = Get-NormalizedFullPath (Join-Path $usrBin 'awk.exe')
    $childProbeTokens['bash'] = 'bash'
    $childProbeTokens['awk'] = 'awk'
}

# Compose launched PATH string WITHOUT modifying $env:Path in this process.
$incomingParts = @()
if ($env:Path) { $incomingParts = @($env:Path -split ';' | Where-Object { $_.Trim().Length -gt 0 }) }
$pathValue = (@($prefixDirs) + $incomingParts -join ';')

# 3. Pure deterministic resolution on $pathValue must match expected exact trusted executable
$pureResolved = @{}
foreach ($key in @($expectedPaths.Keys)) {
    $tok = $childProbeTokens[$key]
    $pureResolved[$key] = Resolve-OnPathString -Token $tok -PathString $pathValue
    if (-not $pureResolved[$key]) {
        Write-FailAndExit "Pure PATH resolution found no executable for $key ($tok)"
    }
    if ((Get-NormalizedFullPath $pureResolved[$key]).ToLowerInvariant() -ne (Get-NormalizedFullPath $expectedPaths[$key]).ToLowerInvariant()) {
        Write-FailAndExit "Wrong executable resolved for ${key}: got $($pureResolved[$key]), expected $($expectedPaths[$key]) (failing closed)"
    }
    Assert-ValidPeExe -ExePath $pureResolved[$key] -Label $key
}
if ($Slug -eq 'bash') {
    $bpLow = $expectedPaths['bash'].ToLowerInvariant().Replace('/', '\')
    foreach ($bad in @('\system32\', '\syswow64\', '\windowsapps\')) {
        if ($bpLow.Contains($bad)) { Write-FailAndExit "Bash resolved to forbidden WSL launcher path: $($expectedPaths['bash'])" }
    }
}

# 4. Verify ACTUAL ambient PATH resolution inside a launched child probe process inheriting $pathValue
$pyCmd = Get-Command py.exe -ErrorAction SilentlyContinue
if (-not $pyCmd) { Write-FailAndExit "py.exe launcher not found for child ambient verification probe" }
$pyExe = $pyCmd.Source

$probePy = @'
import base64, json, os, shutil, sys
items = json.loads(base64.b64decode(sys.argv[1]).decode('utf-8'))
resolved = {}
for k, tok in items.items():
    w = shutil.which(tok, path=os.environ.get('PATH', ''))
    resolved[k] = os.path.abspath(w) if w else None
print('PROBE_JSON=' + json.dumps({'resolved': resolved, 'path': os.environ.get('PATH', '')}))
'@
$b64Tokens = [Convert]::ToBase64String([System.Text.Encoding]::UTF8.GetBytes(($childProbeTokens | ConvertTo-Json -Compress)))
$probeArgs = ConvertTo-NativeArgString -ArgsList @('-3.12', '-B', '-X', 'utf8', '-c', $probePy, $b64Tokens)

$psiProbe = New-Object System.Diagnostics.ProcessStartInfo
$psiProbe.FileName = $pyExe
$psiProbe.Arguments = $probeArgs
$psiProbe.WorkingDirectory = Join-Path $RepoRoot ("implementations\" + $Slug)
$psiProbe.UseShellExecute = $false
$psiProbe.CreateNoWindow = $true
$psiProbe.RedirectStandardOutput = $true
$psiProbe.RedirectStandardError = $true
$psiProbe.EnvironmentVariables['PATH'] = $pathValue

$pProbe = New-Object System.Diagnostics.Process
$pProbe.StartInfo = $psiProbe
try {
    [void]$pProbe.Start()
    $probeOut = $pProbe.StandardOutput.ReadToEnd()
    $probeErr = $pProbe.StandardError.ReadToEnd()
    if (-not $pProbe.WaitForExit(15000)) {
        try { $pProbe.Kill() } catch {}
        Write-FailAndExit "Child ambient PATH verification probe timed out"
    }
    if ($pProbe.ExitCode -ne 0) {
        Write-FailAndExit "Child ambient PATH probe failed rc=$($pProbe.ExitCode): $probeErr"
    }
} finally {
    $pProbe.Dispose()
}

$jsonLine = ($probeOut -split "`n" | Where-Object { $_.StartsWith('PROBE_JSON=') } | Select-Object -First 1)
if (-not $jsonLine) { Write-FailAndExit "Child ambient PATH probe emitted no JSON result: $probeOut $probeErr" }
$probeData = ($jsonLine.Substring('PROBE_JSON='.Length).Trim() | ConvertFrom-Json)
if (($probeData.path -ne $pathValue)) { Write-FailAndExit "Child ambient PATH differs from computed launched PATH" }
foreach ($key in @($expectedPaths.Keys)) {
    $childResolved = $probeData.resolved.$key
    if (-not $childResolved) { Write-FailAndExit "Child ambient PATH could not resolve $key" }
    if ((Get-NormalizedFullPath ([string]$childResolved)).ToLowerInvariant() -ne (Get-NormalizedFullPath $expectedPaths[$key]).ToLowerInvariant()) {
        Write-FailAndExit "Child ambient PATH resolved wrong executable for ${key}: $childResolved vs $($expectedPaths[$key])"
    }
}

if ($CheckOnly) {
    $result = [ordered]@{
        ok = $true
        slug = $Slug
        path = $pathValue
        resolved = $expectedPaths
        child_ambient_verified = $true
        profile_kind = $(if ($Slug -eq 'bash') { 'git-bash-bash-only' } else { 'project-tool-dir' })
    }
    if ($AsJson) {
        [Console]::Out.WriteLine(($result | ConvertTo-Json -Depth 4 -Compress))
    } else {
        Write-Output ([pscustomobject]$result)
    }
    return
}

# 5. Launch original run command with verified executable, child ambient PATH and exact argv tail.
$tailArgs = @()
if ($baseArgv.Count -gt 1) { $tailArgs += $baseArgv[1..($baseArgv.Count - 1)] }
if ($ExtraArgs) { $tailArgs += @($ExtraArgs) }
$argString = ConvertTo-NativeArgString -ArgsList $tailArgs

$targetExe = if ($Slug -eq 'bash') { $expectedPaths['bash'] } else { $expectedPaths['tool'] }
$psiRun = New-Object System.Diagnostics.ProcessStartInfo
$psiRun.FileName = $targetExe
$psiRun.Arguments = $argString
$psiRun.WorkingDirectory = Join-Path $RepoRoot ("implementations\" + $Slug)
$psiRun.UseShellExecute = $false
$psiRun.EnvironmentVariables['PATH'] = $pathValue

$pRun = New-Object System.Diagnostics.Process
$pRun.StartInfo = $psiRun
try {
    if (-not $pRun.Start()) { Write-FailAndExit "Failed to start target process for $Slug" }
    $pRun.WaitForExit()
    $code = $pRun.ExitCode
} finally {
    $pRun.Dispose()
}
$global:LASTEXITCODE = $code
exit $code
