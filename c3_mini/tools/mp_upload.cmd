@echo off
rem Runs mp_upload.ps1 from cmd.exe or Explorer; all arguments are passed through.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0mp_upload.ps1" %*
exit /b %ERRORLEVEL%
