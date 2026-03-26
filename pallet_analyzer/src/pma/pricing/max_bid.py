from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from pma.domain.models import VariantCandidate
from pma.manifest.models import ManifestLine
from pma.pricing.profit import LineOutcome, ProfitConfig, compute_line_outcome


@dataclass(frozen=True, slots=True)
class BidPolicy:
    # Minimum profit desired across known-cost lines.
    min_profit_total: float = 200.0
    # Minimum ROI desired on average (known-cost lines only). Set None to disable.
    min_roi_avg: Optional[float] = 0.25
    # Per-line ROI threshold for "pass" (used for pass rate).
    min_roi_per_line: float = 0.10
    # Require at least this fraction of known-cost lines to be profitable and above min_roi_per_line.
    min_pass_rate_lines: float = 0.60
    # If True, allow max_bid even if some costs missing (uses only known-cost lines).
    allow_partial: bool = False


@dataclass(frozen=True, slots=True)
class ProfitReport:
    line_outcomes: Tuple[LineOutcome, ...]
    known_cost_lines: int
    unknown_cost_lines: int
    total_expected_profit: Optional[float]
    total_expected_cost: Optional[float]
    total_expected_net_sale: Optional[float]
    avg_roi: Optional[float]
    pass_rate: Optional[float]
    recommended_max_bid: Optional[float]
    decision: str  # "buy" | "no_buy" | "incomplete"
    reasons: Tuple[str, ...] = ()


def compute_report(
    lines: List[ManifestLine],
    *,
    resolved: Dict[str, Dict],  # canonical_key -> {chosen_variant_key, pricing_mode, custom_price}
    variants_by_key: Dict[str, VariantCandidate],
    config: ProfitConfig,
    policy: BidPolicy,
) -> ProfitReport:
    outs: List[LineOutcome] = []

    known_cost = 0
    unknown_cost = 0
    total_profit = 0.0
    total_cost = 0.0
    total_net_sale = 0.0
    roi_sum = 0.0
    roi_count = 0
    pass_count = 0

    for line in lines:
        res = resolved.get(line.canonical_key)
        chosen_variant = None
        pricing_mode = "median"
        custom_price = None
        if res:
            pricing_mode = res.get("pricing_mode") or "median"
            custom_price = res.get("custom_price")
            vk = res.get("chosen_variant_key")
            if vk:
                chosen_variant = variants_by_key.get(vk)

        out = compute_line_outcome(
            line,
            chosen_variant=chosen_variant,
            pricing_mode=pricing_mode,
            custom_price=custom_price,
            config=config,
        )
        outs.append(out)

        if out.unit_cost is None:
            unknown_cost += 1
            continue

        known_cost += 1
        total_cost += float(out.unit_cost) * int(out.qty)

        if out.profit_line is not None:
            total_profit += float(out.profit_line)
        if out.net_sale_after_fees is not None:
            total_net_sale += float(out.net_sale_after_fees) * int(out.qty)

        if out.roi is not None:
            roi_sum += float(out.roi)
            roi_count += 1
            if out.profit_per_item is not None and out.profit_per_item > 0 and out.roi >= policy.min_roi_per_line:
                pass_count += 1

    reasons: List[str] = []
    if known_cost == 0:
        return ProfitReport(
            line_outcomes=tuple(outs),
            known_cost_lines=0,
            unknown_cost_lines=len(lines),
            total_expected_profit=None,
            total_expected_cost=None,
            total_expected_net_sale=None,
            avg_roi=None,
            pass_rate=None,
            recommended_max_bid=None,
            decision="incomplete",
            reasons=("No lines had a known cost basis (unit_cost or line_total/qty).",),
        )

    avg_roi = (roi_sum / roi_count) if roi_count > 0 else None
    pass_rate = (pass_count / known_cost) if known_cost > 0 else None

    incomplete = unknown_cost > 0 and not policy.allow_partial
    if incomplete:
        reasons.append(
            "Some lines are missing unit_cost/line_total; set allow_partial=True to compute max bid on known-cost lines only."
        )

    max_bid = total_net_sale - float(policy.min_profit_total)

    if policy.min_roi_avg is not None:
        r = float(policy.min_roi_avg)
        roi_cap = total_net_sale / (1.0 + r) if (1.0 + r) > 0 else max_bid
        if roi_cap < max_bid:
            max_bid = roi_cap
            reasons.append("Max bid clamped by min_roi_avg policy.")

    if max_bid < 0:
        max_bid = 0.0

    decision = "buy"
    if incomplete:
        decision = "incomplete"
    else:
        if total_profit < policy.min_profit_total:
            decision = "no_buy"
            reasons.append("Total expected profit below min_profit_total.")
        if policy.min_roi_avg is not None and avg_roi is not None and avg_roi < policy.min_roi_avg:
            decision = "no_buy"
            reasons.append("Average ROI below min_roi_avg.")
        if pass_rate is not None and pass_rate < policy.min_pass_rate_lines:
            decision = "no_buy"
            reasons.append("Pass rate below min_pass_rate_lines.")

    return ProfitReport(
        line_outcomes=tuple(outs),
        known_cost_lines=known_cost,
        unknown_cost_lines=unknown_cost,
        total_expected_profit=float(total_profit),
        total_expected_cost=float(total_cost),
        total_expected_net_sale=float(total_net_sale),
        avg_roi=avg_roi,
        pass_rate=pass_rate,
        recommended_max_bid=(None if incomplete else float(max_bid)),
        decision=decision,
        reasons=tuple(reasons),
    )