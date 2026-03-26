from __future__ import annotations

import csv
import io
from typing import Any, Dict, List


def export_run_csv(report: Dict[str, Any], *, computed_at_utc: str) -> str:
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    w.writerow(["decision", report.get("decision")])
    w.writerow(["recommended_max_bid", report.get("recommended_max_bid")])
    w.writerow(["total_expected_profit", report.get("total_expected_profit")])
    w.writerow(["avg_roi", report.get("avg_roi")])
    w.writerow(["pass_rate", report.get("pass_rate")])
    w.writerow(["computed_at_utc", computed_at_utc])
    for reason in list(report.get("reasons") or []):
        w.writerow(["reason", reason])
    w.writerow([])
    w.writerow(
        [
            "order_index",
            "title",
            "qty",
            "unit_cost",
            "expected_sale_price",
            "profit",
            "roi",
            "confidence",
            "n_sold",
            "status",
            "variant_label",
        ]
    )
    for row in list(report.get("line_rows") or []):
        w.writerow(
            [
                row.get("order_index"),
                row.get("title"),
                row.get("qty"),
                row.get("unit_cost"),
                row.get("expected_sale_price"),
                row.get("profit"),
                row.get("roi"),
                row.get("confidence"),
                row.get("n_sold"),
                row.get("status"),
                row.get("variant_label"),
            ]
        )
    return out.getvalue()
