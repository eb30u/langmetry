#Requires -Version 5.1
# A03C offline mock tests for B02 five harness and private A03B read-only script copy.
# Pure PowerShell; mocks are in-memory scriptblocks (ZERO WSL or calculator processes spawned).
param()

$ErrorActionPreference = "Stop"
$A03C = ".\work\v36\A03C"
$HarnessPath = Join-Path $A03C "harness\Invoke-B02FiveAcceptance.ps1"
. $HarnessPath -LibraryOnly

$script:Results = New-Object System.Collections.Generic.List[object]
function Add-TestResult([string]$Name, [bool]$Ok, [string]$Detail = "") {
    $script:Results.Add([pscustomobject]@{ name = $Name; ok = $Ok; detail = $Detail }) | Out-Null
}

function New-MockRegistryAndPlan([hashtable]$CallsBySlug, [object]$RealPlanData) {
    # Deep-clone real registry and A03B plan objects; replace mock transcripts consistently in both.
    $reg = Get-Content -LiteralPath (Join-Path $script:RepoRoot "registry\correctness-v35.json") -Raw -Encoding UTF8 | ConvertFrom-Json
    $planClone = ($RealPlanData | ConvertTo-Json -Depth 20) | ConvertFrom-Json
    foreach ($s in $script:B02Order) {
        $bytes = [System.Text.Encoding]::UTF8.GetBytes($CallsBySlug[$s])
        $mockSha = Get-Sha256OfBytes $bytes
        $reg.PSObject.Properties[$s].Value.transcript_sha256 = $mockSha
        $planClone.b02.per_id_facts_and_verified_recipes.$s.registry_transcript_sha256 = $mockSha
    }
    return @{ Registry = $reg; PlanData = $planClone }
}

function Get-MockTranscriptFor([string]$Slug) {
    $map = @{
        forth = 'MOCK_TRANSCRIPT_forth_v1'
        newlisp = 'MOCK_TRANSCRIPT_newlisp_v1'
        rexx = 'MOCK_TRANSCRIPT_rexx_v1'
        nickle = 'MOCK_TRANSCRIPT_nickle_v1'
        pike = 'MOCK_TRANSCRIPT_pike_v1'
    }
    return $map[$Slug]
}

