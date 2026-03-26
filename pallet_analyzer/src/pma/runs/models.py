from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, Optional, Tuple


@dataclass(frozen=True, slots=True)
class RunCreate:
    assumptions: Dict[str, Any] = field(default_factory=dict)
    auto_pick_mode: str = "standard"
    manifest_filename: Optional[str] = None


@dataclass(frozen=True, slots=True)
class RunRecord:
    id: str
    user_id: str
    plan: str
    max_lines_allowed: int
    created_at_utc: str
    assumptions: Dict[str, Any]
    auto_pick_mode: str
    manifest_filename: Optional[str] = None
    line_count: int = 0
    current_bid: Optional[float] = None
    buyers_premium_pct: Optional[float] = None
    buyers_premium_fixed: Optional[float] = None
    inbound_freight: Optional[float] = None
    tax_fees: Optional[float] = None
    all_in_cost: Optional[float] = None
    allocation_method: str = "resale_weighted"


@dataclass(frozen=True, slots=True)
class RunLineRecord:
    id: str
    run_id: str
    order_index: int
    row_index: int
    raw_title: str
    normalized_title: str
    canonical_key: str
    qty: int
    unit_cost: Optional[float]
    line_total: Optional[float]
    is_bundle: bool
    is_non_product: bool
    flags: Tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class RunSelectionRecord:
    run_id: str
    line_id: str
    variant_key: Optional[str]
    pricing_mode: str
    custom_price: Optional[float]
    condition_override: Optional[str]
    is_auto_picked: bool
    warnings: Tuple[str, ...] = ()
    debug_meta: Dict[str, Any] = field(default_factory=dict)
    updated_at_utc: str = ""
