@echo off
rem Runs ports.ps1 from cmd.exe or Explorer; all arguments are passed through.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0ports.ps1" %*
exit /b %ERRORLEVEL%
