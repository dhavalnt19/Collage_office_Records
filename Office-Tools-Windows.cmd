@echo off
setlocal
cd /d "%~dp0" || exit /b 1
set "DOCKER_HOST="
set "DOCKER_CONTEXT="
powershell.exe -NoProfile -Command "$context=(docker context inspect | ConvertFrom-Json); if($LASTEXITCODE -ne 0 -or $context[0].Endpoints.docker.Host -notlike 'npipe://*'){throw 'Start Docker Desktop and select a local context.'}"
if errorlevel 1 goto fail
set "ENVFILE=%LOCALAPPDATA%\CollegeOfficeV1\office.env"
if /i "%~1"=="health" goto health
if /i "%~1"=="drill" goto drill
echo 1 Check requirements   2 Health   3 Repair web   4 Restore test   5 Uninstall keeping data   6 Exit
choice /C 123456 /M "Choose operation"
if errorlevel 6 exit /b
if errorlevel 5 goto uninstall
if errorlevel 4 goto drill
if errorlevel 3 goto repair
if errorlevel 2 goto health
docker version && docker compose version || goto fail
goto done
:repair
call Repair-Windows.cmd
exit /b %errorlevel%
:health
call :compose ps || goto fail
call :compose exec -T web python manage.py check || goto fail
goto done
:drill
call :compose exec -T vault ls /vault || goto fail
set "ARCHIVE="
set /p "ARCHIVE=Enter encrypted filename only: "
powershell.exe -NoProfile -Command "if($env:ARCHIVE -cnotmatch '^college-[0-9-]+\.enc$'){exit 1}"
if errorlevel 1 goto fail
set "DEST=drill_%RANDOM%_%RANDOM%"
call :compose exec -T vault python manage.py vault check "/vault/%ARCHIVE%" || goto fail
call :compose exec -T db createdb -U postgres -O registrar %DEST% || goto fail
call :compose exec -T vault python manage.py vault restore "/vault/%ARCHIVE%" --target %DEST% || goto fail
echo Isolated copy %DEST% restored. Live database unchanged.
goto done
:uninstall
choice /M "Remove Compose containers and preserve volumes and keys"
if errorlevel 2 exit /b
call :compose down || goto fail
goto done
:compose
docker compose -p collegeoffice1 --env-file "%ENVFILE%" -f compose.yaml --profile staff %*
exit /b %errorlevel%
:fail
echo Operation failed. Check the first error.
pause
exit /b 1
:done
pause
