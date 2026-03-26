from pma.api.pipeline import compute_decision_report
from pma.domain.models import CompExample, CompStats, VariantCandidate
from pma.manifest.models import ManifestLine
from pma.pricing.max_bid import BidPolicy
from pma.pricing.profit import ProfitConfig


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
        median=120.0,
        p25=110.0,
        p75=130.0,
        n=6,
        examples=(CompExample(title="ex", price=120.0, sold_date=None),),
    )
    return VariantCandidate(variant_key=key, label=key, confidence=0.9, stats=stats, reason="r")


def _cfg() -> ProfitConfig:
    return ProfitConfig(fees_pct=0.0, fixed_cost_per_item=0.0, returns_allowance_pct=0.0)


def test_zero_resolved_forces_incomplete():
    lines = [_line(1, "a"), _line(2, "b")]
    rep = compute_decision_report(
        lines,
        resolved_map={},
        variants_by_key={"v1": _variant("v1")},
        profit_config=_cfg(),
        bid_policy=BidPolicy(min_profit_total=0.0, min_roi_avg=None, allow_partial=False),
    )
    assert rep.decision == "incomplete"
    assert rep.recommended_max_bid is None


def test_some_resolved_allow_partial_false_stays_incomplete():
    lines = [_line(1, "a"), _line(2, "b")]
    rep = compute_decision_report(
        lines,
        resolved_map={"a": {"chosen_variant_key": "v1", "pricing_mode": "median"}},
        variants_by_key={"v1": _variant("v1")},
        profit_config=_cfg(),
        bid_policy=BidPolicy(min_profit_total=0.0, min_roi_avg=None, allow_partial=False),
    )
    assert rep.decision == "incomplete"
    assert rep.recommended_max_bid is None


def test_some_resolved_allow_partial_true_not_incomplete():
    lines = [_line(1, "a"), _line(2, "b")]
    rep = compute_decision_report(
        lines,
        resolved_map={"a": {"chosen_variant_key": "v1", "pricing_mode": "median"}},
        variants_by_key={"v1": _variant("v1")},
        profit_config=_cfg(),
        bid_policy=BidPolicy(min_profit_total=0.0, min_roi_avg=None, allow_partial=True),
    )
    assert rep.decision in {"buy", "no_buy"}
    assert rep.recommended_max_bid is not None
