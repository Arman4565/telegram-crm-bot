@echo off
cd /d "%~dp0"
rem Restart bot container: picks up changes in code, knowledge and .env
echo Restarting bot in Docker...
docker compose up -d --force-recreate bot
echo.
echo Last bot log lines:
timeout /t 5 /nobreak >nul
docker logs --tail 5 crm_bot
pause
