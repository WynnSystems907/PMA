from pma.pricing.max_bid import ProfitReport
from pma.pricing.profit import LineOutcome
from pma.schemas.artifact import build_report_artifact_v1
from pma.schemas.assumptions import AssumptionsV1


def test_build_report_artifact_v1_stable_shape():
    report = ProfitReport(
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
        reasons=("ok",),
    )

    a = build_report_artifact_v1(
        manifest_filename="m.csv",
        line_count=1,
        assumptions=AssumptionsV1(),
        report=report,
        resolved_map={"ck": {"chosen_variant_key": "vk", "pricing_mode": "median"}},
        variants_used={"vk": {"variant_key": "vk"}},
    )

    b = build_report_artifact_v1(
        manifest_filename="m.csv",
        line_count=1,
        assumptions=AssumptionsV1(),
        report=report,
        resolved_map={"ck": {"chosen_variant_key": "vk", "pricing_mode": "median"}},
        variants_used={"vk": {"variant_key": "vk"}},
    )

    assert a == b
    assert a["version"] == "pma_report_artifact_v1"
    assert "assumptions" in a
    assert "totals" in a
    assert "line_outcomes" in a
    assert "decision" in a
    assert "recommended_max_bid" in a