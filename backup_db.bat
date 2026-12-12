@echo off
cd /d "%~dp0"
for /f %%i in ('powershell -NoProfile -Command "Get-Date -Format yyyy-MM-dd_HH-mm"') do set TS=%%i
echo Saving database backup...
docker exec crm_db sh -c "pg_dump -U $POSTGRES_USER -d $POSTGRES_DB" > "backups\crm_%TS%.sql"
echo Done: backups\crm_%TS%.sql
pause
