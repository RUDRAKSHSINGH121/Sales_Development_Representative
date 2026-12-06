@echo off
title LeadPilot - Mini AI SDR Launcher
echo ========================================================
echo        Starting LeadPilot AI SDR Platform...
echo ========================================================

set "SCRIPT_DIR=%~dp0"
set "NODE_DIR=D:\Users\cursor\resources\app\resources\helpers"
if exist "%NODE_DIR%\node.exe" (
    set "PATH=%NODE_DIR%;%PATH%"
)

echo [1/2] Starting FastAPI Backend on http://localhost:8000 ...
start "LeadPilot Backend (Port 8000)" cmd /k "cd /d "%SCRIPT_DIR%backend" && "%SCRIPT_DIR%backend\.venv\Scripts\python.exe" -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload"

echo [2/2] Starting Next.js Frontend on http://localhost:3000 ...
start "LeadPilot Frontend (Port 3000)" cmd /k "cd /d "%SCRIPT_DIR%frontend" && set "PATH=%NODE_DIR%;%%PATH%%" && node node_modules\next\dist\bin\next dev -p 3000"

echo.
echo ========================================================
echo  Both services launched in separate windows!
echo  - Frontend: http://localhost:3000
echo  - Backend API: http://localhost:8000/docs
echo  - Demo login: demo@leadpilot.dev / LeadPilot123!
echo ========================================================
ping 127.0.0.1 -n 4 >nul
start http://localhost:3000
