@echo off
setlocal
cd /d "%~dp0"
set "OBNC=%~dp0..\..\.tools\v35\obnc\obnc-0.17.2"
set "PATH=%OBNC%;%OBNC%\bin;%PATH%"
call "%OBNC%\obnc.bat" -o calc calc.Mod
if errorlevel 1 exit /b %errorlevel%
if exist calc.exe exit /b 0
if exist calc ren calc calc.exe
exit /b 0
