import pytest

from pma.domain.models import SoldComp
from pma.matching.attributes import extract_attributes
from pma.matching.cluster import cluster_comps_into_variants


def _sc(price, title):
    return SoldComp(price=price, title=title, sold_date=None)


def test_golden_iphone_13_unlocked_128_clusters():
    comps = [
        _sc(420, "Apple iPhone 13 128GB Unlocked - Clean"),
        _sc(410, "iPhone 13 128 gb unlocked"),
        _sc(435, "iPhone 13 128GB UNLOCKED used"),
        _sc(520, "Apple iPhone 13 256GB Unlocked"),
        _sc(510, "iPhone 13 256gb unlocked"),
        _sc(1200, "Lot of 3 iPhone 13 Unlocked 128GB"),
    ]
    manifest_attrs = extract_attributes(
        raw_title="iPhone 13 unlocked",
        normalized_title="iphone 13 unlocked",
        canonical_key="iphone 13 unlocked",
    )

    cards = cluster_comps_into_variants(comps, manifest_attrs=manifest_attrs, max_variants=6)
    assert cards, "expected clusters"

    keys = [c.variant_key for c in cards]
    assert any("128gb" in k and "unlocked" in k and "single" in k for k in keys), keys
    assert any("bundle" in k or c.label.startswith("Bundle") or c.variant_key == "other_noisy" for c, k in zip(cards, keys)), keys


def test_regression_bundle_does_not_poison_single_item_stats():
    comps = [
        _sc(420, "iPhone 13 128GB Unlocked"),
        _sc(410, "iPhone 13 128GB unlocked"),
        _sc(430, "iPhone 13 128GB unlocked"),
        _sc(1200, "Lot of 3 iPhone 13 128GB unlocked"),
        _sc(1400, "Bundle pack of 4 iPhone 13 128GB unlocked"),
    ]
    cards = cluster_comps_into_variants(comps, max_variants=6)

    single = None
    for c in cards:
        if "128gb" in c.variant_key and "single" in c.variant_key:
            single = c
            break
    assert single is not None, [c.variant_key for c in cards]

    assert single.stats.median == pytest.approx(420.0)
    assert single.stats.p75 is not None and single.stats.p25 is not None
    assert (single.stats.p75 - single.stats.p25) < 50


def test_unambiguous_manifest_attrs_prefers_matching_cluster():
    comps = [
        _sc(300, "Apple iPad 9th Gen 64GB Wi-Fi"),
        _sc(310, "iPad 9th gen 64gb wifi"),
        _sc(420, "Apple iPad 9th Gen 256GB Wi-Fi"),
        _sc(430, "iPad 9th gen 256gb wifi"),
        _sc(460, "Apple iPad 9th Gen 64GB Cellular LTE"),
    ]
    manifest_attrs = extract_attributes(
        raw_title="Apple iPad 9th gen 64GB Wi-Fi",
        normalized_title="apple ipad 9th gen 64gb wi fi",
        canonical_key="apple ipad 9th gen 64gb wifi",
    )
    cards = cluster_comps_into_variants(comps, manifest_attrs=manifest_attrs, max_variants=4)
    assert cards

    top = cards[0]
    assert "64gb" in top.variant_key and "wifi" in top.variant_key
    assert top.confidence >= 0.6