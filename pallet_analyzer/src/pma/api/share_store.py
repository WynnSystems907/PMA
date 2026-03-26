from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _json_dumps(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _json_loads(s: str) -> Any:
    try:
        return json.loads(s or "{}")
    except Exception:
        return {}


class ShareStore:
    """
    Minimal share-link storage: token -> payload JSON.
    MVP is local-only. Payload is read-only render state for Streamlit.
    """

    def __init__(self, db_path: str | Path = ".cache/pma/share.sqlite3") -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        con = sqlite3.connect(str(self.db_path), timeout=5.0)
        con.execute("PRAGMA journal_mode=WAL;")
        con.execute("PRAGMA synchronous=NORMAL;")
        con.execute("PRAGMA foreign_keys=ON;")
        con.execute("PRAGMA busy_timeout=5000;")
        return con

    def _init_db(self) -> None:
        con = self._connect()
        try:
            con.execute(
                """
                CREATE TABLE IF NOT EXISTS shared_reports (
                  token TEXT PRIMARY KEY,
                  created_at_utc TEXT NOT NULL,
                  payload_json TEXT NOT NULL
                );
                """
            )
            con.commit()
        finally:
            con.close()

    def save_report(self, payload: Dict[str, Any]) -> str:
        token = uuid.uuid4().hex
        con = self._connect()
        try:
            con.execute(
                "INSERT INTO shared_reports(token, created_at_utc, payload_json) VALUES (?, ?, ?)",
                (token, _utc_now_iso(), _json_dumps(payload)),
            )
            con.commit()
            return token
        finally:
            con.close()

    def load_report(self, token: str) -> Optional[Dict[str, Any]]:
        t = (token or "").strip()
        if not t:
            return None
        con = self._connect()
        try:
            cur = con.execute("SELECT payload_json FROM shared_reports WHERE token=?", (t,))
            row = cur.fetchone()
            if not row:
                return None
            payload = _json_loads(row[0])
            return payload if isinstance(payload, dict) else None
        finally:
            con.close()