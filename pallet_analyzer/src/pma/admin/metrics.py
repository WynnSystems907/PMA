from __future__ import annotations

import hashlib
import sqlite3
import time
from pathlib import Path
from typing import Any, Dict, List


def _connect(path: str | Path) -> sqlite3.Connection:
    con = sqlite3.connect(str(path), timeout=5.0)
    con.row_factory = sqlite3.Row
    return con


def _q(values: List[int], p: float) -> float | None:
    if not values:
        return None
    s = sorted(int(v) for v in values)
    idx = int(round((len(s) - 1) * p))
    idx = max(0, min(len(s) - 1, idx))
    return float(s[idx])


def _redact_user_bucket(k: str) -> str:
    raw = (k or "").strip()
    if not raw.startswith("user:"):
        return raw
    uid = raw[5:]
    digest = hashlib.sha256(uid.encode("utf-8")).hexdigest()[:8]
    return f"user:{digest}"


def build_admin_metrics(*, app_db_path: str | Path, comps_db_path: str | Path, last_minutes: int = 1440) -> Dict[str, Any]:
    minutes = max(1, min(7 * 24 * 60, int(last_minutes)))
    app_con = _connect(app_db_path)
    comps_con = _connect(comps_db_path)
    try:
        run_counts = {"created": 0, "uploaded": 0, "completed": 0}
        cur = app_con.execute(
            """
            SELECT event_type, COUNT(*) AS n
            FROM audit_events
            WHERE created_at_utc >= datetime('now', ?)
            GROUP BY event_type
            """,
            (f"-{minutes} minutes",),
        )
        for row in cur.fetchall():
            et = str(row["event_type"] or "")
            n = int(row["n"] or 0)
            if et == "run_created":
                run_counts["created"] = n
            elif et == "manifest_uploaded":
                run_counts["uploaded"] = n
            elif et == "autopick_completed":
                run_counts["completed"] = n

        resolution_counts = {
            "auto": 0,
            "user": 0,
            "memory_applied": 0,
            "memory_suggested": 0,
        }
        status_counts = {
            "needs_review": 0,
            "no_comps": 0,
            "missing_cost": 0,
            "non_product": 0,
        }
        cur2 = app_con.execute(
            """
            SELECT
              l.is_non_product AS is_non_product,
              l.unit_cost AS unit_cost,
              l.line_total AS line_total,
              s.source AS source,
              s.memory_applied AS memory_applied,
              s.variant_key AS variant_key,
              s.debug_meta_json AS debug_meta_json
            FROM run_lines l
            LEFT JOIN run_selections s ON s.run_id=l.run_id AND s.line_id=l.id
            WHERE l.created_at_utc >= datetime('now', ?)
            """,
            (f"-{minutes} minutes",),
        )
        import json

        for row in cur2.fetchall():
            is_non_product = bool(row["is_non_product"])
            unit_cost = row["unit_cost"]
            line_total = row["line_total"]
            source = str(row["source"] or "AUTO").upper()
            memory_applied = bool(row["memory_applied"]) if row["memory_applied"] is not None else True
            variant_key = row["variant_key"]
            if source == "AUTO":
                resolution_counts["auto"] += 1
            elif source == "USER":
                resolution_counts["user"] += 1
            elif source == "MEMORY":
                if memory_applied:
                    resolution_counts["memory_applied"] += 1
                else:
                    resolution_counts["memory_suggested"] += 1

            if is_non_product:
                status_counts["non_product"] += 1
                continue
            if unit_cost is None and line_total is None:
                status_counts["missing_cost"] += 1
            if not variant_key:
                status_counts["no_comps"] += 1
            dbg_raw = row["debug_meta_json"] or "{}"
            try:
                dbg = json.loads(dbg_raw)
            except Exception:
                dbg = {}
            st = str((dbg or {}).get("status") or "")
            if st == "NEEDS_REVIEW" or (source == "MEMORY" and not memory_applied):
                status_counts["needs_review"] += 1

        cur3 = comps_con.execute(
            """
            SELECT status, cached, duration_ms, query
            FROM comps_requests
            WHERE ts_utc >= datetime('now', ?)
            """,
            (f"-{minutes} minutes",),
        )
        status_bucket: Dict[str, int] = {}
        durations: List[int] = []
        total = 0
        hits = 0
        query_counts: Dict[str, int] = {}
        for row in cur3.fetchall():
            st = str(row["status"] or "unknown")
            status_bucket[st] = status_bucket.get(st, 0) + 1
            durations.append(int(row["duration_ms"] or 0))
            total += 1
            if int(row["cached"] or 0) == 1:
                hits += 1
            q = str(row["query"] or "").strip().lower()
            if q:
                query_counts[q] = query_counts.get(q, 0) + 1

        top_queries = sorted(query_counts.items(), key=lambda kv: (-kv[1], kv[0]))[:20]
        guardrails = {
            "breaker_open_events": int(status_bucket.get("circuit_open", 0)),
            "rate_limited_events": int(status_bucket.get("rate_limited", 0)),
            "timeouts": int(status_bucket.get("timeout", 0)),
            "errors": int(status_bucket.get("live_error", 0)),
        }
        cache_hit_rate = (hits / total) if total > 0 else None
        latency_ms = {
            "variants_p50": _q(durations, 0.50),
            "variants_p95": _q(durations, 0.95),
            "report_p50": None,
            "report_p95": None,
        }
        return {
            "window_minutes": minutes,
            "run_counts": run_counts,
            "resolution_counts": resolution_counts,
            "status_counts": status_counts,
            "latency_ms": latency_ms,
            "cache_hit_rate": cache_hit_rate,
            "guardrails": guardrails,
            "top_queries": [{"query": q, "count": n} for q, n in top_queries],
            "comps_status_counts": status_bucket,
        }
    finally:
        app_con.close()
        comps_con.close()


