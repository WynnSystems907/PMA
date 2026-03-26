import pytest

fastapi = pytest.importorskip("fastapi")
pytest.importorskip("starlette.testclient")

from fastapi.testclient import TestClient

from pma.auth.tokens import sign_token


def test_compute_report_endpoint_minimal_payload():
    import web_api.main as main

    client = TestClient(main.app)
    token = sign_token({"user_id": "u_test", "email": "u@test", "plan": "PRO"}, main.APP_SECRET, ttl_seconds=3600)

    payload = {
        "manifest_filename": "m.csv",
        "assumptions": {"version": "assumptions_v1"},
        "lines": [
            {
                "row_index": 1,
                "raw_title": "Item A",
                "normalized_title": "item a",
                "canonical_key": "ck:a",
                "qty": 1,
                "unit_cost": 50.0,
                "line_total": None,
                "is_bundle": False,
                "is_non_product": False,
                "flags": [],
            }
        ],
        "resolved_map": {
            "ck:a": {
                "chosen_variant_key": "vk1",
                "pricing_mode": "median",
                "custom_price": None,
            }
        },
        "variants_used": {
            "vk1": {
                "variant_key": "vk1",
                "label": "Variant 1",
                "confidence": 0.8,
                "stats": {"median": 120.0, "p25": 100.0, "p75": 140.0, "n": 10},
            }
        },
    }

    r = client.post(
        "/integrations/scout/compute_report",
        json=payload,
        headers={"Authorization": f"Bearer {token}"},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["version"] == "pma_report_artifact_v1"
    assert "decision" in body
