from pma.comps.hardening import CircuitBreakerSQLite, RateLimiterSQLite


def test_rate_limiter_blocks_after_limit(tmp_path):
    now_ref = [120.0]

    def now_func():
        return now_ref[0]

    rl = RateLimiterSQLite(tmp_path / "comps.sqlite3", now_monotonic=now_func)
    assert rl.allow("user:u1", limit_per_minute=2).allowed is True
    assert rl.allow("user:u1", limit_per_minute=2).allowed is True

    blocked = rl.allow("user:u1", limit_per_minute=2)
    assert blocked.allowed is False
    assert blocked.retry_after_seconds > 0

    # Next minute window resets
    now_ref[0] = 180.0
    assert rl.allow("user:u1", limit_per_minute=2).allowed is True


def test_circuit_breaker_opens_and_recovers(tmp_path):
    now_ref = [1000.0]

    def now_func():
        return now_ref[0]

    cb = CircuitBreakerSQLite(tmp_path / "comps.sqlite3", now_time=now_func)
    name = "ebay_sold_comps"

    assert cb.is_open(name) is False
    cb.record_failure(name, error="e1", fail_threshold=3, window_seconds=120, cooldown_seconds=300)
    assert cb.is_open(name) is False
    cb.record_failure(name, error="e2", fail_threshold=3, window_seconds=120, cooldown_seconds=300)
    assert cb.is_open(name) is False
    cb.record_failure(name, error="e3", fail_threshold=3, window_seconds=120, cooldown_seconds=300)
    assert cb.is_open(name) is True

    now_ref[0] = 1299.0
    assert cb.is_open(name) is True
    now_ref[0] = 1301.0
    assert cb.is_open(name) is False

    cb.record_success(name)
    assert cb.is_open(name) is False
