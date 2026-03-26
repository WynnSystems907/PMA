from pma.pricing.max_bid import BidPolicy
from pma.pricing.profit import ProfitConfig
from pma.schemas.assumptions import AssumptionsV1


def test_assumptions_roundtrip_configs_and_dict():
    profit = ProfitConfig(
        fees_pct=0.11,
        fixed_cost_per_item=2.5,
        returns_allowance_pct=0.04,
        shipping_tiers=((10.0, 4.0), (1000.0, 9.0)),
    )
    policy = BidPolicy(
        min_profit_total=123.0,
        min_roi_avg=0.3,
        min_roi_per_line=0.2,
        min_pass_rate_lines=0.7,
        allow_partial=True,
    )

    a1 = AssumptionsV1.from_configs(profit, policy)
    d = a1.to_dict()
    a2 = AssumptionsV1.from_dict(d)

    p2 = a2.to_profit_config()
    b2 = a2.to_bid_policy()

    assert p2.fees_pct == profit.fees_pct
    assert p2.fixed_cost_per_item == profit.fixed_cost_per_item
    assert p2.returns_allowance_pct == profit.returns_allowance_pct
    assert p2.shipping_tiers == profit.shipping_tiers

    assert b2.min_profit_total == policy.min_profit_total
    assert b2.min_roi_avg == policy.min_roi_avg
    assert b2.min_roi_per_line == policy.min_roi_per_line
    assert b2.min_pass_rate_lines == policy.min_pass_rate_lines
    assert b2.allow_partial == policy.allow_partial

    assert d == a2.to_dict()