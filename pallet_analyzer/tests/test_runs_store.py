from pathlib import Path

from pma.manifest.models import ManifestLine
from pma.runs.autopick import truncate_product_lines
from pma.runs.store import RunsStore


def _line(i: int, title: str, *, non_product: bool = False) -> ManifestLine:
    return ManifestLine(
        row_index=i,
        raw_title=title,
        normalized_title=title.lower(),
        canonical_key=f"ck:{i}",
        qty=1,
        unit_cost=10.0,
        line_total=None,
        is_bundle=False,
        is_non_product=non_product,
        flags=(),
    )


def test_runs_store_insert_order_and_selection_roundtrip(tmp_path: Path):
    db = tmp_path / "app.sqlite3"
    store = RunsStore(db)
    run = store.create_run(
        user_id="u1",
        plan="FREE",
        max_lines_allowed=25,
        assumptions={"version": "assumptions_v1"},
        auto_pick_mode="standard",
        manifest_filename="m.csv",
    )
    lines = [_line(1, "B item"), _line(2, "A item")]
    ids = store.replace_run_lines(run["run_id"], lines)
    assert len(ids) == 2

    store.upsert_selection(
        run_id=run["run_id"],
        line_id=ids[0],
        variant_key="vk1",
        pricing_mode="median",
        custom_price=None,
        is_auto_picked=True,
        warnings=["w1"],
        debug_meta={"status": "AUTO", "comps_price": 120.0, "n_sold": 7, "confidence": 0.9, "condition_bucket": "used"},
    )
    rows = store.list_lines_with_selections(run["run_id"])
    assert [r["order_index"] for r in rows] == [0, 1]
    assert rows[0]["selection"]["variant_key"] == "vk1"
    assert rows[0]["selection"]["is_auto_picked"] is True


def test_truncate_product_lines_respects_product_only_cap():
    lines = [_line(1, "P1"), _line(2, "Subtotal", non_product=True), _line(3, "P2"), _line(4, "P3")]
    out, truncated = truncate_product_lines(lines, 2)
    assert truncated is True
    assert len(out) == 3
    assert out[0].raw_title == "P1"
    assert out[1].is_non_product is True
    assert out[2].raw_title == "P2"
