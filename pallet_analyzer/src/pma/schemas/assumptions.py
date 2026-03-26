from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Optional, Tuple

from pma.pricing.max_bid import BidPolicy
from pma.pricing.profit import ProfitConfig


@dataclass(frozen=True, slots=True)
class AssumptionsV1:
    version: str = "assumptions_v1"

    fees_pct: float = 0.13
    fixed_cost_per_item: float = 0.0
    returns_allowance_pct: float = 0.03
    shipping_tiers: Tuple[Tuple[float, float], ...] = (
        (25.0, 6.0),
        (75.0, 9.0),
        (200.0, 12.0),
        (10_000_000.0, 18.0),
    )

    min_profit_total: float = 200.0
    min_roi_avg: Optional[float] = 0.25
    min_roi_per_line: float = 0.10
    min_pass_rate_lines: float = 0.60
    allow_partial: bool = False

    @staticmethod
    def from_configs(profit: ProfitConfig, policy: BidPolicy) -> "AssumptionsV1":
        return AssumptionsV1(
            fees_pct=profit.fees_pct,
            fixed_cost_per_item=profit.fixed_cost_per_item,
            returns_allowance_pct=profit.returns_allowance_pct,
            shipping_tiers=profit.shipping_tiers,
            min_profit_total=policy.min_profit_total,
            min_roi_avg=policy.min_roi_avg,
            min_roi_per_line=policy.min_roi_per_line,
            min_pass_rate_lines=policy.min_pass_rate_lines,
            allow_partial=policy.allow_partial,
        )

    def to_profit_config(self) -> ProfitConfig:
        return ProfitConfig(
            fees_pct=self.fees_pct,
            fixed_cost_per_item=self.fixed_cost_per_item,
            returns_allowance_pct=self.returns_allowance_pct,
            shipping_tiers=self.shipping_tiers,
        )

    def to_bid_policy(self) -> BidPolicy:
        return BidPolicy(
            min_profit_total=self.min_profit_total,
            min_roi_avg=self.min_roi_avg,
            min_roi_per_line=self.min_roi_per_line,
            min_pass_rate_lines=self.min_pass_rate_lines,
            allow_partial=self.allow_partial,
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "version": self.version,
            "fees_pct": float(self.fees_pct),
            "fixed_cost_per_item": float(self.fixed_cost_per_item),
            "returns_allowance_pct": float(self.returns_allowance_pct),
            "shipping_tiers": [[float(a), float(b)] for a, b in self.shipping_tiers],
            "min_profit_total": float(self.min_profit_total),
            "min_roi_avg": (None if self.min_roi_avg is None else float(self.min_roi_avg)),
            "min_roi_per_line": float(self.min_roi_per_line),
            "min_pass_rate_lines": float(self.min_pass_rate_lines),
            "allow_partial": bool(self.allow_partial),
        }

    @staticmethod
    def from_dict(d: Dict[str, Any]) -> "AssumptionsV1":
        ship = tuple((float(x[0]), float(x[1])) for x in (d.get("shipping_tiers") or [])) or AssumptionsV1().shipping_tiers
        mra = d.get("min_roi_avg")
        return AssumptionsV1(
            fees_pct=float(d.get("fees_pct", 0.13)),
            fixed_cost_per_item=float(d.get("fixed_cost_per_item", 0.0)),
            returns_allowance_pct=float(d.get("returns_allowance_pct", 0.03)),
            shipping_tiers=ship,
            min_profit_total=float(d.get("min_profit_total", 200.0)),
            min_roi_avg=(None if mra is None else float(mra)),
            min_roi_per_line=float(d.get("min_roi_per_line", 0.10)),
            min_pass_rate_lines=float(d.get("min_pass_rate_lines", 0.60)),
            allow_partial=bool(d.get("allow_partial", False)),
        )