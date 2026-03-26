import importlib

import pytest

fastapi = pytest.importorskip("fastapi")
pytest.importorskip("starlette.testclient")

from fastapi.testclient import TestClient


def _load_main(monkeypatch, tmp_path):
    monkeypatch.setenv("PMA_DB_PATH", str(tmp_path / "app.sqlite3"))
    monkeypatch.setenv("PMA_APP_SECRET", "test-secret")
    monkeypatch.setenv("PMA_MAX_FREE_LINES", "25")
    monkeypatch.setenv("PMA_WEB_ORIGINS", "http://localhost:3000")
    import web_api.main as main

    return importlib.reload(main)


def _register(client: TestClient, email: str) -> str:
    r = client.post("/auth/register", json={"email": email, "password": "secret123"})
    assert r.status_code == 200
    return r.json()["token"]


def test_memory_api_pro_can_upsert_list_delete(monkeypatch, tmp_path):
    main = _load_main(monkeypatch, tmp_path)
    client = TestClient(main.app)
    token = _register(client, "pro_mem@test.com")
    hdr = {"Authorization": f"Bearer {token}"}

    me = client.get("/me", headers=hdr).json()
    assert main.user_store.set_plan(me["user_id"], "PRO")

    up = client.post(
        "/memory/resolutions",
        json={
            "canonical_key": "v1:apple ipad gen9",
            "chosen_variant_key": "wifi_64gb_locked_or_unknown_used_single",
            "pricing_mode": "conservative",
            "custom_price": None,
            "condition_override": "used",
            "note": "test",
        },
        headers=hdr,
    )
    assert up.status_code == 200
    assert up.json()["ok"] is True

    ls = client.get("/memory/resolutions?q=ipad&limit=50&offset=0", headers=hdr)
    assert ls.status_code == 200
    body = ls.json()
    assert body["total"] >= 1
    assert any(i["canonical_key"] == "v1:apple ipad gen9" for i in body["items"])

    dl = client.delete("/memory/resolutions/v1:apple%20ipad%20gen9", headers=hdr)
    assert dl.status_code == 200
    assert dl.json()["ok"] is True


def test_memory_api_free_forbidden_and_custom_validation(monkeypatch, tmp_path):
    main = _load_main(monkeypatch, tmp_path)
    client = TestClient(main.app)
    token = _register(client, "free_mem@test.com")
    hdr = {"Authorization": f"Bearer {token}"}

    denied = client.get("/memory/resolutions", headers=hdr)
    assert denied.status_code == 403

    me = client.get("/me", headers=hdr).json()
    assert main.user_store.set_plan(me["user_id"], "PRO")

    bad = client.post(
        "/memory/resolutions",
        json={
            "canonical_key": "v1:iphone 13",
            "chosen_variant_key": "cellular_128gb_unlocked_used_single",
            "pricing_mode": "custom",
            "custom_price": None,
        },
        headers=hdr,
    )
    assert bad.status_code == 400
    assert bad.json()["detail"] == "custom_price_required_for_custom_mode"
