from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _json_dumps(obj: Any) -> str:
    return json.dumps(obj or {}, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _json_loads(s: str) -> Any:
    try:
        return json.loads(s or "{}")
    except Exception:
        return {}


class ResolutionStore:
    """
    SQLite-backed resolution memory:
      (user_id, canonical_key) -> chosen_variant_key + pricing_mode + optional custom_price
    """

    def __init__(self, db_path: str | Path = ".cache/pma/resolutions.sqlite3") -> None:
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

    def _schema_sql(self) -> str:
        schema_path = Path(__file__).resolve().parents[1] / "db" / "schema.sql"
        if schema_path.exists():
            return schema_path.read_text(encoding="utf-8")
        return (
            "PRAGMA foreign_keys=ON;\n"
            "CREATE TABLE IF NOT EXISTS resolutions ("
            "user_id TEXT NOT NULL,"
            "canonical_key TEXT NOT NULL,"
            "chosen_variant_key TEXT NOT NULL,"
            "pricing_mode TEXT NOT NULL,"
            "custom_price REAL,"
            "behavior TEXT NOT NULL DEFAULT 'SUGGEST',"
            "meta_json TEXT NOT NULL DEFAULT '{}',"
            "created_at_utc TEXT NOT NULL,"
            "updated_at_utc TEXT NOT NULL,"
            "PRIMARY KEY (user_id, canonical_key)"
            ");"
            "CREATE INDEX IF NOT EXISTS idx_resolutions_user_updated ON resolutions(user_id, updated_at_utc);"
        )

    def _init_db(self) -> None:
        try:
            con = self._connect()
        except Exception:
            return
        try:
            con.executescript(self._schema_sql())
            try:
                con.execute("ALTER TABLE resolutions ADD COLUMN behavior TEXT NOT NULL DEFAULT 'SUGGEST'")
            except Exception:
                pass
            con.commit()
        except Exception:
            pass
        finally:
            con.close()

    def get(self, user_id: str, canonical_key: str) -> Optional[Dict[str, Any]]:
        uid = (user_id or "").strip() or "local"
        ck = (canonical_key or "").strip()
        if not ck:
            return None
        try:
            con = self._connect()
        except Exception:
            return None
        try:
            cur = con.execute(
                """
                SELECT user_id, canonical_key, chosen_variant_key, pricing_mode, custom_price, behavior, meta_json, created_at_utc, updated_at_utc
                FROM resolutions
                WHERE user_id=? AND canonical_key=?
                """,
                (uid, ck),
            )
            row = cur.fetchone()
            if not row:
                return None
            return {
                "user_id": row[0],
                "canonical_key": row[1],
                "chosen_variant_key": row[2],
                "pricing_mode": row[3],
                "custom_price": row[4],
                "behavior": row[5] or "SUGGEST",
                "meta": _json_loads(row[6]),
                "created_at_utc": row[7],
                "updated_at_utc": row[8],
            }
        except Exception:
            return None
        finally:
            con.close()

    def upsert(
        self,
        user_id: str,
        canonical_key: str,
        chosen_variant_key: str,
        pricing_mode: str,
        custom_price: Optional[float] = None,
        behavior: str = "SUGGEST",
        meta: Optional[Dict[str, Any]] = None,
    ) -> None:
        uid = (user_id or "").strip() or "local"
        ck = (canonical_key or "").strip()
        vk = (chosen_variant_key or "").strip()
        pm = (pricing_mode or "").strip().lower()
        if not ck or not vk:
            return
        if pm not in ("median", "conservative", "custom"):
            pm = "median"
        if pm != "custom":
            custom_price = None
        bh = (behavior or "SUGGEST").strip().upper()
        if bh not in ("SUGGEST", "AUTO_WHEN_SAFE"):
            bh = "SUGGEST"
        now = _utc_now_iso()
        try:
            con = self._connect()
        except Exception:
            return
        try:
            con.execute(
                """
                INSERT INTO resolutions (user_id, canonical_key, chosen_variant_key, pricing_mode, custom_price, behavior, meta_json, created_at_utc, updated_at_utc)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(user_id, canonical_key) DO UPDATE SET
                  chosen_variant_key=excluded.chosen_variant_key,
                  pricing_mode=excluded.pricing_mode,
                  custom_price=excluded.custom_price,
                  behavior=excluded.behavior,
                  meta_json=excluded.meta_json,
                  updated_at_utc=excluded.updated_at_utc
                """,
                (uid, ck, vk, pm, custom_price, bh, _json_dumps(meta), now, now),
            )
            con.commit()
        except Exception:
            pass
        finally:
            con.close()

    def bulk_upsert(
        self,
        user_id: str,
        canonical_keys: List[str],
        chosen_variant_key: str,
        pricing_mode: str,
        custom_price: Optional[float] = None,
        behavior: str = "SUGGEST",
        meta: Optional[Dict[str, Any]] = None,
    ) -> int:
        uid = (user_id or "").strip() or "local"
        vk = (chosen_variant_key or "").strip()
        pm = (pricing_mode or "").strip().lower()
        if not vk:
            return 0
        if pm not in ("median", "conservative", "custom"):
            pm = "median"
        if pm != "custom":
            custom_price = None
        bh = (behavior or "SUGGEST").strip().upper()
        if bh not in ("SUGGEST", "AUTO_WHEN_SAFE"):
            bh = "SUGGEST"
        keys = [k.strip() for k in (canonical_keys or []) if (k or "").strip()]
        if not keys:
            return 0
        now = _utc_now_iso()
        try:
            con = self._connect()
        except Exception:
            return 0
        try:
            n = 0
            for ck in keys:
                con.execute(
                    """
                    INSERT INTO resolutions (user_id, canonical_key, chosen_variant_key, pricing_mode, custom_price, behavior, meta_json, created_at_utc, updated_at_utc)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(user_id, canonical_key) DO UPDATE SET
                      chosen_variant_key=excluded.chosen_variant_key,
                      pricing_mode=excluded.pricing_mode,
                      custom_price=excluded.custom_price,
                      behavior=excluded.behavior,
                      meta_json=excluded.meta_json,
                      updated_at_utc=excluded.updated_at_utc
                    """,
                    (uid, ck, vk, pm, custom_price, bh, _json_dumps(meta), now, now),
                )
                n += 1
            con.commit()
            return n
        except Exception:
            return 0
        finally:
            con.close()

    def apply_to_keys(self, user_id: str, canonical_keys: List[str]) -> Dict[str, Dict[str, Any]]:
        uid = (user_id or "").strip() or "local"
        keys = [k.strip() for k in (canonical_keys or []) if (k or "").strip()]
        if not keys:
            return {}
        chunk_size = 200
        out: Dict[str, Dict[str, Any]] = {}
        try:
            con = self._connect()
        except Exception:
            return {}
        try:
            for i in range(0, len(keys), chunk_size):
                chunk = keys[i : i + chunk_size]
                placeholders = ",".join(["?"] * len(chunk))
                cur = con.execute(
                    f"""
                    SELECT canonical_key, chosen_variant_key, pricing_mode, custom_price, meta_json, updated_at_utc, behavior
                    FROM resolutions
                    WHERE user_id=? AND canonical_key IN ({placeholders})
                    """,
                    (uid, *chunk),
                )
                for row in cur.fetchall():
                    ck = row[0]
                    out[ck] = {
                        "canonical_key": ck,
                        "chosen_variant_key": row[1],
                        "pricing_mode": row[2],
                        "custom_price": row[3],
                        "meta": _json_loads(row[4]),
                        "updated_at_utc": row[5],
                        "behavior": row[6] or "SUGGEST",
                    }
            return out
        except Exception:
            return {}
        finally:
            con.close()

    def list_for_user(
        self,
        user_id: str,
        *,
        q: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[List[Dict[str, Any]], int]:
        uid = (user_id or "").strip() or "local"
        lim = max(1, min(200, int(limit)))
        off = max(0, int(offset))
        needle = (q or "").strip().lower()
        like = f"%{needle}%"
        try:
            con = self._connect()
        except Exception:
            return [], 0
        try:
            if needle:
                cur_total = con.execute(
                    """
                    SELECT COUNT(*)
                    FROM resolutions
                    WHERE user_id=? AND (LOWER(canonical_key) LIKE ? OR LOWER(meta_json) LIKE ?)
                    """,
                    (uid, like, like),
                )
                total = int((cur_total.fetchone() or [0])[0] or 0)
                cur = con.execute(
                    """
                    SELECT canonical_key, chosen_variant_key, pricing_mode, custom_price, meta_json, updated_at_utc, behavior
                    FROM resolutions
                    WHERE user_id=? AND (LOWER(canonical_key) LIKE ? OR LOWER(meta_json) LIKE ?)
                    ORDER BY updated_at_utc DESC, canonical_key ASC
                    LIMIT ? OFFSET ?
                    """,
                    (uid, like, like, lim, off),
                )
            else:
                cur_total = con.execute("SELECT COUNT(*) FROM resolutions WHERE user_id=?", (uid,))
                total = int((cur_total.fetchone() or [0])[0] or 0)
                cur = con.execute(
                    """
                    SELECT canonical_key, chosen_variant_key, pricing_mode, custom_price, meta_json, updated_at_utc, behavior
                    FROM resolutions
                    WHERE user_id=?
                    ORDER BY updated_at_utc DESC, canonical_key ASC
                    LIMIT ? OFFSET ?
                    """,
                    (uid, lim, off),
                )
            items: List[Dict[str, Any]] = []
            for row in cur.fetchall():
                meta = _json_loads(row[4])
                items.append(
                    {
                        "canonical_key": row[0],
                        "chosen_variant_key": row[1],
                        "pricing_mode": row[2],
                        "custom_price": row[3],
                        "condition_override": meta.get("condition_override"),
                        "saved_at_utc": row[5],
                        "behavior": row[6] or "SUGGEST",
                        "meta": meta,
                    }
                )
            return items, total
        except Exception:
            return [], 0
        finally:
            con.close()

    def delete(self, user_id: str, canonical_key: str) -> bool:
        uid = (user_id or "").strip() or "local"
        ck = (canonical_key or "").strip()
        if not ck:
            return False
        try:
            con = self._connect()
        except Exception:
            return False
        try:
            cur = con.execute("DELETE FROM resolutions WHERE user_id=? AND canonical_key=?", (uid, ck))
            con.commit()
            return int(cur.rowcount or 0) > 0
        except Exception:
            return False
        finally:
            con.close()
