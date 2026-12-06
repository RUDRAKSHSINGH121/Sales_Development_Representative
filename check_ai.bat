@echo off
cd /d "%~dp0backend"
if not exist "%~dp0logs" mkdir "%~dp0logs"
.venv\Scripts\python.exe -m scripts.check_ai > "%~dp0logs\ai_check.txt" 2>&1
echo Done. You can close this window.
timeout /t 3 >nul
