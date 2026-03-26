from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional, Tuple

_STORAGE_RE = re.compile(r"\b(\d{1,4})\s*(gb|tb)\b")
_WIFI_RE = re.compile(r"\bwifi\b|\bwi[\s-]?fi\b")
_CELL_RE = re.compile(r"\bcellular\b|\blte\b|\b4g\b|\b5g\b")
_UNLOCKED_RE = re.compile(r"\bunlocked\b")

_BUNDLE_PATS = [
    re.compile(r"\blot\b"),
    re.compile(r"\bbundle\b"),
    re.compile(r"\bassorted\b|\bvariety\b|\bmixed\b"),
    re.compile(r"\bset of\s+(\d+)\b"),
    re.compile(r"\bpack of\s+(\d+)\b"),
    re.compile(r"\blot of\s+(\d+)\b"),
    re.compile(r"\bqty[:\s]*([0-9]+)\b"),
    re.compile(r"\b([0-9]+)\s*x\b"),
    re.compile(r"\bw/\b|\bwith\b"),
]

_ACCESSORY_WORDS = re.compile(
    r"\b(case|otterbox|keyboard|charger|cable|screen protector|folio|cover|stand|dock)\b"
)
_DEVICE_WORDS = re.compile(r"\b(iphone|ipad|galaxy|pixel|surface|tablet|phone)\b")

_PARTS_PAT = re.compile(
    r"\b(read|for\s*parts|parts\s*only|broken|cracked|icloud locked|mdm|activation lock|not working|as is)\b"
)
_COND_REFURB = re.compile(r"\b(refurb|refurbished|renewed)\b")
_COND_NEW = re.compile(r"\b(brand\s*new|new|sealed|factory\s*sealed)\b")
_COND_OPEN_BOX = re.compile(r"\b(open\s*box|open-box)\b")
_COND_USED = re.compile(r"\b(used|pre[-\s]?owned)\b")


@dataclass(frozen=True, slots=True)
class ParsedCompTitle:
    storage_gb: Optional[int]
    storage_token: Optional[str]
    connectivity: Optional[str]
    unlocked: bool
    condition_bucket: str  # for_parts|refurbished|new|open_box|used|unknown
    is_bundle: bool
    is_noisy: bool
    bundle_qty_hint: Optional[int]
    flags: Tuple[str, ...] = ()


def _extract_storage(s: str) -> tuple[Optional[int], Optional[str]]:
    m = _STORAGE_RE.search(s)
    if not m:
        return None, None
    num = int(m.group(1))
    unit = m.group(2)
    if unit == "tb":
        return num * 1024, f"{num}tb"
    return num, f"{num}gb"


def _extract_connectivity(s: str) -> Optional[str]:
    wifi = bool(_WIFI_RE.search(s))
    cell = bool(_CELL_RE.search(s))
    if wifi and not cell:
        return "wifi"
    if cell and not wifi:
        return "cellular"
    if wifi and cell:
        return "cellular"
    return None


def _extract_bundle(s: str) -> tuple[bool, Optional[int], Tuple[str, ...]]:
    is_bundle = False
    qty = None
    flags = []
    for pat in _BUNDLE_PATS:
        m = pat.search(s)
        if not m:
            continue
        is_bundle = True
        flags.append(f"bundle:{pat.pattern}")
        if m.lastindex and m.group(1) and m.group(1).isdigit():
            n = int(m.group(1))
            if n >= 2:
                qty = n
    return is_bundle, qty, tuple(flags)


def _extract_condition(s: str) -> tuple[str, Tuple[str, ...]]:
    flags = []
    if _PARTS_PAT.search(s):
        flags.append("cond:for_parts")
        return "for_parts", tuple(flags)
    if _COND_REFURB.search(s):
        flags.append("cond:refurbished")
        return "refurbished", tuple(flags)
    if _COND_NEW.search(s):
        flags.append("cond:new")
        return "new", tuple(flags)
    if _COND_OPEN_BOX.search(s):
        flags.append("cond:open_box")
        return "open_box", tuple(flags)
    if _COND_USED.search(s):
        flags.append("cond:used")
        return "used", tuple(flags)
    return "unknown", tuple(flags)


def _is_accessory_only(s: str) -> bool:
    has_accessory = bool(_ACCESSORY_WORDS.search(s))
    has_device = bool(_DEVICE_WORDS.search(s))
    return has_accessory and not has_device


def parse_comp_title(title: str) -> ParsedCompTitle:
    s = (title or "").strip().lower()
    flags = []

    storage_gb, storage_tok = _extract_storage(s)
    if storage_gb:
        flags.append(f"storage:{storage_tok}")

    conn = _extract_connectivity(s)
    if conn:
        flags.append(f"conn:{conn}")

    unlocked = bool(_UNLOCKED_RE.search(s))
    if unlocked:
        flags.append("unlocked:true")

    cond, cond_flags = _extract_condition(s)
    flags.extend(cond_flags)

    is_bundle, bundle_qty_hint, bundle_flags = _extract_bundle(s)
    flags.extend(bundle_flags)

    accessory_only = _is_accessory_only(s)
    is_noisy = accessory_only or cond == "for_parts"
    if accessory_only:
        flags.append("noisy:accessory_only")
    if cond == "for_parts":
        flags.append("noisy:for_parts")

    return ParsedCompTitle(
        storage_gb=storage_gb,
        storage_token=storage_tok,
        connectivity=conn,
        unlocked=unlocked,
        condition_bucket=cond,
        is_bundle=is_bundle,
        is_noisy=is_noisy,
        bundle_qty_hint=bundle_qty_hint,
        flags=tuple(flags),
    )

