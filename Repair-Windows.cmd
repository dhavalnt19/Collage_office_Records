@echo off
setlocal EnableExtensions
cd /d "%~dp0" || exit /b 1
set "ENVFILE=%LOCALAPPDATA%\CollegeOfficeV1\office.env"
if not exist "%ENVFILE%" goto missing
if not exist compose.yaml goto missing
if not exist web\Dockerfile goto missing
if defined DOCKER_HOST goto fail
echo 1. Checking Docker Desktop and your saved database.
powershell.exe -NoProfile -Command "$ErrorActionPreference='Stop'; $ctx=(docker context inspect | ConvertFrom-Json); if($LASTEXITCODE -ne 0 -or $ctx[0].Endpoints.docker.Host -notlike 'npipe://*'){throw 'Use the local Docker Desktop connection.'}; $v=docker volume inspect collegeoffice1_data | ConvertFrom-Json; if($LASTEXITCODE -ne 0 -or $v[0].Name -ne 'collegeoffice1_data'){throw 'Cannot find collegeoffice1_data. Stop and check Docker Desktop.'}; $id=docker ps -aq --filter 'name=^/collegeoffice1-db-1$'; if($LASTEXITCODE -ne 0){exit 1}; if($id){$db=(docker inspect $id | ConvertFrom-Json)[0];if($db.State.Running){throw 'Database is already running. Use Start or Update instead.'}; if(-not ($db.Mounts | Where-Object {$_.Name -eq 'collegeoffice1_data' -and $_.Destination -eq '/var/lib/postgresql/data'})){throw 'Database location differs. Stop and check the old setup.'}}"
if errorlevel 1 goto fail
call :compose config --quiet || goto fail
docker run --rm --network none --mount type=volume,source=collegeoffice1_data,target=/check,readonly postgres:16-bookworm sh -ec "grep -qx 16 /check/PG_VERSION && test -s /check/global/pg_control" || goto fail
echo 2. Found your PostgreSQL 16 data. This keeps your volume and replaces the stopped database container.
choice /M "Continue with repair and update"
if errorlevel 2 exit /b 1
if errorlevel 1 goto repair
exit /b 1
:repair
call :compose up -d --no-deps --force-recreate --wait --wait-timeout 180 db || goto fail
echo 3. Checking the existing student table.
call :compose exec -T db psql -U postgres -d college -v ON_ERROR_STOP=1 -c "SELECT count(*) AS registrations FROM records_entry" || goto fail
echo 4. Making a verified encrypted backup before updating.
call :compose build vault || goto fail
call :compose run --rm --no-deps -T vault python manage.py vault now || goto fail
echo 5. Starting the updated app.
call Install-Windows.cmd --repaired
exit /b %errorlevel%
:compose
docker compose -p collegeoffice1 --env-file "%ENVFILE%" -f compose.yaml %*
exit /b %errorlevel%
:missing
echo Keep the whole ZIP together. Check that the original office.env exists in CollegeOfficeV1.
:fail
echo Repair stopped. Check the first error above. Keep office.env and collegeoffice1_data.
pause
exit /b 1
