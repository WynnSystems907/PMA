from __future__ import annotations

import re
from typing import List

from pma.manifest.models import ManifestLine
from pma.matching.attributes import extract_attributes


_WS_RE = re.compile(r"\s+")
_STORAGE_RE = re.compile(r"\b(\d{1,4})(gb|tb)\b")
_CONNECT_RE = re.compile(r"\bwifi\b|\bwi[\s-]?fi\b|\bcellular\b|\blte\b|\b4g\b|\b5g\b")
_UNLOCKED_RE = re.compile(r"\bunlocked\b")

# Tokens that often appear but should not define identity by themselves.
_GENERIC_STOP = {
    "gen",
    "generation",
    "wifi",
    "cellular",
    "lte",
    "4g",
    "5g",
    "unlocked",
    "new",
    "sealed",
    "open",
    "box",
    "openbox",
    "open-box",
    "refurb",
    "refurbished",
    "renewed",
    "used",
    "preowned",
    "pre-owned",
    "for",
    "parts",
    "broken",
    "working",
    "not",
    "lot",
    "bundle",
    "set",
    "pack",
    "assorted",
    "variety",
    "mixed",
    "inch",
    "inches",
    "in",
}


def _collapse_ws(s: str) -> str:
    return _WS_RE.sub(" ", (s or "").strip())


def _norm_gen(g: str | None) -> str | None:
    if not g:
        return None
    m = re.search(r"(\d{1,2})", g)
    if not m:
        return None
    return f"gen{m.group(1)}"


def _norm_size(size_in: str | None) -> str | None:
    if not size_in:
        return None
    s = size_in.strip().lower().replace('"', "")
    return f"{s}in"


def _explicit_storage_token(text: str) -> str | None:
    m = _STORAGE_RE.search(text)
    if not m:
        return None
    num = int(m.group(1))
    unit = m.group(2)
    if unit == "tb":
        return f"{num}tb"
    return f"{num}gb"


def _explicit_connectivity(text: str) -> str | None:
    m = _CONNECT_RE.search(text)
    if not m:
        return None
    tok = m.group(0).replace("wi fi", "wifi").replace("wi-fi", "wifi")
    if "wifi" in tok:
        return "wifi"
    return "cellular"


def _is_ordinal_token(t: str) -> bool:
    return bool(re.fullmatch(r"\d{1,2}(st|nd|rd|th)", t))


def _is_numericish_token(t: str) -> bool:
    return bool(re.fullmatch(r"\d+(?:\.\d+)?", t))


def canonical_key_for_text(raw_title: str, normalized_title: str, canonical_key: str) -> str:
    """
    Build a stable identity signature for resolution memory.

    Strategy (v1):
    - Start from extracted attributes: brand, family, generation, size, model tokens.
    - Include storage/connectivity only if explicitly present in the line text.
    - Include strong condition only if explicitly present.
    - Deterministic: lowercase, collapse whitespace, 'v1:' prefix.
    """
    raw_low = _collapse_ws(raw_title).lower()
    canon_low = _collapse_ws(canonical_key or normalized_title).lower()

    attrs = extract_attributes(raw_title=raw_title, normalized_title=normalized_title, canonical_key=canonical_key)

    parts: List[str] = []
    seen = set()

    def add(tok: str | None) -> None:
        if not tok:
            return
        t = tok.strip().lower()
        if not t:
            return
        if t in seen:
            return
        parts.append(t)
        seen.add(t)

    add(attrs.brand)
    add(attrs.family)
    add(_norm_gen(attrs.generation))
    add(_norm_size(attrs.size_in))

    for t in attrs.model_tokens:
        tt = t.strip().lower()
        if not tt or tt in _GENERIC_STOP:
            continue
        if tt == attrs.brand or tt == attrs.family:
            continue
        if _is_ordinal_token(tt) or _is_numericish_token(tt):
            continue
        if re.fullmatch(r"\d+(gb|tb)", tt):
            continue
        if re.fullmatch(r"\d+(?:\.\d+)?in", tt):
            continue
        add(tt)
        if len(parts) >= 8:
            break

    storage_tok = _explicit_storage_token(canon_low) or _explicit_storage_token(raw_low)
    add(storage_tok)

    conn_tok = _explicit_connectivity(canon_low) or _explicit_connectivity(raw_low)
    add(conn_tok)

    if _UNLOCKED_RE.search(canon_low) or _UNLOCKED_RE.search(raw_low):
        add("unlocked")

    if attrs.condition_strong:
        add(attrs.condition_strong)

    if len(parts) < 3:
        for t in canon_low.split():
            if t in _GENERIC_STOP:
                continue
            if _STORAGE_RE.match(t):
                continue
            if _CONNECT_RE.match(t):
                continue
            if _is_numericish_token(t):
                continue
            add(t)
            if len(parts) >= 5:
                break

    sig = _collapse_ws(" ".join(parts)).lower()
    if not sig:
        sig = "unknown-item"
    return f"v1:{sig}"


def canonical_key_for_line(line: ManifestLine) -> str:
    return canonical_key_for_text(line.raw_title, line.normalized_title, line.canonical_key)