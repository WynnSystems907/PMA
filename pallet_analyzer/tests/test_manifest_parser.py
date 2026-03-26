from pathlib import Path

import pytest

from pma.manifest.normalize import normalize_title
from pma.manifest.parser import parse_manifest_csv


FIX = Path(__file__).parent / "fixtures" / "manifests"


def test_normalize_title_stable_canonical_key():
    a = normalize_title("  NEW!!! iPhone 13,  128GB  ")
    b = normalize_title("iphone 13 128gb")
    assert a.canonical_key == b.canonical_key
    assert a.normalized_title != ""


def test_parse_manifest_1_basic():
    m = parse_manifest_csv(FIX / "manifest_1_basic.csv")
    assert len(m.lines) >= 2
    assert m.mapping.title_col.lower() in {"title", "item title"}
    assert any(l.qty == 2 for l in m.lines)
    assert all(l.canonical_key for l in m.lines)


def test_parse_manifest_2_alt_headers():
    m = parse_manifest_csv(FIX / "manifest_2_alt_headers.csv")
    assert m.mapping.title_col.lower() in {"description", "item description"}
    assert any("iphone" in l.canonical_key for l in m.lines)


def test_parse_manifest_3_line_total_only_derives_unit_cost():
    m = parse_manifest_csv(FIX / "manifest_3_line_total_only.csv")
    target = [l for l in m.lines if "usb c cable" in l.canonical_key]
    assert target, "expected usb c cable row"
    assert target[0].unit_cost == pytest.approx(20.0)


def test_parse_manifest_4_bundle_flagging():
    m = parse_manifest_csv(FIX / "manifest_4_messy_noise.csv")
    assert any(l.is_bundle for l in m.lines)


def test_parse_manifest_5_non_product_rows_flagged_not_dropped():
    m = parse_manifest_csv(FIX / "manifest_5_non_product_rows.csv")
    assert any(l.is_non_product for l in m.lines)
    assert len(m.lines) >= 4