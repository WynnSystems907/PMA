from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

from pma.domain.models import CompExample, CompStats, SoldComp, VariantCandidate
from pma.matching.attributes import Attributes
from pma.matching.confidence import compute_confidence
from pma.matching.title_parse import ParsedCompTitle, parse_comp_title


def _safe_price(x: Any) -> Optional[float]:
    try:
        v = float(x)
        return v if v > 0 else None
    except Exception:
        return None


def _quantile_sorted(values: List[float], p: float) -> Optional[float]:
    if not values:
        return None
    n = len(values)
    if n == 1:
        return float(values[0])
    idx = p * (n - 1)
    lo = int(idx)
    hi = min(lo + 1, n - 1)
    frac = idx - lo
    if hi == lo:
        return float(values[lo])
    return float(values[lo] * (1.0 - frac) + values[hi] * frac)


def _stats_for_prices(prices: List[float], examples: List[CompExample]) -> CompStats:
    prices = [float(p) for p in prices if p is not None and float(p) > 0]
    prices.sort()
    return CompStats(
        median=_quantile_sorted(prices, 0.50),
        p25=_quantile_sorted(prices, 0.25),
        p75=_quantile_sorted(prices, 0.75),
        n=len(prices),
        examples=tuple(examples),
    )


def _variant_key(
    *,
    conn: Optional[str],
    storage_gb: Optional[int],
    unlocked: Optional[bool],
    condition_bucket: str,
    is_bundle: bool,
    is_noisy: bool,
) -> str:
    c = conn or "unknownconn"
    s = f"{storage_gb}gb" if storage_gb is not None else "unknownstorage"
    u = "unlocked" if unlocked else "locked_or_unknown"
    b = "bundle" if is_bundle else "single"
    nz = "noisy" if is_noisy else "clean"
    cond = condition_bucket or "unknown"
    return f"{c}_{s}_{u}_{cond}_{b}_{nz}"


def _label(
    *,
    conn: Optional[str],
    storage_gb: Optional[int],
    unlocked: Optional[bool],
    condition_bucket: str,
    is_bundle: bool,
    is_noisy: bool,
) -> str:
    if is_bundle:
        return "Bundle/Lot (likely mixed)"
    if is_noisy:
        return "Noisy / Parts / Accessory"
    parts = []
    if conn:
        parts.append("Wi-Fi" if conn == "wifi" else "Cellular")
    if storage_gb is not None:
        parts.append(f"{storage_gb}GB")
    if unlocked:
        parts.append("Unlocked")
    if condition_bucket and condition_bucket != "unknown":
        parts.append(condition_bucket.replace("_", " ").title())
    if not parts:
        return "Unknown variant"
    return " • ".join(parts)


@dataclass(frozen=True, slots=True)
class _Cluster:
    key: Tuple[Optional[str], Optional[int], Optional[bool], str, bool, bool]
    comps: Tuple[SoldComp, ...]
    parsed: Tuple[ParsedCompTitle, ...]
    stats: CompStats
    confidence: float
    reason: str
    n: int


