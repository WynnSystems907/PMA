#!/usr/bin/env bash
set -euo pipefail

API_PORT="${PMA_API_PORT:-8000}"
WEB_PORT="${PMA_WEB_PORT:-3000}"

export PMA_ENV="${PMA_ENV:-dev}"
export PMA_APP_SECRET="${PMA_APP_SECRET:-dev_secret_change_me_please}"
export PMA_DB_PATH="${PMA_DB_PATH:-.cache/pma/app.sqlite3}"
export PMA_CACHE_DIR="${PMA_CACHE_DIR:-.cache/pma}"
export PMA_WEB_ORIGINS="${PMA_WEB_ORIGINS:-http://localhost:${WEB_PORT}}"
export NEXT_PUBLIC_PMA_API_BASE_URL="${NEXT_PUBLIC_PMA_API_BASE_URL:-http://localhost:${API_PORT}}"

python -m uvicorn web_api.main:app --host 0.0.0.0 --port "${API_PORT}" &
API_PID=$!

(
  cd web_next
  npm run dev -- --hostname 0.0.0.0 --port "${WEB_PORT}"
) &
WEB_PID=$!

trap 'kill $API_PID $WEB_PID' INT TERM
wait
