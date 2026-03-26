from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Tuple

from pma.matching.attributes import Attributes


def _clamp(x: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return lo if x < lo else hi if x > hi else x


@dataclass(frozen=True, slots=True)
class ConfidenceResult:
    confidence: float
    reason_parts: Tuple[str, ...]


def compute_confidence(
    *,
    n: int,
    median: Optional[float],
    p25: Optional[float],
    p75: Optional[float],
    cluster_storage_gb: Optional[int],
    cluster_connectivity: Optional[str],
    cluster_condition: str,
    cluster_unlocked: Optional[bool],
    is_bundle: bool,
    is_noisy: bool,
    mixed_storage_ratio: float = 0.0,
    mixed_connectivity_ratio: float = 0.0,
    manifest_attrs: Optional[Attributes],
) -> ConfidenceResult:
    parts = []

    support = min(1.0, (n / 10.0)) * 0.35
    score = 0.20 + support
    parts.append(f"support:n={n}")

    if median and p25 is not None and p75 is not None and median > 0:
        iqr = float(p75) - float(p25)
        ratio = iqr / float(median) if median else 999.0
        if ratio <= 0.20:
            score += 0.35
            parts.append(f"tight:iqr_ratio={ratio:.2f} (very tight)")
        elif ratio <= 0.35:
            score += 0.20
            parts.append(f"tight:iqr_ratio={ratio:.2f} (tight)")
        elif ratio <= 0.60:
            score += 0.05
            parts.append(f"tight:iqr_ratio={ratio:.2f} (ok)")
        else:
            score -= 0.10
            parts.append(f"tight:iqr_ratio={ratio:.2f} (wide)")
    else:
        score -= 0.05
        parts.append("tight:unknown")

    if is_bundle:
        score -= 0.35
        parts.append("penalty:bundle/lot")
    if is_noisy:
        score -= 0.30
        parts.append("penalty:noisy")

    if cluster_storage_gb is None and cluster_connectivity is None:
        score -= 0.10
        parts.append("penalty:missing_storage_and_connectivity")

    ms = max(0.0, min(1.0, float(mixed_storage_ratio or 0.0)))
    mc = max(0.0, min(1.0, float(mixed_connectivity_ratio or 0.0)))
    if ms > 0.0:
        score -= 0.20 * ms
        parts.append(f"penalty:mixed_storage={ms:.2f}")
    if mc > 0.0:
        score -= 0.15 * mc
        parts.append(f"penalty:mixed_connectivity={mc:.2f}")

    if manifest_attrs is not None:
        if manifest_attrs.storage_gb is not None:
            if cluster_storage_gb == manifest_attrs.storage_gb:
                score += 0.20
                parts.append("align:storage_match")
            else:
                score -= 0.35
                parts.append("misalign:storage_mismatch")
        else:
            parts.append("align:storage_unknown_in_manifest")
            if manifest_attrs.family in {"ipad", "iphone", "galaxy", "pixel", "surface"} and median and p25 is not None and p75 is not None:
                iqr = float(p75) - float(p25)
                ratio = iqr / float(median) if median else 999.0
                if ratio > 0.45:
                    score -= 0.15
                    parts.append("penalty:family_storage_missing_wide_spread")

        if manifest_attrs.connectivity is not None:
            if cluster_connectivity == manifest_attrs.connectivity:
                score += 0.15
                parts.append("align:connectivity_match")
            else:
                score -= 0.25
                parts.append("misalign:connectivity_mismatch")
        else:
            parts.append("align:connectivity_unknown_in_manifest")

        if manifest_attrs.condition_strong is not None:
            m = manifest_attrs.condition_strong
            if (m == "for_parts" and cluster_condition == "for_parts") or (
                m == "broken" and cluster_condition in ("broken", "for_parts")
            ) or (m == "refurbished" and cluster_condition == "refurbished"):
                score += 0.15
                parts.append("align:condition_match")
            else:
                score -= 0.15
                parts.append("misalign:condition_mismatch")

    return ConfidenceResult(confidence=_clamp(score), reason_parts=tuple(parts))
