import importlib
import io
import json
import zipfile

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("starlette.testclient")

from fastapi.testclient import TestClient


def _load_main(monkeypatch, tmp_path):
    monkeypatch.setenv("PMA_DB_PATH", str(tmp_path / "app.sqlite3"))
    monkeypatch.setenv("PMA_APP_SECRET", "SUPER_SECRET_FOR_TEST")
    monkeypatch.setenv("PMA_WEB_ORIGINS", "http://localhost:3000")
    monkeypatch.setenv("PMA_ENABLE_ADMIN", "1")
    monkeypatch.setenv("PMA_ADMIN_EMAILS", "admin@test.com")
    import web_api.main as main

    return importlib.reload(main)


def _register(client: TestClient, email: str) -> str:
    r = client.post("/auth/register", json={"email": email, "password": "secret123"})
    assert r.status_code == 200
    return r.json()["token"]


def test_owner_can_download_debug_bundle_and_no_secrets(monkeypatch, tmp_path):
    main = _load_main(monkeypatch, tmp_path)
    client = TestClient(main.app)
    token = _register(client, "owner@test.com")
    hdr = {"Authorization": f"Bearer {token}"}

    run_id = client.post("/runs", json={"assumptions": {"version": "assumptions_v1"}}, headers=hdr).json()["run_id"]
    csv_data = b"Title,Qty,Unit Cost\nItem A,1,10\n"
    up = client.post(f"/runs/{run_id}/manifest?auto_pick=false", files={"file": ("m.csv", csv_data, "text/csv")}, headers=hdr)
    assert up.status_code == 200

    resp = client.get(f"/runs/{run_id}/debug_bundle", headers=hdr)
    assert resp.status_code == 200
    assert resp.headers.get("content-type", "").startswith("application/zip")

    zf = zipfile.ZipFile(io.BytesIO(resp.content), "r")
    names = sorted(zf.namelist())
    for needed in ("run.json", "lines.json", "report.json", "provenance.json", "comps_log.json", "env.json", "variants_snapshot.json"):
        assert needed in names

    env_json = json.loads(zf.read("env.json").decode("utf-8"))
    blob = json.dumps(env_json, sort_keys=True)
    assert "SUPER_SECRET_FOR_TEST" not in blob
    assert "APP_SECRET" not in blob.upper()

