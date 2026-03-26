from __future__ import annotations

import time
from dataclasses import replace
from typing import Any, Dict, List, Tuple

from pma.comps.scout_ebay_adapter import ScoutEbayCompsAdapter
from pma.domain.models import SoldComp, VariantCandidate
from pma.manifest.models import ManifestLine
from pma.matching.attributes import extract_attributes
from pma.matching.cluster import cluster_comps_into_variants
from pma.matching.query_expand import QueryPlan, expand_queries_for_line
from pma.pricing.max_bid import BidPolicy, ProfitReport, compute_report
from pma.pricing.profit import ProfitConfig
from pma.resolution.canonical_key import canonical_key_for_line
from pma.resolution.store import ResolutionStore


def build_variant_cards_for_line(
    line: ManifestLine,
    adapter: ScoutEbayCompsAdapter,
    *,
    max_queries: int = 6,
    min_comps: int = 20,
    timeout_seconds: float = 15.0,
    max_variants: int = 6,
    user_id: str = "local",
) -> Tuple[List[VariantCandidate], Dict]:
    """
    Returns (variant_cards, debug_meta)
    debug_meta includes: queries_used, comps_count, errors
    """
    if line.is_non_product:
        return [], {"skipped": "non_product"}
    started = time.time()

    manifest_attrs = extract_attributes(line.raw_title, line.normalized_title, line.canonical_key)
    query_plan: QueryPlan = expand_queries_for_line(line, max_queries=max_queries)
    queries = list(query_plan.queries)

    family = (manifest_attrs.family or "").lower()
    if family in {"iphone", "ipad", "galaxy", "pixel", "surface"}:
        max_items = 80
    else:
        max_items = 50

    all_comps = []
    winner_query: str | None = None
    winner_reason: str | None = None
    query_sources: Dict[str, str] = {}
    excluded_counts = {"bundle": 0, "parts": 0, "noisy": 0}
    used: List[str] = []
    errors: List[str] = []
    warnings: List[str] = []

    for q in queries:
        raw = adapter.fetch_raw_comps(q, user_id=user_id, max_items=max_items)
        comps = list(raw.get("comps") or [])
        err = raw.get("error")
        used.append(q)
        query_sources[q] = str(raw.get("status") or "unknown")
        if err:
            errors.append(f"{q}:{err}")
        for w in list(raw.get("warnings") or []):
            warnings.append(f"{q}:{w}")
        all_comps.extend(comps)

        # De-dup interim comps by (title, price) for stable gating.
        seen = set()
        deduped: List[SoldComp] = []
        for c in all_comps:
            k = (c.title.lower(), round(float(c.price), 2))
            if k not in seen:
                seen.add(k)
                deduped.append(c)

        cards_now = cluster_comps_into_variants(
            deduped,
            manifest_attrs=manifest_attrs,
            max_variants=max_variants,
            max_examples=5,
        )
        top = cards_now[0] if cards_now else None
        if top and (len(deduped) >= min_comps and float(top.confidence) >= 0.85 and int(top.stats.n) >= min_comps):
            winner_query = q
            winner_reason = "primary_strong_support"
            break
        if top and winner_query is None:
            winner_query = q
            winner_reason = "best_so_far"
        if len(deduped) >= min_comps:
            break

    # Final de-dup.
    seen2 = set()
    deduped = []
    for c in all_comps:
        k = (c.title.lower(), round(float(c.price), 2))
        if k not in seen2:
            seen2.add(k)
            deduped.append(c)

    cards = cluster_comps_into_variants(
        deduped,
        manifest_attrs=manifest_attrs,
        max_variants=max_variants,
        max_examples=5,
    )

    for c in cards:
        vk = (c.variant_key or "").lower()
        if "bundle" in vk:
            excluded_counts["bundle"] += int(c.stats.n)
        if "for_parts" in vk:
            excluded_counts["parts"] += int(c.stats.n)
        if "noisy" in vk or vk == "other_noisy":
            excluded_counts["noisy"] += int(c.stats.n)

    if winner_query is None and used:
        winner_query = used[0]
        winner_reason = "fallback_first_query"

    comps_source = "live"
    if any("fallback_stale" in w for w in warnings):
        comps_source = "stale_fallback"
    elif used and all((query_sources.get(q, "").startswith("cache") or "cache" in query_sources.get(q, "")) for q in used):
        comps_source = "cache"

    return cards, {
        "canonical_key": canonical_key_for_line(line),
        "query_plan": {
            "primary_query": query_plan.primary_query,
            "family": query_plan.family,
            "disambiguators": query_plan.disambiguators,
            "cap_reason": query_plan.cap_reason,
        },
        "queries_used": used,
        "queries_attempted_count": len(used),
        "query_winner": winner_query,
        "winner_reason": winner_reason,
        "comps_source": comps_source,
        "comps_count": len(deduped),
        "excluded_counts": excluded_counts,
        "duration_ms": int((time.time() - started) * 1000),
        "errors": errors,
        "warnings": warnings,
    }


