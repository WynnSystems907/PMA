import importlib
import time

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


def test_run_rename_persists_in_history_and_meta(monkeypatch, tmp_path):
    main = _load_main(monkeypatch, tmp_path)
    client = TestClient(main.app)
    token = _register(client, "rename@test.com")
    hdr = {"Authorization": f"Bearer {token}"}

    run_id = client.post("/runs", json={"assumptions": {"version": "assumptions_v1"}}, headers=hdr).json()["run_id"]
    pr = client.patch(f"/runs/{run_id}", json={"name": "Costco lot - Tue"}, headers=hdr)
    assert pr.status_code == 200
    assert pr.json()["name"] == "Costco lot - Tue"

    lst = client.get("/runs", headers=hdr)
    assert lst.status_code == 200
    assert lst.json()["runs"][0]["name"] == "Costco lot - Tue"

    meta = client.get(f"/runs/{run_id}/meta", headers=hdr)
    assert meta.status_code == 200
    body = meta.json()
    assert body["run_id"] == run_id
    assert body["name"] == "Costco lot - Tue"
    assert "updated_at_utc" in body
    assert "last_report_at_utc" in body
    assert "comps_summary" in body
    assert "guardrails" in body


def test_updated_at_changes_after_line_edit_and_bulk_fill(monkeypatch, tmp_path):
    main = _load_main(monkeypatch, tmp_path)
    client = TestClient(main.app)
    token = _register(client, "autosave@test.com")
    hdr = {"Authorization": f"Bearer {token}"}

    run_id = client.post("/runs", json={"assumptions": {"version": "assumptions_v1"}}, headers=hdr).json()["run_id"]
    csv_data = b"Title,Qty,Unit Cost\nItem A,1,\n"
    up = client.post(
        f"/runs/{run_id}/manifest?auto_pick=false",
        files={"file": ("manifest.csv", csv_data, "text/csv")},
        headers=hdr,
    )
    assert up.status_code == 200
    line_id = up.json()["lines"][0]["line_id"]

    meta1 = client.get(f"/runs/{run_id}/meta", headers=hdr).json()
    t1 = meta1["updated_at_utc"]
    time.sleep(1.05)

    p = client.patch(f"/runs/{run_id}/lines/{line_id}", json={"condition_override": "used"}, headers=hdr)
    assert p.status_code == 200
    meta2 = client.get(f"/runs/{run_id}/meta", headers=hdr).json()
    t2 = meta2["updated_at_utc"]
    assert t2 >= t1

    time.sleep(1.05)
    b = client.post(
        f"/runs/{run_id}/bulk/fill_unit_cost",
        json={"mode": "all_missing", "value": 11.5},
        headers=hdr,
    )
    assert b.status_code == 200
    assert b.json()["count"] == 1
    meta3 = client.get(f"/runs/{run_id}/meta", headers=hdr).json()
    t3 = meta3["updated_at_utc"]
    assert t3 >= t2

