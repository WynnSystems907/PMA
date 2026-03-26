from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, Optional, Tuple


def _get_stripe():
    try:
        import stripe  # type: ignore

        return stripe
    except Exception:
        return None


def _to_utc_iso(ts: Any) -> Optional[str]:
    try:
        v = int(ts)
    except Exception:
        return None
    return datetime.fromtimestamp(v, tz=timezone.utc).replace(microsecond=0).isoformat()


def create_or_get_customer(*, user: Dict[str, Any], secret_key: str) -> Tuple[Optional[str], Optional[str]]:
    stripe = _get_stripe()
    if stripe is None:
        return None, "stripe_not_installed"
    if not secret_key:
        return None, "missing_STRIPE_SECRET_KEY"
    existing = str(user.get("stripe_customer_id") or "").strip()
    if existing:
        return existing, None
    stripe.api_key = secret_key
    try:
        customer = stripe.Customer.create(
            email=str(user.get("email") or "") or None,
            metadata={"user_id": str(user.get("id") or "")},
        )
        return str(getattr(customer, "id", "") or ""), None
    except Exception as exc:
        return None, f"stripe_customer_error:{type(exc).__name__}:{exc}"


def create_checkout_session(
    *,
    user: Dict[str, Any],
    price_id: str,
    success_url: str,
    cancel_url: str,
    secret_key: str,
) -> Tuple[Optional[str], Optional[str], Optional[str]]:
    stripe = _get_stripe()
    if stripe is None:
        return None, None, "stripe_not_installed"
    if not secret_key:
        return None, None, "missing_STRIPE_SECRET_KEY"
    if not price_id:
        return None, None, "missing_STRIPE_PRICE_ID_PRO"
    stripe.api_key = secret_key

    customer_id = str(user.get("stripe_customer_id") or "").strip() or None
    try:
        kwargs: Dict[str, Any] = {
            "mode": "subscription",
            "line_items": [{"price": price_id, "quantity": 1}],
            "success_url": success_url,
            "cancel_url": cancel_url,
            "client_reference_id": str(user.get("id") or ""),
            "metadata": {"user_id": str(user.get("id") or "")},
        }
        if customer_id:
            kwargs["customer"] = customer_id
        else:
            kwargs["customer_email"] = str(user.get("email") or "") or None
        session = stripe.checkout.Session.create(**kwargs)
        return str(getattr(session, "url", "") or ""), str(getattr(session, "customer", "") or "") or customer_id, None
    except Exception as exc:
        return None, None, f"stripe_checkout_error:{type(exc).__name__}:{exc}"


def create_portal_session(*, customer_id: str, return_url: str, secret_key: str) -> Tuple[Optional[str], Optional[str]]:
    stripe = _get_stripe()
    if stripe is None:
        return None, "stripe_not_installed"
    if not secret_key:
        return None, "missing_STRIPE_SECRET_KEY"
    cid = (customer_id or "").strip()
    if not cid:
        return None, "missing_customer_id"
    stripe.api_key = secret_key
    try:
        session = stripe.billing_portal.Session.create(customer=cid, return_url=return_url)
        return str(getattr(session, "url", "") or ""), None
    except Exception as exc:
        return None, f"stripe_portal_error:{type(exc).__name__}:{exc}"


def parse_webhook_event(raw_body: bytes, signature: str, webhook_secret: str):
    stripe = _get_stripe()
    if stripe is None:
        return None
    try:
        return stripe.Webhook.construct_event(raw_body, signature, webhook_secret)
    except Exception:
        return None


def apply_webhook_event(event: Dict[str, Any], *, user_store, audit_store=None) -> Dict[str, Any]:
    evt_type = str(event.get("type") or "")
    obj = ((event.get("data") or {}).get("object") or {}) if isinstance(event, dict) else {}
    if not isinstance(obj, dict):
        obj = {}

    md = obj.get("metadata") or {}
    if not isinstance(md, dict):
        md = {}
    user_id = str(md.get("user_id") or md.get("pma_user_id") or obj.get("client_reference_id") or "").strip() or None
    customer_id = str(obj.get("customer") or "").strip() or None
    sub_id = str(obj.get("subscription") or obj.get("id") or "").strip() or None

    cancel_at_period_end = bool(obj.get("cancel_at_period_end", False)) if evt_type.startswith("customer.subscription") else None
    current_period_end = _to_utc_iso(obj.get("current_period_end")) if evt_type.startswith("customer.subscription") else None
    if evt_type == "invoice.paid" and obj.get("lines"):
        sub = (obj.get("subscription_details") or {}).get("subscription") if isinstance(obj.get("subscription_details"), dict) else None
        if sub:
            sub_id = str(sub)

    if not user_id and customer_id:
        u = user_store.get_user_by_stripe_customer_id(customer_id)
        user_id = str((u or {}).get("id") or "").strip() or None

    changed = False
    plan = None
    if user_id:
        if evt_type in ("checkout.session.completed", "invoice.paid"):
            plan = "PRO"
            changed = bool(
                user_store.update_billing_state(
                    user_id=user_id,
                    plan="PRO",
                    stripe_customer_id=customer_id,
                    stripe_subscription_id=sub_id,
                    cancel_at_period_end=False,
                    current_period_end_utc=current_period_end,
                )
            )
        elif evt_type == "customer.subscription.updated":
            plan = "PRO"
            changed = bool(
                user_store.update_billing_state(
                    user_id=user_id,
                    plan="PRO",
                    stripe_customer_id=customer_id,
                    stripe_subscription_id=sub_id,
                    cancel_at_period_end=bool(cancel_at_period_end),
                    current_period_end_utc=current_period_end,
                )
            )
        elif evt_type == "customer.subscription.deleted":
            plan = "FREE"
            changed = bool(
                user_store.update_billing_state(
                    user_id=user_id,
                    plan="FREE",
                    stripe_customer_id=customer_id,
                    stripe_subscription_id=sub_id,
                    cancel_at_period_end=False,
                    current_period_end_utc=current_period_end,
                )
            )

    if audit_store is not None:
        audit_store.log_event(
            str(user_id or ""),
            "stripe_webhook_processed",
            {
                "event_type": evt_type,
                "updated": bool(changed),
                "plan": plan,
                "has_customer": bool(customer_id),
                "has_subscription": bool(sub_id),
            },
        )
    return {
        "event_type": evt_type,
        "updated": bool(changed),
        "user_id": user_id,
        "plan": plan,
        "cancel_at_period_end": (None if cancel_at_period_end is None else bool(cancel_at_period_end)),
        "current_period_end_utc": current_period_end,
    }
