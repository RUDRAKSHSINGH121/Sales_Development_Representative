# LeadPilot - PowerShell Launcher
$ErrorActionPreference = "Stop"
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path

$NodeDir = "D:\Users\cursor\resources\app\resources\helpers"
if (Test-Path "$NodeDir\node.exe") {
    $env:PATH = "$NodeDir;$env:PATH"
}

Write-Host "========================================================" -ForegroundColor Cyan
Write-Host "       Starting LeadPilot AI SDR Platform...           " -ForegroundColor Cyan
Write-Host "========================================================" -ForegroundColor Cyan

Write-Host "[1/2] Starting Backend on http://localhost:8000..." -ForegroundColor Green
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$ScriptDir\backend'; & '$ScriptDir\backend\.venv\Scripts\python.exe' -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload"

Write-Host "[2/2] Starting Frontend on http://localhost:3000..." -ForegroundColor Green
Start-Process powershell -ArgumentList "-NoExit", "-Command", "`$env:PATH = '$NodeDir;' + `$env:PATH; cd '$ScriptDir\frontend'; node node_modules\next\dist\bin\next dev -p 3000"

Start-Sleep -Seconds 3
Write-Host "Opening http://localhost:3000 in your browser..." -ForegroundColor Yellow
Start-Process "http://localhost:3000"
