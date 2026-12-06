@echo off
cd /d "%~dp0backend"
if not exist "%~dp0logs" mkdir "%~dp0logs"
echo Running backend tests...
.venv\Scripts\python.exe -m pytest -q > "%~dp0logs\tests.txt" 2>&1
type "%~dp0logs\tests.txt" | findstr /R "passed failed error"
pause
