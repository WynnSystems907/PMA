from __future__ import annotations

import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable


@dataclass(frozen=True, slots=True)
class RateLimitResult:
    allowed: bool
    retry_after_seconds: float


class RateLimiterSQLite:
    """
    Fixed-window per-minute counter limiter (persisted).
    Keyed by (bucket_key, window_epoch_minute).
    """

    def __init__(self, db_path: str | Path, *, now_monotonic: Callable[[], float] = time.time) -> None:
        self.db_path = Path(db_path)
        self.now = now_monotonic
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
                CREATE TABLE IF NOT EXISTS rate_limits (
                  bucket_key TEXT NOT NULL,
                  window_minute INTEGER NOT NULL,
                  count INTEGER NOT NULL,
                  PRIMARY KEY(bucket_key, window_minute)
                );
                """
            )
            con.commit()
        finally:
            con.close()

    def allow(self, bucket_key: str, *, limit_per_minute: int) -> RateLimitResult:
        now_s = float(self.now())
        window_min = int(now_s // 60)
        retry_after = (window_min + 1) * 60 - now_s

        con = self._connect()
        try:
            cur = con.execute(
                "SELECT count FROM rate_limits WHERE bucket_key=? AND window_minute=?",
                (bucket_key, window_min),
            )
            row = cur.fetchone()
            c = int(row[0]) if row else 0
            if c >= int(limit_per_minute):
                return RateLimitResult(False, max(0.0, retry_after))

            con.execute(
                """
                INSERT INTO rate_limits(bucket_key, window_minute, count)
                VALUES (?, ?, 1)
                ON CONFLICT(bucket_key, window_minute) DO UPDATE SET count=count+1
                """,
                (bucket_key, window_min),
            )
            con.commit()
            return RateLimitResult(True, 0.0)
        finally:
            con.close()

    def current_window_counts(self) -> dict:
        now_s = float(self.now())
        window_min = int(now_s // 60)
        con = self._connect()
        try:
            cur = con.execute(
                "SELECT bucket_key, count FROM rate_limits WHERE window_minute=? ORDER BY count DESC",
                (window_min,),
            )
            return {
                "window_minute": window_min,
                "counts": {str(row[0]): int(row[1] or 0) for row in cur.fetchall()},
            }
        finally:
            con.close()


class CircuitBreakerSQLite:
    """
    Simple circuit breaker:
    - Count failures within a time window; open for cooldown if threshold reached.
    """

    def __init__(self, db_path: str | Path, *, now_time: Callable[[], float] = time.time) -> None:
        self.db_path = Path(db_path)
        self.now = now_time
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
                CREATE TABLE IF NOT EXISTS circuit_breakers (
                  name TEXT PRIMARY KEY,
                  opened_until_epoch REAL,
                  window_start_epoch REAL,
                  failure_count INTEGER NOT NULL,
                  last_error TEXT
                );
                """
            )
            con.commit()
        finally:
            con.close()

    def is_open(self, name: str) -> bool:
        now = float(self.now())
        con = self._connect()
        try:
            cur = con.execute("SELECT opened_until_epoch FROM circuit_breakers WHERE name=?", (name,))
            row = cur.fetchone()
            if not row or row[0] is None:
                return False
            return float(row[0]) > now
        finally:
            con.close()

    def record_success(self, name: str) -> None:
        con = self._connect()
        try:
            con.execute(
                """
                INSERT INTO circuit_breakers(name, opened_until_epoch, window_start_epoch, failure_count, last_error)
                VALUES (?, NULL, NULL, 0, NULL)
                ON CONFLICT(name) DO UPDATE SET
                  opened_until_epoch=NULL,
                  window_start_epoch=NULL,
                  failure_count=0,
                  last_error=NULL
                """,
                (name,),
            )
            con.commit()
        finally:
            con.close()

    def record_failure(self, name: str, *, error: str, fail_threshold: int, window_seconds: int, cooldown_seconds: int) -> None:
        now = float(self.now())
        con = self._connect()
        try:
            cur = con.execute(
                "SELECT opened_until_epoch, window_start_epoch, failure_count FROM circuit_breakers WHERE name=?",
                (name,),
            )
            row = cur.fetchone()
            if not row:
                window_start = now
                count = 1
            else:
                _opened_until, window_start, count = row
                window_start = float(window_start) if window_start is not None else now
                count = int(count)
                if (now - window_start) > float(window_seconds):
                    window_start = now
                    count = 1
                else:
                    count += 1

            opened_until_epoch = None
            if count >= int(fail_threshold):
                opened_until_epoch = now + float(cooldown_seconds)

            con.execute(
                """
                INSERT INTO circuit_breakers(name, opened_until_epoch, window_start_epoch, failure_count, last_error)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(name) DO UPDATE SET
                  opened_until_epoch=excluded.opened_until_epoch,
                  window_start_epoch=excluded.window_start_epoch,
                  failure_count=excluded.failure_count,
                  last_error=excluded.last_error
                """,
                (name, opened_until_epoch, window_start, count, error),
            )
            con.commit()
        finally:
            con.close()

    def get_state(self, name: str) -> dict:
        now = float(self.now())
        con = self._connect()
        try:
            cur = con.execute(
                "SELECT opened_until_epoch, window_start_epoch, failure_count, last_error FROM circuit_breakers WHERE name=?",
                (name,),
            )
            row = cur.fetchone()
            if not row:
                return {
                    "name": name,
                    "is_open": False,
                    "opened_until_epoch": None,
                    "cooldown_remaining_seconds": 0.0,
                    "window_start_epoch": None,
                    "failure_count": 0,
                    "last_error": None,
                }
            opened_until = row[0]
            is_open = opened_until is not None and float(opened_until) > now
            return {
                "name": name,
                "is_open": bool(is_open),
                "opened_until_epoch": opened_until,
                "cooldown_remaining_seconds": max(0.0, float(opened_until) - now) if is_open else 0.0,
                "window_start_epoch": row[1],
                "failure_count": int(row[2] or 0),
                "last_error": row[3],
            }
        finally:
            con.close()
