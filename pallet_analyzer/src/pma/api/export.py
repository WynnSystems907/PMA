from __future__ import annotations

import csv
import io

from pma.pricing.max_bid import ProfitReport


def profit_report_to_csv(report: ProfitReport) -> str:
    """
    Deterministic CSV export of line outcomes + top-level summary fields.
    """
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")

    # Summary block.
    w.writerow(["decision", report.decision])
    w.writerow(["recommended_max_bid", report.recommended_max_bid])
    w.writerow(["total_expected_profit", report.total_expected_profit])
    w.writerow(["total_expected_net_sale", report.total_expected_net_sale])
    w.writerow(["total_expected_cost", report.total_expected_cost])
    w.writerow(["avg_roi", report.avg_roi])
    w.writerow(["pass_rate", report.pass_rate])
    for r in report.reasons:
        w.writerow(["reason", r])
    w.writerow([])

    # Line outcomes header.
    w.writerow(
        [
            "canonical_key",
            "title",
            "qty",
            "pricing_mode",
            "variant_key",
            "confidence",
            "raw_sale_price",
            "expected_sale_price",
            "unit_cost",
            "shipping_cost",
            "net_sale_after_fees",
            "profit_per_item",
            "profit_line",
            "roi",
            "warnings",
            "error",
        ]
    )

    for lo in report.line_outcomes:
        w.writerow(
            [
                lo.canonical_key,
                lo.title,
                lo.qty,
                lo.pricing_mode,
                lo.variant_key,
                lo.confidence,
                lo.raw_sale_price,
                lo.expected_sale_price,
                lo.unit_cost,
                lo.shipping_cost,
                lo.net_sale_after_fees,
                lo.profit_per_item,
                lo.profit_line,
                lo.roi,
                ";".join(lo.warnings or ()),
                lo.error,
            ]
        )

    return out.getvalue()


def profit_report_to_pdf_placeholder(_: ProfitReport) -> bytes:
    """
    Placeholder for future PDF export.
    CSV is the supported deterministic export in MVP.
    """
    return b"PDF export is not implemented in MVP. Use CSV export."
