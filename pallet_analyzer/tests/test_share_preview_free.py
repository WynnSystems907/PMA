import importlib

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("starlette.testclient")

from fastapi.testclient import TestClient

from pma.domain.models import CompExample, CompStats, VariantCandidate


def _load_main(monkeypatch, tmp_path):
    monkeypatch.setenv("PMA_ENV", "dev")
    monkeypatch.setenv("PMA_DB_PATH", str(tmp_path / "app.sqlite3"))
    monkeypatch.setenv("PMA_APP_SECRET", "test-secret")
    monkeypatch.setenv("PMA_MAX_FREE_LINES", "25")
    monkeypatch.setenv("PMA_FREE_PREVIEW_LINES", "2")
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


def test_free_preview_share_truncated_and_watermarked(monkeypatch, tmp_path):
    main = _load_main(monkeypatch, tmp_path)
    import pma.runs.autopick as autopick

    def fake_build_variant_cards_for_line(line, adapter, **kwargs):  # noqa: ANN001
        return [_variant()], {"queries_used": ["q1"], "comps_count": 12, "warnings": [], "errors": []}

    monkeypatch.setattr(main, "comps_adapter", object())
    monkeypatch.setattr(autopick.pipeline, "build_variant_cards_for_line", fake_build_variant_cards_for_line)

    client = TestClient(main.app)
    token = _register(client, "preview@test.com")
    hdr = {"Authorization": f"Bearer {token}"}
    run_id = client.post("/runs", json={"assumptions": {"version": "assumptions_v1"}, "auto_pick_mode": "standard"}, headers=hdr).json()["run_id"]
    csv_data = b"Title,Qty,Unit Cost\nItem A,1,100\nItem B,1,110\nItem C,1,120\n"
    client.post(f"/runs/{run_id}/manifest?auto_pick=true", files={"file": ("m.csv", csv_data, "text/csv")}, headers=hdr)

    preview = client.post(f"/runs/{run_id}/share_preview", headers=hdr)
    assert preview.status_code == 200
    shared = client.get(preview.json()["url_path"])
    assert shared.status_code == 200
    payload = shared.json()
    assert payload.get("watermark") is True
    assert payload.get("preview_mode") is True
    assert len(payload.get("lines") or []) == 2


def test_pro_full_share_not_truncated(monkeypatch, tmp_path):
    main = _load_main(monkeypatch, tmp_path)
    import pma.runs.autopick as autopick

    def fake_build_variant_cards_for_line(line, adapter, **kwargs):  # noqa: ANN001
        return [_variant()], {"queries_used": ["q1"], "comps_count": 12, "warnings": [], "errors": []}

    monkeypatch.setattr(main, "comps_adapter", object())
    monkeypatch.setattr(autopick.pipeline, "build_variant_cards_for_line", fake_build_variant_cards_for_line)

    client = TestClient(main.app)
    token = _register(client, "proshare@test.com")
    hdr = {"Authorization": f"Bearer {token}"}
    u = main.user_store.get_user_by_email("proshare@test.com")
    assert u
    main.user_store.set_plan(u["id"], "PRO")

    run_id = client.post("/runs", json={"assumptions": {"version": "assumptions_v1"}, "auto_pick_mode": "standard"}, headers=hdr).json()["run_id"]
    csv_data = b"Title,Qty,Unit Cost\nItem A,1,100\nItem B,1,110\nItem C,1,120\n"
    client.post(f"/runs/{run_id}/manifest?auto_pick=true", files={"file": ("m.csv", csv_data, "text/csv")}, headers=hdr)

    shared_create = client.post(f"/runs/{run_id}/share", headers=hdr)
    assert shared_create.status_code == 200
    shared = client.get(shared_create.json()["url_path"])
    assert shared.status_code == 200
    payload = shared.json()
    assert payload.get("watermark") is False
    assert payload.get("preview_mode") is False
    assert len(payload.get("lines") or []) == 3
