from __future__ import annotations

import io
import json
import platform
import sys
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional

from pma.db.app_db import connect


def _json_bytes(obj: Any) -> bytes:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8")


def _redact_user_id(user_id: Optional[str]) -> str:
    raw = (user_id or "").strip()
    if not raw:
        return ""
    return f"{raw[:6]}***"


def _collect_comps_log_rows(*, comps_db_path: str | Path, user_id: str, limit: int = 200) -> List[Dict[str, Any]]:
    con = connect(comps_db_path)
    try:
        cur = con.execute(
            """
            SELECT ts_utc, user_id, query, cached, status, duration_ms, error
            FROM comps_requests
            WHERE user_id=?
            ORDER BY id DESC
            LIMIT ?
            """,
            (user_id, int(limit)),
        )
        out = []
        for row in cur.fetchall():
            out.append(
                {
                    "ts_utc": row[0],
                    "user_id": _redact_user_id(row[1]),
                    "query": row[2],
                    "cached": bool(row[3]),
                    "status": row[4],
                    "duration_ms": int(row[5] or 0),
                    "error": row[6],
                }
            )
        return out
    except Exception:
        return []
    finally:
        con.close()


def build_debug_bundle_bytes(
    *,
    app_db_path: str | Path,
    comps_db_path: str | Path,
    run: Dict[str, Any],
    lines_dto: List[Dict[str, Any]],
    report: Dict[str, Any],
    artifact: Optional[Dict[str, Any]] = None,
    admin_enabled: bool = False,
) -> bytes:
    run_out = dict(run or {})
    run_out["user_id"] = _redact_user_id(run_out.get("user_id"))

    provenance = []
    variants_snapshot = {}
    for line in lines_dto:
        meta = dict((line.get("debug_meta") or {}))
        provenance.append(
            {
                "line_id": line.get("line_id"),
                "canonical_key": line.get("canonical_key"),
                "query_winner": meta.get("query_winner"),
                "queries_attempted_count": meta.get("queries_attempted_count"),
                "comps_source": meta.get("comps_source"),
                "duration_ms": meta.get("duration_ms"),
                "excluded_counts": meta.get("excluded_counts"),
            }
        )
        sel = line.get("selected") or {}
        variants_snapshot[str(line.get("line_id"))] = {
            "variant_key": sel.get("variant_key"),
            "pricing_mode": sel.get("pricing_mode"),
            "custom_price": sel.get("custom_price"),
            "source": sel.get("source"),
            "memory_applied": sel.get("memory_applied"),
        }

    env_json = {
        "python_version": sys.version.split()[0],
        "platform": platform.platform(),
        "feature_flags": {
            "admin_enabled": bool(admin_enabled),
        },
    }

    comps_log = _collect_comps_log_rows(
        comps_db_path=comps_db_path,
        user_id=str(run.get("user_id") or ""),
    )

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("run.json", _json_bytes(run_out))
        zf.writestr("lines.json", _json_bytes(lines_dto))
        zf.writestr("report.json", _json_bytes(report))
        zf.writestr("variants_snapshot.json", _json_bytes(variants_snapshot))
        zf.writestr("provenance.json", _json_bytes(provenance))
        zf.writestr("comps_log.json", _json_bytes(comps_log))
        zf.writestr("env.json", _json_bytes(env_json))
        if artifact is not None:
            zf.writestr("artifact.json", _json_bytes(artifact))
    return buf.getvalue()

