import importlib

import pytest

fastapi = pytest.importorskip("fastapi")
pytest.importorskip("starlette.testclient")

from fastapi.testclient import TestClient

from pma.domain.models import CompExample, CompStats, VariantCandidate
from pma.resolution.canonical_key import canonical_key_for_text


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


def _variant(vk: str = "memory_variant") -> VariantCandidate:
    return VariantCandidate(
        variant_key=vk,
        label=vk,
        confidence=0.95,
        stats=CompStats(
            median=120.0,
            p25=100.0,
            p75=140.0,
            n=12,
            examples=(CompExample(title="ex", price=120.0, sold_date=None),),
        ),
        reason="r",
    )


def test_manifest_upload_applies_saved_memory_before_autopick(monkeypatch, tmp_path):
    main = _load_main(monkeypatch, tmp_path)

    def fake_build_variant_cards_for_line(line, adapter, **kwargs):  # noqa: ANN001
        return [_variant("memory_variant")], {"queries_used": ["q1"], "comps_count": 20, "errors": [], "warnings": []}

    import pma.runs.autopick as autopick

    monkeypatch.setattr(main, "comps_adapter", object())
    monkeypatch.setattr(main, "build_variant_cards_for_line", fake_build_variant_cards_for_line)
    monkeypatch.setattr(autopick.pipeline, "build_variant_cards_for_line", fake_build_variant_cards_for_line)

    client = TestClient(main.app)
    token = _register(client, "memory_apply@test.com")
    hdr = {"Authorization": f"Bearer {token}"}
    me = client.get("/me", headers=hdr).json()
    assert main.user_store.set_plan(me["user_id"], "PRO")

    ck = canonical_key_for_text("Apple iPad 9th gen", "apple ipad 9th gen", "apple ipad 9th gen")
    add = client.post(
        "/memory/resolutions",
        json={
            "canonical_key": ck,
            "chosen_variant_key": "memory_variant",
            "pricing_mode": "median",
            "custom_price": None,
            "condition_override": "used",
            "behavior": "AUTO_WHEN_SAFE",
        },
        headers=hdr,
    )
    assert add.status_code == 200

    run_id = client.post("/runs", json={"assumptions": {"version": "assumptions_v1"}, "auto_pick_mode": "standard"}, headers=hdr).json()["run_id"]
    csv_data = b"Title,Qty,Unit Cost\nApple iPad 9th gen,1,100\n"
    up = client.post(f"/runs/{run_id}/manifest?auto_pick=true", files={"file": ("m.csv", csv_data, "text/csv")}, headers=hdr)
    assert up.status_code == 200
    line = up.json()["lines"][0]
    assert up.json()["memory_applied"] == 1
    assert up.json()["memory_suggested"] == 0
    assert line["selected"]["variant_key"] == "memory_variant"
    assert line["selected"]["source"] == "MEMORY"
    assert line["status"] in {"MEMORY_APPLIED", "MISSING_COST"}


def test_user_patch_overrides_memory_source(monkeypatch, tmp_path):
    main = _load_main(monkeypatch, tmp_path)

    def fake_build_variant_cards_for_line(line, adapter, **kwargs):  # noqa: ANN001
        return [_variant("auto_variant")], {"queries_used": ["q1"], "comps_count": 20, "errors": [], "warnings": []}

    import pma.runs.autopick as autopick

    monkeypatch.setattr(main, "comps_adapter", object())
    monkeypatch.setattr(main, "build_variant_cards_for_line", fake_build_variant_cards_for_line)
    monkeypatch.setattr(autopick.pipeline, "build_variant_cards_for_line", fake_build_variant_cards_for_line)

    client = TestClient(main.app)
    token = _register(client, "memory_override@test.com")
    hdr = {"Authorization": f"Bearer {token}"}
    me = client.get("/me", headers=hdr).json()
    assert main.user_store.set_plan(me["user_id"], "PRO")

    ck = canonical_key_for_text("Apple iPad 9th gen", "apple ipad 9th gen", "apple ipad 9th gen")
    client.post(
        "/memory/resolutions",
        json={
            "canonical_key": ck,
            "chosen_variant_key": "memory_variant",
            "pricing_mode": "median",
        },
        headers=hdr,
    )

    run_id = client.post("/runs", json={"assumptions": {"version": "assumptions_v1"}, "auto_pick_mode": "standard"}, headers=hdr).json()["run_id"]
    csv_data = b"Title,Qty,Unit Cost\nApple iPad 9th gen,1,100\n"
    up = client.post(f"/runs/{run_id}/manifest?auto_pick=true", files={"file": ("m.csv", csv_data, "text/csv")}, headers=hdr)
    line_id = up.json()["lines"][0]["line_id"]

    pr = client.patch(
        f"/runs/{run_id}/lines/{line_id}",
        json={"variant_key": "user_variant", "pricing_mode": "median"},
        headers=hdr,
    )
    assert pr.status_code == 200
    assert pr.json()["line"]["selected"]["source"] == "USER"
    assert pr.json()["line"]["selected"]["variant_key"] == "user_variant"
