from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

from pma.db.app_db import connect, init_db


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _json_dumps(obj: Any) -> str:
    return json.dumps(obj or {}, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


class AuditStore:
    def __init__(self, db_path: str | Path | None = None) -> None:
        self.db_path = db_path
        init_db(self.db_path)

    def log_event(self, user_id: Optional[str], event_type: str, payload: Optional[Dict[str, Any]] = None) -> str:
        eid = uuid.uuid4().hex
        con = connect(self.db_path)
        try:
            con.execute(
                "INSERT INTO audit_events(id, user_id, event_type, created_at_utc, payload_json) VALUES (?, ?, ?, ?, ?)",
                (eid, (user_id or None), (event_type or ""), _utc_now_iso(), _json_dumps(payload)),
            )
            con.commit()
            return eid
        finally:
            con.close()

    def log_run(
        self,
        user_id: Optional[str],
        report,
        *,
        manifest_filename: Optional[str],
        line_count: int,
    ) -> str:
        rid = uuid.uuid4().hex
        payload = {
            "known_cost_lines": getattr(report, "known_cost_lines", None),
            "unknown_cost_lines": getattr(report, "unknown_cost_lines", None),
            "reasons": list(getattr(report, "reasons", ()) or ()),
        }
        con = connect(self.db_path)
        try:
            now = _utc_now_iso()
            con.execute(
                """
                INSERT INTO runs(
                  id, user_id, name, created_at_utc, updated_at_utc, last_report_at_utc,
                  manifest_filename, line_count, decision,
                  recommended_max_bid, total_expected_profit, avg_roi, pass_rate, payload_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    rid,
                    (user_id or None),
                    None,
                    now,
                    now,
                    now,
                    manifest_filename,
                    int(line_count),
                    str(getattr(report, "decision", "incomplete")),
                    getattr(report, "recommended_max_bid", None),
                    getattr(report, "total_expected_profit", None),
                    getattr(report, "avg_roi", None),
                    getattr(report, "pass_rate", None),
                    _json_dumps(payload),
                ),
            )
            con.commit()
            return rid
        finally:
            con.close()
