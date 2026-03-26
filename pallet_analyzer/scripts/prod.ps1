param(
  [string]$EnvFile = ".env"
)

if (-not (Test-Path $EnvFile)) {
  throw "Missing $EnvFile. Copy .env.example to .env and edit values first."
}

docker compose --env-file $EnvFile up --build -d
$apiPort = if ($env:PMA_API_PORT) { $env:PMA_API_PORT } else { "8000" }
Write-Host "Deployed. Verify with: curl http://localhost:$apiPort/readyz"
