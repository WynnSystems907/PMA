from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Optional

from pma.db.app_db import connect, init_db


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


class ShareStore:
    def __init__(self, db_path: str | Path | None = None) -> None:
        self.db_path = db_path
        init_db(self.db_path)

    def create_token(self, *, run_id: str, user_id: str, ttl_days: int, access_mode: str = "read_only") -> Dict[str, Any]:
        token = secrets.token_urlsafe(24)
        created = datetime.now(timezone.utc)
        expires = created + timedelta(days=max(1, int(ttl_days)))
        con = connect(self.db_path)
        try:
            con.execute(
                """
                INSERT INTO share_tokens(token, run_id, user_id, created_at_utc, expires_at_utc, access_mode)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    token,
                    run_id,
                    user_id,
                    created.replace(microsecond=0).isoformat(),
                    expires.replace(microsecond=0).isoformat(),
                    access_mode,
                ),
            )
            con.commit()
        finally:
            con.close()
        return {
            "token": token,
            "run_id": run_id,
            "user_id": user_id,
            "created_at_utc": created.replace(microsecond=0).isoformat(),
            "expires_at_utc": expires.replace(microsecond=0).isoformat(),
            "access_mode": access_mode,
        }

    def get_token(self, token: str) -> Optional[Dict[str, Any]]:
        t = (token or "").strip()
        if not t:
            return None
        con = connect(self.db_path)
        try:
            cur = con.execute(
                """
                SELECT token, run_id, user_id, created_at_utc, expires_at_utc, access_mode
                FROM share_tokens WHERE token=?
                """,
                (t,),
            )
            row = cur.fetchone()
            if not row:
                return None
            return {
                "token": row[0],
                "run_id": row[1],
                "user_id": row[2],
                "created_at_utc": row[3],
                "expires_at_utc": row[4],
                "access_mode": row[5],
            }
        finally:
            con.close()

    def is_expired(self, token_row: Dict[str, Any]) -> bool:
        try:
            exp = datetime.fromisoformat(str(token_row.get("expires_at_utc")))
        except Exception:
            return True
        return datetime.now(timezone.utc) > exp
