from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple

from pma.api import pipeline
from pma.comps.scout_ebay_adapter import ScoutEbayCompsAdapter
from pma.domain.models import VariantCandidate
from pma.manifest.models import ManifestLine


@dataclass(frozen=True, slots=True)
class AutoPickThresholds:
    conf_threshold: float
    min_n_sold: int
    pricing_mode: str


AUTO_PICK_THRESHOLDS: Dict[str, AutoPickThresholds] = {
    "standard": AutoPickThresholds(conf_threshold=0.80, min_n_sold=8, pricing_mode="median"),
    "conservative": AutoPickThresholds(conf_threshold=0.85, min_n_sold=12, pricing_mode="conservative"),
    "very_conservative": AutoPickThresholds(conf_threshold=0.90, min_n_sold=20, pricing_mode="conservative"),
}


def normalize_auto_pick_mode(mode: str) -> str:
    m = (mode or "standard").strip().lower()
    if m not in AUTO_PICK_THRESHOLDS:
        return "standard"
    return m


def truncate_product_lines(lines: Sequence[ManifestLine], max_product_lines: int) -> Tuple[List[ManifestLine], bool]:
    keep_products = max(0, int(max_product_lines))
    out: List[ManifestLine] = []
    product_seen = 0
    truncated = False
    for line in lines:
        if line.is_non_product:
            out.append(line)
            continue
        if product_seen < keep_products:
            out.append(line)
            product_seen += 1
        else:
            truncated = True
    return out, truncated


def _safe_conservative_price(card: VariantCandidate) -> Optional[float]:
    return card.stats.p25 if card.stats.p25 is not None else card.stats.median


def _condition_bucket_from_variant(card: VariantCandidate) -> Optional[str]:
    vk = (card.variant_key or "").lower()
    label = (card.label or "").lower()
    if "bundle" in vk:
        return "bundle"
    if "for_parts" in vk or "parts" in label:
        return "for_parts"
    if "broken" in vk or "broken" in label:
        return "broken"
    if "refurb" in vk or "refurb" in label:
        return "refurbished"
    if "open_box" in vk or "open box" in label:
        return "used"
    if "used" in vk or "used" in label:
        return "used"
    if "new" in vk or "new" in label:
        return "new"
    return "unknown"


def _best_candidate(cards: Sequence[VariantCandidate]) -> Optional[VariantCandidate]:
    if not cards:
        return None
    ranked = sorted(
        cards,
        key=lambda c: (
            1 if ("bundle" not in (c.variant_key or "") and "noisy" not in (c.variant_key or "") and c.variant_key != "other_noisy") else 0,
            float(c.confidence),
            int(c.stats.n),
        ),
        reverse=True,
    )
    return ranked[0] if ranked else None


def memory_safe_to_apply(
    *,
    saved_variant_key: str,
    variant_cards: Sequence[VariantCandidate],
    confidence_threshold: float = 0.85,
    variant_fetch_error: bool = False,
) -> tuple[bool, str]:
    if variant_fetch_error:
        return False, "variant_fetch_error"
    vk = (saved_variant_key or "").strip()
    if not vk:
        return False, "missing_saved_variant"
    hit = None
    for card in variant_cards:
        if card.variant_key == vk:
            hit = card
            break
    if hit is None:
        return False, "variant_not_found"
    if float(hit.confidence) < float(confidence_threshold):
        return False, f"confidence<{float(confidence_threshold):.2f}"
    return True, f"safe_confidence>={float(confidence_threshold):.2f}"


