@echo off
setlocal
cd /d "%~dp0" || exit /b 1
powershell.exe -NoProfile -File "%~dp0Share-Windows.ps1"
if errorlevel 1 echo Setup did not finish. Read the error above and see Z2-Windows.md.
pause
