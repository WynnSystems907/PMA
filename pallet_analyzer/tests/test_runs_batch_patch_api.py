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


def test_batch_patch_updates_multiple_lines(monkeypatch, tmp_path):
    main = _load_main(monkeypatch, tmp_path)
    client = TestClient(main.app)
    token = _register(client, "batch@test.com")
    hdr = {"Authorization": f"Bearer {token}"}

    run_id = client.post("/runs", json={"assumptions": {"version": "assumptions_v1"}, "auto_pick_mode": "standard"}, headers=hdr).json()["run_id"]
    csv_data = b"Title,Qty,Unit Cost\nItem A,1,10\nItem B,1,20\n"
    up = client.post(f"/runs/{run_id}/manifest?auto_pick=false", files={"file": ("m.csv", csv_data, "text/csv")}, headers=hdr)
    lines = up.json()["lines"]
    l1, l2 = lines[0]["line_id"], lines[1]["line_id"]

    resp = client.patch(
        f"/runs/{run_id}/lines:batch",
        json={
            "updates": [
                {"line_id": l1, "variant_key": "v1", "pricing_mode": "median"},
                {"line_id": l2, "variant_key": "v2", "pricing_mode": "conservative"},
            ]
        },
        headers=hdr,
    )
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["updated"]) == 2
    assert body["errors"] == []


def test_batch_patch_enforces_ownership(monkeypatch, tmp_path):
    main = _load_main(monkeypatch, tmp_path)
    client = TestClient(main.app)
    t1 = _register(client, "batchu1@test.com")
    t2 = _register(client, "batchu2@test.com")
    h1 = {"Authorization": f"Bearer {t1}"}
    h2 = {"Authorization": f"Bearer {t2}"}

    run_id = client.post("/runs", json={"assumptions": {"version": "assumptions_v1"}, "auto_pick_mode": "standard"}, headers=h1).json()["run_id"]
    resp = client.patch(f"/runs/{run_id}/lines:batch", json={"updates": []}, headers=h2)
    assert resp.status_code == 404
