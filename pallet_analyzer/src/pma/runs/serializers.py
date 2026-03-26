from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence

from pma.domain.models import VariantCandidate


def _normalize_condition_bucket(raw: Optional[str]) -> Optional[str]:
    if raw is None:
        return None
    s = str(raw).strip().lower()
    allowed = {"new", "used", "refurbished", "for_parts", "broken", "unknown", "bundle"}
    if s in allowed:
        return s
    return "unknown"


def _why_for_line(*, status: str, source: str, debug_meta: Dict[str, Any]) -> str:
    reasons = [str(x) for x in (debug_meta or {}).get("autopick_reasons", [])]
    if reasons:
        if "bundle_heavy" in reasons:
            return "bundle_heavy"
        if "mixed_attributes" in reasons:
            return "mixed_attributes"
        if "low_support" in reasons:
            return "low_support"
        if "low_confidence" in reasons:
            return "low_confidence"
    if status == "MEMORY_SUGGESTED":
        return "Saved choice needs confirmation"
    if status == "MEMORY_APPLIED":
        return "Saved choice safely auto-applied"
    if status == "MISSING_COST":
        return "Unit cost missing"
    if status == "NO_COMPS":
        return "no_comps"
    if status == "NEEDS_REVIEW":
        if "bundle" in str((debug_meta or {}).get("selected_variant") or "") or "noisy" in str((debug_meta or {}).get("selected_variant") or ""):
            return "bundle_heavy"
        return "low_confidence"
    if status == "NON_PRODUCT":
        return "Non-product row"
    if source == "AUTO":
        return "Auto-picked from comps"
    if source == "USER":
        return "User confirmed selection"
    return "Review suggested"


def line_row_to_dto(row: Dict[str, Any]) -> Dict[str, Any]:
    sel = row.get("selection") or {}
    meta = sel.get("debug_meta") if isinstance(sel, dict) else {}
    if not isinstance(meta, dict):
        meta = {}
    comps_price = meta.get("comps_price")
    n_sold = meta.get("n_sold")
    confidence = meta.get("confidence")
    condition = _normalize_condition_bucket(meta.get("condition_bucket"))
    status = str(meta.get("status") or "NEEDS_REVIEW")
    source = str(sel.get("source") or "AUTO").upper()
    memory_applied = bool(sel.get("memory_applied", True))
    has_cost_basis = row.get("unit_cost") is not None or row.get("line_total") is not None
    has_variant = bool(sel.get("variant_key"))
    if status == "MISSING_COST" and has_cost_basis:
        status = "USER" if has_variant else "NO_COMPS"
    if source == "MEMORY":
        status = "MEMORY_APPLIED" if memory_applied else "MEMORY_SUGGESTED"
    why = _why_for_line(status=status, source=source, debug_meta=meta)

    dto = {
        "line_id": row["line_id"],
        "order_index": int(row["order_index"]),
        "row_index": int(row["row_index"]),
        "raw_title": row["raw_title"],
        "qty": int(row["qty"]),
        "unit_cost": row["unit_cost"],
        "line_total": row["line_total"],
        "is_non_product": bool(row["is_non_product"]),
        "is_bundle": bool(row["is_bundle"]),
        "canonical_key": row["canonical_key"],
        "status": status,
        "why": why,
        "selected": {
            "variant_key": sel.get("variant_key"),
            "pricing_mode": sel.get("pricing_mode") or "median",
            "custom_price": sel.get("custom_price"),
            "condition_override": sel.get("condition_override"),
            "source": source,
            "memory_applied": memory_applied,
            "memory_reason": sel.get("memory_reason"),
        },
        "derived": {
            "comps_price": comps_price,
            "n_sold": n_sold,
            "confidence": confidence,
            "condition_bucket": condition,
            "is_auto_picked": bool(sel.get("is_auto_picked", False)),
            "resolved_by_memory": source == "MEMORY",
        },
        "warnings": list(sel.get("warnings") or []),
        "debug_meta": {
            "queries_used": list(meta.get("queries_used") or []),
            "query_winner": meta.get("query_winner"),
            "queries_attempted_count": int(meta.get("queries_attempted_count") or 0),
            "comps_source": meta.get("comps_source"),
            "duration_ms": int(meta.get("duration_ms") or 0),
            "excluded_counts": dict(meta.get("excluded_counts") or {}),
            "comps_count": int(meta.get("comps_count") or 0),
            "errors": list(meta.get("errors") or []),
        },
    }
    return dto


