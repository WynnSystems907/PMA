import importlib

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


def _cards():
    c1 = VariantCandidate(
        variant_key="wifi_64gb_used_single",
        label="Wi-Fi 64GB Used",
        confidence=0.92,
        stats=CompStats(
            median=220.0,
            p25=200.0,
            p75=240.0,
            n=12,
            examples=(CompExample(title="A", price=220.0, sold_date=None),),
        ),
        reason="r1",
    )
    c2 = VariantCandidate(
        variant_key="other_noisy",
        label="Other / Noisy",
        confidence=0.40,
        stats=CompStats(median=180.0, p25=150.0, p75=210.0, n=3, examples=(CompExample(title="B", price=180.0, sold_date=None),)),
        reason="r2",
    )
    return [c1, c2]


def test_variants_endpoint_returns_sorted_cards(monkeypatch, tmp_path):
    main = _load_main(monkeypatch, tmp_path)

    def fake_build_variant_cards_for_line(line, adapter, **kwargs):  # noqa: ANN001
        return _cards(), {"queries_used": ["q1"], "comps_count": 25, "warnings": ["fallback_stale"], "errors": []}

    monkeypatch.setattr(main, "build_variant_cards_for_line", fake_build_variant_cards_for_line)
    client = TestClient(main.app)
    token = _register(client, "v@test.com")
    hdr = {"Authorization": f"Bearer {token}"}

    run_id = client.post("/runs", json={"assumptions": {"version": "assumptions_v1"}, "auto_pick_mode": "standard"}, headers=hdr).json()["run_id"]
    csv_data = b"Title,Qty,Unit Cost\niPad 9th gen,1,100\n"
    up = client.post(f"/runs/{run_id}/manifest?auto_pick=false", files={"file": ("m.csv", csv_data, "text/csv")}, headers=hdr)
    line_id = up.json()["lines"][0]["line_id"]

    resp = client.post(f"/runs/{run_id}/lines/{line_id}/variants", json={"max_variants": 6, "max_examples": 5}, headers=hdr)
    assert resp.status_code == 200
    body = resp.json()
    assert body["line_id"] == line_id
    assert len(body["variants"]) == 2
    assert body["variants"][0]["variant_key"] == "wifi_64gb_used_single"
    assert body["meta"]["warnings"]


def test_variants_endpoint_non_product_returns_error(monkeypatch, tmp_path):
    main = _load_main(monkeypatch, tmp_path)
    client = TestClient(main.app)
    token = _register(client, "np@test.com")
    hdr = {"Authorization": f"Bearer {token}"}

    run_id = client.post("/runs", json={"assumptions": {"version": "assumptions_v1"}, "auto_pick_mode": "standard"}, headers=hdr).json()["run_id"]
    csv_data = b"Item,Qty,Unit Cost\nSubtotal,,\n"
    up = client.post(f"/runs/{run_id}/manifest?auto_pick=false", files={"file": ("m.csv", csv_data, "text/csv")}, headers=hdr)
    line_id = up.json()["lines"][0]["line_id"]
    resp = client.post(f"/runs/{run_id}/lines/{line_id}/variants", json={}, headers=hdr)
    assert resp.status_code == 200
    assert resp.json()["variants"] == []
    assert resp.json()["meta"]["error"] == "non_product"


def test_variants_endpoint_wrong_user_forbidden(monkeypatch, tmp_path):
    main = _load_main(monkeypatch, tmp_path)

    def fake_build_variant_cards_for_line(line, adapter, **kwargs):  # noqa: ANN001
        return _cards(), {"queries_used": ["q1"], "comps_count": 25, "warnings": [], "errors": []}

    monkeypatch.setattr(main, "build_variant_cards_for_line", fake_build_variant_cards_for_line)
    client = TestClient(main.app)
    t1 = _register(client, "u1v@test.com")
    t2 = _register(client, "u2v@test.com")
    h1 = {"Authorization": f"Bearer {t1}"}
    h2 = {"Authorization": f"Bearer {t2}"}

    run_id = client.post("/runs", json={"assumptions": {"version": "assumptions_v1"}, "auto_pick_mode": "standard"}, headers=h1).json()["run_id"]
    csv_data = b"Title,Qty,Unit Cost\niPad 9th gen,1,100\n"
    up = client.post(f"/runs/{run_id}/manifest?auto_pick=false", files={"file": ("m.csv", csv_data, "text/csv")}, headers=h1)
    line_id = up.json()["lines"][0]["line_id"]
    resp = client.post(f"/runs/{run_id}/lines/{line_id}/variants", json={}, headers=h2)
    assert resp.status_code == 404
