#Requires -Version 5.1
<#
.SYNOPSIS
  A03C prepared portable isolated B02 five interpreted acceptance harness
  (forth, newlisp, rexx, nickle, pike - A03B priority order).

  PREPARED AND OFFLINE MOCK-TESTED ONLY BY A03C - NOT EXECUTED AGAINST REAL WSL BY A03C.
  Requires -ExecuteLiveSlot in a future owner-authorized exclusive slot after RAM gate.
  Uses PowerShell only on Windows side; inside WSL invokes only explicit
  `wsl.exe -d Ubuntu [--cd <ext4>] --exec <absolute ELF binary>` (direct ELF binaries:
  /usr/bin/python3, /usr/bin/env, /usr/bin/timeout - never bash/sh/sh -c, never default distro).
  Uses A03B's exact shim templates verbatim from per_id_plans.json (private ext4 /tmp fixtures
  with POSIX sh shebang files written by Python os.chmod - harness itself never calls a shell).
  Original meta.json and source_files byte-exact and hash-matched to registry pre-run;
  original production policy sha256 verified (7381c300...); Windows outer wsl.exe child env
  filtered by original policy env_allowlist/env_denylist (no monkeypatch).
  Distinct Linux cohort environment_id = 'linux-x86_64/wsl2'. Never measures or records timings.
#>
param(
    [switch]$LibraryOnly,
    [switch]$ExecuteLiveSlot,
    [string]$OutDir = ".\work\v36\A03C\prepared_live_runs\prepared_default",
    [string]$RunToken = "b02five_default",
    [double]$MinFreeRamGiB = 3.2
)

$ErrorActionPreference = "Stop"
$script:RepoRoot = "."
$script:PolicyExpectedSha = "7381c30060b9bed79f7f0bffdee737038cb818c416d12aff6ff7f5389de588aa"
$script:VerifyExpectedSha = "1f7742f95e4a80d0156f5f6bc50f91b4fcb5f96c239b1e04b2520e476d0d7898"
$script:B02Order = @("forth", "newlisp", "rexx", "nickle", "pike")
$script:B02ExpectedCounts = @{ forth = 1159; newlisp = 1159; rexx = 1159; nickle = 1160; pike = 1160 }

$SetupPy = @'
import base64, hashlib, json, os, sys
payload_path, dest = sys.argv[1], sys.argv[2]
assert dest.startswith("/tmp/a03c_b02_"), "dest must be under /tmp/a03c_b02_"
dest_real = os.path.realpath(dest)
with open(payload_path, "rb") as fh:
    payload = json.loads(fh.read().decode("utf-8"))
for entry in payload["files"]:
    rel = entry["rel"]
    assert not os.path.isabs(rel) and ".." not in rel.split("/"), "bad rel path"
    target = os.path.realpath(os.path.join(dest_real, rel))
    assert target.startswith(dest_real + os.sep), "containment escape"
    data = base64.b64decode(entry["b64"])
    assert hashlib.sha256(data).hexdigest() == entry["sha256"], "sha mismatch for " + rel
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target, "wb") as out:
        out.write(data)
    if entry.get("mode") == "0755":
        os.chmod(target, 0o755)
os.makedirs(os.path.join(dest_real, "tmp_private"), exist_ok=True)
print("SETUP_OK " + str(len(payload["files"])))
'@

$ExportPy = @'
import base64, hashlib, json, os, sys
root, slug = sys.argv[1], sys.argv[2]
ev = os.path.join(root, "work", "v35", "evidence", slug)
dirs = [d for d in os.listdir(ev) if os.path.isfile(os.path.join(ev, d, "results.json")) and os.path.isfile(os.path.join(ev, d, "calls.json"))]
if len(dirs) != 1:
    sys.stderr.write("expected exactly 1 evidence dir, got " + str(len(dirs)) + "\n")
    sys.exit(2)
d = os.path.join(ev, dirs[0])
rb = open(os.path.join(d, "results.json"), "rb").read()
cb = open(os.path.join(d, "calls.json"), "rb").read()
print(json.dumps({"results_b64": base64.b64encode(rb).decode("ascii"), "calls_b64": base64.b64encode(cb).decode("ascii"), "results_sha256": hashlib.sha256(rb).hexdigest(), "calls_sha256": hashlib.sha256(cb).hexdigest()}))
'@

$CleanupPy = @'
import shutil, sys
p = sys.argv[1]
assert p.startswith("/tmp/a03c_b02_"), "refusing non-a03c_b02 cleanup path"
shutil.rmtree(p, ignore_errors=True)
print("CLEANED")
'@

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

