from __future__ import annotations

import csv
import io
import re
from pathlib import Path
from typing import Dict, List, Optional

from pma.manifest.models import ColumnMapping, Manifest, ManifestLine, RowError
from pma.manifest.normalize import normalize_title


def _norm_header(h: str) -> str:
    h = (h or "").strip().lower()
    h = re.sub(r"[^a-z0-9]+", " ", h)
    return " ".join(h.split())


_TITLE_SYNONYMS = {
    "title",
    "item",
    "description",
    "item description",
    "product",
    "product name",
    "name",
    "item name",
    "sku description",
    "details",
}
_QTY_SYNONYMS = {"qty", "quantity", "count", "units", "unit", "q ty", "q t y"}
_UNIT_COST_SYNONYMS = {"unit cost", "cost", "unit price", "price", "unitprice", "each", "per unit", "price each"}
_LINE_TOTAL_SYNONYMS = {
    "line total",
    "extended",
    "amount",
    "total",
    "ext cost",
    "extended cost",
    "line amount",
}


def detect_column_mapping(headers: List[str]) -> ColumnMapping:
    cleaned = [h for h in headers if (h or "").strip()]
    if not cleaned:
        return ColumnMapping(title_col="title", confidence=0.0, evidence=("no_headers",))

    # Keep first occurrence for deterministic behavior.
    norm_to_orig: Dict[str, str] = {}
    for h in cleaned:
        nh = _norm_header(h)
        if nh and nh not in norm_to_orig:
            norm_to_orig[nh] = h

    title_col = None
    qty_col = None
    unit_cost_col = None
    line_total_col = None
    evidence: List[str] = []

    for nh, orig in norm_to_orig.items():
        if nh in _TITLE_SYNONYMS:
            title_col = orig
            evidence.append(f"title:{orig}")
            break

    if title_col is None:
        for nh, orig in norm_to_orig.items():
            if "description" in nh or nh.endswith("name"):
                title_col = orig
                evidence.append(f"title_fallback:{orig}")
                break

    for nh, orig in norm_to_orig.items():
        if nh in _QTY_SYNONYMS or nh.endswith("qty") or nh.endswith("quantity"):
            qty_col = orig
            evidence.append(f"qty:{orig}")
            break

    for nh, orig in norm_to_orig.items():
        if nh in _UNIT_COST_SYNONYMS or ("unit" in nh and "cost" in nh) or ("unit" in nh and "price" in nh):
            unit_cost_col = orig
            evidence.append(f"unit_cost:{orig}")
            break

    for nh, orig in norm_to_orig.items():
        if nh in _LINE_TOTAL_SYNONYMS or ("line" in nh and "total" in nh) or nh.startswith("extended"):
            line_total_col = orig
            evidence.append(f"line_total:{orig}")
            break

    if title_col is None:
        title_col = cleaned[0]
        evidence.append(f"title_last_resort:{cleaned[0]}")

    evidence_text = " ".join(evidence)
    conf = 0.3
    conf += 0.3 if "title:" in evidence_text else 0.1
    conf += 0.15 if qty_col else 0.0
    conf += 0.15 if (unit_cost_col or line_total_col) else 0.0
    conf = min(1.0, conf)

    return ColumnMapping(
        title_col=title_col,
        qty_col=qty_col,
        unit_cost_col=unit_cost_col,
        line_total_col=line_total_col,
        confidence=conf,
        evidence=tuple(evidence),
    )


def _parse_int_like(x: Optional[str], default: int = 1) -> int:
    if x is None:
        return default
    s = str(x).strip().lower()
    if not s:
        return default

    # Handle float-like quantities first (e.g. 2.0).
    m_float = re.search(r"-?\d+(?:\.\d+)?", s)
    if m_float:
        try:
            vf = float(m_float.group(0))
            vi = int(vf)
            return vi if vi >= 1 else default
        except Exception:
            pass

    m_int = re.search(r"(\d+)", s)
    if not m_int:
        return default
    try:
        v = int(m_int.group(1))
        return v if v >= 1 else default
    except Exception:
        return default


def _parse_money(x: Optional[str]) -> Optional[float]:
    if x is None:
        return None
    s = str(x).strip()
    if not s:
        return None

    s = re.sub(r"[$€£,]", "", s)
    neg = False
    if s.startswith("(") and s.endswith(")"):
        neg = True
        s = s[1:-1]
    try:
        v = float(s)
        if neg:
            v = -v
        return v
    except Exception:
        return None


def parse_manifest_csv(path: str | Path) -> Manifest:
    p = Path(path)
    data = p.read_bytes()
    return parse_manifest_csv_bytes(data, filename=p.name)


def parse_manifest_csv_bytes(data: bytes, *, filename: str = "uploaded.csv") -> Manifest:
    text = data.decode("utf-8", errors="replace")

    sample = text[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample)
    except Exception:
        dialect = csv.excel

    buf = io.StringIO(text)
    reader = csv.reader(buf, dialect)
    rows = list(reader)

    if not rows:
        mapping = ColumnMapping(title_col="title", confidence=0.0, evidence=("empty_csv",))
        return Manifest(filename=filename, mapping=mapping, lines=(), row_errors=(), detected_headers=())

    header_row_idx = None
    headers: List[str] = []
    for i, row in enumerate(rows):
        if any((c or "").strip() for c in row):
            header_row_idx = i
            headers = [c.strip() for c in row]
            break

    if header_row_idx is None:
        mapping = ColumnMapping(title_col="title", confidence=0.0, evidence=("no_header_found",))
        return Manifest(filename=filename, mapping=mapping, lines=(), row_errors=(), detected_headers=())

    mapping = detect_column_mapping(headers)

    buf2 = io.StringIO(text)
    for _ in range(header_row_idx):
        buf2.readline()

    dict_reader = csv.DictReader(buf2, fieldnames=headers, dialect=dialect)
    next(dict_reader, None)

    lines: List[ManifestLine] = []
    errors: List[RowError] = []

    row_index_1_based = 0
    for row in dict_reader:
        row_index_1_based += 1
        try:
            raw_title = (row.get(mapping.title_col) or "").strip()
            if not raw_title:
                continue

            nt = normalize_title(raw_title)

            qty = _parse_int_like(row.get(mapping.qty_col) if mapping.qty_col else None, default=1)

            unit_cost = _parse_money(row.get(mapping.unit_cost_col)) if mapping.unit_cost_col else None
            line_total = _parse_money(row.get(mapping.line_total_col)) if mapping.line_total_col else None

            if unit_cost is None and line_total is not None and qty > 0:
                unit_cost = line_total / float(qty)

            flags = list(nt.flags)
            if nt.bundle_qty_hint is not None:
                flags.append(f"bundle_qty_hint:{nt.bundle_qty_hint}")

            lines.append(
                ManifestLine(
                    row_index=row_index_1_based,
                    raw_title=nt.raw_title,
                    normalized_title=nt.normalized_title,
                    canonical_key=nt.canonical_key,
                    qty=qty,
                    unit_cost=unit_cost,
                    line_total=line_total,
                    is_bundle=nt.is_bundle,
                    is_non_product=nt.is_non_product,
                    flags=tuple(flags),
                )
            )
        except Exception as e:
            errors.append(
                RowError(
                    row_index=row_index_1_based,
                    message=f"{type(e).__name__}:{e}",
                    raw_row={k: (v or "") for k, v in (row or {}).items()},
                )
            )
            continue

    return Manifest(
        filename=filename,
        mapping=mapping,
        lines=tuple(lines),
        row_errors=tuple(errors),
        detected_headers=tuple(headers),
    )