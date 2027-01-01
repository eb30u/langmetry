# Builds calc.exe from calc.asm.
# Needs NASM and GoLink; if they are not on PATH, portable copies are
# downloaded once into .tools\ next to this script.

param([switch]$Redownload)

$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot

$tools     = Join-Path $PWD '.tools'
$nasmDir   = Join-Path $tools 'nasm'
$golinkDir = Join-Path $tools 'golink'

function Get-Portable($url, $zipPath, $extractDir) {
    Write-Host "Downloading $url"
    New-Item -ItemType Directory -Force -Path $extractDir | Out-Null
    $ProgressPreference = 'SilentlyContinue'
    Invoke-WebRequest -Uri $url -OutFile $zipPath
    Expand-Archive -Force $zipPath $extractDir
}

$nasm = (Get-Command nasm -ErrorAction SilentlyContinue).Source
if (-not $nasm -or $Redownload) {
    $nasm = Get-ChildItem -Recurse -Filter nasm.exe -Path $nasmDir -ErrorAction SilentlyContinue |
            Select-Object -First 1 -ExpandProperty FullName
    if (-not $nasm -or $Redownload) {
        Get-Portable 'https://www.nasm.us/pub/nasm/releasebuilds/2.16.03/win64/nasm-2.16.03-win64.zip' `
                     (Join-Path $tools 'nasm.zip') $nasmDir
        $nasm = Get-ChildItem -Recurse -Filter nasm.exe -Path $nasmDir |
                Select-Object -First 1 -ExpandProperty FullName
    }
}

$golink = (Get-Command GoLink -ErrorAction SilentlyContinue).Source
if (-not $golink -or $Redownload) {
    $golink = Join-Path $golinkDir 'GoLink.exe'
    if (-not (Test-Path $golink) -or $Redownload) {
        Get-Portable 'http://www.godevtool.com/Golink.zip' (Join-Path $tools 'golink.zip') $golinkDir
        $golink = Join-Path $golinkDir 'GoLink.exe'
    }
}

& $nasm -f win64 calc.asm -o calc.obj
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

& $golink /console /entry main calc.obj kernel32.dll
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "Built $(Join-Path $PSScriptRoot 'calc.exe')"
