# Pallet Manifest Analyzer (PMA)

**North Star (MVP):**
Upload a CSV pallet manifest -> generate honest Variant Cards (multiple plausible sold-comp variants) ->
user confirms comps -> profit + ROI + recommended max bid report.

## Integration with Scout (MVP choice)
PMA reuses Scout's existing eBay SOLD comps ingestion **in-process**:
- `app/scout_engine/collectors/ebay_comps.py :: EbayCompsCollector`
  - `fetch_sold_comps(keywords: str) -> FetchResult`
  - `parse(fetched: FetchResult) -> Iterable[dict]` (dict keys: `price`, `title`, `sold_date`)
- **Non-negotiable:** PMA must not duplicate eBay parsing logic.

PMA is a separate python package (`pma`) but imports Scout (`app.*`) via **PYTHONPATH**.
This keeps PMA standalone-friendly while still moving fast in a monorepo-style setup.

## Local dev setup

### 1) Install PMA package (editable)
From the Scout repo root (the directory that contains the `app/` folder):
```bash
cd pallet_analyzer
python -m pip install -e .
```

### 2) Make Scout importable (required)
Still from `pallet_analyzer/` (or anywhere), ensure PYTHONPATH points at Scout repo root.

Linux/macOS:
```bash
export PYTHONPATH="$(pwd)/.."
```

Windows PowerShell:
```powershell
$env:PYTHONPATH = (Resolve-Path ..).Path
```

### 3) Run tests
```bash
pytest
```

### 4) Smoke import
```bash
python -c "import app.scout_engine.collectors.ebay_comps"
```

## Notes
- If you intentionally want to run tests without Scout available:
  - set `ALLOW_NO_SCOUT=1` to skip the import-check test.

## Docker Compose (One Command)
1. Copy env file:
```bash
cp .env.example .env
```
2. Start API + web:
```bash
docker compose --env-file .env up --build
```

Endpoints:
- API health: `http://localhost:8000/healthz`
- API ready: `http://localhost:8000/readyz`
- Web: `http://localhost:3000`

Scout caveat:
- PMA comp collection reuses Scout imports (`app.*`). If your deployment excludes Scout code, comp collection paths may fail unless Scout modules are present in the runtime image/volume.
