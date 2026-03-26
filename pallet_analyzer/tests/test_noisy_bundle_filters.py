import pytest

from pma.domain.models import SoldComp
from pma.matching.cluster import cluster_comps_into_variants
from pma.matching.title_parse import parse_comp_title


def _sc(price: float, title: str) -> SoldComp:
    return SoldComp(price=price, title=title, sold_date=None)


def test_parse_detects_parts_and_accessory_only_noise():
    a = parse_comp_title("READ!!! iPhone 13 for parts cracked screen")
    assert a.condition_bucket == "for_parts"
    assert a.is_noisy is True

    b = parse_comp_title("Otterbox case only")
    assert b.is_noisy is True


def test_bundle_and_noisy_clusters_do_not_poison_recommended():
    comps = [
        _sc(420, "Apple iPhone 13 128GB Unlocked used"),
        _sc(410, "iPhone 13 128GB unlocked"),
        _sc(430, "iPhone 13 128GB unlocked"),
        _sc(1200, "Lot of 3 iPhone 13 128GB unlocked"),
        _sc(95, "READ iPhone 13 for parts broken cracked"),
        _sc(40, "Otterbox case for iPhone 13"),
    ]
    cards = cluster_comps_into_variants(comps, max_variants=6)
    assert cards
    top = cards[0]
    assert "bundle" not in top.variant_key
    assert "noisy" not in top.variant_key
    assert top.stats.median == pytest.approx(420.0)
