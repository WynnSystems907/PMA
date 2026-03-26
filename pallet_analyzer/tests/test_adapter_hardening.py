import time
from pathlib import Path

from pma.comps.scout_ebay_adapter import ScoutEbayCompsAdapter


class FlakyCollector:
    def __init__(self, items, fail_fetch_times=0):
        self.items = list(items)
        self.fail_fetch_times = int(fail_fetch_times)
        self.fetch_calls = 0
        self.parse_calls = 0

    def fetch_sold_comps(self, keywords: str):
        self.fetch_calls += 1
        if self.fetch_calls <= self.fail_fetch_times:
            raise RuntimeError("temporary fetch failure")
        return {"keywords": keywords}

    def parse(self, fetched):
        self.parse_calls += 1
        return list(self.items)


def test_transient_failure_then_success_retries(tmp_path: Path):
    items = [{"price": 100, "title": "A", "sold_date": None}]
    fc = FlakyCollector(items, fail_fetch_times=1)
    ad = ScoutEbayCompsAdapter(
        db_path=tmp_path / "comps.sqlite3",
        collector=fc,
        retry_attempts=3,
        retry_base_delay_s=0.001,
        retry_cap_delay_s=0.002,
        timeout_seconds=5.0,
    )

    out = ad.fetch_raw_comps("iphone 13", user_id="u1")
    assert out["status"] == "live_ok"
    assert len(out["comps"]) == 1
    assert fc.fetch_calls >= 2

    # After success breaker should be closed and metrics log should have data.
    assert ad.breaker.is_open(ad.breaker_name) is False
    metrics = ad.summarize_metrics(last_minutes=120)
    assert metrics["total"] >= 1


def test_rate_limited_falls_back_to_stale_cache(tmp_path: Path):
    items = [{"price": 123, "title": "Cached Item", "sold_date": None}]
    fc = FlakyCollector(items, fail_fetch_times=0)
    ad = ScoutEbayCompsAdapter(
        db_path=tmp_path / "comps.sqlite3",
        collector=fc,
        user_rpm=1,
        global_rpm=100,
        timeout_seconds=5.0,
    )

    # First call fetches live and caches.
    first = ad.get_comp_stats("iphone 13", user_id="u1")
    assert first["n"] == 1
    assert first["cached"] is False

    # Force a miss on fresh cache by querying different string but pre-seed stale row.
    ad.cache.set(
        "iphone 14",
        median=123.0,
        p25=120.0,
        p75=130.0,
        n_prices=1,
        parsed_items=1,
        examples=[{"title": "Cached Item", "price": 123.0, "sold_date": None}],
        meta={},
        ttl_seconds=1,
    )
    time.sleep(1.1)  # make stale

    # Second call for same user exceeds rpm and should use stale fallback.
    raw = ad.fetch_raw_comps("iphone 14", user_id="u1")
    assert raw["status"] == "rate_limited"
    assert raw["cached"] is True
    assert "fallback_stale" in raw["warnings"]


def test_circuit_open_returns_stale_without_fetch(tmp_path: Path):
    items = [{"price": 200, "title": "X", "sold_date": None}]
    fc = FlakyCollector(items, fail_fetch_times=0)
    ad = ScoutEbayCompsAdapter(
        db_path=tmp_path / "comps.sqlite3",
        collector=fc,
        timeout_seconds=5.0,
    )

    ad.cache.set(
        "iphone 15",
        median=200.0,
        p25=190.0,
        p75=210.0,
        n_prices=1,
        parsed_items=1,
        examples=[{"title": "X", "price": 200.0, "sold_date": None}],
        meta={},
    )

    # Manually open breaker via failures.
    ad.breaker.record_failure(
        ad.breaker_name,
        error="boom",
        fail_threshold=1,
        window_seconds=120,
        cooldown_seconds=300,
    )
    assert ad.breaker.is_open(ad.breaker_name) is True

    before = fc.fetch_calls
    raw = ad.fetch_raw_comps("iphone 15", user_id="u2")
    after = fc.fetch_calls

    assert raw["status"] == "circuit_open"
    assert raw["cached"] is True
    assert "circuit_open_stale_cache" in raw["warnings"]
    assert before == after
