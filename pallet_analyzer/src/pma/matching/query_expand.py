from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Iterator, List, Sequence, Set, Tuple

from pma.manifest.models import ManifestLine
from pma.matching.attributes import (
    Attributes,
    extract_attributes,
    is_phone_family,
    is_storage_relevant_family,
    is_tablet_family,
)


_PHONE_FAMILIES = {"iphone", "galaxy", "pixel", "surface"}
_TABLET_FAMILIES = {"ipad", "surface", "tablet"}
_CONSOLE_FAMILIES = {"ps5", "switch", "xbox"}
_TOP_FAMILIES = _PHONE_FAMILIES | _TABLET_FAMILIES


@dataclass(frozen=True, slots=True)
class QueryPlan:
    queries: Tuple[str, ...]
    primary_query: str
    family: str | None
    disambiguators: Dict[str, str]
    cap_reason: str

    def __iter__(self) -> Iterator[str]:
        return iter(self.queries)

    def __len__(self) -> int:
        return len(self.queries)

    def __getitem__(self, idx: int) -> str:
        return self.queries[idx]


def _stable_dedup(items: Sequence[str]) -> List[str]:
    seen: Set[str] = set()
    out: List[str] = []
    for it in items:
        k = " ".join((it or "").split()).strip().lower()
        if not k:
            continue
        if k in seen:
            continue
        seen.add(k)
        out.append(k)
    return out


def _base_query(canonical_key: str, normalized_title: str) -> str:
    q = (canonical_key or "").strip()
    if not q:
        q = (normalized_title or "").strip().lower()
    return " ".join(q.split()).strip().lower()


def _family_cap(family: str | None, max_queries: int) -> tuple[int, str]:
    fam = (family or "").strip().lower()
    if fam in _TOP_FAMILIES:
        return min(int(max_queries), 10), "top_family_cap"
    if fam in _CONSOLE_FAMILIES:
        return min(int(max_queries), 6), "console_cap"
    return min(int(max_queries), 6), "default_cap"


def _storage_variants(attrs: Attributes) -> Tuple[str, ...]:
    if is_tablet_family(attrs.family):
        return ("64gb", "256gb")
    if is_phone_family(attrs.family):
        return ("128gb", "256gb", "512gb")
    if is_storage_relevant_family(attrs.family):
        return ("64gb", "256gb")
    return ()


def _connectivity_variants(attrs: Attributes) -> Tuple[str, ...]:
    if is_tablet_family(attrs.family):
        return ("wifi", "cellular")
    return ()


def _condition_phrase(attrs: Attributes) -> str:
    if attrs.condition_strong == "for_parts":
        return "for parts"
    if attrs.condition_strong == "broken":
        return "broken"
    if attrs.condition_strong == "refurbished":
        return "refurbished"
    return ""


def _compose_query(
    core: str,
    attrs: Attributes,
    *,
    connectivity: str = "",
    storage: str = "",
) -> str:
    parts: List[str] = [core]
    if attrs.generation and attrs.generation not in core:
        parts.append(attrs.generation)
    if attrs.size_in and attrs.size_in not in core:
        parts.append(f'{attrs.size_in}"')
    if connectivity:
        parts.append(connectivity)
    if storage:
        parts.append(storage)
    if attrs.unlocked and "unlocked" not in core:
        parts.append("unlocked")
    cond = _condition_phrase(attrs)
    if cond and cond not in core:
        parts.append(cond)
    return " ".join(parts).strip().lower()


def _token_key(q: str) -> str:
    return " ".join(sorted((q or "").split()))


def expand_query_plan(
    raw_title: str,
    normalized_title: str,
    canonical_key: str,
    *,
    max_queries: int = 12,
) -> QueryPlan:
    attrs = extract_attributes(raw_title, normalized_title, canonical_key)
    core = _base_query(canonical_key, normalized_title)
    primary = _compose_query(core, attrs)

    cap, cap_reason = _family_cap(attrs.family, max_queries=max_queries)
    disambiguators: Dict[str, str] = {}
    if attrs.storage_token:
        disambiguators["storage"] = attrs.storage_token
    if attrs.connectivity:
        disambiguators["connectivity"] = attrs.connectivity
    if attrs.generation:
        disambiguators["generation"] = attrs.generation
    if attrs.size_in:
        disambiguators["size_in"] = attrs.size_in
    if attrs.unlocked:
        disambiguators["unlocked"] = "unlocked"

    out: List[str] = [primary]
    seen_keys: Set[str] = {_token_key(primary)}

    add_storage = attrs.family in _TOP_FAMILIES and attrs.storage_gb is None
    add_connectivity = is_tablet_family(attrs.family) and attrs.connectivity is None
    add_combos = is_tablet_family(attrs.family) and attrs.storage_gb is None and attrs.connectivity is None

    connectivity_variants = _connectivity_variants(attrs) if add_connectivity else ()
    storage_variants = _storage_variants(attrs) if add_storage else ()

    def _maybe_add(q: str) -> None:
        qq = " ".join((q or "").split()).strip().lower()
        if not qq:
            return
        k = _token_key(qq)
        if k in seen_keys:
            return
        seen_keys.add(k)
        out.append(qq)

    for c in connectivity_variants:
        _maybe_add(_compose_query(core, attrs, connectivity=c))
        if len(out) >= cap:
            break

    for s in storage_variants:
        if len(out) >= cap:
            break
        _maybe_add(_compose_query(core, attrs, storage=s))
        if len(out) >= cap:
            break
        if add_combos:
            for c in connectivity_variants:
                _maybe_add(_compose_query(core, attrs, connectivity=c, storage=s))
                if len(out) >= cap:
                    break

    deduped = _stable_dedup(out)[: max(1, cap)]
    primary_out = deduped[0] if deduped else primary
    return QueryPlan(
        queries=tuple(deduped),
        primary_query=primary_out,
        family=attrs.family,
        disambiguators=disambiguators,
        cap_reason=cap_reason,
    )


def expand_queries(
    raw_title: str,
    normalized_title: str,
    canonical_key: str,
    *,
    max_queries: int = 12,
) -> List[str]:
    return list(
        expand_query_plan(
            raw_title=raw_title,
            normalized_title=normalized_title,
            canonical_key=canonical_key,
            max_queries=max_queries,
        ).queries
    )


def expand_queries_for_line(line: ManifestLine, *, max_queries: int = 12) -> QueryPlan:
    return expand_query_plan(
        raw_title=line.raw_title,
        normalized_title=line.normalized_title,
        canonical_key=line.canonical_key,
        max_queries=max_queries,
    )

