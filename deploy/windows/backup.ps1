<# Daily PostgreSQL backup with 30-day retention. Restore: pg_restore -U sam -h 127.0.0.1 -d sam --clean <file> #>
param([string]$Root = "C:\SAM", [int]$KeepDays = 30)
$envFile = Get-Content "$Root\backend\.env" | Where-Object { $_ -match "=" }
$cfg = @{}; foreach ($l in $envFile) { $k, $v = $l -split "=", 2; $cfg[$k.Trim()] = $v.Trim() }
$env:PGPASSWORD = $cfg["SAM_DB_PASSWORD"]
$dir = "$Root\backups"; New-Item -ItemType Directory -Force $dir | Out-Null
$file = Join-Path $dir ("sam_" + (Get-Date -Format "yyyyMMdd_HHmm") + ".dump")
& "C:\Program Files\PostgreSQL\16\bin\pg_dump.exe" -U $cfg["SAM_DB_USER"] -h 127.0.0.1 -F c -f $file $cfg["SAM_DB_NAME"]
Get-ChildItem $dir -Filter "sam_*.dump" | Where-Object { $_.LastWriteTime -lt (Get-Date).AddDays(-$KeepDays) } | Remove-Item -Force
Write-Host "Backup written: $file"
