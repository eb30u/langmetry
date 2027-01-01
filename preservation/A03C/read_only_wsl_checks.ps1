# A03C private verified & hardened copy of work/v36/A03B/evidence/read_only_wsl_checks.ps1
# (A03B original left byte-unchanged; sha256 provenance recorded in A03C evidence.)
#
# Private changes vs A03B original:
# - All outputs (result JSON, refusal JSON, IO capture files) strictly confined under
#   .\work\v36\A03C (lexical + resolved containment enforced; refuses -OutDir outside).
# - RAM gate: Ubuntu Stopped (cold boot) always requires >= 3.2 GiB free RAM before any
#   `wsl.exe -d Ubuntu` call; Ubuntu already Running requires >= max(1.8, MinFreeRamGiB) GiB
#   (safely above 1.5 GiB floor). Refuses with exit 2 and writes refusal JSON under A03C with
#   ZERO `-d Ubuntu` invocations on refusal. Never polls for RAM to rise.
# - Uses single bounded .NET ProcessStartInfo runner (ReadToEndAsync before WaitForExit,
#   private closed stdin pipe, CreateNoWindow=true); on timeout kills only the wsl.exe client
#   process tree via taskkill /PID /T /F - NEVER `wsl --terminate` / `--shutdown` (VM not terminated).
# - Every Linux call is `wsl.exe -d Ubuntu --exec <absolute-direct-ELF>` with strict binary guard
#   (no bash/sh/dash/zsh, no shell `-c`, no /usr/bin/ldd shell script). No calculators, builds,
#   installs, network commands, probes, or timing/duration values recorded.
# - -DryRunGateOnly tests RAM gate & containment offline with 0 wsl.exe invocations of any kind.

param(
    [double]$MinFreeRamGiB = 3.2,
    [double]$MinRunningFreeRamGiB = 1.8,
    [string]$OutDir = ".\work\v36\A03C\evidence\wsl_readonly",
    [string]$RepoDriveWsl = "/mnt/d/ExampleProject",
    [switch]$DryRunGateOnly,
    [double]$SimulatedFreeRamGiB = -1,
    [string]$SimulatedUbuntuState = "Stopped"
)

$ErrorActionPreference = "Stop"
$A03CRootAbs = [System.IO.Path]::GetFullPath(".\work\v36\A03C")
$OutFull = [System.IO.Path]::GetFullPath($OutDir)
$A03CPrefix = $A03CRootAbs + [System.IO.Path]::DirectorySeparatorChar
if (-not $OutFull.StartsWith($A03CPrefix, [StringComparison]::OrdinalIgnoreCase)) {
    throw "Refusing OutDir outside strict work/v36/A03C subtree: $OutFull"
}
$tmpDir = Join-Path $OutFull "tmp_io"
New-Item -ItemType Directory -Force -Path $tmpDir | Out-Null

