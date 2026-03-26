from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any, Callable, Dict, Optional

from fastapi import APIRouter, Header

from pma.admin.metrics import build_admin_metrics, build_guardrails_snapshot


def _schema_version(schema_path: Path) -> str:
    try:
        raw = schema_path.read_bytes()
        return hashlib.sha256(raw).hexdigest()[:12]
    except Exception:  # noqa: BLE001
        return "unknown"


def build_admin_diag_router(
    *,
    auth_admin: Callable[[Optional[str]], Dict[str, Any]],
    app_db_path: str,
    comps_db_path: str,
    cache_dir: str,
    app_version: str,
    build_ref: str,
):
    router = APIRouter(tags=["admin"])
    schema_path = Path(__file__).resolve().parents[2] / "src" / "pma" / "db" / "app_schema.sql"

    @router.get("/admin/diag")
    def admin_diag(authorization: Optional[str] = Header(default=None)):
        auth_admin(authorization)
        metrics = build_admin_metrics(app_db_path=app_db_path, comps_db_path=comps_db_path, last_minutes=60)
        guardrails = build_guardrails_snapshot(comps_db_path=comps_db_path)
        return {
            "db_path": app_db_path,
            "cache_path": cache_dir,
            "schema_version": _schema_version(schema_path),
            "comps_guardrails": guardrails,
            "cache_hit_rate_last_60m": metrics.get("cache_hit_rate"),
            "version": {
                "app_version": app_version,
                "build_ref": build_ref,
            },
            "flags": {
                "PMA_ENABLE_ADMIN": True,
            },
        }

    return router
