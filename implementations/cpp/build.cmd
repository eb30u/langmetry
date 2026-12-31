@echo off
setlocal
cd /d "%~dp0"

set "VSDIR="
set "VSWHERE=%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\vswhere.exe"
if exist "%VSWHERE%" (
    for /f "usebackq tokens=*" %%i in (`"%VSWHERE%" -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath`) do (
        set "VSDIR=%%i"
    )
)
if not defined VSDIR (
    if exist "C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat" (
        set "VSDIR=C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools"
    )
)
if not defined VSDIR (
    echo MSVC Build Tools not found 1>&2
    exit /b 1
)

call "%VSDIR%\VC\Auxiliary\Build\vcvars64.bat" >nul
if errorlevel 1 (
    echo Failed to initialize MSVC environment 1>&2
    exit /b 1
)

cl /nologo /O2 /EHsc /std:c++17 /Fe:calc.exe calc.cpp
if errorlevel 1 exit /b 1
exit /b 0
