from __future__ import annotations

import hashlib
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from pma.comps.cache_sqlite import SQLiteCache, normalize_query
from pma.comps.hardening import CircuitBreakerSQLite, RateLimiterSQLite
from pma.comps.request_log import CompsRequestLog
from pma.domain.models import SoldComp


def _safe_float(x: Any) -> Optional[float]:
    try:
        v = float(x)
        return v if v > 0 else None
    except Exception:
        return None


def _quantile_sorted(values: List[float], p: float) -> Optional[float]:
    """
    Deterministic, numpy-free quantile:
    index = p*(n-1), linear interpolation between floor/ceil.
    """
    if not values:
        return None
    n = len(values)
    if n == 1:
        return float(values[0])
    idx = p * (n - 1)
    lo = int(idx)
    hi = min(lo + 1, n - 1)
    frac = idx - lo
    if hi == lo:
        return float(values[lo])
    return float(values[lo] * (1.0 - frac) + values[hi] * frac)


def _median_sorted(values: List[float]) -> Optional[float]:
    return _quantile_sorted(values, 0.5)


def _stable_jitter(query: str, attempt: int) -> float:
    h = hashlib.sha256(f"{query}|{attempt}".encode("utf-8")).hexdigest()
    return int(h[:8], 16) / float(0xFFFFFFFF)