def cluster_comps_into_variants(
    comps: List[SoldComp],
    *,
    manifest_attrs: Optional[Attributes] = None,
    max_variants: int = 6,
    max_examples: int = 5,
) -> List[VariantCandidate]:
    buckets: Dict[Tuple[Optional[str], Optional[int], Optional[bool], str, bool, bool], List[Tuple[SoldComp, ParsedCompTitle]]] = {}
    for comp in comps:
        pt = parse_comp_title(comp.title)
        key = (pt.connectivity, pt.storage_gb, True if pt.unlocked else None, pt.condition_bucket, pt.is_bundle, pt.is_noisy)
        buckets.setdefault(key, []).append((comp, pt))

    clusters: List[_Cluster] = []
    for key, items in buckets.items():
        conn, storage_gb, unlocked, cond, is_bundle, is_noisy = key

        prices: List[float] = []
        examples: List[CompExample] = []
        for comp, _pt in items:
            p = _safe_price(comp.price)
            if p:
                prices.append(p)
                if len(examples) < max_examples:
                    examples.append(CompExample(title=comp.title, price=p, sold_date=comp.sold_date))

        stats = _stats_for_prices(prices, examples)

        conf_res = compute_confidence(
            n=stats.n,
            median=stats.median,
            p25=stats.p25,
            p75=stats.p75,
            cluster_storage_gb=storage_gb,
            cluster_connectivity=conn,
            cluster_condition=cond,
            cluster_unlocked=unlocked,
            is_bundle=is_bundle,
            is_noisy=is_noisy,
            mixed_storage_ratio=(0.60 if (manifest_attrs and manifest_attrs.family in {"ipad", "iphone", "galaxy", "pixel", "surface"} and storage_gb is None) else 0.0),
            mixed_connectivity_ratio=(0.50 if (manifest_attrs and manifest_attrs.family in {"ipad", "tablet"} and conn is None) else 0.0),
            manifest_attrs=manifest_attrs,
        )

        reason_bits = [
            "Clustered sold listings by title-derived attributes (storage/connectivity/condition/bundle).",
        ]
        if storage_gb is not None:
            reason_bits.append(f"Detected storage about {storage_gb}GB.")
        else:
            reason_bits.append("Storage not detected for this cluster.")
        if conn is not None:
            reason_bits.append(f"Detected connectivity about {conn}.")
        else:
            reason_bits.append("Connectivity not detected for this cluster.")
        if unlocked:
            reason_bits.append("Listings mention unlocked.")
        if cond != "unknown":
            reason_bits.append(f"Condition cues suggest {cond.replace('_', ' ')}.")
        if is_bundle:
            reason_bits.append("Bundle/lot cues found, so this cluster is isolated from single-item pricing.")
        if is_noisy:
            reason_bits.append("Noisy/parts/accessory signals detected; confidence reduced and isolated from recommended picks.")
        if manifest_attrs is not None:
            if manifest_attrs.storage_gb is None:
                reason_bits.append("Manifest does not specify storage; showing plausible storage clusters.")
            if manifest_attrs.connectivity is None:
                reason_bits.append("Manifest does not specify Wi-Fi vs Cellular; both are surfaced where present.")
        reason_bits.append("Confidence factors: " + ", ".join(conf_res.reason_parts))

        clusters.append(
            _Cluster(
                key=key,
                comps=tuple(comp for comp, _ in items),
                parsed=tuple(pt for _, pt in items),
                stats=stats,
                confidence=conf_res.confidence,
                reason=" ".join(reason_bits),
                n=stats.n,
            )
        )

    if not clusters:
        return []

    def _score(cluster: _Cluster) -> Tuple[float, int, str]:
        support = min(1.0, cluster.n / 10.0)
        final = 0.7 * cluster.confidence + 0.3 * support
        conn, storage_gb, unlocked, cond, is_bundle, is_noisy = cluster.key
        return (
            final,
            cluster.n,
            _variant_key(
                conn=conn,
                storage_gb=storage_gb,
                unlocked=unlocked,
                condition_bucket=cond,
                is_bundle=is_bundle,
                is_noisy=is_noisy,
            ),
        )

    clusters_sorted = sorted(clusters, key=_score, reverse=True)

    max_variants = max(1, int(max_variants))
    top = clusters_sorted[:max_variants]
    rest = clusters_sorted[max_variants:]

    out: List[VariantCandidate] = []
    for cluster in top:
        conn, storage_gb, unlocked, cond, is_bundle, is_noisy = cluster.key
        out.append(
            VariantCandidate(
                variant_key=_variant_key(
                    conn=conn,
                    storage_gb=storage_gb,
                    unlocked=unlocked,
                    condition_bucket=cond,
                    is_bundle=is_bundle,
                    is_noisy=is_noisy,
                ),
                label=_label(
                    conn=conn,
                    storage_gb=storage_gb,
                    unlocked=unlocked,
                    condition_bucket=cond,
                    is_bundle=is_bundle,
                    is_noisy=is_noisy,
                ),
                confidence=float(cluster.confidence),
                stats=cluster.stats,
                reason=cluster.reason,
            )
        )

    if rest:
        agg_prices: List[float] = []
        agg_examples: List[CompExample] = []
        for cluster in rest:
            for comp in cluster.comps:
                p = _safe_price(comp.price)
                if p:
                    agg_prices.append(p)
                    if len(agg_examples) < max_examples:
                        agg_examples.append(CompExample(title=comp.title, price=p, sold_date=comp.sold_date))

        agg_stats = _stats_for_prices(agg_prices, agg_examples)
        other_conf = 0.20 if agg_stats.n > 0 else 0.10
        out.append(
            VariantCandidate(
                variant_key="other_noisy",
                label="Other / Noisy",
                confidence=other_conf,
                stats=agg_stats,
                reason="Remaining listings were lower-signal or conflicting (mixed/missing attributes), grouped to protect top-variant pricing.",
            )
        )

    return out
