from __future__ import annotations

import io
from typing import Any, Dict


def export_run_pdf(report: Dict[str, Any], *, computed_at_utc: str) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.units import inch
    from reportlab.pdfgen import canvas

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=letter)
    width, height = letter
    y = height - 0.75 * inch

    c.setFont("Helvetica-Bold", 14)
    c.drawString(0.75 * inch, y, "Pallet Manifest Analyzer (PMA) by Wynn Systems")
    y -= 0.35 * inch

    c.setFont("Helvetica", 10)
    c.drawString(0.75 * inch, y, f"Decision: {report.get('decision')}")
    y -= 0.2 * inch
    c.drawString(0.75 * inch, y, f"Recommended Max Bid: {report.get('recommended_max_bid')}")
    y -= 0.2 * inch
    c.drawString(0.75 * inch, y, f"Total Expected Profit: {report.get('total_expected_profit')}")
    y -= 0.2 * inch
    c.drawString(0.75 * inch, y, f"Avg ROI: {report.get('avg_roi')}")
    y -= 0.2 * inch
    c.drawString(0.75 * inch, y, f"Pass Rate: {report.get('pass_rate')}")
    y -= 0.25 * inch
    c.drawString(0.75 * inch, y, f"Computed: {computed_at_utc}")
    y -= 0.3 * inch

    c.setFont("Helvetica-Bold", 10)
    c.drawString(0.75 * inch, y, "Reasons")
    y -= 0.18 * inch
    c.setFont("Helvetica", 9)
    for reason in list(report.get("reasons") or [])[:6]:
        if y < 1.2 * inch:
            c.showPage()
            y = height - 0.75 * inch
            c.setFont("Helvetica", 9)
        c.drawString(0.9 * inch, y, f"- {reason}")
        y -= 0.16 * inch

    y -= 0.15 * inch
    c.setFont("Helvetica-Bold", 10)
    c.drawString(0.75 * inch, y, "Line Outcomes")
    y -= 0.2 * inch
    headers = ["#", "Title", "Qty", "Unit", "Exp Sale", "Profit", "ROI", "Status"]
    col_x = [0.75, 1.05, 4.55, 5.0, 5.55, 6.15, 6.75, 7.25]
    c.setFont("Helvetica-Bold", 8)
    for x, h in zip(col_x, headers):
        c.drawString(x * inch, y, h)
    y -= 0.12 * inch
    c.setStrokeColor(colors.lightgrey)
    c.line(0.75 * inch, y, 7.85 * inch, y)
    y -= 0.1 * inch
    c.setFont("Helvetica", 8)
    for row in list(report.get("line_rows") or []):
        if y < 1.0 * inch:
            c.showPage()
            y = height - 0.75 * inch
            c.setFont("Helvetica", 8)
        title = str(row.get("title") or "")[:46]
        vals = [
            str((row.get("order_index") or 0) + 1),
            title,
            str(row.get("qty") or ""),
            str(row.get("unit_cost") or ""),
            str(row.get("expected_sale_price") or ""),
            str(row.get("profit") or ""),
            str(row.get("roi") or ""),
            str(row.get("status") or ""),
        ]
        for x, v in zip(col_x, vals):
            c.drawString(x * inch, y, v)
        y -= 0.13 * inch

    c.setFont("Helvetica", 8)
    c.drawCentredString(width / 2.0, 0.5 * inch, "© Wynn Systems")
    c.save()
    return buf.getvalue()
