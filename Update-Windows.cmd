@echo off
call "%~dp0Install-Windows.cmd" --update
exit /b %errorlevel%
