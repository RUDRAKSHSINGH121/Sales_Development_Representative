@echo off
title LeadPilot - Debug Launcher
set "ROOT=%~dp0"
set "NODE_DIR=D:\Users\cursor\resources\app\resources\helpers"
if exist "%NODE_DIR%\node.exe" set "PATH=%NODE_DIR%;%PATH%"
if not exist "%ROOT%logs" mkdir "%ROOT%logs"

echo ==== where node ==== > "%ROOT%logs\env.txt"
where node >> "%ROOT%logs\env.txt" 2>&1
node -v >> "%ROOT%logs\env.txt" 2>&1
echo ==== python ==== >> "%ROOT%logs\env.txt"
"%ROOT%backend\.venv\Scripts\python.exe" --version >> "%ROOT%logs\env.txt" 2>&1
echo ==== ports ==== >> "%ROOT%logs\env.txt"
netstat -ano | findstr ":3000 :8000" >> "%ROOT%logs\env.txt" 2>&1

cd /d "%ROOT%backend"
start "LeadPilot Backend (debug)" cmd /k ".venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 > ..\logs\backend.log 2>&1"

cd /d "%ROOT%frontend"
start "LeadPilot Frontend (debug)" cmd /k "node node_modules\next\dist\bin\next dev -p 3000 > ..\logs\frontend.log 2>&1"

echo Logs are being written to %ROOT%logs - you can close this window.
timeout /t 5 >nul
