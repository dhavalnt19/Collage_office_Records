@echo off
setlocal
cd /d "%~dp0" || exit /b 1
powershell.exe -NoProfile -File "%~dp0Install-Faculty.ps1"
if errorlevel 1 echo Setup stopped. See Faculty-Windows.md or ask your office administrator.
pause
