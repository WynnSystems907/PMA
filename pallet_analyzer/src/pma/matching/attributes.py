from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional, Tuple


# Small, extendable brand lexicon (MVP).
_BRANDS = {
    "apple",
    "samsung",
    "google",
    "microsoft",
    "sony",
    "nintendo",
    "dell",
    "hp",
    "lenovo",
    "asus",
    "acer",
    "lg",
    "bose",
    "beats",
    "jbl",
}

# Families that commonly require storage variants when absent.
_STORAGE_RELEVANT_FAMILIES = {
    "ipad",
    "iphone",
    "galaxy",
    "pixel",
    "surface",
}
_TABLET_FAMILIES = {"ipad", "surface", "tablet"}
_PHONE_FAMILIES = {"iphone", "galaxy", "pixel", "phone"}

_GEN_RE = re.compile(r"\b(\d{1,2})(st|nd|rd|th)\s*gen\b|\bgen\s*(\d{1,2})\b|\bgeneration\s*(\d{1,2})\b")
_SIZE_RE = re.compile(r"\b(\d{1,2}(?:\.\d)?)\s*(?:in|inch|inches|\"|”)?\b")
_STORAGE_RE = re.compile(r"\b(\d{1,4})\s*(gb|tb)\b")
_CONNECT_WIFI_RE = re.compile(r"\bwifi\b|\bwi fi\b|\bwi-fi\b")
_CONNECT_CELL_RE = re.compile(r"\bcellular\b|\blte\b|\b5g\b|\b4g\b")
_UNLOCKED_RE = re.compile(r"\bunlocked\b")

# Strong conditions we should carry into queries (avoid overfitting on soft conditions).
_COND_STRONG = [
    ("for_parts", re.compile(r"\bfor\s*parts\b|\bparts\s*only\b")),
    ("broken", re.compile(r"\bbroken\b|\bnot\s*working\b|\bdoes\s*not\s*work\b|\bas\s*is\b")),
    ("refurbished", re.compile(r"\brefurb\b|\brefurbished\b")),
]
_COND_SOFT = [
    ("open_box", re.compile(r"\bopen\s*box\b|\bopen-box\b")),
    ("used", re.compile(r"\bused\b")),
    ("new", re.compile(r"\bnew\b|\bsealed\b|\bfactory\s*sealed\b")),
]


@dataclass(frozen=True, slots=True)
class Attributes:
    brand: Optional[str]
    family: Optional[str]  # coarse family token, e.g., 'ipad'
    model_tokens: Tuple[str, ...]  # tokens that help identify the item
    generation: Optional[str]  # e.g., '9th gen'
    size_in: Optional[str]  # e.g., '10.2'
    storage_gb: Optional[int]  # normalized int GB (1TB -> 1024)
    storage_token: Optional[str]  # original token like '256gb' or '1tb'
    connectivity: Optional[str]  # 'wifi' | 'cellular' | None
    unlocked: bool
    condition_strong: Optional[str]  # 'for_parts'|'broken'|'refurbished'|None
    condition_soft: Optional[str]  # 'new'|'used'|'open_box'|None


def _pick_brand(tokens: Tuple[str, ...]) -> Optional[str]:
    for t in tokens:
        if t in _BRANDS:
            return t
    return None


def _pick_family(tokens: Tuple[str, ...]) -> Optional[str]:
    for t in ("ipad", "iphone", "galaxy", "pixel", "surface", "switch", "ps5", "xbox"):
        if t in tokens:
            return t
    if "tablet" in tokens:
        return "tablet"
    if "phone" in tokens:
        return "phone"
    return None


def _ordinal_suffix(n: int) -> str:
    if 10 <= (n % 100) <= 20:
        return "th"
    return {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")


def _extract_generation(s: str) -> Optional[str]:
    m = _GEN_RE.search(s)
    if not m:
        return None
    if m.group(1):
        return f"{m.group(1)}{m.group(2)} gen"
    for g in (m.group(3), m.group(4)):
        if g:
            gi = int(g)
            return f"{gi}{_ordinal_suffix(gi)} gen"
    return None


def _extract_storage(s: str) -> tuple[Optional[int], Optional[str]]:
    m = _STORAGE_RE.search(s)
    if not m:
        return None, None
    num = int(m.group(1))
    unit = m.group(2)
    if unit == "tb":
        gb = num * 1024
        token = f"{num}tb"
        return gb, token
    return num, f"{num}gb"


def _extract_connectivity(s: str) -> Optional[str]:
    wifi = bool(_CONNECT_WIFI_RE.search(s))
    cell = bool(_CONNECT_CELL_RE.search(s))
    if wifi and not cell:
        return "wifi"
    if cell and not wifi:
        return "cellular"
    if wifi and cell:
        return "cellular"
    return None


def _extract_size_in(s: str) -> Optional[str]:
    for m in _SIZE_RE.finditer(s):
        val = m.group(1)
        try:
            fv = float(val)
        except Exception:
            continue
        if 7.0 <= fv <= 14.0:
            return val
    return None


def _extract_conditions(raw_lower: str) -> tuple[Optional[str], Optional[str]]:
    strong = None
    soft = None
    for name, pat in _COND_STRONG:
        if pat.search(raw_lower):
            strong = name
            break
    for name, pat in _COND_SOFT:
        if pat.search(raw_lower):
            soft = name
            break
    return strong, soft


def extract_attributes(raw_title: str, normalized_title: str, canonical_key: str) -> Attributes:
    raw_lower = (raw_title or "").strip().lower()
    canon = (canonical_key or normalized_title or "").strip().lower()
    tokens = tuple(t for t in canon.split() if t)

    brand = _pick_brand(tokens)
    family = _pick_family(tokens)
    generation = _extract_generation(canon)
    size_in = _extract_size_in(raw_lower) or _extract_size_in(canon)

    storage_gb, storage_token = _extract_storage(canon)
    connectivity = _extract_connectivity(canon)
    unlocked = bool(_UNLOCKED_RE.search(canon) or _UNLOCKED_RE.search(raw_lower))
    cond_strong, cond_soft = _extract_conditions(raw_lower)

    mt = [t for t in tokens if t not in _BRANDS]
    model_tokens = tuple(mt[:10])

    return Attributes(
        brand=brand,
        family=family,
        model_tokens=model_tokens,
        generation=generation,
        size_in=size_in,
        storage_gb=storage_gb,
        storage_token=storage_token,
        connectivity=connectivity,
        unlocked=unlocked,
        condition_strong=cond_strong,
        condition_soft=cond_soft,
    )


def is_storage_relevant_family(family: Optional[str]) -> bool:
    return bool(family) and family in _STORAGE_RELEVANT_FAMILIES


def is_tablet_family(family: Optional[str]) -> bool:
    return bool(family) and family in _TABLET_FAMILIES


def is_phone_family(family: Optional[str]) -> bool:
    return bool(family) and family in _PHONE_FAMILIES