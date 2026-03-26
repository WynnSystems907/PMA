from __future__ import annotations

import os
from typing import Any, Dict, Optional, Tuple


def _get_stripe():
    try:
        import stripe  # type: ignore

        return stripe
    except Exception:
        return None


def create_checkout_session(
    *,
    user: Dict[str, Any],
    price_id: str,
    success_url: str,
    cancel_url: str,
) -> Tuple[Optional[str], Optional[str]]:
    stripe = _get_stripe()
    if stripe is None:
        return None, "stripe_not_installed"
    secret = os.getenv("STRIPE_SECRET_KEY", "")
    if not secret:
        return None, "missing_STRIPE_SECRET_KEY"
    stripe.api_key = secret
    try:
        session = stripe.checkout.Session.create(
            mode="subscription",
            line_items=[{"price": price_id, "quantity": 1}],
            success_url=success_url,
            cancel_url=cancel_url,
            client_reference_id=str(user.get("id") or ""),
            customer_email=str(user.get("email") or "") or None,
            metadata={"user_id": str(user.get("id") or "")},
        )
        return getattr(session, "url", None), None
    except Exception as exc:
        return None, f"stripe_checkout_error:{type(exc).__name__}:{exc}"


def parse_webhook_event(raw_body: bytes, signature: str, webhook_secret: str):
    stripe = _get_stripe()
    if stripe is None:
        return None
    try:
        return stripe.Webhook.construct_event(raw_body, signature, webhook_secret)
    except Exception:
        return None


def handle_stripe_event(event: Dict[str, Any], user_store, audit_store=None) -> bool:
    evt_type = str(event.get("type") or "")
    data_obj = ((event.get("data") or {}).get("object") or {}) if isinstance(event, dict) else {}

    user_id = None
    customer_id = None
    if isinstance(data_obj, dict):
        md = data_obj.get("metadata") or {}
        if isinstance(md, dict):
            user_id = md.get("user_id") or md.get("pma_user_id")
        customer_id = data_obj.get("customer")
        if not user_id:
            user_id = data_obj.get("client_reference_id")

    updated = False
    if evt_type in ("checkout.session.completed", "invoice.paid") and user_id:
        updated = bool(user_store.set_plan(str(user_id), "PRO", stripe_customer_id=str(customer_id or "") or None))

    if audit_store is not None:
        audit_store.log_event(
            str(user_id or ""),
            "stripe_webhook_processed",
            {"event_type": evt_type, "updated": updated},
        )

    return updated