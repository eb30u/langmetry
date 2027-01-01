@echo off
setlocal
cd /d "%~dp0"
set "OBNC=%~dp0..\..\.tools\v35\obnc\obnc-0.17.2"
if exist "%OBNC%\obnc.bat" goto found_obnc
set "OBNC="
for %%D in ("%PATH:;=" "%") do if not defined OBNC call :search_up "%%~D"
if not defined OBNC goto not_found

:found_obnc
set "PATH=%OBNC%;%OBNC%\bin;%PATH%"
call "%OBNC%\obnc.bat" -o calc calc.Mod
if errorlevel 1 exit /b %errorlevel%
if exist calc.exe goto done_ok
if exist calc ren calc calc.exe
:done_ok
endlocal
exit /b 0

:not_found
echo OBNC toolchain not found via script path or PATH 1>&2
exit /b 1

:search_up
set "CUR=%~1"
if exist "%CUR%\.tools\v35\obnc\obnc-0.17.2\obnc.bat" (
  for %%R in ("%CUR%\.tools\v35\obnc\obnc-0.17.2") do set "OBNC=%%~fR"
  exit /b 0
)
for %%P in ("%CUR%\..") do set "PARENT=%%~fP"
if "%PARENT%"=="%CUR%" exit /b 0
call :search_up "%PARENT%"
exit /b 0
