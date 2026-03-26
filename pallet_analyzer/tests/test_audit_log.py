import sqlite3
from pathlib import Path

from pma.audit.store import AuditStore
from pma.pricing.max_bid import ProfitReport
from pma.pricing.profit import LineOutcome


def test_log_event_and_run(tmp_path: Path):
    db = tmp_path / "app.sqlite3"
    audit = AuditStore(db)

    eid = audit.log_event("u1", "login", {"ok": True})
    assert eid

    report = ProfitReport(
        line_outcomes=(
            LineOutcome(
                canonical_key="ck",
                title="title",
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
    rid = audit.log_run("u1", report, manifest_filename="m.csv", line_count=1)
    assert rid

    con = sqlite3.connect(str(db))
    try:
        c1 = con.execute("SELECT COUNT(*) FROM audit_events").fetchone()[0]
        c2 = con.execute("SELECT COUNT(*) FROM runs").fetchone()[0]
    finally:
        con.close()

    assert c1 == 1
    assert c2 == 1