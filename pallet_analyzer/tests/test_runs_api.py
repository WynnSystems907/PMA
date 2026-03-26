import importlib

import pytest

fastapi = pytest.importorskip("fastapi")
pytest.importorskip("starlette.testclient")

from fastapi.testclient import TestClient

from pma.domain.models import CompExample, CompStats, VariantCandidate


def _load_main(monkeypatch, tmp_path, *, max_free_lines: int):
    monkeypatch.setenv("PMA_DB_PATH", str(tmp_path / "app.sqlite3"))
    monkeypatch.setenv("PMA_APP_SECRET", "test-secret")
    monkeypatch.setenv("PMA_MAX_FREE_LINES", str(max_free_lines))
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


def test_runs_endpoints_create_upload_and_list(monkeypatch, tmp_path):
    main = _load_main(monkeypatch, tmp_path, max_free_lines=1)

    def fake_build_variant_cards_for_line(line, adapter, **kwargs):  # noqa: ANN001
        if "high" in line.raw_title.lower():
            return [_variant(0.92, 10)], {"queries_used": ["q1"], "comps_count": 20, "errors": [], "warnings": []}
        return [_variant(0.70, 3)], {"queries_used": ["q2"], "comps_count": 8, "errors": [], "warnings": []}

    monkeypatch.setattr(main, "comps_adapter", object())
    import pma.runs.autopick as autopick

    monkeypatch.setattr(autopick.pipeline, "build_variant_cards_for_line", fake_build_variant_cards_for_line)

    client = TestClient(main.app)
    reg = client.post("/auth/register", json={"email": "u@test.com", "password": "secret123"})
    assert reg.status_code == 200
    token = reg.json()["token"]
    hdr = {"Authorization": f"Bearer {token}"}

    cr = client.post("/runs", json={"assumptions": {"version": "assumptions_v1"}, "auto_pick_mode": "standard"}, headers=hdr)
    assert cr.status_code == 200
    run_id = cr.json()["run_id"]
    assert run_id

    csv_data = b"Title,Qty,Unit Cost\nHigh Confidence Item,1,10\nLow Confidence Item,1,20\n"
    up = client.post(
        f"/runs/{run_id}/manifest?auto_pick=true",
        files={"file": ("manifest.csv", csv_data, "text/csv")},
        headers=hdr,
    )
    assert up.status_code == 200
    body = up.json()
    assert body["run_id"] == run_id
    assert body["truncated"] is True
    assert body["truncated_to"] == 1
    assert len(body["lines"]) == 1
    assert body["lines"][0]["status"] == "AUTO"

    ls = client.get(f"/runs/{run_id}/lines", headers=hdr)
    assert ls.status_code == 200
    out = ls.json()
    assert len(out["lines"]) == 1
    assert out["summary"]["total_lines"] == 1
    assert out["summary"]["auto_picked"] == 1
    assert out["summary"]["needs_review"] == 0


def test_runs_api_auto_vs_needs_review_status(monkeypatch, tmp_path):
    main = _load_main(monkeypatch, tmp_path, max_free_lines=25)

    def fake_build_variant_cards_for_line(line, adapter, **kwargs):  # noqa: ANN001
        if "high" in line.raw_title.lower():
            return [_variant(0.92, 10)], {"queries_used": ["q1"], "comps_count": 20, "errors": [], "warnings": []}
        return [_variant(0.70, 3)], {"queries_used": ["q2"], "comps_count": 8, "errors": [], "warnings": []}

    monkeypatch.setattr(main, "comps_adapter", object())
    import pma.runs.autopick as autopick

    monkeypatch.setattr(autopick.pipeline, "build_variant_cards_for_line", fake_build_variant_cards_for_line)

    client = TestClient(main.app)
    reg = client.post("/auth/register", json={"email": "u2@test.com", "password": "secret123"})
    token = reg.json()["token"]
    hdr = {"Authorization": f"Bearer {token}"}
    cr = client.post("/runs", json={"assumptions": {"version": "assumptions_v1"}, "auto_pick_mode": "standard"}, headers=hdr)
    run_id = cr.json()["run_id"]

    csv_data = b"Title,Qty,Unit Cost\nHigh Confidence Item,1,10\nLow Confidence Item,1,20\n"
    up = client.post(f"/runs/{run_id}/manifest?auto_pick=true", files={"file": ("manifest.csv", csv_data, "text/csv")}, headers=hdr)
    assert up.status_code == 200
    lines = up.json()["lines"]
    assert len(lines) == 2
    assert lines[0]["status"] == "AUTO"
    assert lines[1]["status"] == "NEEDS_REVIEW"
