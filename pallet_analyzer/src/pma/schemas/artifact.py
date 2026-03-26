from __future__ import annotations

from typing import Any, Dict, Optional

from pma.pricing.max_bid import ProfitReport
from pma.schemas.assumptions import AssumptionsV1


def build_report_artifact_v1(
    *,
    manifest_filename: Optional[str],
    line_count: int,
    assumptions: AssumptionsV1,
    report: ProfitReport,
    resolved_map: Dict[str, Any],
    variants_used: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Versioned JSON artifact for Scout integration.

    resolved_map: canonical_key -> {chosen_variant_key, pricing_mode, custom_price, ...}
    variants_used: variant_key -> minimal snapshot (label/confidence/stats summary)
    """
    return {
        "version": "pma_report_artifact_v1",
        "manifest_filename": manifest_filename,
        "line_count": int(line_count),
        "assumptions": assumptions.to_dict(),
        "decision": report.decision,
        "recommended_max_bid": report.recommended_max_bid,
        "totals": {
            "total_expected_profit": report.total_expected_profit,
            "total_expected_net_sale": report.total_expected_net_sale,
            "total_expected_cost": report.total_expected_cost,
            "avg_roi": report.avg_roi,
            "pass_rate": report.pass_rate,
            "known_cost_lines": report.known_cost_lines,
            "unknown_cost_lines": report.unknown_cost_lines,
            "reasons": list(report.reasons),
        },
        "line_outcomes": [
            {
                "canonical_key": lo.canonical_key,
                "title": lo.title,
                "qty": lo.qty,
                "pricing_mode": lo.pricing_mode,
                "variant_key": lo.variant_key,
                "confidence": lo.confidence,
                "raw_sale_price": lo.raw_sale_price,
                "expected_sale_price": lo.expected_sale_price,
                "unit_cost": lo.unit_cost,
                "shipping_cost": lo.shipping_cost,
                "net_sale_after_fees": lo.net_sale_after_fees,
                "profit_per_item": lo.profit_per_item,
                "profit_line": lo.profit_line,
                "roi": lo.roi,
                "warnings": list(lo.warnings or ()),
                "error": lo.error,
            }
            for lo in report.line_outcomes
        ],
        "resolved_map": resolved_map,
        "variants_used": variants_used,
    }