function Get-Sha256Hex([string]$Path) {
    (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant()
}

function Get-Sha256OfBytes([byte[]]$Bytes) {
    $sha = [System.Security.Cryptography.SHA256]::Create()
    try {
        $h = $sha.ComputeHash($Bytes)
        ([System.BitConverter]::ToString($h)).Replace('-', '').ToLowerInvariant()
    } finally {
        $sha.Dispose()
    }
}

function Assert-StrictChild([string]$Candidate, [string]$Root) {
    $cFull = [System.IO.Path]::GetFullPath($Candidate)
    $rFull = [System.IO.Path]::GetFullPath($Root)
    $prefix = $rFull + [System.IO.Path]::DirectorySeparatorChar
    if ($cFull -eq $rFull -or -not $cFull.StartsWith($prefix, [StringComparison]::OrdinalIgnoreCase)) {
        throw "Refusing path outside strict subtree ($rFull): $cFull"
    }
    if (Test-Path -LiteralPath $cFull) {
        $item = Get-Item -LiteralPath $cFull -Force
        $resolved = $item.FullName
        if (-not $resolved.StartsWith($prefix, [StringComparison]::OrdinalIgnoreCase)) {
            throw "Resolved path escapes strict subtree: $resolved"
        }
    }
    return $cFull
}

function Get-PolicyFilteredEnv([string]$PolicyPath) {
    $sha = Get-Sha256Hex $PolicyPath
    if ($sha -ne $script:PolicyExpectedSha) {
        throw "POLICY_HASH_MISMATCH: $sha != $($script:PolicyExpectedSha) - refusing policy bypass."
    }
    $pol = Get-Content -LiteralPath $PolicyPath -Raw -Encoding UTF8 | ConvertFrom-Json
    $allow = @{}
    foreach ($a in $pol.env_allowlist) { $allow[[string]$a.ToLowerInvariant()] = $true }
    $deny = @($pol.env_denylist | ForEach-Object { [string]$_ })
    $out = @{}
    foreach ($entry in [Environment]::GetEnvironmentVariables().GetEnumerator()) {
        $k = [string]$entry.Key
        $kl = $k.ToLowerInvariant()
        if (-not $allow.ContainsKey($kl)) { continue }
        $denied = $false
        foreach ($pat in $deny) {
            if ($k -like $pat) { $denied = $true; break }
        }
        if (-not $denied) { $out[$k] = [string]$entry.Value }
    }
    $out["DOTNET_CLI_TELEMETRY_OPTOUT"] = "1"
    $out["DOTNET_NOLOGO"] = "1"
    return $out
}

function Invoke-BoundedProcessReal {
    param([string]$ExePath, [string[]]$ArgList, [int]$TimeoutSeconds, [hashtable]$EnvHashtable, [string]$IoDir, [string]$Stem)
    New-Item -ItemType Directory -Force -Path $IoDir | Out-Null
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $ExePath
    $psi.Arguments = ConvertTo-WinArgLine $ArgList
    $psi.UseShellExecute = $false
    $psi.CreateNoWindow = $true
    $psi.RedirectStandardInput = $true
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.EnvironmentVariables.Clear()
    foreach ($k in $EnvHashtable.Keys) { $psi.EnvironmentVariables[$k] = $EnvHashtable[$k] }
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
        # Kills only this client process tree (never WSL --terminate/--shutdown).
        try { & taskkill.exe /PID $p.Id /T /F 2>&1 | Out-Null } catch {}
        try { if (-not $p.HasExited) { $p.Kill() } } catch {}
        $p.WaitForExit(10000) | Out-Null
    }
    $outStr = ""; $errStr = ""
    try { $outStr = $outTask.Result } catch { $outStr = "<stdout read error>" }
    try { $errStr = $errTask.Result } catch { $errStr = "<stderr read error>" }
    $rc = -1
    try { $rc = [int]$p.ExitCode } catch { $rc = -1 }
    $of = Join-Path $IoDir ($Stem + ".stdout.txt")
    $ef = Join-Path $IoDir ($Stem + ".stderr.txt")
    [IO.File]::WriteAllText($of, $outStr, (New-Object System.Text.UTF8Encoding($false)))
    [IO.File]::WriteAllText($ef, $errStr, (New-Object System.Text.UTF8Encoding($false)))
    return @{ rc = $rc; timed_out = $timedOut; stdout_text = ($outStr -replace [char]0, ""); stderr_text = ($errStr -replace [char]0, ""); stdout_file = $of; stderr_file = $ef }
}

function Invoke-WslDirectElf {
    param([string[]]$LinuxArgv, [string]$CdLinux = "", [string]$Label = "exec", [int]$TimeoutSeconds = 120)
    # Hard contract: explicit distro Ubuntu, direct absolute ELF binary (or /usr/bin/env ELF wrapper), never shell.
    if ($LinuxArgv.Count -lt 1) { throw "Empty LinuxArgv" }
    $first = $LinuxArgv[0]
    if (-not $first.StartsWith("/")) { throw "First Linux binary must be absolute ELF path: $first" }
    if ($first -match '(?i)(bash|(^|/)sh|dash|zsh)$') { throw "Shell binary invocation forbidden: $first" }
    if ($first -eq "/usr/bin/ldd") { throw "Shell-script ldd forbidden" }
    if ($LinuxArgv -contains "-c" -and $first -ne "/usr/bin/python3") { throw "-c token outside direct python3 -c forbidden" }
    foreach ($a in $LinuxArgv) {
        if ($a -eq "--terminate" -or $a -eq "--shutdown" -or $a -eq "--manage") { throw "WSL management/termination flag forbidden: $a" }
    }
    $wslArgs = @("-d", "Ubuntu")
    if ($CdLinux) {
        if (-not $CdLinux.StartsWith("/tmp/")) { throw "--cd target must be under Linux /tmp (never /mnt shared drive): $CdLinux" }
        $wslArgs += @("--cd", $CdLinux)
    }
    $wslArgs += @("--exec") + $LinuxArgv
    return @{ wsl_args = $wslArgs; label = $Label; timeout_seconds = $TimeoutSeconds }
}

