import importlib

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("starlette.testclient")

from fastapi.testclient import TestClient


def _load_main(monkeypatch, tmp_path, *, enable_admin: bool, allowlist: str):
    monkeypatch.setenv("PMA_DB_PATH", str(tmp_path / "app.sqlite3"))
    monkeypatch.setenv("PMA_APP_SECRET", "test-secret")
    monkeypatch.setenv("PMA_WEB_ORIGINS", "http://localhost:3000")
    monkeypatch.setenv("PMA_ENABLE_ADMIN", "1" if enable_admin else "0")
    monkeypatch.setenv("PMA_ADMIN_EMAILS", allowlist)
    import web_api.main as main

    return importlib.reload(main)


def _register(client: TestClient, email: str) -> str:
    r = client.post("/auth/register", json={"email": email, "password": "secret123"})
    assert r.status_code == 200
    return r.json()["token"]


def test_admin_endpoints_hidden_when_disabled(monkeypatch, tmp_path):
    main = _load_main(monkeypatch, tmp_path, enable_admin=False, allowlist="admin@test.com")
    client = TestClient(main.app)
    token = _register(client, "admin@test.com")
    me = client.get("/me", headers={"Authorization": f"Bearer {token}"}).json()
    assert main.user_store.set_plan(me["user_id"], "PRO")
    hdr = {"Authorization": f"Bearer {token}"}
    assert client.get("/admin/metrics", headers=hdr).status_code == 404
    assert client.get("/admin/guardrails", headers=hdr).status_code == 404


def test_admin_allowlisted_pro_gets_metrics_shape(monkeypatch, tmp_path):
    main = _load_main(monkeypatch, tmp_path, enable_admin=True, allowlist="admin@test.com")
    client = TestClient(main.app)
    token = _register(client, "admin@test.com")
    me = client.get("/me", headers={"Authorization": f"Bearer {token}"}).json()
    assert main.user_store.set_plan(me["user_id"], "PRO")
    hdr = {"Authorization": f"Bearer {token}"}
    out = client.get("/admin/metrics", headers=hdr)
    assert out.status_code == 200
    body = out.json()
    for k in ("run_counts", "resolution_counts", "status_counts", "latency_ms", "cache_hit_rate", "guardrails"):
        assert k in body
    gr = client.get("/admin/guardrails", headers=hdr)
    assert gr.status_code == 200
    assert "breaker" in gr.json()
    assert "rate_limiter" in gr.json()


def test_admin_non_allowlisted_blocked(monkeypatch, tmp_path):
    main = _load_main(monkeypatch, tmp_path, enable_admin=True, allowlist="admin@test.com")
    client = TestClient(main.app)
    token = _register(client, "other@test.com")
    me = client.get("/me", headers={"Authorization": f"Bearer {token}"}).json()
    assert main.user_store.set_plan(me["user_id"], "PRO")
    hdr = {"Authorization": f"Bearer {token}"}
    assert client.get("/admin/metrics", headers=hdr).status_code in (403, 404)

