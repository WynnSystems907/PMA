import pytest


stripe = pytest.importorskip("stripe")

from pma.billing.stripe_webhook import handle_stripe_event


class DummyStore:
    def __init__(self):
        self.calls = []

    def set_plan(self, user_id, plan, stripe_customer_id=None):
        self.calls.append((user_id, plan, stripe_customer_id))
        return True


def test_handle_stripe_event_sets_plan_pro():
    store = DummyStore()
    event = {
        "type": "checkout.session.completed",
        "data": {
            "object": {
                "metadata": {"user_id": "u123"},
                "customer": "cus_123",
            }
        },
    }
    ok = handle_stripe_event(event, user_store=store)
    assert ok is True
    assert store.calls == [("u123", "PRO", "cus_123")]