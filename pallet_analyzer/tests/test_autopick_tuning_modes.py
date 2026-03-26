from pma.domain.models import CompExample, CompStats, VariantCandidate
from pma.manifest.models import ManifestLine
from pma.runs.autopick import autopick_line


def _line() -> ManifestLine:
    return ManifestLine(
        row_index=1,
        raw_title="Item",
        normalized_title="item",
        canonical_key="item",
        qty=1,
        unit_cost=50.0,
        line_total=None,
        is_bundle=False,
        is_non_product=False,
        flags=(),
    )


def _card(vk: str, conf: float, n: int, median: float = 100.0, p25: float = 90.0, p75: float = 110.0) -> VariantCandidate:
    return VariantCandidate(
        variant_key=vk,
        label=vk,
        confidence=conf,
        stats=CompStats(
            median=median,
            p25=p25,
            p75=p75,
            n=n,
            examples=(CompExample(title="ex", price=median, sold_date=None),),
        ),
        reason="r",
    )


def test_mode_thresholds_standard_vs_conservative():
    line = _line()
    c = _card("wifi_128gb_locked_or_unknown_used_single_clean", conf=0.82, n=9)
    s = autopick_line(line, [c], auto_pick_mode="standard")
    assert s["status"] == "AUTO"

    cons = autopick_line(line, [c], auto_pick_mode="conservative")
    assert cons["status"] == "NEEDS_REVIEW"
    assert "low_support" in (cons["debug_meta"].get("autopick_reasons") or [])


def test_bundle_or_noisy_not_auto_picked():
    line = _line()
    noisy = _card("wifi_128gb_locked_or_unknown_for_parts_single_noisy", conf=0.98, n=40)
    out = autopick_line(line, [noisy], auto_pick_mode="standard")
    assert out["status"] == "NEEDS_REVIEW"
    reasons = out["debug_meta"].get("autopick_reasons") or []
    assert "bundle_heavy" in reasons