class ScoutEbayCompsAdapter:
    """
    PMA wrapper around Scout EbayCompsCollector with hardening:
    - persistent cache
    - per-user/global rate limiting
    - retry/backoff for transient failures
    - persistent circuit breaker
    - request logging for observability
    """

    def __init__(
        self,
        *,
        cache: Optional[SQLiteCache] = None,
        db_path: str | Path = ".cache/pma/comps.sqlite3",
        ttl_seconds: int = 86400,
        timeout_seconds: float = 15.0,
        max_examples: int = 5,
        fees_pct: float = 0.13,
        shipping_cost: float = 0.0,
        fixed_cost: float = 0.0,
        collector: Any = None,
        user_rpm: int = 30,
        global_rpm: int = 120,
        retry_attempts: int = 3,
        retry_base_delay_s: float = 0.4,
        retry_cap_delay_s: float = 3.0,
        retry_jitter_frac: float = 0.25,
        breaker_name: str = "ebay_sold_comps",
        breaker_fail_threshold: int = 5,
        breaker_window_seconds: int = 120,
        breaker_cooldown_seconds: int = 300,
    ) -> None:
        self.db_path = Path(db_path)
        self.cache = cache or SQLiteCache(db_path=self.db_path, ttl_seconds=ttl_seconds)
        self.timeout_seconds = float(timeout_seconds)
        self.max_examples = int(max_examples)
        self.fees_pct = float(fees_pct)
        self.shipping_cost = float(shipping_cost)
        self.fixed_cost = float(fixed_cost)
        self._collector = collector

        self.user_rpm = int(user_rpm)
        self.global_rpm = int(global_rpm)
        self.retry_attempts = max(1, int(retry_attempts))
        self.retry_base_delay_s = float(retry_base_delay_s)
        self.retry_cap_delay_s = float(retry_cap_delay_s)
        self.retry_jitter_frac = max(0.0, float(retry_jitter_frac))

        self.breaker_name = breaker_name
        self.breaker_fail_threshold = int(breaker_fail_threshold)
        self.breaker_window_seconds = int(breaker_window_seconds)
        self.breaker_cooldown_seconds = int(breaker_cooldown_seconds)

        self.rate_limiter = RateLimiterSQLite(self.db_path)
        self.breaker = CircuitBreakerSQLite(self.db_path)
        self.request_log = CompsRequestLog(self.db_path)

    def _get_collector(self) -> Any:
        if self._collector is not None:
            return self._collector
        # Lazy import to avoid hard dependency in tests.
        from app.scout_engine.collectors.ebay_comps import EbayCompsCollector  # type: ignore

        self._collector = EbayCompsCollector()
        return self._collector

    def _log_request(self, *, user_id: str, query: str, cached: bool, status: str, started: float, error: Optional[str] = None) -> None:
        duration_ms = int((time.time() - started) * 1000)
        try:
            self.request_log.log(
                user_id=user_id,
                query=query,
                cached=cached,
                status=status,
                duration_ms=duration_ms,
                error=error,
            )
        except Exception:
            pass

    def summarize_metrics(self, *, last_minutes: int = 60) -> dict:
        try:
            return self.request_log.summarize(last_minutes=last_minutes)
        except Exception:
            return {"counts": {}, "cache_hit_rate": None, "total": 0}

    def _fetch_parse_once(self, query: str, *, max_items: int) -> Tuple[List[SoldComp], int, Optional[str], str]:
        def _do() -> Tuple[List[SoldComp], int, Optional[str]]:
            try:
                collector = self._get_collector()
                fetched = collector.fetch_sold_comps(query)
                parsed = list(collector.parse(fetched))
                out: List[SoldComp] = []
                for item in parsed[:max_items]:
                    try:
                        price = float(item.get("price"))
                        title = (item.get("title") or "").strip()
                        sold_date = item.get("sold_date")
                        if price > 0 and title:
                            out.append(SoldComp(price=price, title=title, sold_date=sold_date))
                    except Exception:
                        continue
                return out, len(parsed), None
            except Exception as e:
                return [], 0, f"{type(e).__name__}:{e}"

        with ThreadPoolExecutor(max_workers=1) as ex:
            fut = ex.submit(_do)
            try:
                comps, parsed_items, err = fut.result(timeout=self.timeout_seconds)
                if err:
                    return [], parsed_items, err, "error"
                return comps, parsed_items, None, "ok"
            except FutureTimeout:
                return [], 0, "timeout", "timeout"
            except Exception as e:
                return [], 0, f"{type(e).__name__}:{e}", "error"

    def _comps_from_cached_examples(self, examples: Any) -> List[SoldComp]:
        out: List[SoldComp] = []
        for ex in examples or []:
            if isinstance(ex, dict):
                p = _safe_float(ex.get("price"))
                t = (ex.get("title") or "").strip()
                if p and t:
                    out.append(SoldComp(price=p, title=t, sold_date=ex.get("sold_date")))
        return out

    def fetch_raw_comps(
        self,
        query: str,
        *,
        user_id: str = "local",
        max_items: int = 80,
    ) -> Dict[str, Any]:
        qn = normalize_query(query)
        uid = (user_id or "local").strip() or "local"
        started = time.time()

        stale = None
        try:
            stale = self.cache.get_stale(qn)
        except Exception:
            stale = None

        if self.breaker.is_open(self.breaker_name):
            warnings = ["circuit_open"]
            if stale is not None:
                comps = self._comps_from_cached_examples(stale.examples)
                self._log_request(user_id=uid, query=qn, cached=True, status="circuit_open", started=started, error=None)
                return {
                    "comps": comps,
                    "parsed_items": int(stale.parsed_items),
                    "error": None,
                    "warnings": warnings + ["circuit_open_stale_cache"],
                    "status": "circuit_open",
                    "cached": True,
                    "retry_after": None,
                }
            self._log_request(user_id=uid, query=qn, cached=False, status="circuit_open", started=started, error="circuit_open_no_cache")
            return {
                "comps": [],
                "parsed_items": 0,
                "error": "circuit_open",
                "warnings": warnings,
                "status": "circuit_open",
                "cached": False,
                "retry_after": None,
            }

        rl_user = self.rate_limiter.allow(f"user:{uid}", limit_per_minute=self.user_rpm)
        rl_global = self.rate_limiter.allow("global", limit_per_minute=self.global_rpm)
        if (not rl_user.allowed) or (not rl_global.allowed):
            retry_after = max(rl_user.retry_after_seconds, rl_global.retry_after_seconds)
            warnings = ["rate_limited"]
            if stale is not None:
                comps = self._comps_from_cached_examples(stale.examples)
                self._log_request(user_id=uid, query=qn, cached=True, status="rate_limited", started=started, error=None)
                return {
                    "comps": comps,
                    "parsed_items": int(stale.parsed_items),
                    "error": None,
                    "warnings": warnings + ["fallback_stale"],
                    "status": "rate_limited",
                    "cached": True,
                    "retry_after": retry_after,
                }
            self._log_request(user_id=uid, query=qn, cached=False, status="rate_limited", started=started, error="rate_limited")
            return {
                "comps": [],
                "parsed_items": 0,
                "error": "rate_limited",
                "warnings": warnings,
                "status": "rate_limited",
                "cached": False,
                "retry_after": retry_after,
            }

        attempts = self.retry_attempts
        last_err: Optional[str] = None
        last_parsed_items = 0
        for attempt in range(1, attempts + 1):
            comps, parsed_items, err, fetch_status = self._fetch_parse_once(qn, max_items=max_items)
            last_parsed_items = parsed_items
            if fetch_status == "ok":
                self.breaker.record_success(self.breaker_name)
                self._log_request(user_id=uid, query=qn, cached=False, status="live_ok", started=started, error=None)
                return {
                    "comps": comps,
                    "parsed_items": parsed_items,
                    "error": None,
                    "warnings": [],
                    "status": "live_ok",
                    "cached": False,
                    "retry_after": None,
                }

            last_err = err
            if fetch_status == "timeout":
                break

            if attempt < attempts:
                exp = self.retry_base_delay_s * (2 ** (attempt - 1))
                exp = min(self.retry_cap_delay_s, exp)
                jitter = (_stable_jitter(qn, attempt) * 2.0 - 1.0) * self.retry_jitter_frac
                delay = max(0.0, exp * (1.0 + jitter))
                time.sleep(delay)

        self.breaker.record_failure(
            self.breaker_name,
            error=str(last_err or "live_error"),
            fail_threshold=self.breaker_fail_threshold,
            window_seconds=self.breaker_window_seconds,
            cooldown_seconds=self.breaker_cooldown_seconds,
        )

        if stale is not None:
            comps = self._comps_from_cached_examples(stale.examples)
            self._log_request(user_id=uid, query=qn, cached=True, status="fallback_stale", started=started, error=last_err)
            return {
                "comps": comps,
                "parsed_items": int(stale.parsed_items),
                "error": None,
                "warnings": ["fallback_stale", f"live_error:{last_err}" if last_err else "live_error"],
                "status": "fallback_stale",
                "cached": True,
                "retry_after": None,
            }

        self._log_request(user_id=uid, query=qn, cached=False, status="live_error", started=started, error=last_err)
        return {
            "comps": [],
            "parsed_items": last_parsed_items,
            "error": last_err or "live_error",
            "warnings": [],
            "status": "live_error",
            "cached": False,
            "retry_after": None,
        }

    def get_sold_comps(self, query: str, *, user_id: str = "local") -> List[SoldComp]:
        stats = self.get_comp_stats(query, user_id=user_id)
        comps: List[SoldComp] = []
        for ex in stats.get("examples") or []:
            price = _safe_float(ex.get("price")) if isinstance(ex, dict) else None
            title = (ex.get("title") or "").strip() if isinstance(ex, dict) else ""
            if price and title:
                comps.append(SoldComp(price=price, title=title, sold_date=ex.get("sold_date")))
        return comps

    def get_comp_stats(self, query: str, *, user_id: str = "local") -> Dict[str, Any]:
        qn = normalize_query(query)
        uid = (user_id or "local").strip() or "local"
        started = time.time()
        cache_error: Optional[str] = None

        try:
            cached_row = self.cache.get(qn)
        except Exception as e:
            cached_row = None
            cache_error = f"cache_error:{type(e).__name__}:{e}"

        if cached_row is not None:
            meta_err = cached_row.meta.get("error") if isinstance(cached_row.meta, dict) else None
            self._log_request(user_id=uid, query=qn, cached=True, status="cache_hit", started=started, error=meta_err)
            return {
                "median": cached_row.median,
                "p25": cached_row.p25,
                "p75": cached_row.p75,
                "n": cached_row.n_prices,
                "examples": cached_row.examples,
                "cached": True,
                "parsed_items": cached_row.parsed_items,
                "error": meta_err,
                "warnings": [],
                "status": "cache_hit",
                "retry_after": None,
            }

        raw = self.fetch_raw_comps(qn, user_id=uid, max_items=200)
        parsed_comps: List[SoldComp] = list(raw.get("comps") or [])

        prices: List[float] = []
        examples: List[Dict[str, Any]] = []
        for comp in parsed_comps:
            p = _safe_float(comp.price)
            title = (comp.title or "").strip()
            if p and title:
                prices.append(p)
                if len(examples) < self.max_examples:
                    examples.append({"title": title, "price": p, "sold_date": comp.sold_date})

        prices.sort()
        median = _median_sorted(prices)
        p25 = _quantile_sorted(prices, 0.25)
        p75 = _quantile_sorted(prices, 0.75)

        payload = {
            "median": median,
            "p25": p25,
            "p75": p75,
            "n": len(prices),
            "examples": examples,
            "cached": bool(raw.get("cached")),
            "parsed_items": int(raw.get("parsed_items") or len(parsed_comps)),
            "error": raw.get("error") or cache_error,
            "warnings": list(raw.get("warnings") or []),
            "status": raw.get("status"),
            "retry_after": raw.get("retry_after"),
        }

        try:
            if raw.get("status") == "live_ok":
                self.cache.set(
                    qn,
                    median=median,
                    p25=p25,
                    p75=p75,
                    n_prices=len(prices),
                    parsed_items=len(parsed_comps),
                    examples=examples,
                    meta={
                        "error": payload["error"],
                        "status": payload.get("status"),
                        "warnings": list(payload.get("warnings") or []),
                        "parsed_items": payload.get("parsed_items"),
                    },
                )
        except Exception:
            pass

        return payload

    def get_comp_price(self, title: str, listing_price: Optional[float] = None) -> Dict[str, Any]:
        stats = self.get_comp_stats(title, user_id="local")
        comp_price = stats.get("median")
        cached = bool(stats.get("cached"))
        source_count = int(stats.get("n") or 0)
        err = stats.get("error")

        buy: Optional[float] = None
        if listing_price is not None:
            try:
                buy = float(listing_price)
            except Exception:
                buy = None

        profit: Optional[float] = None
        roi: Optional[float] = None
        if comp_price is not None:
            try:
                net = float(comp_price) * (1.0 - self.fees_pct) - self.shipping_cost - self.fixed_cost - (buy or 0.0)
                profit = net
                if buy and buy > 0:
                    roi = net / buy
            except Exception as e:
                err = err or f"profit_calc:{type(e).__name__}:{e}"

        return {
            "comp_price": comp_price,
            "roi": roi,
            "profit": profit,
            "source_count": source_count,
            "cached": cached,
            "error": err,
        }
