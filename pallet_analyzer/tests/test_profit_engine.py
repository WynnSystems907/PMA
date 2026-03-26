import pytest

from pma.domain.models import CompExample, CompStats, VariantCandidate
from pma.manifest.models import ManifestLine
from pma.pricing.max_bid import BidPolicy, compute_report
from pma.pricing.profit import ProfitConfig


def _vc(key: str, median: float, p25: float, p75: float, n: int, confidence: float):
    stats = CompStats(median=median, p25=p25, p75=p75, n=n, examples=(CompExample(title="ex", price=median),))
    return VariantCandidate(variant_key=key, label=key, confidence=confidence, stats=stats, reason="r")


def _line(i: int, title: str, qty: int, unit_cost=None, line_total=None, canonical="ck"):
    return ManifestLine(
        row_index=i,
        raw_title=title,
        normalized_title=title.lower(),
        canonical_key=canonical,
        qty=qty,
        unit_cost=unit_cost,
        line_total=line_total,
        is_bundle=False,
        is_non_product=False,
        flags=(),
    )


def test_qty_gt_1_and_line_total_derives_unit_cost():
    line = _line(1, "Item A", qty=4, unit_cost=None, line_total=80.0, canonical="a")
    vc = _vc("v1", median=30.0, p25=25.0, p75=35.0, n=10, confidence=0.9)

    resolved = {"a": {"chosen_variant_key": "v1", "pricing_mode": "median", "custom_price": None}}
    variants = {"v1": vc}

    cfg = ProfitConfig(fees_pct=0.10, fixed_cost_per_item=1.0, returns_allowance_pct=0.0)
    pol = BidPolicy(min_profit_total=0.0, min_roi_avg=None, allow_partial=True)

    rep = compute_report([line], resolved=resolved, variants_by_key=variants, config=cfg, policy=pol)
    assert rep.decision in ("buy", "no_buy", "incomplete")
    out = rep.line_outcomes[0]
    assert out.unit_cost == pytest.approx(20.0)
    assert out.profit_line is not None


def test_conservative_mode_uses_p25():
    line = _line(1, "Item B", qty=1, unit_cost=100.0, canonical="b")
    vc = _vc("v2", median=200.0, p25=150.0, p75=240.0, n=10, confidence=0.9)

    resolved = {"b": {"chosen_variant_key": "v2", "pricing_mode": "conservative", "custom_price": None}}
    variants = {"v2": vc}

    cfg = ProfitConfig(fees_pct=0.0, fixed_cost_per_item=0.0, returns_allowance_pct=0.0, shipping_tiers=((10_000_000.0, 0.0),))
    pol = BidPolicy(min_profit_total=0.0, min_roi_avg=None, allow_partial=True)

    rep = compute_report([line], resolved=resolved, variants_by_key=variants, config=cfg, policy=pol)
    out = rep.line_outcomes[0]
    assert out.raw_sale_price == pytest.approx(150.0)


def test_low_confidence_haircut_reduces_expected_sale():
    line = _line(1, "Item C", qty=1, unit_cost=50.0, canonical="c")
    vc = _vc("v3", median=100.0, p25=90.0, p75=110.0, n=10, confidence=0.30)

    resolved = {"c": {"chosen_variant_key": "v3", "pricing_mode": "median", "custom_price": None}}
    variants = {"v3": vc}

    cfg = ProfitConfig(fees_pct=0.0, fixed_cost_per_item=0.0, returns_allowance_pct=0.0, shipping_tiers=((10_000_000.0, 0.0),))
    pol = BidPolicy(min_profit_total=0.0, min_roi_avg=None, allow_partial=True)

    rep = compute_report([line], resolved=resolved, variants_by_key=variants, config=cfg, policy=pol)
    out = rep.line_outcomes[0]
    assert out.expected_sale_price == pytest.approx(70.0)


def test_max_bid_policy_changes_deterministically():
    line1 = _line(1, "Item D", qty=1, unit_cost=100.0, canonical="d")
    vc1 = _vc("vd", median=200.0, p25=150.0, p75=240.0, n=10, confidence=0.9)

    resolved = {"d": {"chosen_variant_key": "vd", "pricing_mode": "median", "custom_price": None}}
    variants = {"vd": vc1}

    cfg = ProfitConfig(fees_pct=0.0, fixed_cost_per_item=0.0, returns_allowance_pct=0.0, shipping_tiers=((10_000_000.0, 0.0),))
    pol1 = BidPolicy(min_profit_total=50.0, min_roi_avg=None, allow_partial=True)
    pol2 = BidPolicy(min_profit_total=120.0, min_roi_avg=None, allow_partial=True)

    rep1 = compute_report([line1], resolved=resolved, variants_by_key=variants, config=cfg, policy=pol1)
    rep2 = compute_report([line1], resolved=resolved, variants_by_key=variants, config=cfg, policy=pol2)

    assert rep1.recommended_max_bid != rep2.recommended_max_bid
    assert rep1.recommended_max_bid == pytest.approx(200.0 - 50.0)
    assert rep2.recommended_max_bid == pytest.approx(200.0 - 120.0)