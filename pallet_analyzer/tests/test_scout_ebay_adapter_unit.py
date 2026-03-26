import time
from pathlib import Path

import pytest

from pma.comps.cache_sqlite import SQLiteCache
from pma.comps.scout_ebay_adapter import ScoutEbayCompsAdapter


class FakeCollector:
    def __init__(self, parsed_items=None, *, sleep_s=0.0, fetch_raises=None, parse_raises=None):
        self._parsed_items = parsed_items or []
        self.sleep_s = sleep_s
        self.fetch_raises = fetch_raises
        self.parse_raises = parse_raises
        self.fetch_calls = 0
        self.parse_calls = 0

    def fetch_sold_comps(self, keywords: str):
        self.fetch_calls += 1
        if self.fetch_raises:
            raise self.fetch_raises
        if self.sleep_s:
            time.sleep(self.sleep_s)
        return {"keywords": keywords}

    def parse(self, fetched):
        self.parse_calls += 1
        if self.parse_raises:
            raise self.parse_raises
        # Must be dicts with keys: price,title,sold_date
        return list(self._parsed_items)


def test_stats_math_and_examples(tmp_path: Path):
    items = [
        {"price": 10, "title": "A", "sold_date": "2026-01-01"},
        {"price": 20, "title": "B", "sold_date": None},
        {"price": 30, "title": "C", "sold_date": None},
        {"price": 40, "title": "D", "sold_date": None},
    ]
    cache = SQLiteCache(tmp_path / "comps.sqlite3", ttl_seconds=86400)
    fc = FakeCollector(parsed_items=items)
    ad = ScoutEbayCompsAdapter(cache=cache, collector=fc, timeout_seconds=5, max_examples=3)

    out = ad.get_comp_stats("  iPhone   13  ")
    assert out["cached"] is False
    assert out["parsed_items"] == 4
    assert out["n"] == 4
    assert len(out["examples"]) == 3

    # Quantile method: index=p*(n-1)
    # sorted prices = [10,20,30,40]
    # median p=0.5 -> idx=1.5 -> 20*(0.5)+30*(0.5)=25
    assert out["median"] == pytest.approx(25.0)
    # p25 idx=0.75 -> 10*(0.25)+20*(0.75)=17.5
    assert out["p25"] == pytest.approx(17.5)
    # p75 idx=2.25 -> 30*(0.75)+40*(0.25)=32.5
    assert out["p75"] == pytest.approx(32.5)


def test_cache_hit_avoids_collector(tmp_path: Path):
    items = [{"price": 10, "title": "A", "sold_date": None}]
    cache = SQLiteCache(tmp_path / "comps.sqlite3", ttl_seconds=86400)
    fc = FakeCollector(parsed_items=items)
    ad = ScoutEbayCompsAdapter(cache=cache, collector=fc)

    a = ad.get_comp_stats("iphone 13")
    b = ad.get_comp_stats("IPHONE    13")  # normalized same key
    assert a["cached"] is False
    assert b["cached"] is True
    assert fc.fetch_calls == 1
    assert fc.parse_calls == 1


def test_invalid_prices_excluded_but_parsed_items_counted(tmp_path: Path):
    items = [
        {"price": "not-a-number", "title": "Bad", "sold_date": None},
        {"price": -5, "title": "Bad2", "sold_date": None},
        {"price": 99.0, "title": "Good", "sold_date": None},
    ]
    cache = SQLiteCache(tmp_path / "comps.sqlite3", ttl_seconds=86400)
    fc = FakeCollector(parsed_items=items)
    ad = ScoutEbayCompsAdapter(cache=cache, collector=fc)

    out = ad.get_comp_stats("x")
    assert out["parsed_items"] == 3
    assert out["n"] == 1
    assert out["median"] == pytest.approx(99.0)


def test_timeout_guard(tmp_path: Path):
    cache = SQLiteCache(tmp_path / "comps.sqlite3", ttl_seconds=86400)
    fc = FakeCollector(parsed_items=[{"price": 10, "title": "A", "sold_date": None}], sleep_s=0.25)
    ad = ScoutEbayCompsAdapter(cache=cache, collector=fc, timeout_seconds=0.05)

    out = ad.get_comp_stats("iphone 13")
    assert out["median"] is None
    assert out["n"] == 0
    assert out["error"] == "timeout"


def test_get_comp_price_profit_model(tmp_path: Path):
    items = [{"price": 200, "title": "A", "sold_date": None}]
    cache = SQLiteCache(tmp_path / "comps.sqlite3", ttl_seconds=86400)
    fc = FakeCollector(parsed_items=items)
    ad = ScoutEbayCompsAdapter(cache=cache, collector=fc, fees_pct=0.1, shipping_cost=10.0, fixed_cost=5.0)

    out = ad.get_comp_price("iphone 13", listing_price=100.0)
    # comp_price is median of [200]
    assert out["comp_price"] == pytest.approx(200.0)
    # profit = 200*(0.9) - 10 - 5 - 100 = 65
    assert out["profit"] == pytest.approx(65.0)
    assert out["roi"] == pytest.approx(0.65)
    assert out["source_count"] == 1