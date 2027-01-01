# Launch an interactive PowerShell with the Polycalc self-contained environment active.
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
. (Join-Path $root "env.ps1")

Write-Host ""
Write-Host "=============================================" -ForegroundColor Cyan
Write-Host " Polycalc self-contained environment active" -ForegroundColor Cyan
Write-Host " Root: $root" -ForegroundColor Cyan
Write-Host "=============================================" -ForegroundColor Cyan
Write-Host "All toolchains and caches resolve from this folder (plus base Git/Python/.NET/Rust runtimes)."
Write-Host "Useful commands:"
Write-Host "  py -3.14 tests/engine.py --random 50 --seed 20261229 --jobs 12"
Write-Host "  py -3.14 benchmarks/runner/bench.py --all --mode dev --samples 5 --repeats 2"
Write-Host ""
