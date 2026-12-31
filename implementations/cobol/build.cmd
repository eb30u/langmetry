@echo off
setlocal
call "%~dp0..\..\.tools\cobol\set_env.cmd" >nul
cd /d "%~dp0"
cobc -x -free -O2 calc.cob -o calc.exe
if errorlevel 1 exit /b 1
for %%D in (libcob-4.dll libdb-18.1.dll libgcc_s_dw2-1.dll libgmp-10.dll libiconv-2.dll libintl-8.dll pdcurses.dll) do (
  if not exist "%%D" copy /y "%COB_MAIN_DIR%bin\%%D" "%%D" >nul
)
endlocal
exit /b 0
