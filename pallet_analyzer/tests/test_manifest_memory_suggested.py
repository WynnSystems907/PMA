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


def _card(vk: str, conf: float, n: int = 10) -> VariantCandidate:
    return VariantCandidate(
        variant_key=vk,
        label=vk,
        confidence=conf,
        stats=CompStats(
            median=120.0,
            p25=100.0,
            p75=140.0,
            n=n,
            examples=(CompExample(title="ex", price=120.0, sold_date=None),),
        ),
        reason="r",
    )


def test_manifest_upload_memory_suggested_and_confirm_flow(monkeypatch, tmp_path):
    main = _load_main(monkeypatch, tmp_path)

    def fake_build_variant_cards_for_line(line, adapter, **kwargs):  # noqa: ANN001
        title = line.raw_title.lower()
        if "ipad" in title:
            # Same variant key but low confidence => memory suggested only.
            return [_card("memory_variant", 0.70)], {"queries_used": ["q1"], "comps_count": 20, "errors": [], "warnings": []}
        return [_card("auto_variant", 0.95)], {"queries_used": ["q2"], "comps_count": 20, "errors": [], "warnings": []}

    import pma.runs.autopick as autopick

    monkeypatch.setattr(main, "comps_adapter", object())
    monkeypatch.setattr(main, "build_variant_cards_for_line", fake_build_variant_cards_for_line)
    monkeypatch.setattr(autopick.pipeline, "build_variant_cards_for_line", fake_build_variant_cards_for_line)

    client = TestClient(main.app)
    token = _register(client, "mem_suggest@test.com")
    hdr = {"Authorization": f"Bearer {token}"}
    me = client.get("/me", headers=hdr).json()
    assert main.user_store.set_plan(me["user_id"], "PRO")
    assert client.patch("/me/settings", json={"memory_confidence_threshold": 0.85}, headers=hdr).status_code == 200

    ck = canonical_key_for_text("Apple iPad 9th gen", "apple ipad 9th gen", "apple ipad 9th gen")
    up_mem = client.post(
        "/memory/resolutions",
        json={
            "canonical_key": ck,
            "chosen_variant_key": "memory_variant",
            "pricing_mode": "median",
            "behavior": "AUTO_WHEN_SAFE",
        },
        headers=hdr,
    )
    assert up_mem.status_code == 200

    run_id = client.post("/runs", json={"assumptions": {"version": "assumptions_v1"}, "auto_pick_mode": "standard"}, headers=hdr).json()["run_id"]
    csv_data = b"Title,Qty,Unit Cost\nApple iPad 9th gen,1,100\niPhone 13,1,100\n"
    up = client.post(f"/runs/{run_id}/manifest?auto_pick=true", files={"file": ("m.csv", csv_data, "text/csv")}, headers=hdr)
    assert up.status_code == 200
    body = up.json()
    assert body["memory_applied"] == 0
    assert body["memory_suggested"] == 1

    lines = body["lines"]
    mem_line = next(l for l in lines if "ipad" in l["raw_title"].lower())
    auto_line = next(l for l in lines if "iphone" in l["raw_title"].lower())
    assert mem_line["status"] == "MEMORY_SUGGESTED"
    assert mem_line["selected"]["source"] == "MEMORY"
    assert mem_line["selected"]["memory_applied"] is False
    assert auto_line["status"] in {"AUTO", "NEEDS_REVIEW"}

    rep = client.get(f"/runs/{run_id}/report?allow_partial=false", headers=hdr)
    assert rep.status_code == 200
    assert rep.json()["report"]["decision"] == "incomplete"

    confirm = client.patch(f"/runs/{run_id}/lines/{mem_line['line_id']}", json={"confirm_suggested": True}, headers=hdr)
    assert confirm.status_code == 200
    assert confirm.json()["line"]["selected"]["source"] == "USER"

    rep2 = client.get(f"/runs/{run_id}/report?allow_partial=false", headers=hdr)
    assert rep2.status_code == 200
    assert rep2.json()["report"]["decision"] in {"buy", "no_buy"}


def test_free_user_does_not_apply_memory(monkeypatch, tmp_path):
    main = _load_main(monkeypatch, tmp_path)

    def fake_build_variant_cards_for_line(line, adapter, **kwargs):  # noqa: ANN001
        return [_card("auto_variant", 0.95)], {"queries_used": ["q1"], "comps_count": 20, "errors": [], "warnings": []}

    import pma.runs.autopick as autopick

    monkeypatch.setattr(main, "comps_adapter", object())
    monkeypatch.setattr(main, "build_variant_cards_for_line", fake_build_variant_cards_for_line)
    monkeypatch.setattr(autopick.pipeline, "build_variant_cards_for_line", fake_build_variant_cards_for_line)

    client = TestClient(main.app)
    token = _register(client, "free_no_mem@test.com")
    hdr = {"Authorization": f"Bearer {token}"}
    me = client.get("/me", headers=hdr).json()
    uid = me["user_id"]

    ck = canonical_key_for_text("Apple iPad 9th gen", "apple ipad 9th gen", "apple ipad 9th gen")
    main.resolution_store.upsert(
        user_id=uid,
        canonical_key=ck,
        chosen_variant_key="memory_variant",
        pricing_mode="median",
        behavior="AUTO_WHEN_SAFE",
        meta={"memory_version": "v1"},
    )

    run_id = client.post("/runs", json={"assumptions": {"version": "assumptions_v1"}, "auto_pick_mode": "standard"}, headers=hdr).json()["run_id"]
    csv_data = b"Title,Qty,Unit Cost\nApple iPad 9th gen,1,100\n"
    up = client.post(f"/runs/{run_id}/manifest?auto_pick=true", files={"file": ("m.csv", csv_data, "text/csv")}, headers=hdr)
    assert up.status_code == 200
    line = up.json()["lines"][0]
    assert line["selected"]["source"] != "MEMORY"
    assert line["status"] != "MEMORY_APPLIED"
    assert line["status"] != "MEMORY_SUGGESTED"
