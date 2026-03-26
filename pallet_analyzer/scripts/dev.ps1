param(
  [string]$RepoRoot = (Get-Location).Path,
  [int]$ApiPort = 8000,
  [int]$WebPort = 3000
)

$pa = Resolve-Path $RepoRoot
Set-Location $pa

if (-not $env:PMA_ENV) { $env:PMA_ENV = "dev" }
if (-not $env:PMA_APP_SECRET) { $env:PMA_APP_SECRET = "dev_secret_change_me_please" }
if (-not $env:PMA_DB_PATH) { $env:PMA_DB_PATH = ".cache\pma\app.sqlite3" }
if (-not $env:PMA_CACHE_DIR) { $env:PMA_CACHE_DIR = ".cache\pma" }
$env:PMA_WEB_ORIGINS = "http://localhost:$WebPort"
$env:NEXT_PUBLIC_PMA_API_BASE_URL = "http://localhost:$ApiPort"

Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$pa'; python -m uvicorn web_api.main:app --host 0.0.0.0 --port $ApiPort"
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$pa\web_next'; npm run dev -- --hostname 0.0.0.0 --port $WebPort"

Write-Host "API: http://localhost:$ApiPort"
Write-Host "Web: http://localhost:$WebPort"