function New-MockExecutor {
    param([string]$Mode = "ok", [string]$TargetSlug = "", [string]$TestId = "t")
    $mockStore = [hashtable]::Synchronized(@{ verify_counts = @{}; verify_order = New-Object System.Collections.ArrayList; all_calls = New-Object System.Collections.ArrayList })
    $null = $mockStore.verify_counts.Clear()
    foreach ($s in $script:B02Order) { $mockStore.verify_counts[$s] = 0 }
    $plan = Get-A03BPlanData

    $executor = {
        param([string[]]$WslArgs, [string]$Label, [int]$TimeoutSeconds, [hashtable]$EnvHash, [string]$ODir)
        $mockStore.all_calls.Add(@{ wsl_args = $WslArgs; label = $Label; timeout = $TimeoutSeconds }) | Out-Null

        # Hard contract check inside mock executor (throws on any contract violation):
        if ($WslArgs[0] -ne '-d' -or $WslArgs[1] -ne 'Ubuntu') { throw "Executor saw non-Ubuntu wsl args: $($WslArgs -join ' ')" }
        if ($WslArgs -contains '--terminate' -or $WslArgs -contains '--shutdown') { throw "Forbidden VM termination flag" }
        $exIdx = [Array]::IndexOf($WslArgs, '--exec')
        if ($exIdx -lt 0) { throw "Missing --exec in wsl args: $($WslArgs -join ' ')" }
        $bin = $WslArgs[$exIdx + 1]
        if (-not $bin.StartsWith('/')) { throw "First --exec token not absolute Linux path: $bin" }
        if ($bin -match '(?i)(bash|/sh|sh|dash|zsh)$') { throw "Shell invoked via --exec: $bin" }
        $joined = $WslArgs -join ' '
        if ($joined -match '/mnt/c/') { throw "Windows interop /mnt/c path in Linux argv: $joined" }

        if ($Label -eq 'preflight_env_info') {
            return @{ rc = 0; timed_out = $false; stdout_text = "6.18.58.1-1-a03c-mock`nNAME=`"Ubuntu`"`nVERSION_ID=`"24.04`"`n"; stderr_text = "" }
        }
        $slug = ($Label -split '_')[-1]
        if ($slug -eq 'newlisp') { $slug = 'newlisp' }
        if ($Label.StartsWith('setup_')) {
            return @{ rc = 0; timed_out = $false; stdout_text = "SETUP_OK 30`n"; stderr_text = "" }
        }
        if ($Label.StartsWith('smoke_basic_')) {
            if ($Mode -eq 'smoke_fail' -and $slug -eq $TargetSlug) {
                return @{ rc = 0; timed_out = $false; stdout_text = "13`n"; stderr_text = "" }
            }
            $out = if ($slug -eq 'forth') { "1.3999999999999999E1`n" } else { "14`n" }
            return @{ rc = 0; timed_out = $false; stdout_text = $out; stderr_text = "" }
        }
        if ($Label.StartsWith('smoke_err_')) {
            return @{ rc = 1; timed_out = $false; stdout_text = ""; stderr_text = "Error: division by zero`n" }
        }
        if ($Label.StartsWith('verify_')) {
            $mockStore.verify_counts[$slug] = [int]$mockStore.verify_counts[$slug] + 1
            $mockStore.verify_order.Add($slug) | Out-Null
            if ($Mode -eq 'verify_rc_fail' -and $slug -eq $TargetSlug) {
                return @{ rc = 1; timed_out = $false; stdout_text = "$slug failed`n"; stderr_text = "mock failure`n" }
            }
            return @{ rc = 0; timed_out = $false; stdout_text = "$slug mock verify ok`n"; stderr_text = "" }
        }
        if ($Label.StartsWith('export_')) {
            $rObj = [pscustomobject]@{
                language = $slug; passed = $true; tests = $script:B02ExpectedCounts[$slug]
                sources = [pscustomobject]@{}; failures = @()
            }
            # Fill sources from real registry sources (hash-matched) as PSCustomObject via JSON roundtrip:
            $regLive = Get-Content -LiteralPath (Join-Path $script:RepoRoot "registry\correctness-v35.json") -Raw -Encoding UTF8 | ConvertFrom-Json
            $rObj = [pscustomobject]@{
                language = $slug; passed = $true; tests = $script:B02ExpectedCounts[$slug]
                sources = $regLive.PSObject.Properties[$slug].Value.sources; failures = @()
            }
            if ($Mode -eq 'wrong_count' -and $slug -eq $TargetSlug) { $rObj.tests = 1159 }
            if ($Mode -eq 'verify_rc_fail' -and $slug -eq $TargetSlug) {
                $rObj.passed = $false
                $rObj.failures = @([pscustomobject]@{ expr = "mock"; got = "bad" })
            }
            $rText = $rObj | ConvertTo-Json -Compress -Depth 5
            $rBytes = [System.Text.Encoding]::UTF8.GetBytes($rText)
            $callsStr = if ($Mode -eq 'wrong_transcript' -and $slug -eq $TargetSlug) { "CORRUPTED_TRANSCRIPT_$slug" } else { Get-MockTranscriptFor $slug }
            $cBytes = [System.Text.Encoding]::UTF8.GetBytes($callsStr)
            $outJson = (@{
                results_b64 = [Convert]::ToBase64String($rBytes)
                calls_b64 = [Convert]::ToBase64String($cBytes)
                results_sha256 = Get-Sha256OfBytes $rBytes
                calls_sha256 = Get-Sha256OfBytes $cBytes
            } | ConvertTo-Json -Compress)
            return @{ rc = 0; timed_out = $false; stdout_text = $outJson + "`n"; stderr_text = "" }
        }
        if ($Label.StartsWith('cleanup_')) {
            return @{ rc = 0; timed_out = $false; stdout_text = "CLEANED`n"; stderr_text = "" }
        }
        throw "Unexpected mock label: $Label"
    }.GetNewClosure()

    $mgmtCalls = @{ count = 0 }
    $mgmt = {
        param()
        $mgmtCalls.count++
        $ub = $mockStateUbuntu.value
        $txt = "* docker-desktop    Stopped         2`r`n  Ubuntu            $ub          2`r`n"
        return @{ ok = $true; text = $txt; rc = 0 }
    }.GetNewClosure()
    $mockStateUbuntu = @{ value = "Stopped" }

    return @{ executor = $executor; mgmt = $mgmt; store = $mockStore; ubuntu_holder = $mockStateUbuntu }
}

