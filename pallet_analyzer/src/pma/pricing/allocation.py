from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence


@dataclass(frozen=True, slots=True)
class AllocationInput:
    line_id: str
    qty: int
    unit_cost: Optional[float]
    expected_sale_price: Optional[float]
    is_product: bool = True


@dataclass(frozen=True, slots=True)
class AllocationResult:
    per_line_unit_cost: Dict[str, float]
    allocated_lines: int
    excluded_unresolved: int
    warnings: List[str]


def compute_all_in_cost(
    *,
    current_bid: Optional[float],
    buyers_premium_pct: Optional[float],
    buyers_premium_fixed: Optional[float],
    inbound_freight: Optional[float],
    tax_fees: Optional[float],
) -> Optional[float]:
    if current_bid is None:
        return None
    bid = float(current_bid)
    if bid < 0:
        return None
    pct = float(buyers_premium_pct or 0.0)
    fixed = float(buyers_premium_fixed or 0.0)
    freight = float(inbound_freight or 0.0)
    taxes = float(tax_fees or 0.0)
    if pct < 0 or fixed < 0 or freight < 0 or taxes < 0:
        return None
    premium = fixed + (pct * bid)
    return float(bid + premium + freight + taxes)


def allocate_all_in_cost(
    *,
    lines: Sequence[AllocationInput],
    all_in_cost: Optional[float],
    method: str = "resale_weighted",
) -> AllocationResult:
    if all_in_cost is None:
        return AllocationResult(per_line_unit_cost={}, allocated_lines=0, excluded_unresolved=0, warnings=[])

    total_cost = float(all_in_cost)
    if total_cost <= 0:
        return AllocationResult(per_line_unit_cost={}, allocated_lines=0, excluded_unresolved=0, warnings=[])

    rows = [x for x in lines if x.is_product and int(x.qty) > 0]
    existing_total = 0.0
    missing_rows: List[AllocationInput] = []
    for row in rows:
        if row.unit_cost is not None and float(row.unit_cost) > 0:
            existing_total += float(row.unit_cost) * int(row.qty)
        else:
            missing_rows.append(row)

    remainder = total_cost - existing_total
    if remainder <= 0 or not missing_rows:
        return AllocationResult(per_line_unit_cost={}, allocated_lines=0, excluded_unresolved=0, warnings=[])

    excluded_unresolved = 0
    weighted_rows: List[tuple[AllocationInput, float]] = []
    if method == "equal_per_unit":
        for row in missing_rows:
            weighted_rows.append((row, float(max(1, int(row.qty)))))
    else:
        for row in missing_rows:
            sale = row.expected_sale_price
            if sale is None or float(sale) <= 0:
                excluded_unresolved += 1
                continue
            weighted_rows.append((row, float(sale) * float(max(1, int(row.qty)))))

    if not weighted_rows:
        warn = "Unresolved lines prevent all-in allocation. Resolve comps or enable allow_partial."
        return AllocationResult(per_line_unit_cost={}, allocated_lines=0, excluded_unresolved=excluded_unresolved, warnings=[warn])

    denom = sum(max(0.0, w) for _, w in weighted_rows)
    if denom <= 0:
        warn = "Unable to allocate all-in cost: invalid allocation weights."
        return AllocationResult(per_line_unit_cost={}, allocated_lines=0, excluded_unresolved=excluded_unresolved, warnings=[warn])

    out: Dict[str, float] = {}
    for row, weight in weighted_rows:
        ratio = max(0.0, weight) / denom
        line_total_cost = remainder * ratio
        unit = line_total_cost / float(max(1, int(row.qty)))
        out[row.line_id] = float(unit)

    warnings: List[str] = []
    if excluded_unresolved > 0:
        warnings.append("Some unresolved lines were excluded from all-in allocation.")
    return AllocationResult(
        per_line_unit_cost=out,
        allocated_lines=len(out),
        excluded_unresolved=excluded_unresolved,
        warnings=warnings,
    )
