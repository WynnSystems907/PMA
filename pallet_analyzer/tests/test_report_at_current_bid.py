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


def _variant() -> VariantCandidate:
    stats = CompStats(
        median=120.0,
        p25=100.0,
        p75=130.0,
        n=12,
        examples=(CompExample(title="ex", price=120.0, sold_date=None),),
    )
    return VariantCandidate(
        variant_key="wifi_128gb_unlocked_used_single",
        label="Wi-Fi 128GB Used",
        confidence=0.92,
        stats=stats,
        reason="r",
    )


def test_report_includes_current_bid_summary(monkeypatch, tmp_path):
    main = _load_main(monkeypatch, tmp_path)

    def fake_build_variant_cards_for_line(line, adapter, **kwargs):  # noqa: ANN001
        return [_variant()], {"queries_used": ["q"], "comps_count": 20, "errors": [], "warnings": []}

    import pma.runs.autopick as autopick

    monkeypatch.setattr(main, "comps_adapter", object())
    monkeypatch.setattr(autopick.pipeline, "build_variant_cards_for_line", fake_build_variant_cards_for_line)

    client = TestClient(main.app)
    token = _register(client, "bid@test.com")
    hdr = {"Authorization": f"Bearer {token}"}
    run_id = client.post("/runs", json={"assumptions": {"version": "assumptions_v1"}}, headers=hdr).json()["run_id"]

    csv_data = b"Title,Qty,Unit Cost\nItem A,1,\n"
    up = client.post(f"/runs/{run_id}/manifest?auto_pick=true", files={"file": ("m.csv", csv_data, "text/csv")}, headers=hdr)
    assert up.status_code == 200

    pr = client.patch(
        f"/runs/{run_id}",
        json={
            "current_bid": 100.0,
            "buyers_premium_pct": 0.1,
            "buyers_premium_fixed": 5.0,
            "inbound_freight": 20.0,
            "tax_fees": 0.0,
            "allocation_method": "resale_weighted",
        },
        headers=hdr,
    )
    assert pr.status_code == 200
    assert pr.json()["all_in_cost"] == pytest.approx(135.0)

    rep = client.get(f"/runs/{run_id}/report?allow_partial=true", headers=hdr)
    assert rep.status_code == 200
    body = rep.json()["report"]
    assert body["current_bid_summary"]["all_in_cost"] == pytest.approx(135.0)
    assert "delta_vs_max_bid" in body["current_bid_summary"]
    assert "allocation_summary" in body


def test_unresolved_lines_emit_allocation_warning_and_incomplete_without_partial(monkeypatch, tmp_path):
    main = _load_main(monkeypatch, tmp_path)

    def fake_build_variant_cards_for_line(line, adapter, **kwargs):  # noqa: ANN001
        if "unknown" in line.raw_title.lower():
            return [], {"queries_used": ["q2"], "comps_count": 0, "errors": ["none"], "warnings": []}
        return [_variant()], {"queries_used": ["q1"], "comps_count": 20, "errors": [], "warnings": []}

    import pma.runs.autopick as autopick

    monkeypatch.setattr(main, "comps_adapter", object())
    monkeypatch.setattr(autopick.pipeline, "build_variant_cards_for_line", fake_build_variant_cards_for_line)

    client = TestClient(main.app)
    token = _register(client, "warn@test.com")
    hdr = {"Authorization": f"Bearer {token}"}
    run_id = client.post("/runs", json={"assumptions": {"version": "assumptions_v1"}}, headers=hdr).json()["run_id"]

    csv_data = b"Title,Qty,Unit Cost\nKnown Item,1,\nUnknown Item,1,\n"
    up = client.post(f"/runs/{run_id}/manifest?auto_pick=true", files={"file": ("m.csv", csv_data, "text/csv")}, headers=hdr)
    assert up.status_code == 200

    pr = client.patch(
        f"/runs/{run_id}",
        json={"current_bid": 200.0, "allocation_method": "resale_weighted"},
        headers=hdr,
    )
    assert pr.status_code == 200

    rep = client.get(f"/runs/{run_id}/report?allow_partial=false", headers=hdr)
    assert rep.status_code == 200
    body = rep.json()["report"]
    assert body["decision"] == "incomplete"
    assert body["allocation_summary"]["excluded_unresolved"] >= 1
    assert len(body["allocation_summary"]["warnings"]) >= 1
