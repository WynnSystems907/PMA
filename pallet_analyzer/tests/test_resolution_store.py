from pathlib import Path

from pma.resolution.canonical_key import canonical_key_for_text
from pma.resolution.store import ResolutionStore


def test_canonical_key_stable_across_noise():
    a = canonical_key_for_text(
        raw_title="  BRAND NEW!!! Apple iPad (9th Gen) 10.2-inch  ",
        normalized_title="brand new apple ipad 9th gen 10.2 inch",
        canonical_key="apple ipad 9th gen 10.2 inch",
    )
    b = canonical_key_for_text(
        raw_title="Apple iPad 9th gen 10.2in",
        normalized_title="apple ipad 9th gen 10.2in",
        canonical_key="apple ipad 9th gen 10.2in",
    )
    assert a == b


def test_canonical_key_includes_explicit_storage_when_present():
    k1 = canonical_key_for_text(
        raw_title="Apple iPad 9th gen",
        normalized_title="apple ipad 9th gen",
        canonical_key="apple ipad 9th gen",
    )
    k2 = canonical_key_for_text(
        raw_title="Apple iPad 9th gen 64GB",
        normalized_title="apple ipad 9th gen 64gb",
        canonical_key="apple ipad 9th gen 64gb",
    )
    assert k1 != k2
    assert "64gb" in k2


def test_store_upsert_and_auto_apply(tmp_path: Path):
    db = tmp_path / "resolutions.sqlite3"
    store = ResolutionStore(db_path=db)

    key = canonical_key_for_text(
        raw_title="Apple iPad 9th gen",
        normalized_title="apple ipad 9th gen",
        canonical_key="apple ipad 9th gen",
    )

    store.upsert(
        user_id="local",
        canonical_key=key,
        chosen_variant_key="wifi_64gb_locked_or_unknown_used_single",
        pricing_mode="median",
        meta={"note": "picked wifi 64 once"},
    )

    key2 = canonical_key_for_text(
        raw_title="APPLE iPad 9th Gen",
        normalized_title="apple ipad 9th gen",
        canonical_key="apple ipad 9th gen",
    )
    assert key2 == key

    res = store.get("local", key2)
    assert res is not None
    assert res["chosen_variant_key"] == "wifi_64gb_locked_or_unknown_used_single"
    assert res["pricing_mode"] == "median"
    assert res["meta"].get("note") == "picked wifi 64 once"


def test_apply_to_keys_and_bulk_upsert(tmp_path: Path):
    db = tmp_path / "resolutions.sqlite3"
    store = ResolutionStore(db_path=db)

    keys = [
        canonical_key_for_text("iPhone 13", "iphone 13", "iphone 13"),
        canonical_key_for_text("iPhone 13 unlocked", "iphone 13 unlocked", "iphone 13 unlocked"),
        canonical_key_for_text("iPhone 13 128GB", "iphone 13 128gb", "iphone 13 128gb"),
    ]

    n = store.bulk_upsert(
        user_id="local",
        canonical_keys=keys,
        chosen_variant_key="cellular_128gb_unlocked_used_single",
        pricing_mode="conservative",
        meta={"bulk": True},
    )
    assert n == 3

    applied = store.apply_to_keys("local", keys)
    assert len(applied) == 3
    assert all(v["chosen_variant_key"] == "cellular_128gb_unlocked_used_single" for v in applied.values())
    assert all(v["pricing_mode"] == "conservative" for v in applied.values())