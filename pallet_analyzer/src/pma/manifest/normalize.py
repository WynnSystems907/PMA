from __future__ import annotations

import re
from typing import Optional, Tuple

from pma.manifest.models import NormalizedTitle


_WS_RE = re.compile(r"\s+")
_PUNCT_TO_SPACE_RE = re.compile(r"[^a-z0-9]+")
_CURRENCY_RE = re.compile(r"[$€£]")
_NON_PRODUCT_PATTERNS = [
    re.compile(r"^(sub\s*total|subtotal|total|grand\s*total)$"),
    re.compile(r"^(tax|shipping|handling|fees?|discount|refund)$"),
    re.compile(r"^(notes?|memo|invoice|balance|amount\s*due)$"),
]

# Conservative noise tokens (remove only when they appear as whole words/phrases).
_NOISE_PHRASES = [
    "brand new",
    "factory sealed",
    "open box",
    "open-box",
    "new",
    "sealed",
    "oem",
    "genuine",
    "authentic",
    "misc",
    "assorted",
    "various",
]

_BUNDLE_PATTERNS = [
    re.compile(r"\blot of\s+(\d+)\b"),
    re.compile(r"\bset of\s+(\d+)\b"),
    re.compile(r"\bpack of\s+(\d+)\b"),
    re.compile(r"\b(\d+)\s*pack\b"),
    re.compile(r"\bbundle\b"),
    re.compile(r"\bassorted\b"),
    re.compile(r"\bvariety\b"),
    re.compile(r"\bmixed\b"),
]


def _collapse_ws(s: str) -> str:
    return _WS_RE.sub(" ", s).strip()


def _remove_noise_tokens(s: str) -> Tuple[str, Tuple[str, ...]]:
    lowered = s
    removed = []
    for phrase in _NOISE_PHRASES:
        before = lowered
        lowered = re.sub(rf"(?<![a-z0-9]){re.escape(phrase)}(?![a-z0-9])", " ", lowered)
        if lowered != before:
            removed.append(f"removed_noise:{phrase}")
    return _collapse_ws(lowered), tuple(removed)


def _detect_bundle(s: str) -> tuple[bool, Optional[int], Tuple[str, ...]]:
    flags = []
    qty_hint = None
    is_bundle = False
    for pat in _BUNDLE_PATTERNS:
        m = pat.search(s)
        if m:
            is_bundle = True
            flags.append(f"bundle_match:{pat.pattern}")
            if m.lastindex and m.group(1).isdigit():
                n = int(m.group(1))
                if n >= 2:
                    qty_hint = n
    return is_bundle, qty_hint, tuple(flags)


def _detect_non_product(s: str) -> tuple[bool, Tuple[str, ...]]:
    flags = []
    for pat in _NON_PRODUCT_PATTERNS:
        if pat.search(s):
            flags.append(f"non_product_match:{pat.pattern}")
            return True, tuple(flags)
    return False, tuple(flags)


def normalize_title(raw_title: str) -> NormalizedTitle:
    raw = (raw_title or "").strip()
    low = _collapse_ws(raw.lower())

    is_non_product, np_flags = _detect_non_product(low)
    is_bundle, bundle_qty_hint, b_flags = _detect_bundle(low)

    low = _CURRENCY_RE.sub(" ", low)
    low = _collapse_ws(low)

    cleaned, noise_flags = _remove_noise_tokens(low)

    canonical = _PUNCT_TO_SPACE_RE.sub(" ", cleaned)
    canonical = _collapse_ws(canonical)
    if not canonical:
        canonical = "unknown-item"

    flags = tuple([*np_flags, *b_flags, *noise_flags])
    return NormalizedTitle(
        raw_title=raw,
        normalized_title=cleaned,
        canonical_key=canonical,
        is_bundle=is_bundle,
        is_non_product=is_non_product,
        bundle_qty_hint=bundle_qty_hint,
        flags=flags,
    )