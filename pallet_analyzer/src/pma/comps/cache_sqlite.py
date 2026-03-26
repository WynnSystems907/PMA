from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Optional


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _parse_iso(dt: str) -> datetime:
    # Expect ISO8601 with timezone; produced by _utc_now_iso().
    return datetime.fromisoformat(dt)


def normalize_query(q: str) -> str:
    q = (q or "").strip().lower()
    return " ".join(q.split())


def _json_dumps(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _json_loads(s: str) -> Any:
    return json.loads(s)


@dataclass(frozen=True, slots=True)
class CacheRow:
    query: str
    fetched_at_utc: str
    ttl_seconds: int
    median: Optional[float]
    p25: Optional[float]
    p75: Optional[float]
    n_prices: int
    parsed_items: int
    examples: Any
    meta: Any


class SQLiteCache:
    """
    Simple SQLite cache for comps stats keyed by normalized query.

    - WAL mode for better concurrent read behavior.
    - TTL enforced on reads.
    """

    def __init__(self, db_path: str | Path, ttl_seconds: int = 86400, now_func: Optional[Callable[[], datetime]] = None) -> None:
        self.db_path = Path(db_path)
        self.ttl_seconds = int(ttl_seconds)
        self.now_func = now_func or (lambda: datetime.now(timezone.utc))
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        con = sqlite3.connect(str(self.db_path), timeout=5.0)
        con.execute("PRAGMA journal_mode=WAL;")
        con.execute("PRAGMA synchronous=NORMAL;")
        con.execute("PRAGMA foreign_keys=ON;")
        # busy_timeout is milliseconds.
        con.execute("PRAGMA busy_timeout=5000;")
        return con

    def _init_db(self) -> None:
        con = self._connect()
        try:
            con.execute(
                """
                CREATE TABLE IF NOT EXISTS comps_cache (
                  query TEXT PRIMARY KEY,
                  fetched_at_utc TEXT NOT NULL,
                  ttl_seconds INTEGER NOT NULL,
                  median REAL,
                  p25 REAL,
                  p75 REAL,
                  n_prices INTEGER NOT NULL,
                  parsed_items INTEGER NOT NULL,
                  examples_json TEXT NOT NULL,
                  meta_json TEXT NOT NULL
                );
                """
            )
            con.commit()
        finally:
            con.close()

    def _read_row(self, qn: str) -> Optional[CacheRow]:
        con = self._connect()
        try:
            cur = con.execute(
                """
                SELECT query, fetched_at_utc, ttl_seconds, median, p25, p75,
                       n_prices, parsed_items, examples_json, meta_json
                FROM comps_cache
                WHERE query = ?
                """,
                (qn,),
            )
            row = cur.fetchone()
            if not row:
                return None
            return CacheRow(
                query=row[0],
                fetched_at_utc=row[1],
                ttl_seconds=int(row[2]),
                median=row[3],
                p25=row[4],
                p75=row[5],
                n_prices=int(row[6]),
                parsed_items=int(row[7]),
                examples=_json_loads(row[8]),
                meta=_json_loads(row[9]),
            )
        finally:
            con.close()

    def get(self, query: str) -> Optional[CacheRow]:
        qn = normalize_query(query)
        row = self._read_row(qn)
        if row is None:
            return None

        fetched_at = _parse_iso(row.fetched_at_utc)
        expires = fetched_at + timedelta(seconds=int(row.ttl_seconds))
        if self.now_func() > expires:
            return None
        return row

    def get_stale(self, query: str) -> Optional[CacheRow]:
        qn = normalize_query(query)
        return self._read_row(qn)

    def set(
        self,
        query: str,
        *,
        median: Optional[float],
        p25: Optional[float],
        p75: Optional[float],
        n_prices: int,
        parsed_items: int,
        examples: Any,
        meta: Any,
        ttl_seconds: Optional[int] = None,
    ) -> None:
        qn = normalize_query(query)
        ttl = int(ttl_seconds) if ttl_seconds is not None else self.ttl_seconds
        con = self._connect()
        try:
            con.execute(
                """
                INSERT INTO comps_cache (
                  query, fetched_at_utc, ttl_seconds,
                  median, p25, p75,
                  n_prices, parsed_items,
                  examples_json, meta_json
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(query) DO UPDATE SET
                  fetched_at_utc=excluded.fetched_at_utc,
                  ttl_seconds=excluded.ttl_seconds,
                  median=excluded.median,
                  p25=excluded.p25,
                  p75=excluded.p75,
                  n_prices=excluded.n_prices,
                  parsed_items=excluded.parsed_items,
                  examples_json=excluded.examples_json,
                  meta_json=excluded.meta_json
                """,
                (
                    qn,
                    _utc_now_iso(),
                    ttl,
                    median,
                    p25,
                    p75,
                    int(n_prices),
                    int(parsed_items),
                    _json_dumps(examples),
                    _json_dumps(meta),
                ),
            )
            con.commit()
        finally:
            con.close()
