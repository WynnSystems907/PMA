from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, Optional, Tuple


@dataclass(frozen=True, slots=True)
class ColumnMapping:
    title_col: str
    qty_col: Optional[str] = None
    unit_cost_col: Optional[str] = None
    line_total_col: Optional[str] = None
    # Free-form debug details for UI/telemetry later.
    confidence: float = 0.0
    evidence: Tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not self.title_col or not self.title_col.strip():
            raise ValueError("ColumnMapping.title_col must be non-empty")
        if self.confidence < 0.0 or self.confidence > 1.0:
            raise ValueError("ColumnMapping.confidence must be in [0,1]")


@dataclass(frozen=True, slots=True)
class NormalizedTitle:
    raw_title: str
    normalized_title: str
    canonical_key: str
    is_bundle: bool
    is_non_product: bool
    bundle_qty_hint: Optional[int] = None
    flags: Tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class ManifestLine:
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

    def __post_init__(self) -> None:
        if self.row_index < 1:
            raise ValueError("ManifestLine.row_index must be 1-based and >= 1")
        if not self.raw_title.strip():
            raise ValueError("ManifestLine.raw_title must be non-empty")
        if self.qty < 1:
            raise ValueError("ManifestLine.qty must be >= 1")
        if not self.canonical_key.strip():
            raise ValueError("ManifestLine.canonical_key must be non-empty")


@dataclass(frozen=True, slots=True)
class RowError:
    row_index: int
    message: str
    raw_row: Dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class Manifest:
    filename: str
    mapping: ColumnMapping
    lines: Tuple[ManifestLine, ...]
    row_errors: Tuple[RowError, ...] = ()
    detected_headers: Tuple[str, ...] = ()