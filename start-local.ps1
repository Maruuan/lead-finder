# Menes Lab — run on THIS Windows computer (needs Docker Desktop running).
# Right-click this file > "Run with PowerShell", or in a terminal:  powershell -ExecutionPolicy Bypass -File .\start-local.ps1
$ErrorActionPreference = "Stop"
Set-Location -Path $PSScriptRoot

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
  Write-Host "Docker Desktop is not installed. Get it from https://www.docker.com/products/docker-desktop/ and run this again." -ForegroundColor Red; exit 1
}
docker info *> $null
if ($LASTEXITCODE -ne 0) { Write-Host "Start Docker Desktop, wait until it says 'Engine running', then run this again." -ForegroundColor Red; exit 1 }

function New-Secret([int]$Bytes) {
  $b = New-Object byte[] $Bytes
  [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($b)
  -join ($b | ForEach-Object { $_.ToString("x2") })
}

if (-not (Test-Path .env)) {
  Write-Host "First run: creating settings (.env) with random secrets..." -ForegroundColor Cyan
  $demo = Read-Host "Use demo Instagram data instead of your Apify account? [Y/n]"
  $files = "docker-compose.yml:docker-compose.fake-apify.yml"
  $token = ""; $actor = ""
  if ($demo -match '^[nN]') {
    $files = "docker-compose.yml"
    $sec = Read-Host "Apify API token (from console.apify.com > Settings > API & Integrations; input hidden)" -AsSecureString
    $token = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec))
    $actor = Read-Host "Apify actor id [BhJHdtyywfaBVAwA0]"
    if (-not $actor) { $actor = "BhJHdtyywfaBVAwA0" }
  }
  @"
# Created by start-local.ps1. Keep this file private.
COMPOSE_PATH_SEPARATOR=:
COMPOSE_FILE=$files
POSTGRES_USER=igl
POSTGRES_PASSWORD=$(New-Secret 24)
POSTGRES_DB=igl
ADMIN_USERNAME=admin
INTERNAL_API_TOKEN=$(New-Secret 32)
APIFY_WEBHOOK_SECRET=$(New-Secret 24)
APIFY_TOKEN=$token
APIFY_ACTOR_ID=$actor
WEB_BIND=127.0.0.1
WEB_PORT=3000
COOKIE_SECURE=true
OLLAMA_BASE_URL=http://host.docker.internal:11434
OLLAMA_MODEL=gpt-oss:20b
SEARXNG_URL=http://host.docker.internal:8080
"@ | Set-Content -Path .env -Encoding ascii
}

Write-Host "Building and starting (first time: 5-10 minutes)..." -ForegroundColor Cyan
docker compose up -d --build
if ($LASTEXITCODE -eq 0) { docker compose up -d --force-recreate --no-deps web }  # never reuse a half-created web container
if ($LASTEXITCODE -ne 0) {
  Write-Host "Start failed. If it says 'port is already allocated', something else uses port 3000: close it, or set WEB_PORT=3001 in .env and run this again." -ForegroundColor Red
  Write-Host "Otherwise copy the messages above and send them to Claude." -ForegroundColor Red; exit 1
}

$port = ((Get-Content .env | Where-Object { $_ -match '^WEB_PORT=' }) -replace 'WEB_PORT=', '')
if (-not $port) { $port = "3000" }
Write-Host "Waiting for the app..." -ForegroundColor Cyan
$ok = $false
for ($i = 0; $i -lt 90; $i++) {
  try { if ((Invoke-WebRequest -UseBasicParsing -TimeoutSec 3 "http://localhost:$port/api/health").StatusCode -eq 200) { $ok = $true; break } } catch { }
  Start-Sleep -Seconds 2
}
if (-not $ok) { Write-Host "Not answering yet. Check:  docker compose ps   and   docker compose logs web" -ForegroundColor Yellow }

$pw = docker compose logs web 2>$null | Select-String -Pattern "password:" | Select-Object -Last 1
Write-Host ""
Write-Host "  Menes Lab is running:  http://localhost:$port" -ForegroundColor Green
if ($pw) { Write-Host "  First login - $($pw.Line.Split('|')[-1].Trim())   (user: admin; change it after logging in)" -ForegroundColor Green }
else { Write-Host "  Log in with your existing password." }
Write-Host "  Stop:  docker compose stop      Start again: run this script."
Start-Process "http://localhost:$port"
