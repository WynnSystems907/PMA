from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


class CompsRequestLog:
    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init()

    def _connect(self) -> sqlite3.Connection:
        con = sqlite3.connect(str(self.db_path), timeout=5.0)
        con.execute("PRAGMA journal_mode=WAL;")
        con.execute("PRAGMA synchronous=NORMAL;")
        con.execute("PRAGMA busy_timeout=5000;")
        return con

    def _init(self) -> None:
        con = self._connect()
        try:
            con.execute(
                """
                CREATE TABLE IF NOT EXISTS comps_requests (
                  id INTEGER PRIMARY KEY AUTOINCREMENT,
                  ts_utc TEXT NOT NULL,
                  user_id TEXT,
                  query TEXT NOT NULL,
                  cached INTEGER NOT NULL,
                  status TEXT NOT NULL,
                  duration_ms INTEGER NOT NULL,
                  error TEXT
                );
                """
            )
            con.commit()
        finally:
            con.close()

    def log(
        self,
        *,
        user_id: str,
        query: str,
        cached: bool,
        status: str,
        duration_ms: int,
        error: Optional[str] = None,
    ) -> None:
        con = self._connect()
        try:
            con.execute(
                "INSERT INTO comps_requests(ts_utc,user_id,query,cached,status,duration_ms,error) VALUES (?,?,?,?,?,?,?)",
                (_utc_now_iso(), user_id, query, 1 if cached else 0, status, int(duration_ms), error),
            )
            con.commit()
        finally:
            con.close()

    def summarize(self, *, last_minutes: int = 60) -> dict:
        con = self._connect()
        try:
            cur = con.execute(
                """
                SELECT status, COUNT(*) FROM comps_requests
                WHERE ts_utc >= datetime('now', ?)
                GROUP BY status
                """,
                (f"-{int(last_minutes)} minutes",),
            )
            counts = {row[0]: int(row[1]) for row in cur.fetchall()}

            cur2 = con.execute(
                """
                SELECT
                  SUM(CASE WHEN cached=1 THEN 1 ELSE 0 END) as hits,
                  COUNT(*) as total
                FROM comps_requests
                WHERE ts_utc >= datetime('now', ?)
                """,
                (f"-{int(last_minutes)} minutes",),
            )
            row = cur2.fetchone() or (0, 0)
            hits = int(row[0] or 0)
            total = int(row[1] or 0)
            return {
                "counts": counts,
                "cache_hit_rate": (hits / total) if total > 0 else None,
                "total": total,
            }
        finally:
            con.close()

    def summarize_metrics(self, *, last_minutes: int = 60) -> dict:
        return self.summarize(last_minutes=last_minutes)
