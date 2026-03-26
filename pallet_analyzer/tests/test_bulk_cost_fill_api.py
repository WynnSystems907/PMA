import importlib

import pytest

pytest.importorskip("fastapi")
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


def test_bulk_fill_only_missing_and_filter(monkeypatch, tmp_path):
    main = _load_main(monkeypatch, tmp_path)
    client = TestClient(main.app)
    token = _register(client, "bulk@test.com")
    hdr = {"Authorization": f"Bearer {token}"}

    run_id = client.post("/runs", json={"assumptions": {"version": "assumptions_v1"}}, headers=hdr).json()["run_id"]
    csv_data = b"Title,Qty,Unit Cost\nItem A,1,\nItem B,1,25\nItem C,1,\n"
    up = client.post(f"/runs/{run_id}/manifest?auto_pick=false", files={"file": ("m.csv", csv_data, "text/csv")}, headers=hdr)
    assert up.status_code == 200

    r1 = client.post(
        f"/runs/{run_id}/bulk/fill_unit_cost",
        json={"mode": "filtered_missing", "value": 12.0, "filter": {"only_statuses": ["MISSING_COST"], "only_product_rows": True}},
        headers=hdr,
    )
    assert r1.status_code == 200
    assert r1.json()["count"] == 2

    lines = client.get(f"/runs/{run_id}/lines", headers=hdr).json()["lines"]
    costs = [l["unit_cost"] for l in lines]
    assert costs[0] == pytest.approx(12.0)
    assert costs[1] == pytest.approx(25.0)
    assert costs[2] == pytest.approx(12.0)

    r2 = client.post(
        f"/runs/{run_id}/bulk/fill_unit_cost",
        json={"mode": "all_missing", "value": 15.0},
        headers=hdr,
    )
    assert r2.status_code == 200
    assert r2.json()["count"] == 0


def test_bulk_fill_ownership_enforced(monkeypatch, tmp_path):
    main = _load_main(monkeypatch, tmp_path)
    client = TestClient(main.app)
    t1 = _register(client, "owner@test.com")
    t2 = _register(client, "other@test.com")
    h1 = {"Authorization": f"Bearer {t1}"}
    h2 = {"Authorization": f"Bearer {t2}"}

    run_id = client.post("/runs", json={"assumptions": {"version": "assumptions_v1"}}, headers=h1).json()["run_id"]
    csv_data = b"Title,Qty,Unit Cost\nItem A,1,\n"
    up = client.post(f"/runs/{run_id}/manifest?auto_pick=false", files={"file": ("m.csv", csv_data, "text/csv")}, headers=h1)
    assert up.status_code == 200

    bad = client.post(
        f"/runs/{run_id}/bulk/fill_unit_cost",
        json={"mode": "all_missing", "value": 10.0},
        headers=h2,
    )
    assert bad.status_code == 404

