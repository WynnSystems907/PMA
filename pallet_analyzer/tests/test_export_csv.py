from pma.api.export import profit_report_to_csv
from pma.pricing.max_bid import ProfitReport
from pma.pricing.profit import LineOutcome


def test_export_csv_deterministic_smoke():
    rep = ProfitReport(
        line_outcomes=(
            LineOutcome(
                canonical_key="ck",
                title="t",
                qty=1,
                pricing_mode="median",
                variant_key="vk",
                confidence=0.9,
                raw_sale_price=100.0,
                expected_sale_price=90.0,
                unit_cost=50.0,
                shipping_cost=6.0,
                net_sale_after_fees=80.0,
                profit_per_item=30.0,
                profit_line=30.0,
                roi=0.6,
                warnings=(),
                error=None,
            ),
        ),
        known_cost_lines=1,
        unknown_cost_lines=0,
        total_expected_profit=30.0,
        total_expected_cost=50.0,
        total_expected_net_sale=80.0,
        avg_roi=0.6,
        pass_rate=1.0,
        recommended_max_bid=60.0,
        decision="buy",
        reasons=(),
    )
    csv1 = profit_report_to_csv(rep)
    csv2 = profit_report_to_csv(rep)
    assert csv1 == csv2
    assert "decision" in csv1
    assert "canonical_key" in csv1