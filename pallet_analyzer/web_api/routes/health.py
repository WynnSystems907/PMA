from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any, Dict

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from pma.db.app_db import connect, init_db


def _check_readiness(*, db_path: str, cache_dir: str) -> Dict[str, Any]:
    checks: Dict[str, Any] = {
        "db_connect": False,
        "db_schema": False,
        "cache_write": False,
    }
    errors = []

    try:
        con = connect(db_path)
        try:
            con.execute("SELECT 1")
            checks["db_connect"] = True
        finally:
            con.close()
    except Exception as exc:  # noqa: BLE001
        errors.append(f"db_connect:{type(exc).__name__}:{exc}")

    try:
        init_db(db_path)
        checks["db_schema"] = True
    except Exception as exc:  # noqa: BLE001
        errors.append(f"db_schema:{type(exc).__name__}:{exc}")

    try:
        p = Path(cache_dir)
        p.mkdir(parents=True, exist_ok=True)
        probe = p / ".readyz_probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
        checks["cache_write"] = True
    except Exception as exc:  # noqa: BLE001
        errors.append(f"cache_write:{type(exc).__name__}:{exc}")

    return {
        "ok": all(bool(v) for v in checks.values()),
        "checks": checks,
        "errors": errors,
    }


def build_health_router(*, db_path: str, cache_dir: str):
    router = APIRouter(tags=["health"])

    @router.get("/healthz")
    def healthz():
        return {"ok": True, "service": "pma-api"}

    @router.get("/readyz")
    def readyz():
        out = _check_readiness(db_path=db_path, cache_dir=cache_dir)
        if out["ok"]:
            return out
        return JSONResponse(status_code=503, content=out)

    return router
