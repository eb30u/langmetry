# Rebuild sq-double.exe from the official Squirrel 3.1 sources in .tools\squirrel_src.
# The portable sq.exe on PATH was compiled with 32-bit SQFloat, which cannot meet
# Polycalc's 1e-9 tolerance. Squirrel 3.1 officially supports SQUSEDOUBLE to use
# IEEE double precision; this compiles an unmodified Squirrel 3.1 with
# -DSQUSEDOUBLE -D_SQ64 and links it statically into this directory.
# Calculator logic is NOT here; everything lives in calc.nut.
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$root = Resolve-Path (Join-Path $here '..\..')
$srcRoot = Join-Path $root '.tools\squirrel_src\squirrel3'
$build = Join-Path $here '_build_sq'

if (Test-Path $build) { Remove-Item -Recurse -Force $build }
New-Item -ItemType Directory -Force $build | Out-Null
try {
    $incs = @("-I$srcRoot\include", "-I$srcRoot\sqstdlib")
    $objs = @()
    $cppFiles = @(Get-ChildItem "$srcRoot\squirrel\*.cpp") + @(Get-ChildItem "$srcRoot\sqstdlib\*.cpp")
    foreach ($f in $cppFiles) {
        $o = Join-Path $build ($f.BaseName + '.o')
        & g++ -std=gnu++98 -O2 -DSQUSEDOUBLE -D_SQ64 -static @incs -c $f.FullName -o $o
        if ($LASTEXITCODE -ne 0) { throw "Failed to compile $($f.Name)" }
        $objs += $o
    }
    $sqo = Join-Path $build 'sq.o'
    & gcc -std=gnu99 -O2 -DSQUSEDOUBLE -D_SQ64 -static @incs -c "$srcRoot\sq\sq.c" -o $sqo
    if ($LASTEXITCODE -ne 0) { throw 'Failed to compile sq.c' }
    & g++ -static -o (Join-Path $here 'sq-double.exe') $objs $sqo -lm
    if ($LASTEXITCODE -ne 0) { throw 'Failed to link sq-double.exe' }
} finally {
    if (Test-Path $build) { Remove-Item -Recurse -Force $build }
}
