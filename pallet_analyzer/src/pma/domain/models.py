from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional, Tuple


@dataclass(frozen=True, slots=True)
class SoldComp:
    """A single SOLD comp item parsed from Scout EbayCompsCollector.parse()."""

    price: float
    title: str
    sold_date: Optional[str] = None

    def __post_init__(self) -> None:
        if not isinstance(self.title, str) or not self.title.strip():
            raise ValueError("SoldComp.title must be a non-empty string")
        if not isinstance(self.price, (int, float)) or float(self.price) <= 0:
            raise ValueError("SoldComp.price must be a positive number")


@dataclass(frozen=True, slots=True)
class CompExample:
    title: str
    price: float
    sold_date: Optional[str] = None

    def __post_init__(self) -> None:
        if not isinstance(self.title, str) or not self.title.strip():
            raise ValueError("CompExample.title must be a non-empty string")
        if not isinstance(self.price, (int, float)) or float(self.price) <= 0:
            raise ValueError("CompExample.price must be a positive number")


@dataclass(frozen=True, slots=True)
class CompStats:
    """Deterministic summary stats for a set of sold comp prices."""

    median: Optional[float]
    p25: Optional[float]
    p75: Optional[float]
    n: int
    examples: Tuple[CompExample, ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        if not isinstance(self.n, int) or self.n < 0:
            raise ValueError("CompStats.n must be a non-negative int")
        for v in (self.median, self.p25, self.p75):
            if v is not None and (not isinstance(v, (int, float)) or float(v) <= 0):
                raise ValueError("CompStats percentiles must be positive numbers or None")


@dataclass(frozen=True, slots=True)
class VariantCandidate:
    """A plausible variant for an ambiguous manifest line."""

    variant_key: str
    label: str
    confidence: float  # 0..1
    stats: CompStats
    reason: str

    def __post_init__(self) -> None:
        if not isinstance(self.variant_key, str) or not self.variant_key.strip():
            raise ValueError("VariantCandidate.variant_key must be a non-empty string")
        if not isinstance(self.label, str) or not self.label.strip():
            raise ValueError("VariantCandidate.label must be a non-empty string")
        if not isinstance(self.reason, str) or not self.reason.strip():
            raise ValueError("VariantCandidate.reason must be a non-empty string")
        if not isinstance(self.confidence, (int, float)):
            raise ValueError("VariantCandidate.confidence must be a number")
        c = float(self.confidence)
        if c < 0.0 or c > 1.0:
            raise ValueError("VariantCandidate.confidence must be within [0, 1]")
