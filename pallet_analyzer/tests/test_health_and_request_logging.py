import importlib
import json

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("starlette.testclient")

from fastapi.testclient import TestClient


def _load_main(monkeypatch, tmp_path, *, cache_as_file: bool = False):
    monkeypatch.setenv("PMA_ENV", "dev")
    monkeypatch.setenv("PMA_DB_PATH", str(tmp_path / "app.sqlite3"))
    monkeypatch.setenv("PMA_APP_SECRET", "test-secret")
    monkeypatch.setenv("PMA_WEB_ORIGINS", "http://localhost:3000")
    if cache_as_file:
        p = tmp_path / "bad_cache"
        p.write_text("x", encoding="utf-8")
        monkeypatch.setenv("PMA_CACHE_DIR", str(p))
    else:
        monkeypatch.setenv("PMA_CACHE_DIR", str(tmp_path / "cache"))
    import web_api.main as main

    return importlib.reload(main)


def test_healthz_and_readyz_ok(monkeypatch, tmp_path):
    main = _load_main(monkeypatch, tmp_path, cache_as_file=False)
    client = TestClient(main.app)

    h = client.get("/healthz")
    assert h.status_code == 200
    assert h.json().get("ok") is True

    r = client.get("/readyz")
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert body["checks"]["db_connect"] is True


def test_readyz_503_when_cache_probe_fails(monkeypatch, tmp_path):
    main = _load_main(monkeypatch, tmp_path, cache_as_file=False)
    import web_api.routes.health as health_routes

    monkeypatch.setattr(
        health_routes,
        "_check_readiness",
        lambda **_: {"ok": False, "checks": {"db_connect": True, "db_schema": True, "cache_write": False}, "errors": ["cache_write:simulated"]},
    )
    client = TestClient(main.app)

    r = client.get("/readyz")
    assert r.status_code == 503
    body = r.json()
    assert body["ok"] is False
    assert any(str(e).startswith("cache_write:") for e in body.get("errors", []))


def test_request_id_header_and_structured_log(monkeypatch, tmp_path, caplog):
    main = _load_main(monkeypatch, tmp_path, cache_as_file=False)
    client = TestClient(main.app)
    caplog.set_level("INFO", logger="pma.api")

    rid = "req-abc-123"
    resp = client.get("/healthz", headers={"X-Request-ID": rid})
    assert resp.status_code == 200
    assert resp.headers.get("X-Request-ID") == rid

    found = False
    for rec in caplog.records:
        msg = rec.getMessage()
        try:
            row = json.loads(msg)
        except Exception:
            continue
        if row.get("path") == "/healthz":
            found = True
            assert row.get("request_id") == rid
            assert row.get("status") == 200
            assert isinstance(row.get("duration_ms"), int)
    assert found