# Wrap mock setup so ubuntu_holder is created before scriptblock closure references it:
function New-MockBundle {
    param([string]$Mode = "ok", [string]$TargetSlug = "", [string]$UbuntuState = "Stopped")
    $expectedCountsLocal = @{ forth = 1159; newlisp = 1159; rexx = 1159; nickle = 1160; pike = 1160 }
    $repoRootLocal = "."
    $store = [hashtable]::Synchronized(@{ verify_counts = @{}; verify_order = New-Object System.Collections.ArrayList; all_calls = New-Object System.Collections.ArrayList })
    foreach ($s in @("forth", "newlisp", "rexx", "nickle", "pike")) { $store.verify_counts[$s] = 0 }
    $uHolder = @{ value = $UbuntuState }
    $executor = {
        param([string[]]$WslArgs, [string]$Label, [int]$TimeoutSeconds, [hashtable]$EnvHash, [string]$ODir)
        $store.all_calls.Add(@{ wsl_args = $WslArgs; label = $Label }) | Out-Null
        if ($WslArgs[0] -ne '-d' -or $WslArgs[1] -ne 'Ubuntu') { throw "Non-Ubuntu wsl args" }
        $exIdx = [Array]::IndexOf($WslArgs, '--exec')
        if ($exIdx -lt 0) { throw "Missing --exec" }
        $bin = $WslArgs[$exIdx + 1]
        if (-not $bin.StartsWith('/')) { throw "Non-absolute ELF first token after --exec" }
        if ($bin -match '(?i)(bash|/sh|sh|dash|zsh)$') { throw "Shell binary passed to --exec: $bin" }
        if (($WslArgs -join ' ') -match '/mnt/c/') { throw "Windows interop /mnt/c present in Linux argv" }

        if ($Label -eq 'preflight_env_info') {
            return @{ rc = 0; timed_out = $false; stdout_text = "6.18.58.1-1-a03c-mock`nNAME=`"Ubuntu`"`nVERSION_ID=`"24.04`"`n"; stderr_text = "" }
        }
        $slug = ($Label -split '_')[-1]
        if ($Label.StartsWith('setup_')) { return @{ rc = 0; timed_out = $false; stdout_text = "SETUP_OK 30`n"; stderr_text = "" } }
        if ($Label.StartsWith('smoke_basic_')) {
            if ($Mode -eq 'smoke_fail' -and $slug -eq $TargetSlug) { return @{ rc = 0; timed_out = $false; stdout_text = "13`n"; stderr_text = "" } }
            $out = if ($slug -eq 'forth') { "1.3999999999999999E1`n" } else { "14`n" }
            return @{ rc = 0; timed_out = $false; stdout_text = $out; stderr_text = "" }
        }
        if ($Label.StartsWith('smoke_err_')) { return @{ rc = 1; timed_out = $false; stdout_text = ""; stderr_text = "Error: division by zero`n" } }
        if ($Label.StartsWith('verify_')) {
            $store.verify_counts[$slug] = [int]$store.verify_counts[$slug] + 1
            $store.verify_order.Add($slug) | Out-Null
            return @{ rc = 0; timed_out = $false; stdout_text = "$slug mock verify ok`n"; stderr_text = "" }
        }
        if ($Label.StartsWith('export_')) {
            $regLive = Get-Content -LiteralPath (Join-Path $repoRootLocal "registry\correctness-v35.json") -Raw -Encoding UTF8 | ConvertFrom-Json
            $passed = $true
            $fails = @()
            if ($Mode -eq 'verify_rc_fail' -and $slug -eq $TargetSlug) { $passed = $false; $fails = @([pscustomobject]@{ expr = "mock"; got = "bad" }) }
            $rObj = [pscustomobject]@{ language = $slug; passed = $passed; tests = $expectedCountsLocal[$slug]; sources = $regLive.PSObject.Properties[$slug].Value.sources; failures = $fails }
            if ($Mode -eq 'wrong_count' -and $slug -eq $TargetSlug) { $rObj.tests = 1159 }
            $rText = $rObj | ConvertTo-Json -Compress -Depth 5
            $rBytes = [System.Text.Encoding]::UTF8.GetBytes($rText)
            $callsStr = if ($Mode -eq 'wrong_transcript' -and $slug -eq $TargetSlug) { "CORRUPTED_TRANSCRIPT_$slug" } else { Get-MockTranscriptFor $slug }
            $cBytes = [System.Text.Encoding]::UTF8.GetBytes($callsStr)
            $outJson = (@{ results_b64 = [Convert]::ToBase64String($rBytes); calls_b64 = [Convert]::ToBase64String($cBytes); results_sha256 = Get-Sha256OfBytes $rBytes; calls_sha256 = Get-Sha256OfBytes $cBytes } | ConvertTo-Json -Compress)
            return @{ rc = 0; timed_out = $false; stdout_text = $outJson + "`n"; stderr_text = "" }
        }
        if ($Label.StartsWith('cleanup_')) { return @{ rc = 0; timed_out = $false; stdout_text = "CLEANED`n"; stderr_text = "" } }
        throw "Unexpected mock label: $Label"
    }.GetNewClosure()
    $mgmt = {
        $txt = "* docker-desktop    Stopped         2`r`n  Ubuntu            " + $uHolder.value + "            2`r`n"
        return @{ ok = $true; text = $txt; rc = 0 }
    }.GetNewClosure()
    return @{ executor = $executor; mgmt = $mgmt; store = $store }
}

