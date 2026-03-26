import importlib

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("starlette.testclient")

from fastapi.testclient import TestClient


def _load_main(monkeypatch, tmp_path):
    monkeypatch.setenv("PMA_ENV", "dev")
    monkeypatch.setenv("PMA_DB_PATH", str(tmp_path / "app.sqlite3"))
    monkeypatch.setenv("PMA_APP_SECRET", "test-secret")
    monkeypatch.setenv("PMA_WEB_ORIGINS", "http://localhost:3000")
    monkeypatch.setenv("PMA_BILLING_ENABLED", "1")
    monkeypatch.setenv("PMA_STRIPE_SECRET_KEY", "sk_test_x")
    monkeypatch.setenv("PMA_STRIPE_WEBHOOK_SECRET", "whsec_x")
    monkeypatch.setenv("PMA_STRIPE_PRICE_ID_PRO", "price_pro")
    import web_api.main as main

    return importlib.reload(main)


def _register(client: TestClient, email: str) -> str:
    r = client.post("/auth/register", json={"email": email, "password": "secret123"})
    assert r.status_code == 200
    return r.json()["token"]


def test_billing_portal_disabled(monkeypatch, tmp_path):
    monkeypatch.setenv("PMA_BILLING_ENABLED", "0")
    monkeypatch.setenv("PMA_DB_PATH", str(tmp_path / "app.sqlite3"))
    monkeypatch.setenv("PMA_APP_SECRET", "test-secret")
    monkeypatch.setenv("PMA_WEB_ORIGINS", "http://localhost:3000")
    import web_api.main as main

    main = importlib.reload(main)
    client = TestClient(main.app)
    token = _register(client, "portal-off@test.com")
    out = client.post("/billing/portal", headers={"Authorization": f"Bearer {token}"})
    assert out.status_code == 400
    assert out.json()["detail"] == "billing_disabled"


def test_billing_portal_creates_for_user_with_or_without_customer(monkeypatch, tmp_path):
    main = _load_main(monkeypatch, tmp_path)

    monkeypatch.setattr(main, "create_or_get_stripe_customer", lambda **kwargs: ("cus_123", None))
    monkeypatch.setattr(main, "create_stripe_portal_session", lambda **kwargs: ("https://portal.local/session", None))

    client = TestClient(main.app)
    token = _register(client, "portal-on@test.com")
    hdr = {"Authorization": f"Bearer {token}"}

    out = client.post("/billing/portal", headers=hdr)
    assert out.status_code == 200
    assert out.json()["url"].startswith("https://portal.local")

    u = main.user_store.get_user_by_email("portal-on@test.com")
    assert u and u.get("stripe_customer_id") == "cus_123"


def test_webhook_plan_transitions_and_status(monkeypatch, tmp_path):
    main = _load_main(monkeypatch, tmp_path)
    client = TestClient(main.app)
    token = _register(client, "plan@test.com")
    hdr = {"Authorization": f"Bearer {token}"}
    user = main.user_store.get_user_by_email("plan@test.com")
    assert user is not None
    uid = user["id"]

    updated_evt = {
        "type": "customer.subscription.updated",
        "data": {
            "object": {
                "metadata": {"user_id": uid},
                "customer": "cus_abc",
                "id": "sub_abc",
                "cancel_at_period_end": True,
                "current_period_end": 1_900_000_000,
            }
        },
    }
    monkeypatch.setattr(main, "parse_stripe_webhook_event", lambda raw, sig, secret: updated_evt)
    r1 = client.post("/billing/webhook", data=b"{}", headers={"stripe-signature": "sig"})
    assert r1.status_code == 200

    status = client.get("/billing/status", headers=hdr)
    assert status.status_code == 200
    body = status.json()
    assert body["plan"] == "PRO"
    assert body["cancel_at_period_end"] is True
    assert body["current_period_end_utc"] is not None

    deleted_evt = {
        "type": "customer.subscription.deleted",
        "data": {
            "object": {
                "metadata": {"user_id": uid},
                "customer": "cus_abc",
                "id": "sub_abc",
                "cancel_at_period_end": False,
            }
        },
    }
    monkeypatch.setattr(main, "parse_stripe_webhook_event", lambda raw, sig, secret: deleted_evt)
    r2 = client.post("/billing/webhook", data=b"{}", headers={"stripe-signature": "sig"})
    assert r2.status_code == 200

    status2 = client.get("/billing/status", headers=hdr)
    assert status2.status_code == 200
    body2 = status2.json()
    assert body2["plan"] == "FREE"
    assert body2["cancel_at_period_end"] is False
