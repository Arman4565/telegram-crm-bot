@echo off
cd /d "%~dp0"
echo Building and starting bot + admin panel...
docker compose up -d --build bot admin
echo.
timeout /t 5 /nobreak >nul
docker logs --tail 5 crm_admin
echo.
echo Admin panel: http://localhost:8000  (login/password: ADMIN_USER / ADMIN_PASSWORD in .env)
start http://localhost:8000
pause
