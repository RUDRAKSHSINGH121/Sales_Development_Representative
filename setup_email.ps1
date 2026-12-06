$envPath = Join-Path $PSScriptRoot "backend\.env"
Write-Host ""
Write-Host "=== LeadPilot - Email sending setup ===" -ForegroundColor Cyan
Write-Host "This saves your Gmail address and Gmail App Password into backend\.env"
Write-Host "(Get the App Password at https://myaccount.google.com/apppasswords)"
Write-Host ""
$user = Read-Host "Your Gmail address"
$sec  = Read-Host "Your 16-letter App Password (typing is hidden)" -AsSecureString
$pass = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec))
$user = $user.Trim()
$pass = ($pass -replace '\s', '')

if (-not ($user -match '^[^@\s]+@[^@\s]+\.[^@\s]+$')) { Write-Host "That doesn't look like an email address. Nothing was saved." -ForegroundColor Red; Read-Host "Press Enter to close"; exit 1 }
if ($pass.Length -ne 16) { Write-Host "App Password should be 16 letters (you entered $($pass.Length)). Saving anyway." -ForegroundColor Yellow }

$lines = Get-Content $envPath
$lines = $lines | Where-Object { $_ -notmatch '^SMTP_USER=' -and $_ -notmatch '^SMTP_PASSWORD=' }
$lines += "SMTP_USER=$user"
$lines += "SMTP_PASSWORD=$pass"
Set-Content -Path $envPath -Value $lines -Encoding ASCII

Write-Host ""
Write-Host "Saved to $envPath" -ForegroundColor Green
Write-Host "Restarting LeadPilot so the change takes effect..."
Start-Process -FilePath (Join-Path $PSScriptRoot "restart.bat") -WorkingDirectory $PSScriptRoot
Start-Sleep -Seconds 3
