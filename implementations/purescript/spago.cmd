@echo off
rem Local wrapper for `spago build` so Windows PATH casing stays compatible
rem with spago 1.0.6 cross-spawn lookups when spawned from sanitized envs.
node "%~dp0spago-wrapper.js" %*
exit /b %ERRORLEVEL%