def summarize_lines(lines: List[Dict[str, Any]]) -> Dict[str, int]:
    total = len(lines)
    product = 0
    needs_review = 0
    missing_cost = 0
    non_product = 0
    auto_picked = 0
    for line in lines:
        status = str(line.get("status") or "")
        if bool(line.get("is_non_product")):
            non_product += 1
            continue
        product += 1
        if status == "NEEDS_REVIEW":
            needs_review += 1
        if status == "MEMORY_SUGGESTED":
            needs_review += 1
        if status == "MISSING_COST" or (line.get("unit_cost") is None and line.get("line_total") is None):
            missing_cost += 1
        if bool(((line.get("derived") or {}).get("is_auto_picked"))):
            auto_picked += 1
    return {
        "total_lines": total,
        "product_lines": product,
        "needs_review": needs_review,
        "missing_cost": missing_cost,
        "non_product": non_product,
        "auto_picked": auto_picked,
    }


def mapping_to_dict(mapping: Any) -> Dict[str, Any]:
    return {
        "title_col": getattr(mapping, "title_col", None),
        "qty_col": getattr(mapping, "qty_col", None),
        "unit_cost_col": getattr(mapping, "unit_cost_col", None),
        "line_total_col": getattr(mapping, "line_total_col", None),
        "confidence": getattr(mapping, "confidence", None),
        "evidence": list(getattr(mapping, "evidence", ()) or ()),
    }


def default_pricing_mode_for_variant(*, confidence: float, auto_pick_mode: str) -> str:
    mode = (auto_pick_mode or "standard").strip().lower()
    if mode in {"conservative", "very_conservative"}:
        return "conservative"
    return "median" if confidence >= 0.75 else "conservative"


def _variant_flags(card: VariantCandidate) -> List[str]:
    flags: List[str] = []
    vk = (card.variant_key or "").lower()
    if "bundle" in vk:
        flags.append("bundle")
    if vk == "other_noisy":
        flags.append("noisy")
    if int(card.stats.n) < 5:
        flags.append("low_support")
    return flags


def sort_variants_for_ui(cards: Sequence[VariantCandidate]) -> List[VariantCandidate]:
    def _key(c: VariantCandidate) -> tuple[int, float, int, str]:
        vk = (c.variant_key or "").lower()
        noisy = 1 if ("bundle" in vk or vk == "other_noisy") else 0
        return (noisy, -float(c.confidence), -int(c.stats.n), vk)

    return sorted(list(cards), key=_key)


def variant_candidates_to_dtos(cards: Sequence[VariantCandidate], *, auto_pick_mode: str, max_examples: int = 5) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for card in sort_variants_for_ui(cards):
        out.append(
            {
                "variant_key": card.variant_key,
                "label": card.label,
                "confidence": float(card.confidence),
                "n": int(card.stats.n),
                "median": card.stats.median,
                "p25": card.stats.p25,
                "p75": card.stats.p75,
                "examples": [
                    {"title": ex.title, "price": float(ex.price), "sold_date": ex.sold_date}
                    for ex in list(card.stats.examples or ())[: max(1, int(max_examples))]
                ],
                "reason": card.reason,
                "flags": _variant_flags(card),
                "default_pricing_mode": default_pricing_mode_for_variant(
                    confidence=float(card.confidence),
                    auto_pick_mode=auto_pick_mode,
                ),
            }
        )
    return out