def apply_resolutions(
    lines: List[ManifestLine],
    store: ResolutionStore,
    *,
    user_id: str = "local",
) -> Dict[str, Dict]:
    keys = [canonical_key_for_line(l) for l in lines if not l.is_non_product]
    return store.apply_to_keys(user_id, keys)


def merge_resolutions(saved_map: Dict[str, Dict], session_map: Dict[str, Dict]) -> Dict[str, Dict]:
    out: Dict[str, Dict] = {}
    for ck, payload in (saved_map or {}).items():
        if not isinstance(payload, dict):
            continue
        out[ck] = dict(payload)
    for ck, payload in (session_map or {}).items():
        if not isinstance(payload, dict):
            continue
        out[ck] = dict(payload)
    return out


def count_resolved_lines(
    lines: List[ManifestLine],
    merged_map: Dict[str, Dict],
    variants_by_key: Dict[str, VariantCandidate],
) -> Tuple[int, int]:
    product_lines = [l for l in lines if not l.is_non_product]
    total = len(product_lines)
    resolved = 0
    for line in product_lines:
        row = merged_map.get(line.canonical_key) or {}
        vk = row.get("chosen_variant_key")
        if vk and vk in variants_by_key:
            resolved += 1
    return resolved, total


def summarize_variant_card(card: VariantCandidate) -> Dict[str, Any]:
    condition = "unknown"
    for part in (card.variant_key or "").split("_"):
        if part in {"for", "forparts", "parts", "broken", "refurbished", "new", "used", "open", "openbox", "open-box"}:
            condition = part
            break
    if "bundle" in (card.variant_key or ""):
        condition = "bundle"
    return {
        "variant_key": card.variant_key,
        "label": card.label,
        "price": card.stats.median,
        "p25": card.stats.p25,
        "p75": card.stats.p75,
        "n": card.stats.n,
        "condition": condition,
        "confidence": card.confidence,
    }


def build_variants_index(all_cards: List[VariantCandidate]) -> Dict[str, VariantCandidate]:
    out: Dict[str, VariantCandidate] = {}
    for c in all_cards:
        out[c.variant_key] = c
    return out


def compute_decision_report(
    lines: List[ManifestLine],
    resolved_map: Dict[str, Dict],
    variants_by_key: Dict[str, VariantCandidate],
    *,
    profit_config: ProfitConfig,
    bid_policy: BidPolicy,
) -> ProfitReport:
    # NOTE: compute_report expects resolved keyed by line.canonical_key.
    report = compute_report(
        lines,
        resolved=resolved_map,
        variants_by_key=variants_by_key,
        config=profit_config,
        policy=bid_policy,
    )

    resolved_count, total_product = count_resolved_lines(lines, resolved_map, variants_by_key)
    unresolved = max(0, total_product - resolved_count)
    reasons = list(report.reasons)

    if resolved_count == 0 and total_product > 0:
        if "No comps selected yet. Pick a variant for at least 1 line." not in reasons:
            reasons.insert(0, "No comps selected yet. Pick a variant for at least 1 line.")
        return replace(
            report,
            decision="incomplete",
            recommended_max_bid=None,
            reasons=tuple(reasons),
        )

    if unresolved > 0 and not bid_policy.allow_partial:
        msg = f"{unresolved} product lines still need variant selections. Resolve all lines or enable allow_partial."
        if msg not in reasons:
            reasons.insert(0, msg)
        return replace(
            report,
            decision="incomplete",
            recommended_max_bid=None,
            reasons=tuple(reasons),
        )

    if unresolved > 0 and bid_policy.allow_partial:
        msg = f"Computed from resolved subset only ({resolved_count}/{total_product} product lines resolved)."
        if msg not in reasons:
            reasons.insert(0, msg)
        return replace(report, reasons=tuple(reasons))

    return report
