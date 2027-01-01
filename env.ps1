# Polycalc self-contained environment (dot-source this file to activate).
# Sets up PATH and cache locations strictly inside this folder + documented base runtimes.

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
if (-not $root) { $root = (Get-Location).Path }

$localRelDirs = @(
  # Project-local npm and Python packages
  ".env\npm",
  ".env\npm\node_modules\.bin",
  ".env\pyvenv\Scripts",

  # Portable copies of toolchains stored inside .tools\portable
  ".tools\portable\nodejs",
  ".tools\portable\jdk17\bin",
  ".tools\portable\bb",
  ".tools\portable\gleam",
  ".tools\portable\dart\dart-sdk\bin",
  ".tools\portable\php",
  ".tools\portable\odin",
  ".tools\portable\winlibs\mingw64\bin",
  ".tools\portable\julia\bin",
  ".tools\portable\lua\bin",
  ".tools\portable\r\bin",
  ".tools\portable\rakudo\bin",
  ".tools\portable\swipl\bin",
  ".tools\portable\go\bin",
  ".tools\portable\scala-cli",
  ".tools\portable\groovy\bin",
  ".tools\portable\elixir\bin",
  ".tools\portable\erlang\bin",
  ".tools\portable\gawk",
  ".tools\ghc\ghc-9.10.1-x86_64-unknown-mingw32\bin",
  ".tools\sbcl\PFiles\Steel Bank Common Lisp",
  ".tools\petite\bin",
  ".tools\c3\c3",
  ".tools\koka\bin",
  ".tools\polyml\PFiles\Poly ML",
  ".tools\portable\squirrel",
  ".tools\pony\bin",
  ".tools\portable\pforth",

  # Project-local toolchains in .tools
  ".tools\kotlin\kotlinc\bin",
  ".tools\zig\zig-x86_64-windows-0.17.1",
  ".tools\nim\nim-2.2.4\bin",
  ".tools\v\v",
  ".tools\dmd\dmd2\windows\bin",
  ".tools\wren\wren-cli-windows-0.4.0",
  ".tools\haxe\haxe_20250509143529_e0b355c",
  ".tools\freebasic\FreeBASIC-1.10.1-win64",
  ".tools\tcl",
  ".tools\autoit\install",
  ".tools\j\j9.5\bin",
  ".tools\janet",
  ".tools\ahk",
  ".tools\neko\neko-2.4.1-win64",
  ".tools\cobol\bin",
  ".tools\racket",
  ".tools\crystal",
  ".tools\gnat\gnat-x86_64-windows64-16.1.0-1\bin"
)

$localDirs = @()
foreach ($rel in $localRelDirs) {
  $full = Join-Path $root $rel
  if (Test-Path $full) { $localDirs += $full }
  else { Write-Warning "Polycalc env path missing: $rel" }
}

# Base runtimes shared with Windows (Git, Python launcher, .NET, PowerShell, MSVC tools, Rust via cargo).
$machinePath = [Environment]::GetEnvironmentVariable('Path', 'Machine')
$cargoBin = Join-Path $env:USERPROFILE ".cargo\bin"
$baseParts = @()
if ($machinePath) { $baseParts += ($machinePath -split ';') }
if (Test-Path $cargoBin) { $baseParts += $cargoBin }
$baseParts += "C:\Ruby33-x64\bin"

$cleanBase = @()
foreach ($p in $baseParts) {
  if ([string]::IsNullOrWhiteSpace($p)) { continue }
  # Never pull in anything from an old checkout path.
  if ($p -like '*Default Project*') { continue }
  if ($cleanBase -notcontains $p) { $cleanBase += $p }
}

$env:Path = (($localDirs + $cleanBase) -join ';')

# Redirect project package caches into .env inside this folder.
$env:ELM_HOME = Join-Path $root ".env\cache\elm"
$env:npm_config_prefix = Join-Path $root ".env\npm"
$env:npm_config_cache = Join-Path $root ".env\cache\npm"
$env:PIP_CACHE_DIR = Join-Path $root ".env\cache\pip"
$env:GOCACHE = Join-Path $root ".env\cache\go-build"
$env:GOPATH = Join-Path $root ".env\go-path"
$env:GOROOT = Join-Path $root ".tools\portable\go"
$env:JAVA_HOME = Join-Path $root ".tools\portable\jdk17"
$env:GROOVY_HOME = Join-Path $root ".tools\portable\groovy"
$env:XDG_CACHE_HOME = Join-Path $root ".env\cache\xdg"
# Redirect LOCALAPPDATA-based tool caches (Coursier for scala-cli, spago-nodejs) into .env.
$env:LOCALAPPDATA = Join-Path $root ".env\localappdata"
$env:R_HOME = Join-Path $root ".tools\portable\r"

Set-Location $root