function Convert-WinToWslMount([string]$WinPath) {
    $full = [System.IO.Path]::GetFullPath($WinPath)
    $drive = $full.Substring(0, 1).ToLowerInvariant()
    $rest = $full.Substring(2).TrimStart('\') -replace '\\', '/'
    return "/mnt/$drive/$rest"
}

function Get-DefaultDistroFromListText([string]$Txt) {
    foreach ($line in ($Txt -split "`r?`n")) {
        $t = $line.Trim()
        if ($t.StartsWith("*")) {
            $clean = ($t -replace '^\*\s*', '').Trim()
            return ($clean -split '\s+')[0]
        }
    }
    return "unknown"
}

function Get-A03BPlanData {
    $p = Get-Content -LiteralPath ".\work\v36\A03B\evidence\per_id_plans.json" -Raw -Encoding UTF8 | ConvertFrom-Json
    $b02 = $p.b02_five_interpreted_clean_acceptance_prerequisites
    $smokeDigest = (Get-Content -LiteralPath ".\work\v36\A03B\evidence\prior_evidence_digest.json" -Raw -Encoding UTF8 | ConvertFrom-Json).A03_summary_raw.b02_elf5_verified_wsl_recipes
    return @{ b02 = $b02; smoke_facts = $smokeDigest; source_plan_sha256 = Get-Sha256Hex ".\work\v36\A03B\evidence\per_id_plans.json" }
}

function New-SlugPayload {
    param([string]$Slug, [object]$PlanData, [object]$RegEntry)
    $mPath = Join-Path $script:RepoRoot ("implementations\" + $Slug + "\meta.json")
    $metaSha = Get-Sha256Hex $mPath
    if ($metaSha -ne $RegEntry.meta_sha256 -or $metaSha -ne $PlanData.b02.per_id_facts_and_verified_recipes.$Slug.registry_meta_sha256) {
        throw "META_HASH_DRIFT $Slug live meta $metaSha != registry/A03B - refusing modified source bytes."
    }
    $meta = Get-Content -LiteralPath $mPath -Raw -Encoding UTF8 | ConvertFrom-Json
    $files = New-Object System.Collections.Generic.List[object]
    $addFile = {
        param([string]$Rel, [string]$AbsPath, [string]$Mode)
        $bytes = [IO.File]::ReadAllBytes($AbsPath)
        $files.Add([pscustomobject]@{
            rel = $Rel; b64 = [Convert]::ToBase64String($bytes); sha256 = Get-Sha256OfBytes $bytes; mode = $Mode
        })
    }
    & $addFile ("implementations\" + $Slug + "\meta.json" -replace '\\', '/') $mPath "0644"
    foreach ($sf in $meta.source_files) {
        $sp = Join-Path (Join-Path $script:RepoRoot ("implementations\" + $Slug)) $sf
        $sh = Get-Sha256Hex $sp
        if ($RegEntry.sources.$sf -ne $sh) { throw "SOURCE_HASH_DRIFT $Slug/$sf $sh != registry" }
        & $addFile ("implementations/" + $Slug + "/" + ($sf -replace '\\', '/')) $sp "0644"
    }
    $verifyPath = Join-Path $script:RepoRoot "tests\verify_v35.py"
    if ((Get-Sha256Hex $verifyPath) -ne $script:VerifyExpectedSha) { throw "verify_v35.py hash drift - refusing non-verbatim verify." }
    & $addFile "tests/verify_v35.py" $verifyPath "0644"
    & $addFile "tests/random_cases.py" (Join-Path $script:RepoRoot "tests\random_cases.py") "0644"
    foreach ($vf in (Get-ChildItem -LiteralPath (Join-Path $script:RepoRoot "tests\vectors") -Filter "*.json" -File | Sort-Object Name)) {
        & $addFile ("tests/vectors/" + $vf.Name) $vf.FullName "0644"
    }
    foreach ($rel in @("benchmarks/__init__.py", "benchmarks/runner/__init__.py", "benchmarks/runner/reference.py")) {
        & $addFile $rel (Join-Path $script:RepoRoot ($rel -replace '/', '\')) "0644"
    }
    # Shim from A03B verbatim template - key MUST equal m.run[0][0] (original command name).
    $shimName = [string]$meta.run[0][0]
    $tpls = $PlanData.b02.shim_recipe_templates_ext4_sh
    if ($tpls.PSObject.Properties.Name -notcontains $shimName) { throw "No A03B shim template for $shimName" }
    $tplText = [string]$tpls.$shimName
    if ($tplText -notmatch '^\#\!/bin/sh\nexec /usr/bin/env ') { throw "Unexpected A03B shim template format for $shimName" }
    if ($tplText -notmatch '"\$@"') { throw "A03B shim template missing literal `"`$@`"" }
    if ($shimName -eq "regina" -and $tplText -notmatch 'regina "\$@"') { throw "regina shim must not duplicate -a" }
    $shimBytes = [System.Text.Encoding]::UTF8.GetBytes(($tplText -replace "`r`n", "`n"))
    $files.Add([pscustomobject]@{
        rel = "bin/$shimName"; b64 = [Convert]::ToBase64String($shimBytes); sha256 = Get-Sha256OfBytes $shimBytes; mode = "0755"
    })

    return [pscustomobject]@{
        slug = $Slug
        files = $files
        shim_name = $shimName
        run0_tail = @($meta.run[0][1..($meta.run[0].Count - 1)])
        meta_sha256 = $metaSha
    }
}

function Write-Utf8JsonNoBom([string]$Path, [object]$Obj, [int]$Depth = 10) {
    $parent = Split-Path -Parent $Path
    if ($parent -and -not (Test-Path -LiteralPath $parent)) { New-Item -ItemType Directory -Force -Path $parent | Out-Null }
    $json = $Obj | ConvertTo-Json -Depth $Depth
    [IO.File]::WriteAllText($Path, $json, (New-Object System.Text.UTF8Encoding($false)))
}

function Invoke-B02FiveAcceptanceCore {
    param(
        [object]$PlanData,
        [object]$RegistryData,
        [string]$OutDir,
        [string]$RunToken,
        [scriptblock]$Executor,
        [scriptblock]$ManagementQuery,
        [double]$HostFreeRamGiB,
        [double]$MinFreeRamGiB = 3.2,
        [double]$MinRunningFreeRamGiB = 2.0
    )
    $OutFull = Assert-StrictChild $OutDir (Join-Path $script:RepoRoot "work\v36")
    if ($RunToken -notmatch '^[A-Za-z0-9_]+$') { throw "RunToken must match ^[A-Za-z0-9_]+$" }
    $summaryPath = Join-Path $OutFull "summary.json"
    if (Test-Path -LiteralPath $summaryPath) { throw "Refusing overwrite of existing summary.json at $OutFull" }
    New-Item -ItemType Directory -Force -Path (Join-Path $OutFull "payloads") | Out-Null

    $script:execCallCount = 0
    $execLabels = New-Object System.Collections.Generic.List[string]

    $callExec = {
        param($WslArgs, $Label, $TimeoutSeconds, $EnvHash)
        $script:execCallCount++
        $execLabels.Add($Label)
        $res = & $Executor $WslArgs $Label $TimeoutSeconds $EnvHash $OutFull
        return $res
    }

    # Snapshot frozen work/v35 and registry on Windows host (read-only hash checks).
    $regPath = Join-Path $script:RepoRoot "registry\correctness-v35.json"
    $regShaBefore = Get-Sha256Hex $regPath
    $policyPath = Join-Path $script:RepoRoot "runtimes\policy.json"
    $policyShaBefore = Get-Sha256Hex $policyPath
    if ($policyShaBefore -ne $script:PolicyExpectedSha) {
        return [pscustomobject]@{ ok = $false; stage = "policy_hash_mismatch"; wsl_exec_calls = 0; policy_sha256 = $policyShaBefore }
    }
    $policyEnv = Get-PolicyFilteredEnv $policyPath
    $hostTmp = Join-Path $OutFull "host_isolated_temp"
    New-Item -ItemType Directory -Force -Path $hostTmp | Out-Null
    $policyEnv["TEMP"] = $hostTmp
    $policyEnv["TMP"] = $hostTmp

    $w35Before = @{}
    foreach ($s in $script:B02Order) {
        $d = Join-Path $script:RepoRoot ("work\v35\evidence\" + $s)
        $map = @{}
        if (Test-Path -LiteralPath $d) {
            foreach ($f in (Get-ChildItem -LiteralPath $d -Recurse -File)) { $map[$f.FullName] = Get-Sha256Hex $f.FullName }
        }
        $w35Before[$s] = $map
    }

    $summary = [ordered]@{
        ok = $false; complete = $false; stage = "ram_gate"
        mode = "wsl2_ubuntu_b02_five_prepared_harness_isolated_ext4"
        environment_id = "linux-x86_64/wsl2"; target_id = "linux-x86_64"; environment = "wsl2"
        execution_method_detail = "wsl2_ubuntu_ext4_tmp_private_path_shims"
        distinct_from = "windows-x86_64/native"
        slugs_order = $script:B02Order; sequential = $true; fail_stop = $true; retries = 0
        policy_sha256 = $policyShaBefore; policy_monkeypatch_used = $false
        timing_values_recorded = $false; engine_measure_called = $false; timing_authorized = $false
        host_free_ram_gib = $HostFreeRamGiB
        wsl_exec_calls = 0; per_slug = [ordered]@{}; aborted_remaining_slugs = @()
        a03b_plan_sha256 = $PlanData.source_plan_sha256
    }

    # RAM & Ubuntu state gate BEFORE any -d Ubuntu executor call (management query only, never poll).
    $mgmtBefore = & $ManagementQuery
    if (-not $mgmtBefore.ok) {
        $summary.stage = "management_query_failed"; $summary.complete = $true; $summary.reason = "management query failed/timeout - no boot attempted"
        Write-Utf8JsonNoBom $summaryPath ([pscustomobject]$summary)
        return [pscustomobject]$summary
    }
    $ubuntuState = "unknown"
    if ($mgmtBefore.text -match '(?im)^\s*\*?\s*Ubuntu\s+Running\s+2') { $ubuntuState = "Running" }
    elseif ($mgmtBefore.text -match '(?im)^\s*\*?\s*Ubuntu\s+Stopped\s+2') { $ubuntuState = "Stopped" }
    elseif ($mgmtBefore.text -match '(?im)Ubuntu\s+Running') { $ubuntuState = "Running" }
    elseif ($mgmtBefore.text -match '(?im)Ubuntu\s+Stopped') { $ubuntuState = "Stopped" }
    $defaultBefore = Get-DefaultDistroFromListText $mgmtBefore.text
    $summary["ubuntu_state_before"] = $ubuntuState
    $summary["default_distro_before"] = $defaultBefore
    $effMin = if ($ubuntuState -eq "Stopped") { $MinFreeRamGiB } elseif ($ubuntuState -eq "Running") { $MinRunningFreeRamGiB } else { 99.0 }
    if ($HostFreeRamGiB -lt $effMin -or $ubuntuState -eq "unknown") {
        $summary.stage = "ram_gate"
        $summary["ram_gate_refused"] = $true
        $summary["effective_min_ram_gib"] = $effMin
        $summary["wsl_exec_calls"] = $script:execCallCount
        $summary["reason"] = "Ubuntu=" + $ubuntuState + " free RAM " + $HostFreeRamGiB + " GiB < effective min " + $effMin + " GiB - NO -d Ubuntu call made, NO boot, NO poll."
        $summary.complete = $true
        Write-Utf8JsonNoBom $summaryPath ([pscustomobject]$summary)
        return [pscustomobject]$summary
    }
    $summary["effective_min_ram_gib"] = $effMin

    # Preflight provenance hashes for all 5 BEFORE first -d Ubuntu call (pure Windows file reads).
    foreach ($s in $script:B02Order) {
        $re = $RegistryData.PSObject.Properties[$s].Value
        $fact = $PlanData.b02.per_id_facts_and_verified_recipes.$s
        if ([int]$re.tests -ne $script:B02ExpectedCounts[$s] -or [int]$fact.registry_tests -ne [int]$re.tests) {
            throw "Registry/A03B test count mismatch for ${s}: reg=$($re.tests) plan=$($fact.registry_tests)"
        }
        if ($re.transcript_sha256 -ne $fact.registry_transcript_sha256) { throw "Transcript hash plan mismatch for $s" }
    }

    # Preflight os-release + uname (direct ELFs via /usr/bin/python3 single call, no shell) after RAM gate.
    $envInfoPy = 'import platform; print(platform.release()); print(open("/etc/os-release").read())'
    $envInfoArgs = (Invoke-WslDirectElf -LinuxArgv @('/usr/bin/python3', '-B', '-c', $envInfoPy) -Label "preflight_env_info" -TimeoutSeconds 30).wsl_args
    $rInfo = & $callExec $envInfoArgs "preflight_env_info" 30 $policyEnv
    $kernelRelease = ""
    $ubuntuVersion = "24.04"
    if ($rInfo.rc -eq 0 -and -not $rInfo.timed_out) {
        $lines = @($rInfo.stdout_text -split "`r?`n" | Where-Object { $_.Trim() -ne "" })
        if ($lines.Count -ge 1) { $kernelRelease = $lines[0].Trim() }
        if ($rInfo.stdout_text -match 'VERSION_ID="?([0-9.]+)"?') { $ubuntuVersion = $Matches[1] }
    }
    $summary["ubuntu_version_id"] = $ubuntuVersion
    $summary["kernel_release"] = $kernelRelease
    $summary["stage"] = "sequential_acceptance"

    $aborted = $false
    $remainingAll = @($script:B02Order)
    for ($i = 0; $i -lt $script:B02Order.Count; $i++) {
        $slug = $script:B02Order[$i]
        if ($aborted) { break }
        $re = $RegistryData.PSObject.Properties[$slug].Value
        $row = [ordered]@{ slug = $slug; ok = $false; expected_tests = [int]$re.tests; expected_transcript_sha256 = $re.transcript_sha256 }
        $payload = New-SlugPayload -Slug $slug -PlanData $PlanData -RegEntry $re
        $payloadPathWin = Join-Path $OutFull ("payloads\" + $slug + ".json")
        Write-Utf8JsonNoBom $payloadPathWin $payload 8
        $payloadPathLinux = Convert-WinToWslMount $payloadPathWin
        $ext4Root = "/tmp/a03c_b02_" + $RunToken + "/" + $slug
        $shimName = $payload.shim_name

        # 1. Fixture setup on Linux ext4 via direct /usr/bin/python3 ELF (no shell; /mnt/d payload read-only).
        $sArgs = (Invoke-WslDirectElf -LinuxArgv @('/usr/bin/python3', '-B', '-c', $SetupPy, $payloadPathLinux, $ext4Root) -Label "setup_$slug" -TimeoutSeconds 120).wsl_args
        $rs = & $callExec $sArgs "setup_$slug" 120 $policyEnv
        if ($rs.rc -ne 0 -or $rs.timed_out -or ($rs.stdout_text -notmatch 'SETUP_OK')) {
            $row["fail_stage"] = "fixture_setup"; $row["runner_rc"] = $rs.rc; $row["stderr_tail"] = $rs.stderr_text; $row["stdout_tail"] = $rs.stdout_text
            $summary["per_slug"][$slug] = [pscustomobject]$row
            $summary["aborted_remaining_slugs"] = @($script:B02Order[($i + 1)..($script:B02Order.Count - 1)])
            $summary["wsl_exec_calls"] = $script:execCallCount
            $summary["stage"] = "fail_stop_setup"; $summary["complete"] = $true
            Write-Utf8JsonNoBom $summaryPath ([pscustomobject]$summary)
            return [pscustomobject]$summary
        }

        # 2. Preflight smoke via shim (basic numeric 14 with tolerance + error channel 'Error: division by zero').
        $runTail = @($payload.run0_tail)
        $smokeEnvPrefix = @('/usr/bin/env', "PATH=$ext4Root/bin:/usr/bin:/bin", "HOME=$ext4Root/tmp_private", "TMPDIR=$ext4Root/tmp_private", '/usr/bin/timeout', '-k', '5', '30', "$ext4Root/bin/$shimName")
        $basicLinux = $smokeEnvPrefix + $runTail + @('2+3*4')
        $rb1 = & $callExec ((Invoke-WslDirectElf -LinuxArgv $basicLinux -Label "smoke_basic_$slug" -TimeoutSeconds 45).wsl_args) "smoke_basic_$slug" 45 $policyEnv
        $basicOk = $false
        if ($rb1.rc -eq 0 -and -not $rb1.timed_out) {
            $olines = @($rb1.stdout_text -split "`r?`n" | Where-Object { $_.Trim() -ne "" })
            if ($olines.Count -ge 1) {
                try {
                    $val = [double]::Parse($olines[-1].Trim(), [System.Globalization.CultureInfo]::InvariantCulture)
                    if ([math]::Abs($val - 14.0) -le 1e-9) { $basicOk = $true }
                } catch {}
            }
        }
        $errLinux = $smokeEnvPrefix + $runTail + @('1/0')
        $rb2 = & $callExec ((Invoke-WslDirectElf -LinuxArgv $errLinux -Label "smoke_err_$slug" -TimeoutSeconds 45).wsl_args) "smoke_err_$slug" 45 $policyEnv
        $errOk = ($rb2.rc -eq 1 -and -not $rb2.timed_out -and $rb2.stderr_text.Contains('Error: division by zero'))
        $row["smoke_basic_ok"] = $basicOk; $row["smoke_error_ok"] = $errOk
        if (-not ($basicOk -and $errOk)) {
            $row["fail_stage"] = "smoke"
            $row["smoke_basic"] = @{ rc = $rb1.rc; stdout = $rb1.stdout_text; stderr = $rb1.stderr_text }
            $row["smoke_err"] = @{ rc = $rb2.rc; stdout = $rb2.stdout_text; stderr = $rb2.stderr_text }
            $summary["per_slug"][$slug] = [pscustomobject]$row
            $rem = @(); for ($j = $i + 1; $j -lt $script:B02Order.Count; $j++) { $rem += $script:B02Order[$j] }
            $summary["aborted_remaining_slugs"] = $rem
            $summary["wsl_exec_calls"] = $script:execCallCount
            $summary["stage"] = "fail_stop_smoke"; $summary["complete"] = $true
            Write-Utf8JsonNoBom $summaryPath ([pscustomobject]$summary)
            return [pscustomobject]$summary
        }

        # 3. Verbatim tests/verify_v35.py on Linux /usr/bin/python3 (PATH excludes /mnt/c Windows interop).
        $vLinux = @('/usr/bin/env', "PATH=$ext4Root/bin:/usr/bin:/bin", "HOME=$ext4Root/tmp_private", "TMPDIR=$ext4Root/tmp_private", '/usr/bin/timeout', '-k', '5', '900', '/usr/bin/python3', '-B', 'tests/verify_v35.py', $slug)
        $vWsl = (Invoke-WslDirectElf -LinuxArgv $vLinux -CdLinux $ext4Root -Label "verify_$slug" -TimeoutSeconds 960).wsl_args
        $rv = & $callExec $vWsl "verify_$slug" 960 $policyEnv
        $row["verify_runner_rc"] = $rv.rc; $row["verify_timed_out"] = $rv.timed_out
        $row["verify_stdout_tail"] = $rv.stdout_text; $row["verify_stderr_tail"] = $rv.stderr_text

        # 4. Export results.json and calls.json via direct python3 to stdout (no writes to /mnt/d by Linux).
        $eWsl = (Invoke-WslDirectElf -LinuxArgv @('/usr/bin/python3', '-B', '-c', $ExportPy, $ext4Root, $slug) -Label "export_$slug" -TimeoutSeconds 60).wsl_args
        $rexp = & $callExec $eWsl "export_$slug" 60 $policyEnv
        $expObj = $null
        if ($rexp.rc -eq 0 -and -not $rexp.timed_out) {
            try { $expObj = $rexp.stdout_text.Trim() | ConvertFrom-Json } catch { $expObj = $null }
        }

        $allPass = ($rv.rc -eq 0 -and -not $rv.timed_out -and $null -ne $expObj)
        if ($null -ne $expObj) {
            $rBytes = [Convert]::FromBase64String([string]$expObj.results_b64)
            $cBytes = [Convert]::FromBase64String([string]$expObj.calls_b64)
            $rSha = Get-Sha256OfBytes $rBytes
            $cSha = Get-Sha256OfBytes $cBytes
            $rFile = Join-Path $OutFull ("results_" + $slug + ".json")
            $cFile = Join-Path $OutFull ("calls_" + $slug + ".json")
            [IO.File]::WriteAllBytes($rFile, $rBytes)
            [IO.File]::WriteAllBytes($cFile, $cBytes)
            $row["results_json_file"] = $rFile; $row["calls_json_file"] = $cFile
            $row["calls_sha256_recomputed"] = $cSha
            $row["transcript_exact_match"] = ($cSha -eq $re.transcript_sha256 -and $expObj.calls_sha256 -eq $cSha)
            $rj = ([System.Text.Encoding]::UTF8.GetString($rBytes)) | ConvertFrom-Json
            $row["tests"] = [int]$rj.tests; $row["passed_flag"] = [bool]$rj.passed
            $row["failures_count"] = @($rj.failures).Count
            $srcOk = $true
            $regSrcProps = @($re.sources.PSObject.Properties)
            foreach ($sp in $regSrcProps) {
                $sv = $rj.sources.PSObject.Properties[$sp.Name]
                if ($null -eq $sv -or $sv.Value -ne $sp.Value) { $srcOk = $false; break }
            }
            if ($regSrcProps.Count -ne $rj.sources.PSObject.Properties.Count) { $srcOk = $false }
            $row["sources_match_registry"] = $srcOk
            $allPass = $allPass -and $row["passed_flag"] -and ($row["failures_count"] -eq 0) -and ($row["tests"] -eq [int]$re.tests) -and $srcOk -and $row["transcript_exact_match"]
        } else {
            $row["transcript_exact_match"] = $false; $row["sources_match_registry"] = $false
        }

        # Per-slug Linux cohort manifest (distinct from Windows native cohort, with sha256 links).
        $cohortDir = Join-Path $OutFull $slug
        New-Item -ItemType Directory -Force -Path $cohortDir | Out-Null
        $srcLiveHashes = @{}
        $metaObj = Get-Content -LiteralPath (Join-Path $script:RepoRoot ("implementations\" + $slug + "\meta.json")) -Raw -Encoding UTF8 | ConvertFrom-Json
        foreach ($sf in $metaObj.source_files) { $srcLiveHashes[$sf] = Get-Sha256Hex (Join-Path (Join-Path $script:RepoRoot ("implementations\" + $slug)) $sf) }
        $cohort = [ordered]@{
            slug = $slug
            environment_id = "linux-x86_64/wsl2"; target_id = "linux-x86_64"; environment = "wsl2"
            execution_method_detail = "wsl2_ubuntu_ext4_tmp_private_path_shims"
            distro = "Ubuntu"; ubuntu_version_id = $ubuntuVersion; kernel_release = $kernelRelease
            cohort = "wsl2_ubuntu_linux_x86_64_ext4"; distinct_from = "windows-x86_64/native"
            policy_sha256 = $policyShaBefore
            meta_json_sha256 = $payload.meta_sha256; source_files_sha256 = $srcLiveHashes
            results_json_sha256 = if ($row.Contains("results_json_file")) { Get-Sha256Hex $row["results_json_file"] } else { $null }
            calls_json_sha256 = if ($row.Contains("calls_json_file")) { Get-Sha256Hex $row["calls_json_file"] } else { $null }
            timing_values_recorded = $false; timing_authorized = $false
        }
        $cohortPath = Join-Path $cohortDir "cohort_manifest.json"
        Write-Utf8JsonNoBom $cohortPath ([pscustomobject]$cohort) 6
        $row["cohort_manifest_path"] = $cohortPath
        $row["cohort_environment_id"] = "linux-x86_64/wsl2"

        # Cleanup Linux ext4 fixture via direct python3 ELF (never /mnt/d).
        $cWsl = (Invoke-WslDirectElf -LinuxArgv @('/usr/bin/python3', '-B', '-c', $CleanupPy, $ext4Root) -Label "cleanup_$slug" -TimeoutSeconds 60).wsl_args
        $rclean = & $callExec $cWsl "cleanup_$slug" 60 $policyEnv
        $row["fixture_cleanup_rc"] = $rclean.rc

        $row["ok"] = $allPass
        $summary["per_slug"][$slug] = [pscustomobject]$row
        if (-not $allPass) {
            $rem = @(); for ($j = $i + 1; $j -lt $script:B02Order.Count; $j++) { $rem += $script:B02Order[$j] }
            $summary["aborted_remaining_slugs"] = $rem
            $summary["stage"] = "fail_stop_acceptance_gate"
            $summary["wsl_exec_calls"] = $script:execCallCount
            $summary["complete"] = $true
            $summary["ok"] = $false
            Write-Utf8JsonNoBom $summaryPath ([pscustomobject]$summary)
            return [pscustomobject]$summary
        }
    }

    # Final checks: default distro unchanged, registry & policy & frozen work/v35 unchanged on Windows host.
    $mgmtAfter = & $ManagementQuery
    $defaultAfter = if ($mgmtAfter.ok) { Get-DefaultDistroFromListText $mgmtAfter.text } else { "unknown_query_failed" }
    $summary["default_distro_after"] = $defaultAfter
    $summary["default_distro_unchanged"] = ($defaultBefore -ne "unknown" -and $defaultAfter -eq $defaultBefore)
    $summary["wsl_exec_calls"] = $script:execCallCount
    $summary["registry_json_unchanged"] = ((Get-Sha256Hex $regPath) -eq $regShaBefore)
    $summary["policy_json_unchanged"] = ((Get-Sha256Hex $policyPath) -eq $policyShaBefore)
    $w35Unchanged = $true
    foreach ($s in $script:B02Order) {
        $d = Join-Path $script:RepoRoot ("work\v35\evidence\" + $s)
        $map = @{}
        if (Test-Path -LiteralPath $d) { foreach ($f in (Get-ChildItem -LiteralPath $d -Recurse -File)) { $map[$f.FullName] = Get-Sha256Hex $f.FullName } }
        $beforeMap = $w35Before[$s]
        if ($map.Count -ne $beforeMap.Count) { $w35Unchanged = $false; break }
        foreach ($k in $beforeMap.Keys) { if ($map[$k] -ne $beforeMap[$k]) { $w35Unchanged = $false; break } }
    }
    $summary["frozen_work_v35_unchanged"] = $w35Unchanged
    $summary["ok"] = ($summary["per_slug"].Count -eq 5) -and ($defaultAfter -eq $defaultBefore) -and ($defaultBefore -ne "unknown") -and $summary["registry_json_unchanged"] -and $summary["policy_json_unchanged"] -and $w35Unchanged
    $summary["complete"] = $true
    if ($summary["ok"]) { $summary["stage"] = "all_passed" } elseif ($summary["stage"] -eq "sequential_acceptance") { $summary["stage"] = "post_run_integrity_failed" }
    Write-Utf8JsonNoBom $summaryPath ([pscustomobject]$summary)
    return [pscustomobject]$summary
}

if ($LibraryOnly) { return }

if (-not $ExecuteLiveSlot) {
    Write-Output '{"ok": false, "stage": "slot_guard_refused", "exit_code": 3, "wsl_exec_calls": 0, "reason": "Pass -ExecuteLiveSlot only in owner-authorized exclusive WSL slot after RAM gate passes. A03C never ran live mode."}'
    exit 3
}

# Real mode (never executed by A03C):
$OutFullReal = Assert-StrictChild $OutDir (Join-Path $script:RepoRoot "work\v36")
New-Item -ItemType Directory -Force -Path (Join-Path $OutFullReal "io") | Out-Null
$WslExePath = (Get-Command wsl.exe -ErrorAction Stop).Source
if (-not $WslExePath) { $WslExePath = "C:\Windows\System32\wsl.exe" }

$mgmtSb = {
    $envH = Get-PolicyFilteredEnv (Join-Path $script:RepoRoot "runtimes\policy.json")
    $r = Invoke-BoundedProcessReal -ExePath $WslExePath -ArgList @("--list", "--verbose") -TimeoutSeconds 30 -EnvHashtable $envH -IoDir (Join-Path $OutFullReal "io") -Stem "mgmt_list_verbose"
    return @{ ok = ($r.rc -eq 0 -and -not $r.timed_out); text = $r.stdout_text; rc = $r.rc }
}.GetNewClosure()

$execSb = {
    param([string[]]$WslArgs, [string]$Label, [int]$TimeoutSeconds, [hashtable]$EnvHash, [string]$ODir)
    $ioD = Join-Path $ODir "io"
    # Hard verify WSL args start with -d Ubuntu ... --exec and never shell argv0
    if ($WslArgs[0] -ne '-d' -or $WslArgs[1] -ne 'Ubuntu') { throw "Executor guard: missing -d Ubuntu" }
    return Invoke-BoundedProcessReal -ExePath $WslExePath -ArgList $WslArgs -TimeoutSeconds $TimeoutSeconds -EnvHashtable $EnvHash -IoDir $ioD -Stem ("wsl_" + $Label + "_" + $WslArgs.Count)
}.GetNewClosure()

$osH = Get-CimInstance Win32_OperatingSystem
$freeGiBReal = [math]::Round($osH.FreePhysicalMemory / 1MB, 2)
$planDataReal = Get-A03BPlanData
$regDataReal = Get-Content -LiteralPath (Join-Path $script:RepoRoot "registry\correctness-v35.json") -Raw -Encoding UTF8 | ConvertFrom-Json

$finalRes = Invoke-B02FiveAcceptanceCore -PlanData $planDataReal -RegistryData $regDataReal -OutDir $OutFullReal -RunToken $RunToken -Executor $execSb -ManagementQuery $mgmtSb -HostFreeRamGiB $freeGiBReal -MinFreeRamGiB $MinFreeRamGiB
if ($finalRes.stage -eq 'ram_gate' -or $finalRes.stage -eq 'policy_hash_mismatch') { exit 2 }
if ($finalRes.ok) { exit 0 }
exit 1
