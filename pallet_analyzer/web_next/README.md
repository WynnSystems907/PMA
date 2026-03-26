# PMA Next.js Frontend (B1.1)

Next.js App Router scaffold for PMA SaaS UI, branded as **Pallet Manifest Analyzer by Wynn Systems**.

## Features in this milestone

- Auth routes: `/login`, `/register`, `/logout`
- Home route: `/` (protected)
- FastAPI auth wiring:
  - `POST /auth/register`
  - `POST /auth/login`
  - `GET /me` with Bearer token
- Token persistence:
  - `localStorage` (`pma_token`)
  - cookie (`pma_token`) for middleware route guard
- Home shell layout:
  - Header: brand + plan/email + logout
  - Sidebar with auto-pick mode selector + New Run action
  - Main upload wired to run upload API
  - Right report placeholder
  - Footer branding
- Run API wiring:
  - `POST /runs`
  - `POST /runs/{run_id}/manifest` (multipart CSV)
  - `GET /runs/{run_id}/lines`
- Run ID persistence in browser (`pma_run_id`)
- Lines table rendering from `RunLineDTO`
- Status chips and `Show only Needs Review` filter
- Truncation banner for FREE caps

## Run

1. Start PMA FastAPI backend (from `pallet_analyzer/`):
```bash
python -m uvicorn web_api.main:app --host 0.0.0.0 --port 8000
```

2. Start Next app:
```bash
cd pallet_analyzer/web_next
npm install
cp .env.example .env.local
npm run dev
```

3. Open:
- `http://localhost:3000`

## Environment

`.env.local`
```bash
NEXT_PUBLIC_PMA_API_BASE_URL=http://localhost:8000
```

## Notes

- Middleware checks for `pma_token` cookie on protected routes.
- Home page also validates token via `/me` and redirects to `/login` if invalid.
- CORS origin should include `http://localhost:3000` via API env `PMA_WEB_ORIGINS`.
- Report panel is still placeholder in B1.1.
