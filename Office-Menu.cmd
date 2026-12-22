@echo off
setlocal EnableExtensions
cd /d "%~dp0" || exit /b 1
echo Collage Office Records RC6.2.3 - Windows
echo.
echo 1  Install on a new computer
echo 2  Start the app
echo 3  Stop the app
echo 4  Update a running app
echo 5  Make a backup
echo 6  Test a backup in a separate database
echo 7  Check the app
echo 8  Repair the old database connection and update
echo 9  Read the Ubuntu Kubernetes guide
echo W  Connect faculty computers over Wi-Fi
echo 0  Exit
choice /C 1234567890W /M "Press a number or W"
if errorlevel 11 goto share
if errorlevel 10 exit /b
if errorlevel 9 goto guide
if errorlevel 8 goto repair
if errorlevel 7 goto health
if errorlevel 6 goto restore
if errorlevel 5 goto backup
if errorlevel 4 goto update
if errorlevel 3 goto stop
if errorlevel 2 goto start
if errorlevel 1 goto install
exit /b 1
:guide
start "" notepad.exe "%~dp0OFFICE-DEPLOYMENT.md"
exit /b
:repair
call Repair-Windows.cmd
exit /b %errorlevel%
:health
call Office-Tools-Windows.cmd health
exit /b %errorlevel%
:restore
call Office-Tools-Windows.cmd drill
exit /b %errorlevel%
:backup
call Backup-Windows.cmd
exit /b %errorlevel%
:update
call Update-Windows.cmd
exit /b %errorlevel%
:stop
call Stop-Windows.cmd
exit /b %errorlevel%
:start
call Start-Windows.cmd
exit /b %errorlevel%
:install
call Install-Windows.cmd
exit /b %errorlevel%

:share
call Share-Windows.cmd
exit /b %errorlevel%
