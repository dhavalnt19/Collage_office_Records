@echo off
setlocal EnableExtensions DisableDelayedExpansion
set "COUNTFILE="
cd /d "%~dp0" || goto failed
echo Collage Office Records - Windows Docker setup - RC6.2.3
echo [1/6] Checking Docker Desktop and Compose
if not exist "compose.yaml" goto extract
if not exist "web\Dockerfile" goto extract
docker context show
if errorlevel 1 goto failed
docker compose version
if errorlevel 1 goto failed
powershell.exe -NoProfile -Command "$ErrorActionPreference='Stop'; if($env:DOCKER_HOST){throw 'DOCKER_HOST override detected. Select the local Docker Desktop context first.'}; $context=(docker context inspect | ConvertFrom-Json); if($LASTEXITCODE -ne 0 -or $context[0].Endpoints.docker.Host -notlike 'npipe://*'){throw 'Expected a local Docker Desktop named pipe.'}; $os=docker info --format '{{.OSType}}'; if($LASTEXITCODE -ne 0 -or $os -ne 'linux'){throw 'Start Docker Desktop using Linux containers.'}"
if errorlevel 1 goto failed
echo [2/6] Checking Collage Office Records settings
set "COLLEGE_STATE=%LOCALAPPDATA%\CollegeOfficeV1"
set "ENVFILE=%COLLEGE_STATE%\office.env"
if not exist "%ENVFILE%" goto newsettings
if not "%~1"=="" goto validate
powershell.exe -NoProfile -Command "$ids=docker ps -aq --filter label=com.docker.compose.project=collegeoffice1; if($LASTEXITCODE -ne 0 -or $ids){throw 'Existing installation detected. Use option 2 to start or 4 to update. For an interrupted first install, check the original error first.'}"
if errorlevel 1 goto failed
goto validate
:newsettings
if not "%~1"=="" (
 echo Cannot find the saved office.env file for this Windows user. Sign in with the original Windows account.
 goto failed
)
powershell.exe -NoProfile -Command "$ErrorActionPreference='Stop'; $vol=docker volume ls --filter name=collegeoffice1_data -q; if($LASTEXITCODE -ne 0 -or $vol){throw 'Could not confirm a fresh database. Check for an existing office.env before continuing.'}; $dir=Join-Path $env:COLLEGE_STATE 'backups'; [void][IO.Directory]::CreateDirectory($dir); $rng=[Security.Cryptography.RandomNumberGenerator]::Create(); $lines=foreach($name in 'ROOT_PASSWORD','OFFICE_KEY','DB_PASSWORD','VAULT_KEY'){ $n=48; if($name -eq 'VAULT_KEY'){$n=32}; $b=New-Object byte[] $n; $rng.GetBytes($b); $name+'='+[Convert]::ToBase64String($b).Replace('+','-').Replace('/','_') }; $lines+=('BACKUP_DIR='+$dir.Replace([char]92,[char]47)); [IO.File]::WriteAllLines($env:ENVFILE,[string[]]$lines)"
if errorlevel 1 goto failed
:validate
set "COUNTFILE=%COLLEGE_STATE%\update-%RANDOM%-%RANDOM%-%RANDOM%.tmp"
set "STAFF_PROFILE="
findstr /B /C:"COLLAGE_SHARE_IP=" "%ENVFILE%" >nul && set "STAFF_PROFILE=--profile staff"
if /i "%~1"=="--start" docker volume inspect collegeoffice1_data >nul
if /i "%~1"=="--start" if errorlevel 1 goto missingvolume
if /i not "%~1"=="--update" goto config
echo [2a] Checking the existing database volume
docker volume inspect collegeoffice1_data >nul
if errorlevel 1 goto missingvolume
echo [2b] Checking the current services
docker compose -p collegeoffice1 --env-file "%ENVFILE%" -f compose.yaml ps -a db web vault
if errorlevel 1 goto failed
call :count before
if errorlevel 1 goto countfailed
:config
echo [3/6] Validating compose.yaml without printing passwords
docker compose -p collegeoffice1 --env-file "%ENVFILE%" -f compose.yaml config --quiet
if errorlevel 1 goto failed
if "%~1"=="--stop" goto stop
if "%~1"=="--backup" goto backup
if "%~1"=="--start" goto startapp
if "%~1"=="--faculty" goto faculty
if /i not "%~1"=="--update" goto build
echo [3a] Creating and checking an encrypted backup before the update
docker compose -p collegeoffice1 --env-file "%ENVFILE%" -f compose.yaml exec -T vault python manage.py vault now
if errorlevel 1 goto backupfailed
:build
echo [4/6] Building the application. First download may take several minutes.
docker compose --progress plain -p collegeoffice1 --env-file "%ENVFILE%" -f compose.yaml build web vault
if errorlevel 1 goto failed
:startapp
echo [5/6] Starting PostgreSQL, Collage Office Records and backup service
docker compose -p collegeoffice1 --env-file "%ENVFILE%" -f compose.yaml %STAFF_PROFILE% up -d --no-build --wait --wait-timeout 300
if errorlevel 1 goto logs
echo [6/6] Checking the local web service and administrator
powershell.exe -NoProfile -Command "$ErrorActionPreference='Stop'; $res=Invoke-WebRequest -UseBasicParsing -Uri 'http://127.0.0.1:8790/health/' -TimeoutSec 15; if($res.StatusCode -ne 200){throw 'Unexpected application response'}"
if errorlevel 1 goto logs
docker compose -p collegeoffice1 --env-file "%ENVFILE%" -f compose.yaml exec web python manage.py staff
if errorlevel 1 goto failed
if /i not "%~1"=="--update" goto ready
call :count after
if errorlevel 1 goto countfailed
echo Registration counts match.
:ready
if exist "%COUNTFILE%" del /q "%COUNTFILE%"
echo Ready at http://127.0.0.1:8790/
start "" "http://127.0.0.1:8790/"
pause
exit /b 0
:count
echo Checking registrations %~1 update...
set "PHASE=%~1"
powershell.exe -NoProfile -Command "$ErrorActionPreference='Stop'; $out=@(docker compose -p collegeoffice1 --env-file $env:ENVFILE -f compose.yaml exec -T web python -c 'import office.wsgi; from records.models import Entry; print(Entry.objects.count())'); if($LASTEXITCODE -ne 0){throw 'The web service could not read the registration count. Check that web and db are running and healthy.'}; $value=($out -join [Environment]::NewLine).Trim(); if($value -notmatch '^[0-9]+$'){throw 'Expected one number from the web container. No count was accepted.'}; Write-Host ('Registrations ' + $env:PHASE + ' update = ' + $value); if($env:PHASE -eq 'before'){[IO.File]::WriteAllText($env:COUNTFILE,$value)} elseif([IO.File]::ReadAllText($env:COUNTFILE) -ne $value){throw 'Registration counts differ. Keep staff signed out. Check records and backup. No automatic rollback.'}"
exit /b %errorlevel%
:missingvolume
echo Cannot find collegeoffice1_data. Check the Docker engine. Do not reinstall or delete volumes.
goto failed
:countfailed
echo Registration check failed %PHASE% update.
if /i "%PHASE%"=="before" echo No update was applied. In Docker Desktop start collegeoffice1 and wait for web and db to be healthy.
if /i "%PHASE%"=="after" echo The update ran. Keep staff signed out until the records have been checked.
goto failed
:backupfailed
echo Backup failed. Check that vault is running and the backup drive is available. The update did not start.
goto failed
:faculty
docker compose -p collegeoffice1 --env-file "%ENVFILE%" -f compose.yaml exec web python manage.py staff --faculty
exit /b %errorlevel%
:stop
docker compose -p collegeoffice1 --env-file "%ENVFILE%" -f compose.yaml %STAFF_PROFILE% stop
exit /b %errorlevel%
:backup
docker compose -p collegeoffice1 --env-file "%ENVFILE%" -f compose.yaml exec -T vault python manage.py vault now
exit /b %errorlevel%
:logs
docker compose -p collegeoffice1 --env-file "%ENVFILE%" -f compose.yaml ps -a
docker compose -p collegeoffice1 --env-file "%ENVFILE%" -f compose.yaml logs --tail 12 db web vault
goto failed
:extract
echo Extract the entire ZIP first. Run Install-Windows.cmd next to compose.yaml.
:failed
if defined COUNTFILE if exist "%COUNTFILE%" del /q "%COUNTFILE%"
echo Setup stopped. Check the first error above. Do not share office.env or passwords.
pause
exit /b 1
