$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$timestamp = Get-Date -Format "yyyyMMdd-HHmmss"
$backupDir = Join-Path $PSScriptRoot "backups"
New-Item -ItemType Directory -Force -Path $backupDir | Out-Null
$backupFile = Join-Path $backupDir "gbob-$timestamp.sql"
$password = (Get-Content .env | Where-Object { $_ -match '^POSTGRES_PASSWORD=(.*)$' } | Select-Object -First 1) -replace '^POSTGRES_PASSWORD=', ''
$env:PGPASSWORD = $password
docker compose exec -T db pg_dump -U gbob -d gbob > $backupFile
Write-Output $backupFile