def autopick_line(
    line: ManifestLine,
    cards: Sequence[VariantCandidate],
    *,
    auto_pick_mode: str,
    warnings: Optional[List[str]] = None,
    debug_meta: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    mode = normalize_auto_pick_mode(auto_pick_mode)
    th = AUTO_PICK_THRESHOLDS[mode]
    warning_list = list(warnings or [])
    meta = dict(debug_meta or {})

    if line.is_non_product:
        return {
            "variant_key": None,
            "pricing_mode": th.pricing_mode,
            "custom_price": None,
            "status": "NON_PRODUCT",
            "is_auto_picked": False,
            "source": "AUTO",
            "comps_price": None,
            "n_sold": None,
            "confidence": None,
            "condition_bucket": None,
            "warnings": warning_list,
            "debug_meta": meta,
        }

    picked = _best_candidate(cards)
    if picked is None:
        status = "MISSING_COST" if line.unit_cost is None and line.line_total is None else "NO_COMPS"
        return {
            "variant_key": None,
            "pricing_mode": th.pricing_mode,
            "custom_price": None,
            "status": status,
            "is_auto_picked": False,
            "source": "AUTO",
            "comps_price": None,
            "n_sold": None,
            "confidence": None,
            "condition_bucket": None,
            "warnings": warning_list,
            "debug_meta": meta,
        }

    price = picked.stats.median if th.pricing_mode == "median" else _safe_conservative_price(picked)
    cond = _condition_bucket_from_variant(picked)
    is_noisy = ("bundle" in picked.variant_key) or ("noisy" in picked.variant_key) or (picked.variant_key == "other_noisy")
    conf_ok = float(picked.confidence) >= th.conf_threshold
    n_ok = int(picked.stats.n) >= th.min_n_sold
    auto_ok = conf_ok and n_ok and not is_noisy

    if line.unit_cost is None and line.line_total is None:
        status = "MISSING_COST"
    elif auto_ok:
        status = "AUTO"
    else:
        status = "NEEDS_REVIEW"
        if not conf_ok:
            warning_list.append("low_confidence")
        if not n_ok:
            warning_list.append("low_support")
        if is_noisy:
            warning_list.append("bundle_heavy")
        if picked.stats.p25 is not None and picked.stats.p75 is not None and picked.stats.median:
            iqr = float(picked.stats.p75) - float(picked.stats.p25)
            if (iqr / float(picked.stats.median)) > 0.50:
                warning_list.append("mixed_attributes")

    return {
        "variant_key": picked.variant_key,
        "pricing_mode": th.pricing_mode,
        "custom_price": None,
        "status": status,
        "is_auto_picked": bool(auto_ok),
        "source": "AUTO",
        "comps_price": price,
        "n_sold": int(picked.stats.n),
        "confidence": float(picked.confidence),
        "condition_bucket": cond,
        "warnings": warning_list,
        "debug_meta": {
            **meta,
            "selected_variant": picked.variant_key,
            "selected_label": picked.label,
            "stats_summary": {
                "median": picked.stats.median,
                "p25": picked.stats.p25,
                "p75": picked.stats.p75,
                "n": picked.stats.n,
            },
            "autopick_reasons": list(dict.fromkeys(warning_list)),
        },
    }


def autopick_lines_for_run(
    *,
    lines: Sequence[ManifestLine],
    adapter: ScoutEbayCompsAdapter,
    user_id: str,
    auto_pick_mode: str,
) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    mode = normalize_auto_pick_mode(auto_pick_mode)
    for line in lines:
        cards, meta = pipeline.build_variant_cards_for_line(
            line,
            adapter,
            max_queries=3,
            min_comps=20,
            timeout_seconds=15.0,
            max_variants=6,
            user_id=user_id,
        )
        picked = autopick_line(
            line,
            cards,
            auto_pick_mode=mode,
            warnings=list(meta.get("warnings") or []),
            debug_meta={
                "queries_used": list(meta.get("queries_used") or []),
                "query_winner": meta.get("query_winner"),
                "queries_attempted_count": int(meta.get("queries_attempted_count") or 0),
                "comps_source": meta.get("comps_source"),
                "excluded_counts": dict(meta.get("excluded_counts") or {}),
                "comps_count": int(meta.get("comps_count") or 0),
                "errors": list(meta.get("errors") or []),
            },
        )
        out.append(picked)
    return out
