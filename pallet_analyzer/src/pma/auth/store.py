from __future__ import annotations

import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

from pma.auth.passwords import hash_password, verify_password
from pma.db.app_db import connect, init_db


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


class UserStore:
    def __init__(self, db_path: str | Path | None = None) -> None:
        self.db_path = db_path
        init_db(self.db_path)

    def create_user(self, email: str, password: str) -> Optional[str]:
        e = (email or "").strip().lower()
        if not e or not password:
            return None
        pw = hash_password(password)
        uid = uuid.uuid4().hex
        now = _utc_now_iso()
        con = connect(self.db_path)
        try:
            con.execute(
                """
                INSERT INTO users(
                  id, email, pw_hash, pw_salt, plan, stripe_customer_id,
                  stripe_subscription_id, cancel_at_period_end, current_period_end_utc,
                  created_at_utc, updated_at_utc
                )
                VALUES (?, ?, ?, ?, 'FREE', NULL, NULL, 0, NULL, ?, ?)
                """,
                (uid, e, pw.hash_b64, pw.salt_b64, now, now),
            )
            con.commit()
            return uid
        except Exception:
            return None
        finally:
            con.close()

    def get_user_by_email(self, email: str) -> Optional[Dict[str, Any]]:
        e = (email or "").strip().lower()
        if not e:
            return None
        con = connect(self.db_path)
        try:
            cur = con.execute(
                """
                SELECT
                  id, email, pw_hash, pw_salt, plan, stripe_customer_id,
                  stripe_subscription_id, cancel_at_period_end, current_period_end_utc,
                  created_at_utc, updated_at_utc
                FROM users WHERE email=?
                """,
                (e,),
            )
            row = cur.fetchone()
            if not row:
                return None
            return {
                "id": row[0],
                "email": row[1],
                "pw_hash": row[2],
                "pw_salt": row[3],
                "plan": row[4],
                "stripe_customer_id": row[5],
                "stripe_subscription_id": row[6],
                "cancel_at_period_end": bool(row[7]),
                "current_period_end_utc": row[8],
                "created_at_utc": row[9],
                "updated_at_utc": row[10],
            }
        finally:
            con.close()

    def get_user_by_id(self, user_id: str) -> Optional[Dict[str, Any]]:
        uid = (user_id or "").strip()
        if not uid:
            return None
        con = connect(self.db_path)
        try:
            cur = con.execute(
                """
                SELECT
                  id, email, pw_hash, pw_salt, plan, stripe_customer_id,
                  stripe_subscription_id, cancel_at_period_end, current_period_end_utc,
                  created_at_utc, updated_at_utc
                FROM users WHERE id=?
                """,
                (uid,),
            )
            row = cur.fetchone()
            if not row:
                return None
            return {
                "id": row[0],
                "email": row[1],
                "pw_hash": row[2],
                "pw_salt": row[3],
                "plan": row[4],
                "stripe_customer_id": row[5],
                "stripe_subscription_id": row[6],
                "cancel_at_period_end": bool(row[7]),
                "current_period_end_utc": row[8],
                "created_at_utc": row[9],
                "updated_at_utc": row[10],
            }
        finally:
            con.close()

    def get_user_by_stripe_customer_id(self, customer_id: str) -> Optional[Dict[str, Any]]:
        cid = (customer_id or "").strip()
        if not cid:
            return None
        con = connect(self.db_path)
        try:
            cur = con.execute(
                """
                SELECT id, email, pw_hash, pw_salt, plan, stripe_customer_id, stripe_subscription_id,
                       cancel_at_period_end, current_period_end_utc, created_at_utc, updated_at_utc
                FROM users WHERE stripe_customer_id=?
                """,
                (cid,),
            )
            row = cur.fetchone()
            if not row:
                return None
            return {
                "id": row[0],
                "email": row[1],
                "pw_hash": row[2],
                "pw_salt": row[3],
                "plan": row[4],
                "stripe_customer_id": row[5],
                "stripe_subscription_id": row[6],
                "cancel_at_period_end": bool(row[7]),
                "current_period_end_utc": row[8],
                "created_at_utc": row[9],
                "updated_at_utc": row[10],
            }
        finally:
            con.close()

    def verify_login(self, email: str, password: str) -> Optional[Dict[str, Any]]:
        u = self.get_user_by_email(email)
        if not u:
            return None
        ok = verify_password(password, hash_b64=u["pw_hash"], salt_b64=u["pw_salt"])
        if not ok:
            return None
        return {
            "id": u["id"],
            "email": u["email"],
            "plan": u["plan"],
            "stripe_customer_id": u["stripe_customer_id"],
        }

    def set_plan(self, user_id: str, plan: str, stripe_customer_id: Optional[str] = None) -> bool:
        uid = (user_id or "").strip()
        p = (plan or "FREE").strip().upper()
        if p not in ("FREE", "PRO"):
            p = "FREE"
        if not uid:
            return False
        now = _utc_now_iso()
        con = connect(self.db_path)
        try:
            if stripe_customer_id:
                con.execute(
                    "UPDATE users SET plan=?, stripe_customer_id=?, updated_at_utc=? WHERE id=?",
                    (p, stripe_customer_id, now, uid),
                )
            else:
                con.execute(
                    "UPDATE users SET plan=?, updated_at_utc=? WHERE id=?",
                    (p, now, uid),
                )
            con.commit()
            return True
        except Exception:
            return False
        finally:
            con.close()

    def update_billing_state(
        self,
        *,
        user_id: str,
        plan: Optional[str] = None,
        stripe_customer_id: Optional[str] = None,
        stripe_subscription_id: Optional[str] = None,
        cancel_at_period_end: Optional[bool] = None,
        current_period_end_utc: Optional[str] = None,
    ) -> bool:
        uid = (user_id or "").strip()
        if not uid:
            return False
        now = _utc_now_iso()
        sets = ["updated_at_utc=?"]
        args: list[Any] = [now]
        if plan is not None:
            p = (plan or "FREE").strip().upper()
            if p not in ("FREE", "PRO"):
                p = "FREE"
            sets.append("plan=?")
            args.append(p)
        if stripe_customer_id is not None:
            sets.append("stripe_customer_id=?")
            args.append((stripe_customer_id or "").strip() or None)
        if stripe_subscription_id is not None:
            sets.append("stripe_subscription_id=?")
            args.append((stripe_subscription_id or "").strip() or None)
        if cancel_at_period_end is not None:
            sets.append("cancel_at_period_end=?")
            args.append(1 if bool(cancel_at_period_end) else 0)
        if current_period_end_utc is not None:
            sets.append("current_period_end_utc=?")
            args.append((current_period_end_utc or "").strip() or None)
        args.append(uid)
        con = connect(self.db_path)
        try:
            con.execute(f"UPDATE users SET {', '.join(sets)} WHERE id=?", tuple(args))
            con.commit()
            return True
        except Exception:
            return False
        finally:
            con.close()