function ConvertTo-WinArgLine([string[]]$ArgsList) {
    $parts = foreach ($a in $ArgsList) {
        $s = [string]$a
        if ($s.Length -eq 0) { '""'; continue }
        if ($s -notmatch '[\s"]') { $s; continue }
        $sb = New-Object System.Text.StringBuilder
        [void]$sb.Append('"')
        $bs = 0
        foreach ($ch in $s.ToCharArray()) {
            if ($ch -eq '\') { $bs++; continue }
            if ($ch -eq '"') {
                [void]$sb.Append(('\' * (2 * $bs)) + '\"')
                $bs = 0
            } else {
                if ($bs -gt 0) { [void]$sb.Append(('\' * $bs)); $bs = 0 }
                [void]$sb.Append($ch)
            }
        }
        if ($bs -gt 0) { [void]$sb.Append(('\' * (2 * $bs))) }
        [void]$sb.Append('"')
        $sb.ToString()
    }
    ($parts -join ' ')
}

$script:WslExe = (Get-Command wsl.exe -ErrorAction Stop).Source
if (-not $script:WslExe) { $script:WslExe = "C:\Windows\System32\wsl.exe" }

function Invoke-BoundedProcess {
    param([string]$ExePath, [string[]]$ArgList, [int]$TimeoutSeconds = 60, [string]$Stem = "proc")
    $outFile = Join-Path $tmpDir ($Stem + ".stdout.txt")
    $errFile = Join-Path $tmpDir ($Stem + ".stderr.txt")
    $inFile = Join-Path $tmpDir "empty_stdin.bin"
    if (-not (Test-Path -LiteralPath $inFile)) { [IO.File]::WriteAllBytes($inFile, [byte[]]@()) }

    # Use PowerShell native call via file redirection with timeout through a helper? Use verified .NET with ReadToEndAsync:
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $ExePath
    $psi.Arguments = ConvertTo-WinArgLine $ArgList
    $psi.UseShellExecute = $false
    $psi.CreateNoWindow = $true
    $psi.RedirectStandardInput = $true
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $p = New-Object System.Diagnostics.Process
    $p.StartInfo = $psi
    [void]$p.Start()
    $outTask = $p.StandardOutput.ReadToEndAsync()
    $errTask = $p.StandardError.ReadToEndAsync()
    $p.StandardInput.Close()
    $exited = $p.WaitForExit([int]($TimeoutSeconds * 1000))
    $timedOut = $false
    if (-not $exited) {
        $timedOut = $true
        # Kill ONLY this client process tree (never WSL VM termination commands).
        try { & taskkill.exe /PID $p.Id /T /F 2>&1 | Out-Null } catch {}
        try { if (-not $p.HasExited) { $p.Kill() } } catch {}
        $p.WaitForExit(10000) | Out-Null
    }
    $outStr = ""
    $errStr = ""
    try { $outStr = $outTask.Result } catch { $outStr = "<stdout read error>" }
    try { $errStr = $errTask.Result } catch { $errStr = "<stderr read error>" }
    $rc = -1
    try { $rc = [int]$p.ExitCode } catch { $rc = -1 }
    [IO.File]::WriteAllText($outFile, $outStr)
    [IO.File]::WriteAllText($errFile, $errStr)
    return @{ rc = $rc; timed_out = $timedOut; stdout = ($outStr -replace [char]0, ""); stderr = ($errStr -replace [char]0, ""); stdout_file = $outFile; stderr_file = $errFile }
}

function Invoke-MgmtListVerbose {
    if ($DryRunGateOnly) { return @{ ok = $true; text = ""; skipped_dry_run = $true } }
    $r = Invoke-BoundedProcess -ExePath $script:WslExe -ArgList @("--list", "--verbose") -TimeoutSeconds 30 -Stem "mgmt_list_verbose"
    return @{ ok = ($r.rc -eq 0 -and -not $r.timed_out); text = $r.stdout; rc = $r.rc }
}

function Get-UbuntuStateFromListText([string]$Txt) {
    if ($Txt -match '(?im)^\s*\*?\s*Ubuntu\s+Running\s+2') { return "Running" }
    if ($Txt -match '(?im)^\s*\*?\s*Ubuntu\s+Stopped\s+2') { return "Stopped" }
    if ($Txt -match '(?im)Ubuntu\s+Running') { return "Running" }
    if ($Txt -match '(?im)Ubuntu\s+Stopped') { return "Stopped" }
    return "unknown"
}

function Get-A03BCheckList([string]$Root) {
    $ovUsr = "$Root/.tools/v35/linux/usr"
    $ovLib = "$ovUsr/lib/x86_64-linux-gnu"
    $ovIverilog = "$Root/.tools/v35/iverilog/xt"
    $list = New-Object System.Collections.Generic.List[object]
    $add = { param($label, $argv) $list.Add([pscustomobject]@{ label = $label; argv = $argv }) }
    & $add "uname" @("/usr/bin/uname", "-srm")
    & $add "os_release" @("/usr/bin/cat", "/etc/os-release")
    & $add "mount_tmp_and_mnt_d" @("/usr/bin/df", "-h", "/tmp", "/mnt/d")
    & $add "tmp_free_bytes" @("/usr/bin/df", "--output=avail", "/tmp")
    & $add "dpkg_core_libs" @(
        "/usr/bin/dpkg-query", "-W", "-f=`${Package}|`${Status}|`${Version}`n",
        "libx11-6", "libquadmath0", "libglib2.0-0t64", "libglib2.0-0", "libglib2.0-dev",
        "libreadline8t64", "libreadline8", "libstdc++6", "libtinfo6", "binutils", "gcc", "pkg-config", "pkgconf"
    )
    & $add "dpkg_lua_and_pike_optional" @(
        "/usr/bin/dpkg-query", "-W", "-f=`${Package}|`${Status}|`${Version}`n",
        "lua5.4", "lua5.3", "lua5.1", "lua-argparse", "lua-filesystem", "lua-lpeg",
        "libnettle8t64", "libhogweed6t64", "libnsl2", "bsdextrautils", "procps"
    )
    & $add "ld_linux_valac_all_overlay" @("/usr/bin/env", "LD_LIBRARY_PATH=${ovLib}:${ovLib}/vala-0.56", "/lib64/ld-linux-x86-64.so.2", "--list", "$ovUsr/bin/valac-0.56")
    & $add "ld_linux_fish_overlay_lib" @("/usr/bin/env", "LD_LIBRARY_PATH=${ovLib}", "/lib64/ld-linux-x86-64.so.2", "--list", "$ovUsr/bin/fish")
    & $add "ld_linux_iconx" @("/lib64/ld-linux-x86-64.so.2", "--list", "$ovUsr/bin/iconx")
    & $add "ld_linux_icont" @("/lib64/ld-linux-x86-64.so.2", "--list", "$ovUsr/bin/icont")
    & $add "ld_linux_ocamlopt" @("/lib64/ld-linux-x86-64.so.2", "--list", "$ovUsr/bin/ocamlopt.opt")
    & $add "ld_linux_a68g" @("/lib64/ld-linux-x86-64.so.2", "--list", "$ovUsr/bin/a68g")
    & $add "ld_linux_vvp" @("/usr/bin/env", "LD_LIBRARY_PATH=$ovIverilog/usr/lib/x86_64-linux-gnu", "/lib64/ld-linux-x86-64.so.2", "--list", "$ovIverilog/usr/bin/vvp")
    & $add "ld_linux_iverilog_ivl" @("/usr/bin/env", "LD_LIBRARY_PATH=$ovIverilog/usr/lib/x86_64-linux-gnu", "/lib64/ld-linux-x86-64.so.2", "--list", "$ovIverilog/usr/lib/x86_64-linux-gnu/ivl/ivl")
    & $add "ld_linux_pkgconf" @("/usr/bin/env", "LD_LIBRARY_PATH=${ovLib}", "/lib64/ld-linux-x86-64.so.2", "--list", "$ovUsr/bin/pkgconf")
    & $add "overlay_dev_symlinks_ls_l" @("/usr/bin/ls", "-l",
        "$ovUsr/lib/x86_64-linux-gnu/libglib-2.0.so", "$ovUsr/lib/x86_64-linux-gnu/libgobject-2.0.so",
        "$ovUsr/lib/gcc/x86_64-linux-gnu/13/libobjc.so", "$ovUsr/bin/ocamlopt", "$ovUsr/bin/valac", "$ovUsr/bin/gm2-13", "$ovUsr/bin/pkgconf")
    & $add "ubuntu_tool_paths_ls_l" @("/usr/bin/ls", "-l",
        "/usr/bin/cc", "/usr/bin/gcc", "/usr/bin/as", "/usr/bin/ld", "/usr/bin/ar", "/usr/bin/nm",
        "/usr/bin/pkg-config", "/usr/bin/pkgconf", "/usr/bin/bash", "/usr/bin/python3",
        "/usr/bin/lua", "/usr/bin/lua5.4", "/usr/bin/timeout",
        "/lib/x86_64-linux-gnu/libX11.so.6", "/lib/x86_64-linux-gnu/libquadmath.so.0",
        "/lib/x86_64-linux-gnu/libglib-2.0.so.0", "/lib/x86_64-linux-gnu/libgobject-2.0.so.0",
        "/usr/lib/x86_64-linux-gnu/libglib-2.0.so", "/usr/lib/x86_64-linux-gnu/libgobject-2.0.so")
    & $add "overlay_overlay_paths_check" @("/usr/bin/ls", "-d",
        "$ovUsr/lib/ocaml", "$ovUsr/share/vala-0.56/vapi", "$ovUsr/share/fish",
        "$Root/.tools/v35/iverilog/xt/usr/lib/x86_64-linux-gnu/ivl")
    return $list
}

# Evaluate RAM gate before ANY -d Ubuntu call.
$freeGiB = $SimulatedFreeRamGiB
$ubuntuState = $SimulatedUbuntuState
if (-not $DryRunGateOnly) {
    $os = Get-CimInstance Win32_OperatingSystem
    $freeGiB = [math]::Round($os.FreePhysicalMemory / 1MB, 2)
    $mgmt = Invoke-MgmtListVerbose
    if (-not $mgmt.ok) {
        $refusal = [ordered]@{ ok = $false; gate = "management_query_failed_or_timeout"; wsl_exec_calls = 0; free_ram_gib = $freeGiB; ubuntu_state = "unknown" }
        $refusal | ConvertTo-Json -Depth 4 | Set-Content -Path (Join-Path $OutFull "wsl_readonly_refused.json") -Encoding UTF8
        exit 2
    }
    $ubuntuState = Get-UbuntuStateFromListText $mgmt.text
}
$effMin = if ($ubuntuState -eq "Stopped") { $MinFreeRamGiB } elseif ($ubuntuState -eq "Running") { $MinRunningFreeRamGiB } else { 99.0 }
if ($freeGiB -lt $effMin) {
    $refusal = [ordered]@{
        ok = $false; gate = "ram_gate_refused_no_boot_no_poll"; wsl_exec_calls = 0
        free_ram_gib = $freeGiB; effective_min_ram_gib = $effMin; ubuntu_state = $ubuntuState
        dry_run_gate_only = [bool]$DryRunGateOnly
        note = "Zero -d Ubuntu invocations; VM not started and not terminated; no polling performed."
    }
    $refusal | ConvertTo-Json -Depth 4 | Set-Content -Path (Join-Path $OutFull "wsl_readonly_refused.json") -Encoding UTF8
    Write-Output ("REFUSED_RAM_GATE: free RAM " + $freeGiB + " GiB < effective min " + $effMin + " GiB (Ubuntu=" + $ubuntuState + "); zero -d Ubuntu calls.")
    exit 2
}
if ($DryRunGateOnly) {
    $okOut = [ordered]@{ ok = $true; dry_run_would_allow = $true; wsl_exec_calls = 0; free_ram_gib = $freeGiB; effective_min_ram_gib = $effMin; ubuntu_state = $ubuntuState }
    $okOut | ConvertTo-Json -Depth 4 | Set-Content -Path (Join-Path $OutFull "wsl_readonly_dryrun_allow.json") -Encoding UTF8
    Write-Output "DRY_RUN_GATE_WOULD_ALLOW (0 wsl.exe invocations)"
    exit 0
}

# Real read-only direct-ELF checks (only reached if RAM gate passed; A03C did NOT reach this path).
$checks = Get-A03BCheckList $RepoDriveWsl
$results = New-Object System.Collections.Generic.List[object]
$seq = 0
foreach ($c in $checks) {
    $seq++
    $bin = $c.argv[0]
    if (-not $bin.StartsWith("/")) { throw "Linux binary must be absolute path: $bin" }
    if ($bin -match '(?i)(bash|/sh|sh|dash|zsh)$') { throw "Shell binary forbidden: $bin" }
    if ($c.argv -contains "-c") { throw "Shell -c flag forbidden in read-only checks" }
    if ($bin -eq "/usr/bin/ldd") { throw "/usr/bin/ldd shell script forbidden; use /lib64 loader --list" }
    $wslArgs = @("-d", "Ubuntu", "--exec") + $c.argv
    $r = Invoke-BoundedProcess -ExePath $script:WslExe -ArgList $wslArgs -TimeoutSeconds 60 -Stem ("check_" + $seq)
    $results.Add([ordered]@{
        seq = $seq; label = $c.label; wsl_argv = @("wsl.exe") + $wslArgs; rc = $r.rc; timed_out = $r.timed_out; output = $r.stdout; stderr = $r.stderr
    }) | Out-Null
    if ($r.timed_out) {
        $report = [ordered]@{ mission = "A03C-readonly-precheck"; ok = $false; fail_stop = "timeout_on_client_process"; free_ram_gib_before = $freeGiB; ubuntu_state_before = $ubuntuState; checks = $results; note_no_vm_termination = "Only wsl.exe client process killed on timeout; VM never terminated." }
        $report | ConvertTo-Json -Depth 6 | Set-Content -Path (Join-Path $OutFull "wsl_readonly_checks_result.json") -Encoding UTF8
        exit 4
    }
}
$stateAfterMgmt = Invoke-MgmtListVerbose
$osAfter = Get-CimInstance Win32_OperatingSystem
$report = [ordered]@{
    mission = "A03C-readonly-precheck-from-A03B-script"
    origin_script = "work/v36/A03B/evidence/read_only_wsl_checks.ps1 (A03B original byte-unchanged)"
    ok = $true
    free_ram_gib_before = $freeGiB
    free_ram_gib_after = [math]::Round($osAfter.FreePhysicalMemory / 1MB, 2)
    ubuntu_state_before = $ubuntuState
    wsl_list_verbose_after = $stateAfterMgmt.text
    timing_values_recorded = $false
    note_no_vm_termination = "Ubuntu intentionally left running (termination forbidden by mission)."
    checks = $results
}
$report | ConvertTo-Json -Depth 6 | Set-Content -Path (Join-Path $OutFull "wsl_readonly_checks_result.json") -Encoding UTF8
Write-Output ("Wrote read-only results under A03C: " + (Join-Path $OutFull "wsl_readonly_checks_result.json"))
exit 0
