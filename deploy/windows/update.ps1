<# Pull the latest code and redeploy. Run as Administrator: C:\SAM\deploy\windows\update.ps1 #>
param([string]$Root = "C:\SAM", [string]$Branch = "main")
$ErrorActionPreference = "Stop"
Set-Location $Root
& "$Root\deploy\windows\backup.ps1"
git fetch origin $Branch
git checkout $Branch
git pull origin $Branch
Set-Location "$Root\backend"
& .\.venv\Scripts\pip.exe install -r requirements.txt
& .\.venv\Scripts\python.exe manage.py migrate --noinput
& .\.venv\Scripts\python.exe manage.py collectstatic --noinput
Set-Location "$Root\frontend"
& npm ci
& npm run build
nssm restart SAM-API
if (Get-Service SAM-Caddy -ErrorAction SilentlyContinue) { nssm restart SAM-Caddy }
Write-Host "SAM updated." -ForegroundColor Green
