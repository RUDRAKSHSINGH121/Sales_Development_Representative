$envPath = Join-Path $PSScriptRoot "backend\.env"
Write-Host ""
Write-Host "=== LeadPilot - Lead sources setup ===" -ForegroundColor Cyan
Write-Host "Paste your API keys below. Press Enter on a line to keep the current value."
Write-Host "  Hunter.io key: https://hunter.io/api-keys"
Write-Host "  Apollo.io key: Apollo > Settings > Integrations > API (create a MASTER key)"
Write-Host ""
function Ask($label) {
  $sec = Read-Host $label -AsSecureString
  $plain = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec))
  return ($plain -replace '\s', '')
}
$hunter = Ask "Hunter.io API key (hidden)"
$apollo = Ask "Apollo.io API key (hidden)"

$lines = @(Get-Content $envPath)
function SetKey($name, $value) {
  if (-not $value) { return }
  $script:lines = @($script:lines | Where-Object { $_ -notmatch "^$name=" })
  $script:lines += "$name=$value"
  Write-Host "  saved $name" -ForegroundColor Green
}
SetKey "HUNTER_API_KEY" $hunter
SetKey "APOLLO_API_KEY" $apollo
Set-Content -Path $envPath -Value $lines -Encoding ASCII

Write-Host ""
Write-Host "Restarting LeadPilot so the change takes effect..."
Start-Process -FilePath (Join-Path $PSScriptRoot "restart.bat") -WorkingDirectory $PSScriptRoot
Start-Sleep -Seconds 3