# 1. Slot guard without -ExecuteLiveSlot (one local PowerShell child, zero WSL).
$guardOut = Join-Path $A03C "tests_out\mock_slot_guard_no_dir"
if (Test-Path -LiteralPath $guardOut) { Remove-Item -LiteralPath $guardOut -Recurse -Force }
& powershell.exe -NoProfile -ExecutionPolicy Bypass -File $HarnessPath -OutDir $guardOut 2>&1 | Out-Null
$guardRc = $LASTEXITCODE
Add-TestResult "slot_guard_refuses_without_ExecuteLiveSlot" ($guardRc -eq 3 -and -not (Test-Path -LiteralPath $guardOut)) "rc=$guardRc dir_created=$(Test-Path -LiteralPath $guardOut)"

# 2. Shims verbatim from A03B templates + meta run[0] names.
$pd = Get-A03BPlanData
$tpls = $pd.b02.shim_recipe_templates_ext4_sh
$shimChecks = @(
    $tpls.gforth.StartsWith("#!/bin/sh`nexec /usr/bin/env ") -and ($tpls.gforth.Contains(' -i ') -and $tpls.gforth.Contains('gforth.fi') -and $tpls.gforth.Contains('"$@"')),
    $tpls.newlisp.Contains('NEWLISPDIR=') -and $tpls.newlisp.Contains('newlisp "$@"'),
    $tpls.nickle.Contains('NICKLESTART=') -and $tpls.nickle.Contains('NICKLEPATH='),
    $tpls.'pike8.0'.Contains('PIKE_MASTER=') -and $tpls.'pike8.0'.Contains('PIKE_MODULE_PATH=') -and $tpls.'pike8.0'.Contains('PIKE_PROGRAM_PATH='),
    ($tpls.regina -match 'regina "\$@"') -and ($tpls.regina -notmatch 'regina -a')
)
Add-TestResult "a03b_shim_templates_exact_reused" ($shimChecks -notcontains $false)

