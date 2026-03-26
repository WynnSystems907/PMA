from __future__ import annotations

import os
import sqlite3
from pathlib import Path


DEFAULT_DB_PATH = ".cache/pma/app.sqlite3"


def resolve_db_path(db_path: str | Path | None = None) -> Path:
    if db_path is not None:
        return Path(db_path)
    return Path(os.getenv("PMA_DB_PATH", DEFAULT_DB_PATH))


def connect(db_path: str | Path | None = None) -> sqlite3.Connection:
    path = resolve_db_path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(path), timeout=5.0)
    con.execute("PRAGMA journal_mode=WAL;")
    con.execute("PRAGMA synchronous=NORMAL;")
    con.execute("PRAGMA foreign_keys=ON;")
    con.execute("PRAGMA busy_timeout=5000;")
    return con


def init_db(db_path: str | Path | None = None) -> None:
    schema_path = Path(__file__).resolve().parent / "app_schema.sql"
    sql = schema_path.read_text(encoding="utf-8")
    con = connect(db_path)
    try:
        con.executescript(sql)
        try:
            con.execute("ALTER TABLE run_selections ADD COLUMN source TEXT NOT NULL DEFAULT 'AUTO'")
        except Exception:
            pass
        try:
            con.execute("ALTER TABLE run_selections ADD COLUMN memory_applied INTEGER NOT NULL DEFAULT 1")
        except Exception:
            pass
        try:
            con.execute("ALTER TABLE run_selections ADD COLUMN memory_reason TEXT")
        except Exception:
            pass
        try:
            con.execute("ALTER TABLE resolutions ADD COLUMN behavior TEXT NOT NULL DEFAULT 'SUGGEST'")
        except Exception:
            pass
        try:
            con.execute("ALTER TABLE users ADD COLUMN stripe_subscription_id TEXT")
        except Exception:
            pass
        try:
            con.execute("ALTER TABLE users ADD COLUMN cancel_at_period_end INTEGER NOT NULL DEFAULT 0")
        except Exception:
            pass
        try:
            con.execute("ALTER TABLE users ADD COLUMN current_period_end_utc TEXT")
        except Exception:
            pass
        try:
            con.execute("ALTER TABLE runs ADD COLUMN name TEXT")
        except Exception:
            pass
        try:
            con.execute("ALTER TABLE runs ADD COLUMN updated_at_utc TEXT")
        except Exception:
            pass
        try:
            con.execute("ALTER TABLE runs ADD COLUMN last_report_at_utc TEXT")
        except Exception:
            pass
        try:
            con.execute("ALTER TABLE runs ADD COLUMN current_bid REAL")
        except Exception:
            pass
        try:
            con.execute("ALTER TABLE runs ADD COLUMN buyers_premium_pct REAL")
        except Exception:
            pass
        try:
            con.execute("ALTER TABLE runs ADD COLUMN buyers_premium_fixed REAL")
        except Exception:
            pass
        try:
            con.execute("ALTER TABLE runs ADD COLUMN inbound_freight REAL")
        except Exception:
            pass
        try:
            con.execute("ALTER TABLE runs ADD COLUMN tax_fees REAL")
        except Exception:
            pass
        try:
            con.execute("ALTER TABLE runs ADD COLUMN all_in_cost REAL")
        except Exception:
            pass
        try:
            con.execute("ALTER TABLE runs ADD COLUMN allocation_method TEXT NOT NULL DEFAULT 'resale_weighted'")
        except Exception:
            pass
        try:
            con.execute("ALTER TABLE run_lines ADD COLUMN updated_at_utc TEXT")
        except Exception:
            pass
        con.execute("UPDATE runs SET updated_at_utc=COALESCE(updated_at_utc, created_at_utc)")
        con.execute("UPDATE runs SET last_report_at_utc=COALESCE(last_report_at_utc, NULL)")
        con.execute("UPDATE run_lines SET updated_at_utc=COALESCE(updated_at_utc, created_at_utc)")
        con.execute(
            """
            CREATE TABLE IF NOT EXISTS user_settings (
              user_id TEXT PRIMARY KEY,
              memory_mode TEXT NOT NULL DEFAULT 'AUTO_WHEN_SAFE',
              memory_confidence_threshold REAL NOT NULL DEFAULT 0.85,
              updated_at_utc TEXT NOT NULL
            )
            """
        )
        con.commit()
    finally:
        con.close()
