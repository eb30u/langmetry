@echo off
setlocal
set "KOKA=koka"
where koka >nul 2>nul || set "KOKA=D:\Polycalc\.tools\koka\bin\koka.exe"
"%KOKA%" --builddir=build --output=calc --cc=D:/Polycalc/.tools/portable/winlibs/mingw64/bin/gcc.exe -O2 calc.kk
if errorlevel 1 exit /b 1
if exist "D:\Polycalc\.tools\portable\winlibs\mingw64\bin\libmcfgthread-2.dll" (
  copy /Y "D:\Polycalc\.tools\portable\winlibs\mingw64\bin\libmcfgthread-2.dll" "libmcfgthread-2.dll" >nul
)
exit /b 0
