from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Tuple

from pma.domain.models import VariantCandidate
from pma.manifest.models import ManifestLine


@dataclass(frozen=True, slots=True)
class ProfitConfig:
    fees_pct: float = 0.13
    fixed_cost_per_item: float = 0.0
    returns_allowance_pct: float = 0.03
    # shipping tiers: (max_price_inclusive, shipping_cost)
    shipping_tiers: Tuple[Tuple[float, float], ...] = (
        (25.0, 6.0),
        (75.0, 9.0),
        (200.0, 12.0),
        (10_000_000.0, 18.0),
    )

    def shipping_cost(self, expected_sale_price: float) -> float:
        p = float(expected_sale_price)
        for max_p, ship in self.shipping_tiers:
            if p <= max_p:
                return float(ship)
        return float(self.shipping_tiers[-1][1])

    def risk_multiplier(self, confidence: float) -> float:
        c = float(confidence)
        if c >= 0.80:
            return 1.00
        if c >= 0.60:
            return 0.93
        if c >= 0.40:
            return 0.85
        return 0.70


@dataclass(frozen=True, slots=True)
class LineOutcome:
    canonical_key: str
    title: str
    qty: int
    pricing_mode: str
    variant_key: Optional[str]
    confidence: Optional[float]
    raw_sale_price: Optional[float]  # before risk/returns
    expected_sale_price: Optional[float]  # after risk/returns
    unit_cost: Optional[float]
    shipping_cost: Optional[float]
    net_sale_after_fees: Optional[float]  # per item, after fees+shipping+fixed
    profit_per_item: Optional[float]
    profit_line: Optional[float]
    roi: Optional[float]
    warnings: Tuple[str, ...] = ()
    error: Optional[str] = None


def _pick_sale_price(stats, pricing_mode: str, custom_price: Optional[float]) -> Optional[float]:
    pm = (pricing_mode or "median").lower()
    if pm == "custom":
        try:
            cp = float(custom_price) if custom_price is not None else None
        except Exception:
            cp = None
        return cp if cp is not None and cp > 0 else None
    if stats is None:
        return None
    if pm == "conservative":
        return stats.p25 if stats.p25 is not None else stats.median
    return stats.median


def _derive_unit_cost(line: ManifestLine) -> Optional[float]:
    if line.unit_cost is not None:
        try:
            return float(line.unit_cost)
        except Exception:
            return None
    if line.line_total is not None and line.qty > 0:
        try:
            return float(line.line_total) / float(line.qty)
        except Exception:
            return None
    return None


def compute_line_outcome(
    line: ManifestLine,
    *,
    chosen_variant: Optional[VariantCandidate],
    pricing_mode: str,
    custom_price: Optional[float],
    config: ProfitConfig,
) -> LineOutcome:
    warnings = []
    pm = (pricing_mode or "median").lower()

    unit_cost = _derive_unit_cost(line)
    if unit_cost is None:
        warnings.append("missing_unit_cost")

    try:
        stats = chosen_variant.stats if chosen_variant is not None else None
        raw_sale = _pick_sale_price(stats, pm, custom_price)
        if raw_sale is None:
            return LineOutcome(
                canonical_key=line.canonical_key,
                title=line.raw_title,
                qty=line.qty,
                pricing_mode=pm,
                variant_key=chosen_variant.variant_key if chosen_variant else None,
                confidence=chosen_variant.confidence if chosen_variant else None,
                raw_sale_price=None,
                expected_sale_price=None,
                unit_cost=unit_cost,
                shipping_cost=None,
                net_sale_after_fees=None,
                profit_per_item=None,
                profit_line=None,
                roi=None,
                warnings=tuple(warnings),
                error="missing_sale_price",
            )

        conf = chosen_variant.confidence if chosen_variant is not None else 0.0
        sale_after_returns = float(raw_sale) * (1.0 - float(config.returns_allowance_pct))
        expected_sale = sale_after_returns * float(config.risk_multiplier(conf))

        ship = config.shipping_cost(expected_sale)
        net_sale = expected_sale * (1.0 - float(config.fees_pct)) - ship - float(config.fixed_cost_per_item)

        profit_per_item = None
        roi = None
        if unit_cost is not None:
            profit_per_item = net_sale - float(unit_cost)
            if unit_cost > 0:
                roi = profit_per_item / float(unit_cost)

        profit_line = profit_per_item * line.qty if profit_per_item is not None else None

        return LineOutcome(
            canonical_key=line.canonical_key,
            title=line.raw_title,
            qty=line.qty,
            pricing_mode=pm,
            variant_key=chosen_variant.variant_key if chosen_variant else None,
            confidence=conf if chosen_variant else None,
            raw_sale_price=float(raw_sale),
            expected_sale_price=float(expected_sale),
            unit_cost=unit_cost,
            shipping_cost=float(ship),
            net_sale_after_fees=float(net_sale),
            profit_per_item=profit_per_item,
            profit_line=profit_line,
            roi=roi,
            warnings=tuple(warnings),
            error=None,
        )
    except Exception as exc:
        return LineOutcome(
            canonical_key=line.canonical_key,
            title=line.raw_title,
            qty=line.qty,
            pricing_mode=pm,
            variant_key=chosen_variant.variant_key if chosen_variant else None,
            confidence=chosen_variant.confidence if chosen_variant else None,
            raw_sale_price=None,
            expected_sale_price=None,
            unit_cost=unit_cost,
            shipping_cost=None,
            net_sale_after_fees=None,
            profit_per_item=None,
            profit_line=None,
            roi=None,
            warnings=tuple(warnings),
            error=f"line_outcome_error:{type(exc).__name__}:{exc}",
        )