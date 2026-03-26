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


def _variant(conf: float, n: int) -> VariantCandidate:
    stats = CompStats(
        median=120.0,
        p25=100.0,
        p75=130.0,
        n=n,
        examples=(CompExample(title="ex", price=120.0, sold_date=None),),
    )
    return VariantCandidate(
        variant_key="wifi_128gb_unlocked_used_single",
        label="Wi-Fi 128GB Used",
        confidence=conf,
        stats=stats,
        reason="r",
    )


def _register(client: TestClient, email: str) -> str:
    r = client.post("/auth/register", json={"email": email, "password": "secret123"})
    assert r.status_code == 200
    return r.json()["token"]


def test_patch_updates_selection_and_clears_auto(monkeypatch, tmp_path):
    main = _load_main(monkeypatch, tmp_path)

    def fake_build_variant_cards_for_line(line, adapter, **kwargs):  # noqa: ANN001
        return [_variant(0.9, 10)], {"queries_used": ["q1"], "comps_count": 10, "errors": [], "warnings": []}

    import pma.runs.autopick as autopick

    monkeypatch.setattr(main, "comps_adapter", object())
    monkeypatch.setattr(autopick.pipeline, "build_variant_cards_for_line", fake_build_variant_cards_for_line)

    client = TestClient(main.app)
    token = _register(client, "edit@test.com")
    hdr = {"Authorization": f"Bearer {token}"}

    run_id = client.post("/runs", json={"assumptions": {"version": "assumptions_v1"}, "auto_pick_mode": "standard"}, headers=hdr).json()["run_id"]
    csv_data = b"Title,Qty,Unit Cost\nItem A,1,10\n"
    up = client.post(f"/runs/{run_id}/manifest?auto_pick=true", files={"file": ("m.csv", csv_data, "text/csv")}, headers=hdr)
    line_id = up.json()["lines"][0]["line_id"]

    pr = client.patch(
        f"/runs/{run_id}/lines/{line_id}",
        json={"pricing_mode": "custom", "custom_price": 222.0, "condition_override": "refurbished"},
        headers=hdr,
    )
    assert pr.status_code == 200
    body = pr.json()
    assert body["ok"] is True
    assert body["line"]["selected"]["pricing_mode"] == "custom"
    assert body["line"]["selected"]["custom_price"] == 222.0
    assert body["line"]["selected"]["condition_override"] == "refurbished"
    assert body["line"]["derived"]["is_auto_picked"] is False

    lines = client.get(f"/runs/{run_id}/lines", headers=hdr).json()["lines"]
    assert lines[0]["selected"]["pricing_mode"] == "custom"
    assert lines[0]["selected"]["custom_price"] == 222.0


def test_report_incomplete_when_zero_resolved(monkeypatch, tmp_path):
    main = _load_main(monkeypatch, tmp_path)
    client = TestClient(main.app)
    token = _register(client, "r0@test.com")
    hdr = {"Authorization": f"Bearer {token}"}

    run_id = client.post("/runs", json={"assumptions": {"version": "assumptions_v1"}, "auto_pick_mode": "standard"}, headers=hdr).json()["run_id"]
    csv_data = b"Title,Qty,Unit Cost\nItem A,1,10\n"
    client.post(f"/runs/{run_id}/manifest?auto_pick=false", files={"file": ("m.csv", csv_data, "text/csv")}, headers=hdr)

    rep = client.get(f"/runs/{run_id}/report?allow_partial=true", headers=hdr)
    assert rep.status_code == 200
    assert rep.json()["report"]["decision"] == "incomplete"


def test_report_not_incomplete_when_some_resolved_allow_partial_true(monkeypatch, tmp_path):
    main = _load_main(monkeypatch, tmp_path)

    def fake_build_variant_cards_for_line(line, adapter, **kwargs):  # noqa: ANN001
        return [_variant(0.95, 10)], {"queries_used": ["q1"], "comps_count": 10, "errors": [], "warnings": []}

    import pma.runs.autopick as autopick

    monkeypatch.setattr(main, "comps_adapter", object())
    monkeypatch.setattr(autopick.pipeline, "build_variant_cards_for_line", fake_build_variant_cards_for_line)

    client = TestClient(main.app)
    token = _register(client, "r1@test.com")
    hdr = {"Authorization": f"Bearer {token}"}

    run_id = client.post("/runs", json={"assumptions": {"version": "assumptions_v1"}, "auto_pick_mode": "standard"}, headers=hdr).json()["run_id"]
    csv_data = b"Title,Qty,Unit Cost\nItem A,1,10\n"
    client.post(f"/runs/{run_id}/manifest?auto_pick=true", files={"file": ("m.csv", csv_data, "text/csv")}, headers=hdr)

    rep = client.get(f"/runs/{run_id}/report?allow_partial=true", headers=hdr)
    assert rep.status_code == 200
    assert rep.json()["report"]["decision"] in {"buy", "no_buy"}


def test_wrong_user_cannot_patch_or_report(monkeypatch, tmp_path):
    main = _load_main(monkeypatch, tmp_path)
    client = TestClient(main.app)
    t1 = _register(client, "u1@test.com")
    t2 = _register(client, "u2@test.com")
    h1 = {"Authorization": f"Bearer {t1}"}
    h2 = {"Authorization": f"Bearer {t2}"}

    run_id = client.post("/runs", json={"assumptions": {"version": "assumptions_v1"}, "auto_pick_mode": "standard"}, headers=h1).json()["run_id"]
    csv_data = b"Title,Qty,Unit Cost\nItem A,1,10\n"
    up = client.post(f"/runs/{run_id}/manifest?auto_pick=false", files={"file": ("m.csv", csv_data, "text/csv")}, headers=h1)
    line_id = up.json()["lines"][0]["line_id"]

    pr = client.patch(f"/runs/{run_id}/lines/{line_id}", json={"pricing_mode": "median"}, headers=h2)
    rr = client.get(f"/runs/{run_id}/report", headers=h2)
    assert pr.status_code == 404
    assert rr.status_code == 404
