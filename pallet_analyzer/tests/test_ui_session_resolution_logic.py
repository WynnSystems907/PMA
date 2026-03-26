from pma.api.pipeline import count_resolved_lines, merge_resolutions
from pma.domain.models import CompExample, CompStats, VariantCandidate
from pma.manifest.models import ManifestLine


def _line(i: int, ck: str) -> ManifestLine:
    return ManifestLine(
        row_index=i,
        raw_title=f"Item {i}",
        normalized_title=f"item {i}",
        canonical_key=ck,
        qty=1,
        unit_cost=50.0,
        line_total=None,
        is_bundle=False,
        is_non_product=False,
        flags=(),
    )


def _variant(key: str) -> VariantCandidate:
    stats = CompStats(
        median=100.0,
        p25=90.0,
        p75=110.0,
        n=5,
        examples=(CompExample(title="ex", price=100.0, sold_date=None),),
    )
    return VariantCandidate(variant_key=key, label=key, confidence=0.9, stats=stats, reason="r")


def test_merge_resolutions_session_overrides_saved():
    saved = {"ck1": {"chosen_variant_key": "saved_v", "pricing_mode": "median"}}
    session = {"ck1": {"chosen_variant_key": "session_v", "pricing_mode": "conservative"}}
    merged = merge_resolutions(saved, session)
    assert merged["ck1"]["chosen_variant_key"] == "session_v"
    assert merged["ck1"]["pricing_mode"] == "conservative"


def test_resolved_count_uses_effective_map_and_variants_index():
    lines = [_line(1, "ck1"), _line(2, "ck2")]
    merged = {
        "ck1": {"chosen_variant_key": "v1", "pricing_mode": "median"},
        "ck2": {"chosen_variant_key": "missing_variant", "pricing_mode": "median"},
    }
    variants = {"v1": _variant("v1")}
    resolved, total = count_resolved_lines(lines, merged, variants)
    assert total == 2
    assert resolved == 1
