@echo off
title LeadPilot - Restart
echo Stopping anything still running on ports 8000 and 3000...
for /f "tokens=5" %%P in ('netstat -ano ^| findstr /R /C:":8000 .*LISTENING" /C:":3000 .*LISTENING"') do (
    taskkill /F /T /PID %%P >nul 2>&1 && echo   stopped process %%P
)
timeout /t 2 >nul
echo Starting LeadPilot fresh...
call "%~dp0debug_run.bat"
timeout /t 12 >nul
start http://localhost:3000
