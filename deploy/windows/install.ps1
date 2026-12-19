<#
  SAM ERP - one-time installer for Windows Server 2022.
  Run in an elevated PowerShell (Run as Administrator):
      Set-ExecutionPolicy -Scope Process Bypass -Force
      C:\SAM\deploy\windows\install.ps1 -DbPassword "StrongPass#1" -Domain "game.samalube-oil.com"
  The repository must already be at C:\SAM (git clone https://github.com/xxSami1995/SAM- C:\SAM).
#>
param(
  [Parameter(Mandatory = $true)][string]$DbPassword,
  [string]$Domain = "game.samalube-oil.com",
  [string]$Root = "C:\SAM",
  [switch]$NoDemo
)
$ErrorActionPreference = "Stop"
function Step($m) { Write-Host "`n==> $m" -ForegroundColor Green }

Step "Installing prerequisites with winget (Python, PostgreSQL, Node.js, Caddy, NSSM, Git)"
$pkgs = @("Python.Python.3.12", "OpenJS.NodeJS.LTS", "CaddyServer.Caddy", "NSSM.NSSM", "Git.Git")
foreach ($p in $pkgs) { winget install --id $p -e --silent --accept-package-agreements --accept-source-agreements --scope machine 2>$null }
if (-not (Test-Path "C:\Program Files\PostgreSQL\16\bin\psql.exe")) {
  winget install --id PostgreSQL.PostgreSQL.16 -e --silent --accept-package-agreements --accept-source-agreements `
    --override "--mode unattended --unattendedmodeui none --superpassword `"$DbPassword`" --servicename postgresql-16 --serverport 5432"
}
$env:Path = [System.Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [System.Environment]::GetEnvironmentVariable("Path", "User")
$pgbin = "C:\Program Files\PostgreSQL\16\bin"
$py = (Get-Command python).Source
$nssm = (Get-Command nssm).Source
$caddy = (Get-Command caddy).Source
New-Item -ItemType Directory -Force "$Root\logs", "$Root\backups" | Out-Null

Step "Creating PostgreSQL database 'sam'"
$env:PGPASSWORD = $DbPassword
$exists = & "$pgbin\psql.exe" -U postgres -h 127.0.0.1 -tAc "SELECT 1 FROM pg_roles WHERE rolname='sam'"
if (-not $exists) { & "$pgbin\psql.exe" -U postgres -h 127.0.0.1 -c "CREATE ROLE sam LOGIN PASSWORD '$DbPassword';" }
$dbx = & "$pgbin\psql.exe" -U postgres -h 127.0.0.1 -tAc "SELECT 1 FROM pg_database WHERE datname='sam'"
if (-not $dbx) { & "$pgbin\psql.exe" -U postgres -h 127.0.0.1 -c "CREATE DATABASE sam OWNER sam ENCODING 'UTF8' TEMPLATE template0;" }

Step "Backend: virtualenv, packages, settings"
Set-Location "$Root\backend"
if (-not (Test-Path ".venv")) { & $py -m venv .venv }
& .\.venv\Scripts\python.exe -m pip install --upgrade pip
& .\.venv\Scripts\pip.exe install -r requirements.txt
if (-not (Test-Path ".env")) {
  $secret = -join ((48..57) + (65..90) + (97..122) | Get-Random -Count 50 | ForEach-Object { [char]$_ })
  @"
SAM_SECRET_KEY=$secret
SAM_DEBUG=0
SAM_ALLOWED_HOSTS=$Domain,localhost,127.0.0.1
SAM_CSRF_ORIGINS=https://$Domain
SAM_DB_NAME=sam
SAM_DB_USER=sam
SAM_DB_PASSWORD=$DbPassword
SAM_DB_HOST=127.0.0.1
SAM_DB_PORT=5432
"@ | Out-File -Encoding ascii ".env"
}
& .\.venv\Scripts\python.exe manage.py migrate --noinput
& .\.venv\Scripts\python.exe manage.py collectstatic --noinput
if (-not $NoDemo) { & .\.venv\Scripts\python.exe manage.py seed_demo }

Step "Frontend: build static site"
Set-Location "$Root\frontend"
& npm ci
& npm run build

Step "Windows services (SAM-API via waitress, SAM-Caddy)"
& $nssm stop SAM-API 2>$null; & $nssm remove SAM-API confirm 2>$null
& $nssm install SAM-API "$Root\backend\.venv\Scripts\waitress-serve.exe" "--listen=127.0.0.1:8000 --threads=8 sam.wsgi:application"
& $nssm set SAM-API AppDirectory "$Root\backend"
& $nssm set SAM-API AppStdout "$Root\logs\api.log"
& $nssm set SAM-API AppStderr "$Root\logs\api-error.log"
& $nssm set SAM-API Start SERVICE_AUTO_START
& $nssm set SAM-API DependOnService postgresql-16
& $nssm start SAM-API

(Get-Content "$Root\deploy\windows\Caddyfile") -replace "game\.samalube-oil\.com", $Domain | Set-Content "$Root\Caddyfile"
& $nssm stop SAM-Caddy 2>$null; & $nssm remove SAM-Caddy confirm 2>$null
& $nssm install SAM-Caddy $caddy "run --config `"$Root\Caddyfile`" --adapter caddyfile"
& $nssm set SAM-Caddy AppDirectory $Root
& $nssm set SAM-Caddy AppStdout "$Root\logs\caddy.log"
& $nssm set SAM-Caddy AppStderr "$Root\logs\caddy-error.log"
& $nssm set SAM-Caddy Start SERVICE_AUTO_START
& $nssm start SAM-Caddy

Step "Firewall (80, 443)"
New-NetFirewallRule -DisplayName "SAM HTTP" -Direction Inbound -Protocol TCP -LocalPort 80 -Action Allow -ErrorAction SilentlyContinue | Out-Null
New-NetFirewallRule -DisplayName "SAM HTTPS" -Direction Inbound -Protocol TCP -LocalPort 443 -Action Allow -ErrorAction SilentlyContinue | Out-Null

Step "Daily database backup at 02:00"
$action = New-ScheduledTaskAction -Execute "powershell.exe" -Argument "-NoProfile -ExecutionPolicy Bypass -File `"$Root\deploy\windows\backup.ps1`""
$trigger = New-ScheduledTaskTrigger -Daily -At 2am
Register-ScheduledTask -TaskName "SAM-Backup" -Action $action -Trigger $trigger -User "SYSTEM" -RunLevel Highest -Force | Out-Null

Write-Host "`nSAM ERP is installed: https://$Domain  (demo users password: Sama@2026, change it after first login)" -ForegroundColor Cyan