def build_guardrails_snapshot(*, comps_db_path: str | Path) -> Dict[str, Any]:
    now = float(time.time())
    con = _connect(comps_db_path)
    try:
        cur = con.execute(
            "SELECT name, opened_until_epoch, window_start_epoch, failure_count, last_error FROM circuit_breakers WHERE name=?",
            ("ebay_sold_comps",),
        )
        row = cur.fetchone()
        if row:
            opened_until = row["opened_until_epoch"]
            is_open = opened_until is not None and float(opened_until) > now
            cooldown_remaining = (float(opened_until) - now) if is_open else 0.0
            breaker = {
                "name": str(row["name"]),
                "is_open": bool(is_open),
                "opened_until_epoch": opened_until,
                "cooldown_remaining_seconds": max(0.0, cooldown_remaining),
                "window_start_epoch": row["window_start_epoch"],
                "failure_count": int(row["failure_count"] or 0),
                "last_error": row["last_error"],
            }
        else:
            breaker = {
                "name": "ebay_sold_comps",
                "is_open": False,
                "opened_until_epoch": None,
                "cooldown_remaining_seconds": 0.0,
                "window_start_epoch": None,
                "failure_count": 0,
                "last_error": None,
            }

        current_min = int(now // 60)
        cur2 = con.execute(
            "SELECT bucket_key, count FROM rate_limits WHERE window_minute=? ORDER BY count DESC",
            (current_min,),
        )
        global_count = 0
        users: List[Dict[str, Any]] = []
        for row in cur2.fetchall():
            k = str(row["bucket_key"] or "")
            c = int(row["count"] or 0)
            if k == "global":
                global_count = c
            elif k.startswith("user:"):
                users.append({"bucket": _redact_user_bucket(k), "count": c})

        return {
            "breaker": breaker,
            "rate_limiter": {
                "window_minute": current_min,
                "global_count": global_count,
                "top_users": users[:20],
            },
        }
    finally:
        con.close()

