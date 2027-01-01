@echo off
setlocal
cd /d "%~dp0"
set "COB_DIR=%~dp0..\..\.tools\cobol"
if exist "%COB_DIR%\set_env.cmd" goto have_cob
set "COB_DIR="
set "COBC="
for %%I in (cobc.exe) do set "COBC=%%~$PATH:I"
if "%COBC%"=="" goto not_found
for %%J in ("%COBC%\..\..") do set "COB_DIR=%%~fJ"
if not exist "%COB_DIR%\set_env.cmd" goto not_found

:have_cob
call "%COB_DIR%\set_env.cmd" >nul
cd /d "%~dp0"
cobc -x -free -O2 calc.cob -o calc.exe
if errorlevel 1 exit /b 1
for %%D in (libcob-4.dll libdb-18.1.dll libgcc_s_dw2-1.dll libgmp-10.dll libiconv-2.dll libintl-8.dll pdcurses.dll) do (
  if not exist "%%D" copy /y "%COB_MAIN_DIR%bin\%%D" "%%D" >nul
)
endlocal
exit /b 0

:not_found
echo GnuCOBOL toolchain set_env.cmd not found via script path or PATH 1>&2
exit /b 1
