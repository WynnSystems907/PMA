from __future__ import annotations

import json
import hashlib
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from pma.db.app_db import connect, init_db
from pma.manifest.models import ManifestLine
from pma.pricing.allocation import compute_all_in_cost


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _json_dumps(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _json_loads(s: str, default: Any) -> Any:
    try:
        return json.loads(s)
    except Exception:
        return default


def _float_or_none(v: Any) -> Optional[float]:
    if v is None:
        return None
    try:
        out = float(v)
    except Exception:
        return None
    return out


class RunsStore:
    def __init__(self, db_path: str | Path | None = None) -> None:
        self.db_path = db_path
        init_db(self.db_path)

    def create_run(
        self,
        *,
        user_id: str,
        plan: str,
        max_lines_allowed: int,
        assumptions: Dict[str, Any],
        auto_pick_mode: str,
        manifest_filename: Optional[str] = None,
    ) -> Dict[str, Any]:
        rid = uuid.uuid4().hex
        now = _utc_now_iso()
        payload = {
            "assumptions": assumptions,
            "auto_pick_mode": auto_pick_mode,
            "max_lines_allowed": int(max_lines_allowed),
            "plan": plan,
        }
        con = connect(self.db_path)
        try:
            con.execute(
                """
                INSERT INTO runs(
                  id, user_id, name, created_at_utc, updated_at_utc, last_report_at_utc,
                  manifest_filename, current_bid, buyers_premium_pct, buyers_premium_fixed, inbound_freight, tax_fees, all_in_cost, allocation_method,
                  line_count, decision,
                  recommended_max_bid, total_expected_profit, avg_roi, pass_rate, payload_json
                ) VALUES (?, ?, ?, ?, ?, NULL, ?, NULL, NULL, NULL, NULL, NULL, NULL, 'resale_weighted', ?, ?, NULL, NULL, NULL, NULL, ?)
                """,
                (
                    rid,
                    user_id,
                    None,
                    now,
                    now,
                    manifest_filename,
                    0,
                    "incomplete",
                    _json_dumps(payload),
                ),
            )
            con.commit()
        finally:
            con.close()
        return {
            "run_id": rid,
            "user_id": user_id,
            "plan": plan,
            "max_lines_allowed": int(max_lines_allowed),
            "created_at_utc": now,
            "assumptions": assumptions,
            "auto_pick_mode": auto_pick_mode,
            "manifest_filename": manifest_filename,
        }

    def get_run_for_user(self, run_id: str, user_id: str) -> Optional[Dict[str, Any]]:
        rid = (run_id or "").strip()
        uid = (user_id or "").strip()
        if not rid or not uid:
            return None
        con = connect(self.db_path)
        try:
            cur = con.execute(
                """
                SELECT
                  id, user_id, name, created_at_utc, updated_at_utc, last_report_at_utc, manifest_filename,
                  current_bid, buyers_premium_pct, buyers_premium_fixed, inbound_freight, tax_fees, all_in_cost, allocation_method,
                  line_count, decision, payload_json
                FROM runs WHERE id=? AND user_id=?
                """,
                (rid, uid),
            )
            row = cur.fetchone()
            if not row:
                return None
            payload = _json_loads(row[16] or "{}", {})
            return {
                "id": row[0],
                "user_id": row[1],
                "name": row[2],
                "created_at_utc": row[3],
                "updated_at_utc": row[4],
                "last_report_at_utc": row[5],
                "manifest_filename": row[6],
                "current_bid": _float_or_none(row[7]),
                "buyers_premium_pct": _float_or_none(row[8]),
                "buyers_premium_fixed": _float_or_none(row[9]),
                "inbound_freight": _float_or_none(row[10]),
                "tax_fees": _float_or_none(row[11]),
                "all_in_cost": _float_or_none(row[12]),
                "allocation_method": str(row[13] or "resale_weighted"),
                "line_count": int(row[14] or 0),
                "decision": row[15],
                "assumptions": payload.get("assumptions") if isinstance(payload, dict) else {},
                "auto_pick_mode": payload.get("auto_pick_mode", "standard") if isinstance(payload, dict) else "standard",
                "max_lines_allowed": int(payload.get("max_lines_allowed", 25)) if isinstance(payload, dict) else 25,
                "plan": str(payload.get("plan", "FREE")) if isinstance(payload, dict) else "FREE",
                "payload": payload if isinstance(payload, dict) else {},
            }
        finally:
            con.close()

    def get_run_by_id(self, run_id: str) -> Optional[Dict[str, Any]]:
        rid = (run_id or "").strip()
        if not rid:
            return None
        con = connect(self.db_path)
        try:
            cur = con.execute(
                """
                SELECT
                  id, user_id, name, created_at_utc, updated_at_utc, last_report_at_utc, manifest_filename,
                  current_bid, buyers_premium_pct, buyers_premium_fixed, inbound_freight, tax_fees, all_in_cost, allocation_method,
                  line_count, decision, payload_json
                FROM runs WHERE id=?
                """,
                (rid,),
            )
            row = cur.fetchone()
            if not row:
                return None
            payload = _json_loads(row[16] or "{}", {})
            return {
                "id": row[0],
                "user_id": row[1],
                "name": row[2],
                "created_at_utc": row[3],
                "updated_at_utc": row[4],
                "last_report_at_utc": row[5],
                "manifest_filename": row[6],
                "current_bid": _float_or_none(row[7]),
                "buyers_premium_pct": _float_or_none(row[8]),
                "buyers_premium_fixed": _float_or_none(row[9]),
                "inbound_freight": _float_or_none(row[10]),
                "tax_fees": _float_or_none(row[11]),
                "all_in_cost": _float_or_none(row[12]),
                "allocation_method": str(row[13] or "resale_weighted"),
                "line_count": int(row[14] or 0),
                "decision": row[15],
                "assumptions": payload.get("assumptions") if isinstance(payload, dict) else {},
                "auto_pick_mode": payload.get("auto_pick_mode", "standard") if isinstance(payload, dict) else "standard",
                "max_lines_allowed": int(payload.get("max_lines_allowed", 25)) if isinstance(payload, dict) else 25,
                "plan": str(payload.get("plan", "FREE")) if isinstance(payload, dict) else "FREE",
                "payload": payload if isinstance(payload, dict) else {},
            }
        finally:
            con.close()

    def replace_run_lines(self, run_id: str, lines: Sequence[ManifestLine]) -> List[str]:
        rid = (run_id or "").strip()
        if not rid:
            return []
        now = _utc_now_iso()
        ids: List[str] = []
        con = connect(self.db_path)
        try:
            con.execute("DELETE FROM run_selections WHERE run_id=?", (rid,))
            con.execute("DELETE FROM run_lines WHERE run_id=?", (rid,))
            for i, line in enumerate(lines):
                lid = uuid.uuid4().hex
                ids.append(lid)
                con.execute(
                    """
                    INSERT INTO run_lines(
                      id, run_id, order_index, row_index, raw_title, normalized_title, canonical_key,
                      qty, unit_cost, line_total, is_bundle, is_non_product, flags_json, created_at_utc, updated_at_utc
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        lid,
                        rid,
                        i,
                        int(line.row_index),
                        line.raw_title,
                        line.normalized_title,
                        line.canonical_key,
                        int(line.qty),
                        line.unit_cost,
                        line.line_total,
                        1 if line.is_bundle else 0,
                        1 if line.is_non_product else 0,
                        _json_dumps(list(line.flags or ())),
                        now,
                        now,
                    ),
                )
            con.execute("UPDATE runs SET line_count=?, updated_at_utc=? WHERE id=?", (len(ids), now, rid))
            con.commit()
        finally:
            con.close()
        return ids

    def update_run_manifest_metadata(self, run_id: str, *, manifest_filename: Optional[str], line_count: int, extra: Dict[str, Any]) -> None:
        rid = (run_id or "").strip()
        if not rid:
            return
        now = _utc_now_iso()
        con = connect(self.db_path)
        try:
            cur = con.execute("SELECT payload_json FROM runs WHERE id=?", (rid,))
            row = cur.fetchone()
            payload = _json_loads((row[0] if row else "{}") or "{}", {})
            if not isinstance(payload, dict):
                payload = {}
            payload.update(extra or {})
            con.execute(
                "UPDATE runs SET manifest_filename=?, line_count=?, payload_json=?, updated_at_utc=? WHERE id=?",
                (manifest_filename, int(line_count), _json_dumps(payload), now, rid),
            )
            con.commit()
        finally:
            con.close()

    def rename_run(self, run_id: str, *, name: Optional[str]) -> Optional[Dict[str, Any]]:
        rid = (run_id or "").strip()
        if not rid:
            return None
        nm = (name or "").strip() or None
        now = _utc_now_iso()
        con = connect(self.db_path)
        try:
            con.execute(
                "UPDATE runs SET name=?, updated_at_utc=? WHERE id=?",
                (nm, now, rid),
            )
            con.commit()
            cur = con.execute("SELECT id, name, updated_at_utc FROM runs WHERE id=?", (rid,))
            row = cur.fetchone()
            if not row:
                return None
            return {"run_id": row[0], "name": row[1], "updated_at_utc": row[2]}
        finally:
            con.close()

    def update_run_fields(
        self,
        run_id: str,
        *,
        name: Optional[str] = None,
        current_bid: Optional[float] = None,
        buyers_premium_pct: Optional[float] = None,
        buyers_premium_fixed: Optional[float] = None,
        inbound_freight: Optional[float] = None,
        tax_fees: Optional[float] = None,
        allocation_method: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        rid = (run_id or "").strip()
        if not rid:
            return None
        now = _utc_now_iso()
        nm = (name or "").strip() or None
        alloc = (allocation_method or "resale_weighted").strip().lower()
        if alloc not in {"resale_weighted", "equal_per_unit"}:
            alloc = "resale_weighted"

        bid = _float_or_none(current_bid)
        pct = _float_or_none(buyers_premium_pct)
        fixed = _float_or_none(buyers_premium_fixed)
        freight = _float_or_none(inbound_freight)
        taxes = _float_or_none(tax_fees)
        all_in = compute_all_in_cost(
            current_bid=bid,
            buyers_premium_pct=pct,
            buyers_premium_fixed=fixed,
            inbound_freight=freight,
            tax_fees=taxes,
        )

        con = connect(self.db_path)
        try:
            con.execute(
                """
                UPDATE runs
                SET name=?,
                    current_bid=?,
                    buyers_premium_pct=?,
                    buyers_premium_fixed=?,
                    inbound_freight=?,
                    tax_fees=?,
                    all_in_cost=?,
                    allocation_method=?,
                    updated_at_utc=?
                WHERE id=?
                """,
                (nm, bid, pct, fixed, freight, taxes, all_in, alloc, now, rid),
            )
            con.commit()
            cur = con.execute(
                """
                SELECT id, name, current_bid, buyers_premium_pct, buyers_premium_fixed, inbound_freight, tax_fees, all_in_cost, allocation_method, updated_at_utc
                FROM runs WHERE id=?
                """,
                (rid,),
            )
            row = cur.fetchone()
            if not row:
                return None
            return {
                "run_id": row[0],
                "name": row[1],
                "current_bid": _float_or_none(row[2]),
                "buyers_premium_pct": _float_or_none(row[3]),
                "buyers_premium_fixed": _float_or_none(row[4]),
                "inbound_freight": _float_or_none(row[5]),
                "tax_fees": _float_or_none(row[6]),
                "all_in_cost": _float_or_none(row[7]),
                "allocation_method": str(row[8] or "resale_weighted"),
                "updated_at_utc": row[9],
            }
        finally:
            con.close()

    def upsert_selection(
        self,
        *,
        run_id: str,
        line_id: str,
        variant_key: Optional[str],
        pricing_mode: str,
        custom_price: Optional[float],
        condition_override: Optional[str] = None,
        is_auto_picked: bool = False,
        source: str = "AUTO",
        memory_applied: bool = True,
        memory_reason: Optional[str] = None,
        warnings: Optional[List[str]] = None,
        debug_meta: Optional[Dict[str, Any]] = None,
    ) -> None:
        rid = (run_id or "").strip()
        lid = (line_id or "").strip()
        if not rid or not lid:
            return
        pm = (pricing_mode or "median").strip().lower()
        if pm not in ("median", "conservative", "custom"):
            pm = "median"
        if pm != "custom":
            custom_price = None
        src = (source or "AUTO").strip().upper()
        if src not in ("AUTO", "MEMORY", "USER"):
            src = "AUTO"
        con = connect(self.db_path)
        try:
            now = _utc_now_iso()
            con.execute(
                """
                INSERT INTO run_selections(
                  run_id, line_id, variant_key, pricing_mode, custom_price, condition_override,
                  is_auto_picked, source, memory_applied, memory_reason, warnings_json, debug_meta_json, updated_at_utc
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(run_id, line_id) DO UPDATE SET
                  variant_key=excluded.variant_key,
                  pricing_mode=excluded.pricing_mode,
                  custom_price=excluded.custom_price,
                  condition_override=excluded.condition_override,
                  is_auto_picked=excluded.is_auto_picked,
                  source=excluded.source,
                  memory_applied=excluded.memory_applied,
                  memory_reason=excluded.memory_reason,
                  warnings_json=excluded.warnings_json,
                  debug_meta_json=excluded.debug_meta_json,
                  updated_at_utc=excluded.updated_at_utc
                """,
                (
                    rid,
                    lid,
                    variant_key,
                    pm,
                    custom_price,
                    condition_override,
                    1 if is_auto_picked else 0,
                    src,
                    1 if memory_applied else 0,
                    memory_reason,
                    _json_dumps(list(warnings or [])),
                    _json_dumps(debug_meta or {}),
                    now,
                ),
            )
            con.execute("UPDATE runs SET updated_at_utc=? WHERE id=?", (now, rid))
            con.commit()
        finally:
            con.close()

    def list_lines_with_selections(self, run_id: str) -> List[Dict[str, Any]]:
        rid = (run_id or "").strip()
        if not rid:
            return []
        con = connect(self.db_path)
        try:
            cur = con.execute(
                """
                SELECT
                  l.id, l.order_index, l.row_index, l.raw_title, l.normalized_title, l.canonical_key,
                  l.qty, l.unit_cost, l.line_total, l.is_bundle, l.is_non_product, l.flags_json,
                  s.variant_key, s.pricing_mode, s.custom_price, s.condition_override,
                  s.is_auto_picked, s.source, s.memory_applied, s.memory_reason, s.warnings_json, s.debug_meta_json
                FROM run_lines l
                LEFT JOIN run_selections s
                  ON s.run_id=l.run_id AND s.line_id=l.id
                WHERE l.run_id=?
                ORDER BY l.order_index ASC
                """,
                (rid,),
            )
            out: List[Dict[str, Any]] = []
            for row in cur.fetchall():
                out.append(
                    {
                        "line_id": row[0],
                        "order_index": int(row[1]),
                        "row_index": int(row[2]),
                        "raw_title": row[3],
                        "normalized_title": row[4],
                        "canonical_key": row[5],
                        "qty": int(row[6]),
                        "unit_cost": row[7],
                        "line_total": row[8],
                        "is_bundle": bool(row[9]),
                        "is_non_product": bool(row[10]),
                        "flags": tuple(_json_loads(row[11] or "[]", [])),
                        "selection": {
                            "variant_key": row[12],
                            "pricing_mode": row[13] or "median",
                            "custom_price": row[14],
                            "condition_override": row[15],
                            "is_auto_picked": bool(row[16]) if row[16] is not None else False,
                            "source": (row[17] or "AUTO"),
                            "memory_applied": bool(row[18]) if row[18] is not None else True,
                            "memory_reason": row[19],
                            "warnings": list(_json_loads(row[20] or "[]", [])),
                            "debug_meta": _json_loads(row[21] or "{}", {}),
                        },
                    }
                )
            return out
        finally:
            con.close()

    def list_runs_for_user(self, user_id: str, *, limit: int = 20) -> List[Dict[str, Any]]:
        uid = (user_id or "").strip()
        if not uid:
            return []
        con = connect(self.db_path)
        try:
            cur = con.execute(
                """
                SELECT id, name, created_at_utc, updated_at_utc, manifest_filename, line_count, decision,
                       recommended_max_bid, total_expected_profit, pass_rate, payload_json
                FROM runs
                WHERE user_id=?
                ORDER BY created_at_utc DESC
                LIMIT ?
                """,
                (uid, max(1, int(limit))),
            )
            out: List[Dict[str, Any]] = []
            for row in cur.fetchall():
                payload = _json_loads(row[10] or "{}", {})
                summary = payload.get("summary") if isinstance(payload, dict) else {}
                out.append(
                    {
                        "run_id": row[0],
                        "name": row[1],
                        "created_at_utc": row[2],
                        "updated_at_utc": row[3],
                        "manifest_filename": row[4],
                        "total_lines": int(row[5] or 0),
                        "decision": row[6],
                        "max_bid": row[7],
                        "total_profit": row[8],
                        "pass_rate": row[9],
                        "needs_review": int((summary or {}).get("needs_review", 0)),
                    }
                )
            return out
        finally:
            con.close()

    @staticmethod
    def compute_line_hash(rows: Sequence[Dict[str, Any]]) -> str:
        parts = []
        for row in rows:
            sel = row.get("selection") or {}
            parts.append(
                {
                    "line_id": row.get("line_id"),
                    "variant_key": sel.get("variant_key"),
                    "pricing_mode": sel.get("pricing_mode"),
                    "custom_price": sel.get("custom_price"),
                    "condition_override": sel.get("condition_override"),
                    "source": sel.get("source"),
                    "memory_applied": sel.get("memory_applied"),
                    "memory_reason": sel.get("memory_reason"),
                    "unit_cost": row.get("unit_cost"),
                    "qty": row.get("qty"),
                }
            )
        blob = _json_dumps(parts).encode("utf-8")
        return hashlib.sha256(blob).hexdigest()

    def get_run_artifact(self, run_id: str) -> Optional[Dict[str, Any]]:
        rid = (run_id or "").strip()
        if not rid:
            return None
        con = connect(self.db_path)
        try:
            cur = con.execute(
                """
                SELECT artifact_version, artifact_json, computed_at_utc, assumptions_json, line_hash
                FROM run_artifacts WHERE run_id=?
                """,
                (rid,),
            )
            row = cur.fetchone()
            if not row:
                return None
            return {
                "run_id": rid,
                "artifact_version": row[0],
                "artifact": _json_loads(row[1] or "{}", {}),
                "computed_at_utc": row[2],
                "assumptions": _json_loads(row[3] or "{}", {}),
                "line_hash": row[4],
            }
        finally:
            con.close()

    def upsert_run_artifact(
        self,
        *,
        run_id: str,
        artifact: Dict[str, Any],
        assumptions: Dict[str, Any],
        line_hash: str,
        artifact_version: str = "pma_report_artifact_v1",
    ) -> str:
        rid = (run_id or "").strip()
        if not rid:
            return _utc_now_iso()
        ts = _utc_now_iso()
        con = connect(self.db_path)
        try:
            con.execute(
                """
                INSERT INTO run_artifacts(run_id, artifact_version, artifact_json, computed_at_utc, assumptions_json, line_hash)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(run_id) DO UPDATE SET
                  artifact_version=excluded.artifact_version,
                  artifact_json=excluded.artifact_json,
                  computed_at_utc=excluded.computed_at_utc,
                  assumptions_json=excluded.assumptions_json,
                  line_hash=excluded.line_hash
                """,
                (
                    rid,
                    artifact_version,
                    _json_dumps(artifact),
                    ts,
                    _json_dumps(assumptions),
                    line_hash,
                ),
            )
            con.commit()
            return ts
        finally:
            con.close()

    def update_run_summary(self, run_id: str, *, decision: str, max_bid: Any, total_profit: Any, avg_roi: Any, pass_rate: Any, summary: Dict[str, Any]) -> None:
        rid = (run_id or "").strip()
        if not rid:
            return
        now = _utc_now_iso()
        con = connect(self.db_path)
        try:
            cur = con.execute("SELECT payload_json FROM runs WHERE id=?", (rid,))
            row = cur.fetchone()
            payload = _json_loads((row[0] if row else "{}") or "{}", {})
            if not isinstance(payload, dict):
                payload = {}
            payload["summary"] = summary or {}
            con.execute(
                """
                UPDATE runs
                SET decision=?, recommended_max_bid=?, total_expected_profit=?, avg_roi=?, pass_rate=?, payload_json=?, updated_at_utc=?, last_report_at_utc=?
                WHERE id=?
                """,
                (decision, max_bid, total_profit, avg_roi, pass_rate, _json_dumps(payload), now, now, rid),
            )
            con.commit()
        finally:
            con.close()

    def get_run_meta(self, run_id: str) -> Optional[Dict[str, Any]]:
        rid = (run_id or "").strip()
        if not rid:
            return None
        con = connect(self.db_path)
        try:
            cur = con.execute(
                "SELECT id, name, updated_at_utc, last_report_at_utc FROM runs WHERE id=?",
                (rid,),
            )
            row = cur.fetchone()
            if not row:
                return None
            return {
                "run_id": row[0],
                "name": row[1],
                "updated_at_utc": row[2],
                "last_report_at_utc": row[3],
            }
        finally:
            con.close()

    def mark_report_accessed(self, run_id: str, *, when_utc: Optional[str] = None) -> None:
        rid = (run_id or "").strip()
        if not rid:
            return
        ts = when_utc or _utc_now_iso()
        con = connect(self.db_path)
        try:
            con.execute("UPDATE runs SET last_report_at_utc=? WHERE id=?", (ts, rid))
            con.commit()
        finally:
            con.close()

    def bulk_fill_unit_cost(
        self,
        *,
        run_id: str,
        value: float,
        only_line_ids: Optional[Sequence[str]] = None,
    ) -> int:
        rid = (run_id or "").strip()
        if not rid:
            return 0
        try:
            unit_cost = float(value)
        except Exception:
            return 0
        if unit_cost <= 0:
            return 0

        line_ids = [str(x).strip() for x in (only_line_ids or []) if str(x).strip()]
        now = _utc_now_iso()
        con = connect(self.db_path)
        try:
            if line_ids:
                placeholders = ",".join(["?"] * len(line_ids))
                args: List[Any] = [unit_cost, now, rid]
                args.extend(line_ids)
                cur = con.execute(
                    f"""
                    UPDATE run_lines
                    SET unit_cost=?, updated_at_utc=?
                    WHERE run_id=?
                      AND id IN ({placeholders})
                      AND qty > 0
                      AND (unit_cost IS NULL OR unit_cost <= 0)
                    """,
                    tuple(args),
                )
            else:
                cur = con.execute(
                    """
                    UPDATE run_lines
                    SET unit_cost=?, updated_at_utc=?
                    WHERE run_id=?
                      AND qty > 0
                      AND (unit_cost IS NULL OR unit_cost <= 0)
                    """,
                    (unit_cost, now, rid),
                )
            changed = int(cur.rowcount or 0)
            if changed > 0:
                con.execute("UPDATE runs SET updated_at_utc=? WHERE id=?", (now, rid))
            con.commit()
            return changed
        finally:
            con.close()

    def get_line_with_selection(self, run_id: str, line_id: str) -> Optional[Dict[str, Any]]:
        rid = (run_id or "").strip()
        lid = (line_id or "").strip()
        if not rid or not lid:
            return None
        con = connect(self.db_path)
        try:
            cur = con.execute(
                """
                SELECT
                  l.id, l.order_index, l.row_index, l.raw_title, l.normalized_title, l.canonical_key,
                  l.qty, l.unit_cost, l.line_total, l.is_bundle, l.is_non_product, l.flags_json,
                  s.variant_key, s.pricing_mode, s.custom_price, s.condition_override,
                  s.is_auto_picked, s.source, s.memory_applied, s.memory_reason, s.warnings_json, s.debug_meta_json
                FROM run_lines l
                LEFT JOIN run_selections s
                  ON s.run_id=l.run_id AND s.line_id=l.id
                WHERE l.run_id=? AND l.id=?
                """,
                (rid, lid),
            )
            row = cur.fetchone()
            if not row:
                return None
            return {
                "line_id": row[0],
                "order_index": int(row[1]),
                "row_index": int(row[2]),
                "raw_title": row[3],
                "normalized_title": row[4],
                "canonical_key": row[5],
                "qty": int(row[6]),
                "unit_cost": row[7],
                "line_total": row[8],
                "is_bundle": bool(row[9]),
                "is_non_product": bool(row[10]),
                "flags": tuple(_json_loads(row[11] or "[]", [])),
                "selection": {
                    "variant_key": row[12],
                    "pricing_mode": row[13] or "median",
                    "custom_price": row[14],
                    "condition_override": row[15],
                    "is_auto_picked": bool(row[16]) if row[16] is not None else False,
                    "source": (row[17] or "AUTO"),
                    "memory_applied": bool(row[18]) if row[18] is not None else True,
                    "memory_reason": row[19],
                    "warnings": list(_json_loads(row[20] or "[]", [])),
                    "debug_meta": _json_loads(row[21] or "{}", {}),
                },
            }
        finally:
            con.close()