# 3. Policy env filter allowlist/denylist + hash gate against modified policy copy.
$polEnv = Get-PolicyFilteredEnv (Join-Path $script:RepoRoot "runtimes\policy.json")
$polKeysOk = $true
foreach ($k in $polEnv.Keys) { if ($k -like '*TOKEN*' -or $k -like '*KEY*' -or $k -like '*SECRET*') { $polKeysOk = $false } }
$polThrew = $false
$badPolCopy = Join-Path $A03C "tests_out\policy_copy_bad.json"
New-Item -ItemType Directory -Force -Path (Split-Path -Parent $badPolCopy) | Out-Null
$bpObj = Get-Content -LiteralPath (Join-Path $script:RepoRoot "runtimes\policy.json") -Raw -Encoding UTF8 | ConvertFrom-Json
$bpObj.env_allowlist = @($bpObj.env_allowlist) + @("PHARO_IMAGE")
$bpObj | ConvertTo-Json | Set-Content -Path $badPolCopy -Encoding UTF8
try { $null = Get-PolicyFilteredEnv $badPolCopy } catch { $polThrew = $true }
Add-TestResult "original_policy_filter_and_hash_gate_refuses_modified_policy" ($polKeysOk -and $polThrew -and $polEnv['DOTNET_CLI_TELEMETRY_OPTOUT'] -eq '1')

