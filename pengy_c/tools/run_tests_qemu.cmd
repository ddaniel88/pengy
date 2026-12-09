@echo off
rem Runs run_tests_qemu.ps1 from cmd.exe or Explorer; all arguments are passed through.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0run_tests_qemu.ps1" %*
exit /b %ERRORLEVEL%
