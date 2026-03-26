# PMA VPS Deploy Guide

## 1) Prereqs
- Docker + Docker Compose plugin installed.
- Domain pointing to your VPS.
- Repo checked out at `pallet_analyzer/`.

## 2) Configure env
```bash
cd pallet_analyzer
cp .env.example .env
```
Edit `.env` at minimum:
- `PMA_ENV=prod`
- `PMA_APP_SECRET=<strong random secret>`
- `PMA_ADMIN_EMAILS=<comma-separated admin emails>`
- `PMA_ENABLE_ADMIN=1` (only if you need admin endpoints)
- Stripe vars if billing is enabled.

## 3) Start services
```bash
docker compose --env-file .env up --build -d
```

## 4) Verify
```bash
curl -f http://localhost:${PMA_API_PORT:-8000}/healthz
curl -f http://localhost:${PMA_API_PORT:-8000}/readyz
```

## 5) Reverse proxy
Use Caddy or Nginx to route:
- `https://yourdomain` -> `web` at `${PMA_WEB_PORT}`
- `https://api.yourdomain` -> `api` at `${PMA_API_PORT}`

### Caddy example
```caddyfile
yourdomain.com {
  reverse_proxy 127.0.0.1:3000
}

api.yourdomain.com {
  reverse_proxy 127.0.0.1:8000
}
```

### Nginx example
```nginx
server {
  server_name yourdomain.com;
  location / {
    proxy_pass http://127.0.0.1:3000;
  }
}

server {
  server_name api.yourdomain.com;
  location / {
    proxy_pass http://127.0.0.1:8000;
  }
}
```

## 6) Upgrades
```bash
git pull
docker compose --env-file .env up --build -d
curl -f http://localhost:${PMA_API_PORT:-8000}/readyz
```

## 7) Backups
- DB file at `PMA_DB_PATH` (default `/data/app.sqlite3` in container).
- Take periodic file-level backups of the Docker volume (`pma_data`).

## 8) systemd (optional)
Create a service that runs:
```bash
docker compose --env-file /path/to/.env up -d
```
with restart policy `always`.

## Notes
- Admin endpoints are hidden unless `PMA_ENABLE_ADMIN=1` and user is allowlisted PRO.
- `/readyz` validates DB and cache dir writability; use it for uptime checks.
