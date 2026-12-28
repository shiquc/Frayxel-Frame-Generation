@echo off
setlocal
set "PSModulePath=%SystemRoot%\System32\WindowsPowerShell\v1.0\Modules"
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File "%~dp0test.ps1" %*
exit /b %errorlevel%
