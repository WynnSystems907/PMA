import importlib
from datetime import datetime, timedelta, timezone

import pytest

fastapi = pytest.importorskip("fastapi")
pytest.importorskip("starlette.testclient")

from fastapi.testclient import TestClient

from pma.domain.models import CompExample, CompStats, VariantCandidate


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


def _variant() -> VariantCandidate:
    stats = CompStats(
        median=150.0,
        p25=130.0,
        p75=170.0,
        n=8,
        examples=(CompExample(title="ex", price=150.0, sold_date=None),),
    )
    return VariantCandidate(variant_key="wifi_64gb_used_single", label="Wi-Fi 64GB Used", confidence=0.9, stats=stats, reason="r")


def test_share_pro_only_and_expiry(monkeypatch, tmp_path):
    main = _load_main(monkeypatch, tmp_path)
    import pma.runs.autopick as autopick

    def fake_build_variant_cards_for_line(line, adapter, **kwargs):  # noqa: ANN001
        return [_variant()], {"queries_used": ["q1"], "comps_count": 12, "warnings": [], "errors": []}

    monkeypatch.setattr(main, "comps_adapter", object())
    monkeypatch.setattr(autopick.pipeline, "build_variant_cards_for_line", fake_build_variant_cards_for_line)

    client = TestClient(main.app)
    token = _register(client, "share@test.com")
    hdr = {"Authorization": f"Bearer {token}"}
    run_id = client.post("/runs", json={"assumptions": {"version": "assumptions_v1"}, "auto_pick_mode": "standard"}, headers=hdr).json()["run_id"]
    csv_data = b"Title,Qty,Unit Cost\nItem A,1,100\n"
    client.post(f"/runs/{run_id}/manifest?auto_pick=true", files={"file": ("m.csv", csv_data, "text/csv")}, headers=hdr)

    free_share = client.post(f"/runs/{run_id}/share", headers=hdr)
    assert free_share.status_code == 403

    u = main.user_store.get_user_by_email("share@test.com")
    assert u
    main.user_store.set_plan(u["id"], "PRO")

    sh = client.post(f"/runs/{run_id}/share", headers=hdr)
    assert sh.status_code == 200
    token_value = sh.json()["token"]
    shared = client.get(f"/share/{token_value}")
    assert shared.status_code == 200
    assert "report" in shared.json()

    rec = main.share_store.get_token(token_value)
    assert rec is not None
    past = (datetime.now(timezone.utc) - timedelta(days=1)).replace(microsecond=0).isoformat()
    con = main.runs_store.db_path  # type: ignore[attr-defined]
    from pma.db.app_db import connect

    db = connect(con)
    try:
        db.execute("UPDATE share_tokens SET expires_at_utc=? WHERE token=?", (past, token_value))
        db.commit()
    finally:
        db.close()

    expired = client.get(f"/share/{token_value}")
    assert expired.status_code == 404
