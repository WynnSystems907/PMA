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


def test_runs_history_respects_free_cap(monkeypatch, tmp_path):
    main = _load_main(monkeypatch, tmp_path)
    client = TestClient(main.app)
    token = _register(client, "hist@test.com")
    hdr = {"Authorization": f"Bearer {token}"}

    for _ in range(8):
        r = client.post("/runs", json={"assumptions": {"version": "assumptions_v1"}, "auto_pick_mode": "standard"}, headers=hdr)
        assert r.status_code == 200

    out = client.get("/runs?limit=20", headers=hdr)
    assert out.status_code == 200
    body = out.json()
    assert body["plan"] == "FREE"
    assert len(body["runs"]) <= 5
    assert body["pruned"] is True