# 4. Happy path all 5 (mock registry with matching mock transcript hashes, mock executor pure scriptblock).
$mockTrans = @{}
foreach ($s in $script:B02Order) { $mockTrans[$s] = Get-MockTranscriptFor $s }
$mockBundle = New-MockRegistryAndPlan $mockTrans $pd
$mockReg = $mockBundle.Registry
$happyOut = Join-Path $A03C "tests_out\mock_happy"
if (Test-Path -LiteralPath $happyOut) { Remove-Item -LiteralPath $happyOut -Recurse -Force }
$mb = New-MockBundle -Mode "ok"
$hs = Invoke-B02FiveAcceptanceCore -PlanData $mockBundle.PlanData -RegistryData $mockBundle.Registry -OutDir $happyOut -RunToken "happy_1" -Executor $mb.executor -ManagementQuery $mb.mgmt -HostFreeRamGiB 3.6 -MinFreeRamGiB 3.2
$hsJson = Get-Content -LiteralPath (Join-Path $happyOut "summary.json") -Raw -Encoding UTF8 | ConvertFrom-Json
$orderOk = (($mb.store.verify_order) -join ',') -eq 'forth,newlisp,rexx,nickle,pike'
$wslCountOk = ($hs.wsl_exec_calls -eq 31) # 1 preflight_env_info + 6 per slug * 5 = 31
$cohortOk = $true
foreach ($s in $script:B02Order) {
    $cmPath = Join-Path $happyOut ("$s\cohort_manifest.json")
    $cm = Get-Content -LiteralPath $cmPath -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($cm.environment_id -ne 'linux-x86_64/wsl2' -or $cm.target_id -ne 'linux-x86_64' -or $cm.environment -ne 'wsl2' -or $cm.distro -ne 'Ubuntu' -or $cm.timing_authorized -ne $false -or $cm.policy_sha256 -ne '7381c30060b9bed79f7f0bffdee737038cb818c416d12aff6ff7f5389de588aa' -or $cm.kernel_release -ne '6.18.58.1-1-a03c-mock') { $cohortOk = $false }
    # Verify payload meta + core source bytes preserved exact (sha256 in payload match registry and decode matches):
    $pl = Get-Content -LiteralPath (Join-Path $happyOut ("payloads\" + $s + ".json")) -Raw -Encoding UTF8 | ConvertFrom-Json
    foreach ($fEntry in $pl.files) {
        $bts = [Convert]::FromBase64String($fEntry.b64)
        if ((Get-Sha256OfBytes $bts) -ne $fEntry.sha256) { $cohortOk = $false }
        if ($fEntry.rel -eq "bin/$($pl.shim_name)") {
            if ($fEntry.mode -ne '0755' -or ([System.Text.Encoding]::UTF8.GetString($bts) -ne $tpls.($pl.shim_name))) { $cohortOk = $false }
        }
    }
    $metaPayloadSha = ($pl.files | Where-Object { $_.rel -eq "implementations/$s/meta.json" }).sha256
    if ($metaPayloadSha -ne $mockReg.PSObject.Properties[$s].Value.meta_sha256) { $cohortOk = $false }
}
Add-TestResult "core_happy_path_all_5_pass_exact_mock_transcripts_and_cohorts" ($hs.ok -and $hsJson.ok -and $orderOk -and $wslCountOk -and $cohortOk) "wsl_calls=$($hs.wsl_exec_calls) order=$(( $mb.store.verify_order ) -join ',')"

# 5. Fail-stop on wrong transcript at rexx -> nickle and pike never run verify, no retry on rexx.
$wtOut = Join-Path $A03C "tests_out\mock_wrong_transcript"
if (Test-Path -LiteralPath $wtOut) { Remove-Item -LiteralPath $wtOut -Recurse -Force }
$mb2 = New-MockBundle -Mode "wrong_transcript" -TargetSlug "rexx"
$ws = Invoke-B02FiveAcceptanceCore -PlanData $mockBundle.PlanData -RegistryData $mockBundle.Registry -OutDir $wtOut -RunToken "wt_1" -Executor $mb2.executor -ManagementQuery $mb2.mgmt -HostFreeRamGiB 3.5 -MinFreeRamGiB 3.2
$remOk = (($ws.aborted_remaining_slugs) -join ',') -eq 'nickle,pike'
Add-TestResult "wrong_transcript_fail_stop_aborts_nickle_pike_no_retry" (-not $ws.ok -and $ws.stage -eq 'fail_stop_acceptance_gate' -and $remOk -and $mb2.store.verify_counts['rexx'] -eq 1 -and $mb2.store.verify_counts['nickle'] -eq 0 -and $mb2.store.verify_counts['pike'] -eq 0 -and $ws.per_slug.rexx.transcript_exact_match -eq $false)

# 6. Fail-stop on nickle 1159 instead of 1160 trap -> pike never verified.
$wcOut = Join-Path $A03C "tests_out\mock_wrong_count_nickle"
if (Test-Path -LiteralPath $wcOut) { Remove-Item -LiteralPath $wcOut -Recurse -Force }
$mb3 = New-MockBundle -Mode "wrong_count" -TargetSlug "nickle"
$ncs = Invoke-B02FiveAcceptanceCore -PlanData $mockBundle.PlanData -RegistryData $mockBundle.Registry -OutDir $wcOut -RunToken "wc_1" -Executor $mb3.executor -ManagementQuery $mb3.mgmt -HostFreeRamGiB 3.5 -MinFreeRamGiB 3.2
Add-TestResult "nickle_1160_count_trap_fail_stop_blocks_pike" (-not $ncs.ok -and $ncs.per_slug.nickle.ok -eq $false -and $ncs.per_slug.nickle.tests -eq 1159 -and $ncs.per_slug.nickle.expected_tests -eq 1160 -and $mb3.store.verify_counts['pike'] -eq 0 -and $mb3.store.verify_counts['nickle'] -eq 1)

# 7. Smoke failure fail-stop before any verify.
$smOut = Join-Path $A03C "tests_out\mock_smoke_fail"
if (Test-Path -LiteralPath $smOut) { Remove-Item -LiteralPath $smOut -Recurse -Force }
$mb4 = New-MockBundle -Mode "smoke_fail" -TargetSlug "forth"
$ss = Invoke-B02FiveAcceptanceCore -PlanData $mockBundle.PlanData -RegistryData $mockBundle.Registry -OutDir $smOut -RunToken "sm_1" -Executor $mb4.executor -ManagementQuery $mb4.mgmt -HostFreeRamGiB 3.5 -MinFreeRamGiB 3.2
$totalV = 0; foreach ($s in $script:B02Order) { $totalV += [int]$mb4.store.verify_counts[$s] }
Add-TestResult "smoke_failure_fail_stop_before_any_verify" (-not $ss.ok -and $ss.stage -eq 'fail_stop_smoke' -and $totalV -eq 0 -and $ss.aborted_remaining_slugs.Count -eq 4)

# 8. RAM gates: Ubuntu Stopped + 2.5 GiB refused with 0 executor calls; Running + 1.6 GiB refused; Running + 2.5 GiB allowed in mock.
$rgOut1 = Join-Path $A03C "tests_out\mock_ram_stopped_2_5"
if (Test-Path -LiteralPath $rgOut1) { Remove-Item -LiteralPath $rgOut1 -Recurse -Force }
$mb5 = New-MockBundle -Mode "ok" -UbuntuState "Stopped"
$rs1 = Invoke-B02FiveAcceptanceCore -PlanData $mockBundle.PlanData -RegistryData $mockBundle.Registry -OutDir $rgOut1 -RunToken "rg_1" -Executor $mb5.executor -ManagementQuery $mb5.mgmt -HostFreeRamGiB 2.5 -MinFreeRamGiB 3.2

$rgOut2 = Join-Path $A03C "tests_out\mock_ram_running_1_6"
if (Test-Path -LiteralPath $rgOut2) { Remove-Item -LiteralPath $rgOut2 -Recurse -Force }
$mb6 = New-MockBundle -Mode "ok" -UbuntuState "Running"
$rs2 = Invoke-B02FiveAcceptanceCore -PlanData $mockBundle.PlanData -RegistryData $mockBundle.Registry -OutDir $rgOut2 -RunToken "rg_2" -Executor $mb6.executor -ManagementQuery $mb6.mgmt -HostFreeRamGiB 1.6 -MinFreeRamGiB 3.2

$rgOut3 = Join-Path $A03C "tests_out\mock_ram_running_2_5"
if (Test-Path -LiteralPath $rgOut3) { Remove-Item -LiteralPath $rgOut3 -Recurse -Force }
$mb7 = New-MockBundle -Mode "ok" -UbuntuState "Running"
$rs3 = Invoke-B02FiveAcceptanceCore -PlanData $mockBundle.PlanData -RegistryData $mockBundle.Registry -OutDir $rgOut3 -RunToken "rg_3" -Executor $mb7.executor -ManagementQuery $mb7.mgmt -HostFreeRamGiB 2.5 -MinFreeRamGiB 3.2
Add-TestResult "ram_gates_refuse_cold_boot_and_low_running_ram_zero_wsl_calls" (
    ($rs1.stage -eq 'ram_gate' -and $rs1.wsl_exec_calls -eq 0 -and $mb5.store.all_calls.Count -eq 0) -and
    ($rs2.stage -eq 'ram_gate' -and $rs2.wsl_exec_calls -eq 0 -and $mb6.store.all_calls.Count -eq 0) -and
    ($rs3.ok -eq $true -and $mb7.store.all_calls.Count -gt 0)
)

# 9. OutDir containment outside work\v36 rejected before creating directory.
$outsideBad = ".\work\v36_evil_a03c_never"
if (Test-Path -LiteralPath $outsideBad) { throw "preexisting unexpected dir" }
$containedThrew = $false
try { $null = Assert-StrictChild $outsideBad (Join-Path $script:RepoRoot "work\v36") } catch { $containedThrew = $true }
Add-TestResult "outdir_containment_rejects_work_v36_sibling_escape" ($containedThrew -and -not (Test-Path -LiteralPath $outsideBad))

# 10. Private A03B read-only script copy offline checks (DryRun gate only, 0 wsl.exe calls; already executed earlier but re-verify artifacts):
$roRefuseJson = Join-Path $A03C "tests_out\ro_refuse\wsl_readonly_refused.json"
$roAllowJson = Join-Path $A03C "tests_out\ro_allow\wsl_readonly_dryrun_allow.json"
$rrOk = $false; $raOk = $false
if (Test-Path -LiteralPath $roRefuseJson) { $rr = Get-Content -LiteralPath $roRefuseJson -Raw -Encoding UTF8 | ConvertFrom-Json; $rrOk = ($rr.ok -eq $false -and $rr.wsl_exec_calls -eq 0) }
if (Test-Path -LiteralPath $roAllowJson) { $ra = Get-Content -LiteralPath $roAllowJson -Raw -Encoding UTF8 | ConvertFrom-Json; $raOk = ($ra.dry_run_would_allow -eq $true -and $ra.wsl_exec_calls -eq 0) }
Add-TestResult "private_readonly_script_dryrun_gate_tests_passed_zero_wsl_exec" ($rrOk -and $raOk)

# Static AST parse checks on all .ps1 under A03C (excluding test helper temp) and A03B original hash unchanged:
$astFiles = @(
    (Join-Path $A03C "read_only_wsl_checks.ps1"),
    $HarnessPath
)
$astOk = $true
foreach ($f in $astFiles) {
    $tokens = $null; $errs = $null
    [void][System.Management.Automation.Language.Parser]::ParseFile($f, [ref]$tokens, [ref]$errs)
    if ($errs.Count -ne 0) { $astOk = $false }
}
Add-TestResult "powershell_ast_parse_zero_errors_on_harness_and_readonly_copy" $astOk

$a03bOrigHash = Get-Sha256Hex ".\work\v36\A03B\evidence\read_only_wsl_checks.ps1"
$privHash = Get-Sha256Hex (Join-Path $A03C "read_only_wsl_checks.ps1")
Add-TestResult "private_readonly_copy_differs_from_a03b_original_hash" ($a03bOrigHash -ne $privHash) "a03b_orig=$a03bOrigHash priv=$privHash"

$allOk = ($script:Results | Where-Object { -not $_.ok }).Count -eq 0
$summary = [ordered]@{
    ok = $allOk
    total_tests = $script:Results.Count
    passed = ($script:Results | Where-Object { $_.ok }).Count
    failed = ($script:Results | Where-Object { -not $_.ok }).Count
    wsl_or_calculator_launches_by_mocks = 0
    timing_values_recorded = $false
    tests = $script:Results.ToArray()
}
Write-Utf8JsonNoBom (Join-Path $A03C "evidence\offline_mock_test_results.json") ([pscustomobject]$summary) 8
# Results printed below
foreach ($t in $script:Results) { Write-Output ("PASS=" + $t.ok + " :: " + $t.name + " :: " + $t.detail) }
Write-Output ("SUMMARY_OK=" + $allOk + " passed=" + $summary.passed + "/" + $summary.total_tests)
if ($allOk) { exit 0 } else { exit 1 }
