from __future__ import annotations

import logging
import os
import time
import json
import hashlib
from typing import Any, Dict, List, Optional, Tuple

from fastapi import FastAPI, File, Header, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from pma.admin.debug_bundle import build_debug_bundle_bytes
from pma.admin.metrics import build_admin_metrics, build_guardrails_snapshot
from pma.audit.store import AuditStore
from pma.auth.store import UserStore
from pma.auth.tokens import sign_token, verify_token
from pma.billing.stripe_service import (
    apply_webhook_event as apply_stripe_webhook_event,
    create_checkout_session as create_stripe_checkout_session,
    create_or_get_customer as create_or_get_stripe_customer,
    create_portal_session as create_stripe_portal_session,
    parse_webhook_event as parse_stripe_webhook_event,
)
from pma.comps.scout_ebay_adapter import ScoutEbayCompsAdapter
from pma.comps.request_log import CompsRequestLog
from pma.domain.models import CompExample
from pma.db.app_db import connect, init_db
from pma.domain.models import CompStats, VariantCandidate
from pma.entitlements import PlanEntitlements, get_entitlements
from pma.export.export_csv import export_run_csv
from pma.export.export_pdf import export_run_pdf
from pma.integrations.facade import PMAIntegrationFacade
from pma.manifest.models import ManifestLine
from pma.manifest.parser import parse_manifest_csv_bytes
from pma.pricing.max_bid import BidPolicy
from pma.pricing.profit import ProfitConfig
from pma.pricing.allocation import AllocationInput, allocate_all_in_cost, compute_all_in_cost
from pma.resolution.canonical_key import canonical_key_for_line
from pma.resolution.store import ResolutionStore
from pma.api.pipeline import build_variant_cards_for_line, compute_decision_report
from pma.runs.autopick import autopick_lines_for_run, memory_safe_to_apply, normalize_auto_pick_mode, truncate_product_lines
from pma.runs.serializers import line_row_to_dto, mapping_to_dict, summarize_lines, variant_candidates_to_dtos
from pma.runs.store import RunsStore
from pma.schemas.assumptions import AssumptionsV1
from pma.share.store import ShareStore
from fastapi.responses import PlainTextResponse, Response
from web_api.middleware.logging import StructuredLoggingMiddleware
from web_api.middleware.request_id import RequestIdMiddleware
from web_api.routes.admin_diag import build_admin_diag_router
from web_api.routes.health import build_health_router
from web_api.settings import load_settings


settings = load_settings()
logging.basicConfig(level=os.getenv("PMA_LOG_LEVEL", "INFO"))

app = FastAPI(title=settings.app_name, version=settings.app_version)

DB_PATH = settings.db_path
APP_SECRET = settings.app_secret
PUBLIC_BASE_URL = settings.public_base_url
PRICE_ID_PRO = settings.stripe_price_id_pro
WEBHOOK_SECRET = settings.stripe_webhook_secret
BILLING_ENABLED = settings.billing_enabled
STRIPE_SECRET_KEY = settings.stripe_secret_key
MAX_FREE_LINES = settings.max_free_lines
FREE_PREVIEW_LINES = settings.free_preview_lines
WEB_ORIGINS = settings.web_origins
ENABLE_ADMIN = settings.enable_admin
ADMIN_EMAILS = set(settings.admin_emails)

app.add_middleware(
    CORSMiddleware,
    allow_origins=WEB_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["Authorization", "Content-Type", "Accept"],
)
app.add_middleware(RequestIdMiddleware)
app.add_middleware(StructuredLoggingMiddleware, token_verifier=verify_token, token_secret=APP_SECRET)

init_db(DB_PATH)
user_store = UserStore(DB_PATH)
audit_store = AuditStore(DB_PATH)
integration_facade = PMAIntegrationFacade()
runs_store = RunsStore(DB_PATH)
comps_adapter = ScoutEbayCompsAdapter()
share_store = ShareStore(DB_PATH)
resolution_store = ResolutionStore(DB_PATH)
comps_request_log = CompsRequestLog(comps_adapter.db_path)
app.include_router(build_health_router(db_path=DB_PATH, cache_dir=settings.cache_dir))
app.include_router(
    build_admin_diag_router(
        auth_admin=lambda auth: _auth_admin(auth),
        app_db_path=DB_PATH,
        comps_db_path=comps_adapter.db_path,
        cache_dir=settings.cache_dir,
        app_version=settings.app_version,
        build_ref=settings.build_ref,
    )
)


class RegisterIn(BaseModel):
    email: str
    password: str


class LoginIn(BaseModel):
    email: str
    password: str


class ScoutComputeReportIn(BaseModel):
    manifest_filename: Optional[str] = None
    assumptions: Dict[str, Any] = Field(default_factory=dict)
    lines: List[Dict[str, Any]] = Field(default_factory=list)
    resolved_map: Dict[str, Dict[str, Any]] = Field(default_factory=dict)
    variants_used: Dict[str, Dict[str, Any]] = Field(default_factory=dict)


class CreateRunIn(BaseModel):
    assumptions: Dict[str, Any] = Field(default_factory=dict)
    auto_pick_mode: str = "standard"
    manifest_filename: Optional[str] = None


class PatchRunLineIn(BaseModel):
    variant_key: Optional[str] = None
    pricing_mode: Optional[str] = None
    custom_price: Optional[float] = None
    condition_override: Optional[str] = None
    clear_selection: bool = False
    save_for_future: bool = False
    confirm_suggested: bool = False


class BatchPatchItemIn(PatchRunLineIn):
    line_id: str


class BatchPatchIn(BaseModel):
    updates: List[BatchPatchItemIn] = Field(default_factory=list)


class RunLineVariantsIn(BaseModel):
    max_variants: int = 6
    max_examples: int = 5
    refresh: bool = False


class MemoryResolutionIn(BaseModel):
    canonical_key: str
    chosen_variant_key: str
    pricing_mode: str
    custom_price: Optional[float] = None
    condition_override: Optional[str] = None
    behavior: str = "SUGGEST"
    note: Optional[str] = None


class ApplyMemoryIn(BaseModel):
    apply_to_all_lines: bool = True


class PatchSettingsIn(BaseModel):
    memory_mode: Optional[str] = None
    memory_confidence_threshold: Optional[float] = None


class PatchRunIn(BaseModel):
    name: Optional[str] = None
    current_bid: Optional[float] = None
    buyers_premium_pct: Optional[float] = None
    buyers_premium_fixed: Optional[float] = None
    inbound_freight: Optional[float] = None
    tax_fees: Optional[float] = None
    allocation_method: Optional[str] = None


class BulkFillUnitCostFilterIn(BaseModel):
    only_statuses: Optional[List[str]] = None
    only_product_rows: bool = True


class BulkFillUnitCostIn(BaseModel):
    mode: str = "all_missing"
    value: float
    filter: Optional[BulkFillUnitCostFilterIn] = None


def _auth_user(authorization: Optional[str], *, request: Optional[Request] = None) -> dict:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="missing bearer token")
    token = authorization.split(" ", 1)[1].strip()
    payload = verify_token(token, APP_SECRET)
    if not payload:
        raise HTTPException(status_code=401, detail="invalid token")
    if request is not None:
        request.state.user_id = str(payload.get("user_id") or "")
    return payload


def _auth_db_user(authorization: Optional[str], *, request: Optional[Request] = None) -> Dict[str, Any]:
    p = _auth_user(authorization, request=request)
    uid = str(p.get("user_id") or "")
    u = user_store.get_user_by_id(uid)
    if not u:
        raise HTTPException(status_code=401, detail="user_not_found")
    if request is not None:
        request.state.user_id = str(u.get("id") or uid)
    return u


def _auth_admin(authorization: Optional[str]) -> Dict[str, Any]:
    if not ENABLE_ADMIN:
        raise HTTPException(status_code=404, detail="not_found")
    u = _auth_db_user(authorization)
    email = str(u.get("email") or "").strip().lower()
    plan = str(u.get("plan") or "FREE").strip().upper()
    if plan != "PRO":
        raise HTTPException(status_code=403, detail="admin_requires_pro")
    if email not in ADMIN_EMAILS:
        raise HTTPException(status_code=404, detail="not_found")
    return u


def _effective_entitlements(plan: str) -> PlanEntitlements:
    ent = get_entitlements(plan)
    if ent.plan == "FREE":
        return PlanEntitlements(
            plan=ent.plan,
            max_lines=MAX_FREE_LINES,
            can_save_resolutions=ent.can_save_resolutions,
            can_export_pdf=ent.can_export_pdf,
            can_export_csv=ent.can_export_csv,
            can_share_full=ent.can_share_full,
            can_share_preview=ent.can_share_preview,
            watermark=ent.watermark,
            max_history=ent.max_history,
            share_ttl_days=ent.share_ttl_days,
        )
    return ent


def _line_from_dict(d: Dict[str, Any], idx: int) -> Optional[ManifestLine]:
    try:
        row_index = int(d.get("row_index", idx + 1))
        raw_title = str(d.get("raw_title", "")).strip()
        normalized_title = str(d.get("normalized_title", raw_title.lower())).strip()
        canonical_key = str(d.get("canonical_key", "")).strip()
        qty = int(d.get("qty", 1))
        if row_index < 1 or qty < 1 or not raw_title or not canonical_key:
            return None
        unit_cost = d.get("unit_cost", None)
        line_total = d.get("line_total", None)
        unit_cost = (None if unit_cost is None else float(unit_cost))
        line_total = (None if line_total is None else float(line_total))
        return ManifestLine(
            row_index=row_index,
            raw_title=raw_title,
            normalized_title=normalized_title,
            canonical_key=canonical_key,
            qty=qty,
            unit_cost=unit_cost,
            line_total=line_total,
            is_bundle=bool(d.get("is_bundle", False)),
            is_non_product=bool(d.get("is_non_product", False)),
            flags=tuple(d.get("flags", ()) or ()),
        )
    except Exception:
        return None


def _variant_from_dict(vk: str, d: Dict[str, Any]) -> Optional[VariantCandidate]:
    try:
        stats_d = d.get("stats") or {}
        stats = CompStats(
            median=(None if stats_d.get("median") is None else float(stats_d.get("median"))),
            p25=(None if stats_d.get("p25") is None else float(stats_d.get("p25"))),
            p75=(None if stats_d.get("p75") is None else float(stats_d.get("p75"))),
            n=int(stats_d.get("n", 0)),
            examples=(),
        )
        confidence = float(d.get("confidence", 0.5))
        if confidence < 0.0:
            confidence = 0.0
        if confidence > 1.0:
            confidence = 1.0
        label = str(d.get("label") or vk or "variant")
        return VariantCandidate(
            variant_key=str(d.get("variant_key") or vk),
            label=label,
            confidence=confidence,
            stats=stats,
            reason=str(d.get("reason") or "from integration payload"),
        )
    except Exception:
        return None


def _canonicalize_manifest_lines(lines: List[ManifestLine]) -> List[ManifestLine]:
    out: List[ManifestLine] = []
    for line in lines:
        ck = canonical_key_for_line(line)
        out.append(
            ManifestLine(
                row_index=line.row_index,
                raw_title=line.raw_title,
                normalized_title=line.normalized_title,
                canonical_key=ck,
                qty=line.qty,
                unit_cost=line.unit_cost,
                line_total=line.line_total,
                is_bundle=line.is_bundle,
                is_non_product=line.is_non_product,
                flags=line.flags,
            )
        )
    return out


def _manifest_line_from_row(row: Dict[str, Any]) -> ManifestLine:
    return ManifestLine(
        row_index=int(row["row_index"]),
        raw_title=str(row["raw_title"]),
        normalized_title=str(row.get("normalized_title") or str(row["raw_title"]).lower()),
        canonical_key=str(row["canonical_key"]),
        qty=int(row["qty"]),
        unit_cost=row.get("unit_cost"),
        line_total=row.get("line_total"),
        is_bundle=bool(row.get("is_bundle", False)),
        is_non_product=bool(row.get("is_non_product", False)),
        flags=tuple(row.get("flags", ()) or ()),
    )


def _normalize_condition_override(raw: Optional[str]) -> Optional[str]:
    if raw is None:
        return None
    s = str(raw).strip().lower()
    allowed = {"new", "used", "refurbished", "for_parts", "unknown"}
    return s if s in allowed else None


def _compute_price_from_mode(stats_summary: Dict[str, Any], pricing_mode: str, custom_price: Optional[float]) -> Optional[float]:
    pm = (pricing_mode or "median").strip().lower()
    if pm == "custom":
        if custom_price is None:
            return None
        try:
            v = float(custom_price)
            return v if v > 0 else None
        except Exception:
            return None
    median = stats_summary.get("median")
    p25 = stats_summary.get("p25")
    if pm == "conservative":
        return p25 if p25 is not None else median
    return median


def _status_from_row_and_selection(row: Dict[str, Any], variant_key: Optional[str]) -> str:
    if bool(row.get("is_non_product")):
        return "NON_PRODUCT"
    if row.get("unit_cost") is None and row.get("line_total") is None:
        return "MISSING_COST"
    if not variant_key:
        return "NO_COMPS"
    return "USER"


def _memory_to_dto(item: Dict[str, Any]) -> Dict[str, Any]:
    meta = item.get("meta") if isinstance(item.get("meta"), dict) else {}
    return {
        "canonical_key": item.get("canonical_key"),
        "chosen_variant_key": item.get("chosen_variant_key"),
        "pricing_mode": item.get("pricing_mode"),
        "custom_price": item.get("custom_price"),
        "condition_override": item.get("condition_override", meta.get("condition_override")),
        "saved_at_utc": item.get("saved_at_utc", item.get("updated_at_utc")),
        "behavior": item.get("behavior", "SUGGEST"),
    }


def _norm_memory_mode(raw: Optional[str]) -> str:
    s = str(raw or "AUTO_WHEN_SAFE").strip().upper()
    return s if s in {"SUGGEST", "AUTO_WHEN_SAFE"} else "AUTO_WHEN_SAFE"


def _norm_memory_threshold(v: Optional[float]) -> float:
    try:
        x = float(v if v is not None else 0.85)
    except Exception:
        x = 0.85
    if x < 0.70:
        x = 0.70
    if x > 0.95:
        x = 0.95
    return x


def _get_user_settings(user_id: str) -> Dict[str, Any]:
    uid = str(user_id or "").strip()
    if not uid:
        return {"memory_mode": "AUTO_WHEN_SAFE", "memory_confidence_threshold": 0.85}
    con = connect(DB_PATH)
    try:
        cur = con.execute(
            "SELECT memory_mode, memory_confidence_threshold, updated_at_utc FROM user_settings WHERE user_id=?",
            (uid,),
        )
        row = cur.fetchone()
        if not row:
            return {"memory_mode": "AUTO_WHEN_SAFE", "memory_confidence_threshold": 0.85}
        return {
            "memory_mode": _norm_memory_mode(row[0]),
            "memory_confidence_threshold": _norm_memory_threshold(row[1]),
            "updated_at_utc": row[2],
        }
    finally:
        con.close()


def _set_user_settings(user_id: str, *, memory_mode: str, memory_confidence_threshold: float) -> Dict[str, Any]:
    uid = str(user_id or "").strip()
    from datetime import datetime, timezone

    now = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    mm = _norm_memory_mode(memory_mode)
    th = _norm_memory_threshold(memory_confidence_threshold)
    con = connect(DB_PATH)
    try:
        con.execute(
            """
            INSERT INTO user_settings(user_id, memory_mode, memory_confidence_threshold, updated_at_utc)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
              memory_mode=excluded.memory_mode,
              memory_confidence_threshold=excluded.memory_confidence_threshold,
              updated_at_utc=excluded.updated_at_utc
            """,
            (uid, mm, th, now),
        )
        con.commit()
    finally:
        con.close()
    return {"memory_mode": mm, "memory_confidence_threshold": th, "updated_at_utc": now}


def _comps_guardrails_snapshot(*, user_id: str) -> Dict[str, Any]:
    now = float(time.time())
    retry_after_seconds: Optional[float] = None
    rate_limited = False
    breaker_open = False
    con = connect(comps_adapter.db_path)
    try:
        cur = con.execute("SELECT opened_until_epoch FROM circuit_breakers WHERE name=?", (comps_adapter.breaker_name,))
        row = cur.fetchone()
        if row and row[0] is not None and float(row[0]) > now:
            breaker_open = True

        window_min = int(now // 60)
        retry_after = max(0.0, (window_min + 1) * 60 - now)
        cur2 = con.execute(
            """
            SELECT bucket_key, count
            FROM rate_limits
            WHERE window_minute=? AND bucket_key IN (?, ?)
            """,
            (window_min, "global", f"user:{user_id}"),
        )
        for bucket, count in cur2.fetchall():
            c = int(count or 0)
            if str(bucket) == "global" and c >= int(comps_adapter.global_rpm):
                rate_limited = True
            if str(bucket) == f"user:{user_id}" and c >= int(comps_adapter.user_rpm):
                rate_limited = True
        if rate_limited:
            retry_after_seconds = retry_after
    finally:
        con.close()
    return {
        "rate_limited": bool(rate_limited),
        "breaker_open": bool(breaker_open),
        "retry_after_seconds": retry_after_seconds,
    }


def _pick_from_memory(line: ManifestLine, mem: Dict[str, Any], *, applied: bool, reason: str) -> Dict[str, Any]:
    pricing_mode = str(mem.get("pricing_mode") or "median").strip().lower()
    if pricing_mode not in ("median", "conservative", "custom"):
        pricing_mode = "median"
    custom_price = mem.get("custom_price") if pricing_mode == "custom" else None
    if pricing_mode == "custom":
        try:
            cp = float(custom_price) if custom_price is not None else None
            custom_price = cp if cp is not None and cp > 0 else None
        except Exception:
            custom_price = None
    status = "MEMORY_APPLIED" if applied else "MEMORY_SUGGESTED"
    if line.unit_cost is None and line.line_total is None:
        status = "MISSING_COST"
    meta = mem.get("meta") if isinstance(mem.get("meta"), dict) else {}
    cond = meta.get("condition_override")
    return {
        "variant_key": mem.get("chosen_variant_key"),
        "pricing_mode": pricing_mode,
        "custom_price": custom_price,
        "status": status,
        "is_auto_picked": bool(applied),
        "source": "MEMORY",
        "memory_applied": bool(applied),
        "memory_reason": reason,
        "comps_price": None,
        "n_sold": None,
        "confidence": None,
        "condition_bucket": cond,
        "warnings": (["applied_saved_memory"] if applied else ["suggested_saved_memory"]),
        "debug_meta": {
            "selected_variant": mem.get("chosen_variant_key"),
            "selected_label": mem.get("chosen_variant_key"),
            "stats_summary": {},
            "memory_version": meta.get("memory_version", "v1"),
        },
    }


def _variant_from_row_selection(row: Dict[str, Any]) -> Optional[VariantCandidate]:
    sel = row.get("selection") or {}
    variant_key = sel.get("variant_key")
    if not variant_key:
        return None
    meta = sel.get("debug_meta") if isinstance(sel, dict) else {}
    if not isinstance(meta, dict):
        meta = {}
    stats = meta.get("stats_summary") if isinstance(meta.get("stats_summary"), dict) else {}
    try:
        comp_stats = CompStats(
            median=(None if stats.get("median") is None else float(stats.get("median"))),
            p25=(None if stats.get("p25") is None else float(stats.get("p25"))),
            p75=(None if stats.get("p75") is None else float(stats.get("p75"))),
            n=int(stats.get("n", 0)),
            examples=(CompExample(title="snapshot", price=float(stats.get("median") or 1.0), sold_date=None),)
            if stats.get("median") is not None and float(stats.get("median") or 0) > 0
            else (),
        )
        confidence = float(meta.get("confidence") if meta.get("confidence") is not None else 0.0)
        confidence = 0.0 if confidence < 0 else 1.0 if confidence > 1 else confidence
        label = str(meta.get("selected_label") or variant_key)
        return VariantCandidate(
            variant_key=str(variant_key),
            label=label,
            confidence=confidence,
            stats=comp_stats,
            reason="run_selection_snapshot",
        )
    except Exception:
        return None


def _build_report_for_run(
    rows: List[Dict[str, Any]],
    assumptions: Dict[str, Any],
    *,
    allow_partial: bool,
    run_bid: Optional[Dict[str, Any]] = None,
) -> Tuple[Dict[str, Any], Dict[str, int]]:
    lines = [_manifest_line_from_row(r) for r in rows]
    variants_by_key: Dict[str, VariantCandidate] = {}
    resolved_map: Dict[str, Dict[str, Any]] = {}
    resolved_count = 0
    total_product = 0

    for row in rows:
        if not bool(row.get("is_non_product")):
            total_product += 1
        sel = row.get("selection") or {}
        vk = sel.get("variant_key")
        src = str(sel.get("source") or "AUTO").upper()
        mem_applied = bool(sel.get("memory_applied", True))
        counts_as_resolved = bool(vk) and (src != "MEMORY" or mem_applied)
        if counts_as_resolved:
            resolved_count += 1
            resolved_map[str(row.get("canonical_key"))] = {
                "chosen_variant_key": vk,
                "pricing_mode": sel.get("pricing_mode") or "median",
                "custom_price": sel.get("custom_price"),
            }
            variant = _variant_from_row_selection(row)
            if variant is not None:
                variants_by_key[variant.variant_key] = variant

    current_bid = None if not run_bid else run_bid.get("current_bid")
    buyers_premium_pct = None if not run_bid else run_bid.get("buyers_premium_pct")
    buyers_premium_fixed = None if not run_bid else run_bid.get("buyers_premium_fixed")
    inbound_freight = None if not run_bid else run_bid.get("inbound_freight")
    tax_fees = None if not run_bid else run_bid.get("tax_fees")
    allocation_method = str((run_bid or {}).get("allocation_method") or "resale_weighted")
    all_in_cost = None if not run_bid else run_bid.get("all_in_cost")
    if all_in_cost is None:
        all_in_cost = compute_all_in_cost(
            current_bid=current_bid,
            buyers_premium_pct=buyers_premium_pct,
            buyers_premium_fixed=buyers_premium_fixed,
            inbound_freight=inbound_freight,
            tax_fees=tax_fees,
        )

    alloc_inputs: List[AllocationInput] = []
    for i, row in enumerate(rows):
        sel = row.get("selection") or {}
        meta = sel.get("debug_meta") if isinstance(sel, dict) else {}
        if not isinstance(meta, dict):
            meta = {}
        comps_price = meta.get("comps_price")
        if comps_price is None:
            stats_summary = meta.get("stats_summary") if isinstance(meta.get("stats_summary"), dict) else {}
            comps_price = _compute_price_from_mode(
                stats_summary,
                str(sel.get("pricing_mode") or "median"),
                sel.get("custom_price"),
            )
        alloc_inputs.append(
            AllocationInput(
                line_id=str(row.get("line_id") or f"line-{i}"),
                qty=int(row.get("qty") or 1),
                unit_cost=row.get("unit_cost"),
                expected_sale_price=(None if comps_price is None else float(comps_price)),
                is_product=not bool(row.get("is_non_product")),
            )
        )
    alloc = allocate_all_in_cost(lines=alloc_inputs, all_in_cost=all_in_cost, method=allocation_method)

    adjusted_lines: List[ManifestLine] = []
    for idx, line in enumerate(lines):
        line_id = str(rows[idx].get("line_id") or f"line-{idx}")
        allocated = alloc.per_line_unit_cost.get(line_id)
        unit_cost = line.unit_cost
        if (unit_cost is None or float(unit_cost) <= 0) and allocated is not None and allocated > 0:
            unit_cost = float(allocated)
        adjusted_lines.append(
            ManifestLine(
                row_index=line.row_index,
                raw_title=line.raw_title,
                normalized_title=line.normalized_title,
                canonical_key=line.canonical_key,
                qty=line.qty,
                unit_cost=unit_cost,
                line_total=line.line_total,
                is_bundle=line.is_bundle,
                is_non_product=line.is_non_product,
                flags=line.flags,
            )
        )

    a = AssumptionsV1.from_dict(assumptions or {})
    profit_cfg = a.to_profit_config()
    bid_policy = a.to_bid_policy()
    bid_policy = BidPolicy(
        min_profit_total=bid_policy.min_profit_total,
        min_roi_avg=bid_policy.min_roi_avg,
        min_roi_per_line=bid_policy.min_roi_per_line,
        min_pass_rate_lines=bid_policy.min_pass_rate_lines,
        allow_partial=bool(allow_partial),
    )
    report = compute_decision_report(adjusted_lines, resolved_map, variants_by_key, profit_config=profit_cfg, bid_policy=bid_policy)

    line_outcomes = []
    line_rows = []
    for i, outcome in enumerate(report.line_outcomes):
        line_id = rows[i]["line_id"] if i < len(rows) else None
        src = rows[i] if i < len(rows) else {}
        src_sel = src.get("selection") or {}
        src_meta = src_sel.get("debug_meta") if isinstance(src_sel, dict) else {}
        if not isinstance(src_meta, dict):
            src_meta = {}
        line_outcomes.append(
            {
                "line_id": line_id,
                "canonical_key": outcome.canonical_key,
                "title": outcome.title,
                "qty": outcome.qty,
                "expected_sale_price": outcome.expected_sale_price,
                "profit": outcome.profit_line,
                "roi": outcome.roi,
                "warnings": list(outcome.warnings or ()),
            }
        )
        line_rows.append(
            {
                "line_id": line_id,
                "order_index": int(src.get("order_index", i)),
                "title": outcome.title,
                "qty": outcome.qty,
                "unit_cost": src.get("unit_cost"),
                "expected_sale_price": outcome.expected_sale_price,
                "profit": outcome.profit_line,
                "roi": outcome.roi,
                "cost_basis": (
                    "manifest"
                    if src.get("unit_cost") is not None and float(src.get("unit_cost") or 0) > 0
                    else "allocated"
                    if str(src.get("line_id") or "") in alloc.per_line_unit_cost
                    else "none"
                ),
                "confidence": src_meta.get("confidence"),
                "n_sold": src_meta.get("n_sold"),
                "status": (
                    "MEMORY_APPLIED"
                    if str(src_sel.get("source") or "").upper() == "MEMORY" and bool(src_sel.get("memory_applied", True))
                    else "MEMORY_SUGGESTED"
                    if str(src_sel.get("source") or "").upper() == "MEMORY"
                    else (src_meta.get("status") or "NEEDS_REVIEW")
                ),
                "variant_label": src_meta.get("selected_label"),
            }
        )

    needs_review = 0
    missing_cost = 0
    for row in rows:
        sel = row.get("selection") or {}
        if str(sel.get("source") or "").upper() == "MEMORY" and not bool(sel.get("memory_applied", True)):
            needs_review += 1
        status = str((sel or {}).get("debug_meta", {}).get("status") or "")
        if status == "NEEDS_REVIEW":
            needs_review += 1
        if status == "MISSING_COST":
            missing_cost += 1

    reasons = list(report.reasons)
    if all_in_cost is not None and alloc.excluded_unresolved > 0:
        reasons.append("Unresolved lines were excluded from all-in allocation.")
    if all_in_cost is not None and alloc.warnings:
        reasons.extend(list(alloc.warnings))

    decision = report.decision
    if all_in_cost is not None and alloc.excluded_unresolved > 0 and not allow_partial:
        decision = "incomplete"
        reasons.append("Unresolved lines prevent full allocation at current bid.")

    max_bid = report.recommended_max_bid
    delta_vs_max_bid = None
    if all_in_cost is not None and max_bid is not None:
        try:
            delta_vs_max_bid = float(all_in_cost) - float(max_bid)
        except Exception:
            delta_vs_max_bid = None

    out = {
        "decision": decision,
        "recommended_max_bid": max_bid,
        "total_expected_profit": report.total_expected_profit,
        "avg_roi": report.avg_roi,
        "pass_rate": report.pass_rate,
        "reasons": reasons,
        "line_outcomes": line_outcomes,
        "line_rows": line_rows,
        "current_bid_summary": {
            "all_in_cost": all_in_cost,
            "current_bid": current_bid,
            "delta_vs_max_bid": delta_vs_max_bid,
            "profit_at_bid": report.total_expected_profit,
            "roi_at_bid": report.avg_roi,
        },
        "allocation_summary": {
            "method": allocation_method,
            "allocated_lines": int(alloc.allocated_lines),
            "excluded_unresolved": int(alloc.excluded_unresolved),
            "warnings": list(alloc.warnings),
        },
    }
    summary = {
        "resolved_lines": resolved_count,
        "total_product_lines": total_product,
        "needs_review": needs_review,
        "missing_cost": missing_cost,
    }
    return out, summary


def _get_or_compute_run_artifact(run: Dict[str, Any], rows: List[Dict[str, Any]], *, allow_partial: bool) -> Tuple[Dict[str, Any], Dict[str, int], str]:
    run_id = str(run.get("id") or "")
    assumptions = run.get("assumptions") or {}
    line_hash = RunsStore.compute_line_hash(rows)
    bid_sig = {
        "current_bid": run.get("current_bid"),
        "buyers_premium_pct": run.get("buyers_premium_pct"),
        "buyers_premium_fixed": run.get("buyers_premium_fixed"),
        "inbound_freight": run.get("inbound_freight"),
        "tax_fees": run.get("tax_fees"),
        "all_in_cost": run.get("all_in_cost"),
        "allocation_method": run.get("allocation_method"),
        "allow_partial": bool(allow_partial),
    }
    bid_blob = json.dumps(bid_sig, sort_keys=True, separators=(",", ":")).encode("utf-8")
    line_hash = f"{line_hash}:{hashlib.sha256(bid_blob).hexdigest()}"
    cached = runs_store.get_run_artifact(run_id)
    if cached and str(cached.get("line_hash")) == line_hash:
        report = cached.get("artifact", {}).get("report") if isinstance(cached.get("artifact"), dict) else None
        summary = cached.get("artifact", {}).get("summary") if isinstance(cached.get("artifact"), dict) else None
        if isinstance(report, dict) and isinstance(summary, dict):
            computed_at = str(cached.get("computed_at_utc") or "")
            runs_store.mark_report_accessed(run_id, when_utc=(computed_at or None))
            return report, summary, computed_at

    report, summary = _build_report_for_run(
        rows,
        assumptions,
        allow_partial=allow_partial,
        run_bid=bid_sig,
    )
    artifact_payload = {
        "report": report,
        "summary": summary,
    }
    computed = runs_store.upsert_run_artifact(
        run_id=run_id,
        artifact=artifact_payload,
        assumptions=assumptions if isinstance(assumptions, dict) else {},
        line_hash=line_hash,
    )
    runs_store.update_run_summary(
        run_id,
        decision=str(report.get("decision") or "incomplete"),
        max_bid=report.get("recommended_max_bid"),
        total_profit=report.get("total_expected_profit"),
        avg_roi=report.get("avg_roi"),
        pass_rate=report.get("pass_rate"),
        summary=summary,
    )
    return report, summary, computed


@app.post("/auth/register")
def register(inp: RegisterIn):
    uid = user_store.create_user(inp.email, inp.password)
    if not uid:
        raise HTTPException(status_code=400, detail="register_failed_or_email_exists")
    u = user_store.get_user_by_id(uid)
    token = sign_token({"user_id": uid, "email": u["email"], "plan": u["plan"]}, APP_SECRET, ttl_seconds=7 * 24 * 3600)
    audit_store.log_event(uid, "auth_register", {"email": u["email"]})
    return {"token": token}


@app.post("/auth/login")
def login(inp: LoginIn):
    u = user_store.verify_login(inp.email, inp.password)
    if not u:
        raise HTTPException(status_code=401, detail="invalid_credentials")
    token = sign_token({"user_id": u["id"], "email": u["email"], "plan": u["plan"]}, APP_SECRET, ttl_seconds=7 * 24 * 3600)
    audit_store.log_event(u["id"], "auth_login", {"email": u["email"]})
    return {"token": token}


@app.get("/me")
def me(authorization: Optional[str] = Header(default=None)):
    p = _auth_user(authorization)
    u = user_store.get_user_by_id(str(p.get("user_id") or ""))
    if not u:
        raise HTTPException(status_code=401, detail="user_not_found")
    return {"user_id": u["id"], "email": u["email"], "plan": u["plan"]}


@app.get("/me/settings")
def me_settings(authorization: Optional[str] = Header(default=None)):
    u = _auth_db_user(authorization)
    uid = str(u.get("id") or "")
    s = _get_user_settings(uid)
    return {
        "memory_mode": _norm_memory_mode(s.get("memory_mode")),
        "memory_confidence_threshold": _norm_memory_threshold(s.get("memory_confidence_threshold")),
    }


@app.patch("/me/settings")
def patch_me_settings(inp: PatchSettingsIn, authorization: Optional[str] = Header(default=None)):
    u = _auth_db_user(authorization)
    uid = str(u.get("id") or "")
    ent = _effective_entitlements(str(u.get("plan") or "FREE"))
    if not ent.can_save_resolutions:
        raise HTTPException(status_code=403, detail="settings_requires_pro")
    cur = _get_user_settings(uid)
    mm = _norm_memory_mode(inp.memory_mode if inp.memory_mode is not None else cur.get("memory_mode"))
    th = _norm_memory_threshold(
        inp.memory_confidence_threshold
        if inp.memory_confidence_threshold is not None
        else cur.get("memory_confidence_threshold")
    )
    out = _set_user_settings(uid, memory_mode=mm, memory_confidence_threshold=th)
    return {
        "memory_mode": out["memory_mode"],
        "memory_confidence_threshold": out["memory_confidence_threshold"],
    }


@app.get("/admin/metrics")
def admin_metrics(last_minutes: int = Query(default=1440), authorization: Optional[str] = Header(default=None)):
    admin = _auth_admin(authorization)
    out = build_admin_metrics(
        app_db_path=DB_PATH,
        comps_db_path=comps_adapter.db_path,
        last_minutes=last_minutes,
    )
    audit_store.log_event(str(admin.get("id") or ""), "admin_metrics_view", {"last_minutes": int(last_minutes)})
    return out


@app.get("/admin/guardrails")
def admin_guardrails(authorization: Optional[str] = Header(default=None)):
    admin = _auth_admin(authorization)
    out = build_guardrails_snapshot(comps_db_path=comps_adapter.db_path)
    audit_store.log_event(str(admin.get("id") or ""), "admin_guardrails_view", {})
    return out


@app.post("/billing/checkout")
def billing_checkout(authorization: Optional[str] = Header(default=None)):
    if not BILLING_ENABLED:
        raise HTTPException(status_code=400, detail="billing_disabled")
    p = _auth_user(authorization)
    u = user_store.get_user_by_id(str(p.get("user_id") or ""))
    if not u:
        raise HTTPException(status_code=401, detail="user_not_found")
    if not STRIPE_SECRET_KEY:
        raise HTTPException(status_code=400, detail="missing_STRIPE_SECRET_KEY")
    success_url = f"{PUBLIC_BASE_URL}?checkout=success"
    cancel_url = f"{PUBLIC_BASE_URL}?checkout=cancel"
    url, customer_id, err = create_stripe_checkout_session(
        user=u,
        price_id=PRICE_ID_PRO,
        success_url=success_url,
        cancel_url=cancel_url,
        secret_key=STRIPE_SECRET_KEY,
    )
    if customer_id and not str(u.get("stripe_customer_id") or "").strip():
        user_store.update_billing_state(user_id=str(u.get("id") or ""), stripe_customer_id=customer_id)
    audit_store.log_event(u["id"], "billing_checkout_created", {"ok": bool(url), "error": err})
    if err or not url:
        raise HTTPException(status_code=400, detail=err or "checkout_failed")
    return {"url": url}


@app.post("/billing/portal")
def billing_portal(authorization: Optional[str] = Header(default=None)):
    if not BILLING_ENABLED:
        raise HTTPException(status_code=400, detail="billing_disabled")
    u = _auth_db_user(authorization)
    uid = str(u.get("id") or "")
    if not STRIPE_SECRET_KEY:
        raise HTTPException(status_code=400, detail="missing_STRIPE_SECRET_KEY")
    customer_id, err = create_or_get_stripe_customer(user=u, secret_key=STRIPE_SECRET_KEY)
    if err or not customer_id:
        audit_store.log_event(uid, "billing_portal_created", {"ok": False, "error": err})
        raise HTTPException(status_code=400, detail=err or "portal_customer_failed")
    user_store.update_billing_state(user_id=uid, stripe_customer_id=customer_id)
    url, perr = create_stripe_portal_session(customer_id=customer_id, return_url=PUBLIC_BASE_URL, secret_key=STRIPE_SECRET_KEY)
    audit_store.log_event(uid, "billing_portal_created", {"ok": bool(url), "error": perr})
    if perr or not url:
        raise HTTPException(status_code=400, detail=perr or "portal_failed")
    return {"url": url}


@app.get("/billing/status")
def billing_status(authorization: Optional[str] = Header(default=None)):
    u = _auth_db_user(authorization)
    plan = str(u.get("plan") or "FREE").upper()
    return {
        "plan": plan,
        "is_pro": bool(plan == "PRO"),
        "cancel_at_period_end": bool(u.get("cancel_at_period_end", False)),
        "current_period_end_utc": u.get("current_period_end_utc"),
    }


@app.post("/billing/webhook")
async def billing_webhook(request: Request):
    if not BILLING_ENABLED:
        raise HTTPException(status_code=400, detail="billing_disabled")
    raw = await request.body()
    sig = request.headers.get("stripe-signature", "")
    if not WEBHOOK_SECRET:
        raise HTTPException(status_code=400, detail="missing_STRIPE_WEBHOOK_SECRET")
    evt = parse_stripe_webhook_event(raw, sig, WEBHOOK_SECRET)
    if evt is None:
        raise HTTPException(status_code=400, detail="invalid_webhook")

    if hasattr(evt, "to_dict"):
        evt_dict = evt.to_dict()
    else:
        evt_dict = dict(evt)

    apply_stripe_webhook_event(evt_dict, user_store=user_store, audit_store=audit_store)
    return {"ok": True}


@app.post("/integrations/scout/compute_report")
def integrations_scout_compute_report(inp: ScoutComputeReportIn, authorization: Optional[str] = Header(default=None)):
    p = _auth_user(authorization)
    user_id = str(p.get("user_id") or "")

    assumptions = AssumptionsV1.from_dict(inp.assumptions or {})

    lines: List[ManifestLine] = []
    for i, d in enumerate(inp.lines or []):
        if not isinstance(d, dict):
            continue
        line = _line_from_dict(d, i)
        if line is not None:
            lines.append(line)

    if not lines:
        raise HTTPException(status_code=400, detail="no_valid_lines")

    variants_by_key: Dict[str, VariantCandidate] = {}
    for vk, vd in (inp.variants_used or {}).items():
        if not isinstance(vd, dict):
            continue
        v = _variant_from_dict(str(vk), vd)
        if v is not None:
            variants_by_key[v.variant_key] = v

    artifact = integration_facade.compute_report_artifact_from_lines(
        lines=lines,
        resolved_map=inp.resolved_map or {},
        variants_by_key=variants_by_key,
        assumptions=assumptions,
        manifest_filename=inp.manifest_filename,
    )

    audit_store.log_event(user_id, "integration_compute_report", {"line_count": len(lines), "decision": artifact.get("decision")})
    return artifact


@app.post("/runs")
def create_run(inp: CreateRunIn, authorization: Optional[str] = Header(default=None)):
    u = _auth_db_user(authorization)
    uid = str(u.get("id") or "")
    plan = str(u.get("plan") or "FREE").upper()
    ent = _effective_entitlements(plan)
    assumptions = AssumptionsV1.from_dict(inp.assumptions or {}).to_dict()
    auto_pick_mode = normalize_auto_pick_mode(inp.auto_pick_mode)
    rec = runs_store.create_run(
        user_id=uid,
        plan=plan,
        max_lines_allowed=ent.max_lines,
        assumptions=assumptions,
        auto_pick_mode=auto_pick_mode,
        manifest_filename=inp.manifest_filename,
    )
    audit_store.log_event(uid, "run_created", {"run_id": rec["run_id"], "auto_pick_mode": auto_pick_mode, "plan": plan})
    return rec


@app.patch("/runs/{run_id}")
def patch_run(run_id: str, inp: PatchRunIn, authorization: Optional[str] = Header(default=None)):
    u = _auth_db_user(authorization)
    uid = str(u.get("id") or "")
    run = runs_store.get_run_for_user(run_id, uid)
    if not run:
        raise HTTPException(status_code=404, detail="run_not_found")
    if inp.name is None and inp.current_bid is None and inp.buyers_premium_pct is None and inp.buyers_premium_fixed is None and inp.inbound_freight is None and inp.tax_fees is None and inp.allocation_method is None:
        raise HTTPException(status_code=400, detail="no_fields_to_patch")
    for name, val in (
        ("current_bid", inp.current_bid),
        ("buyers_premium_pct", inp.buyers_premium_pct),
        ("buyers_premium_fixed", inp.buyers_premium_fixed),
        ("inbound_freight", inp.inbound_freight),
        ("tax_fees", inp.tax_fees),
    ):
        if val is not None and float(val) < 0:
            raise HTTPException(status_code=400, detail=f"{name}_must_be_non_negative")
    out = runs_store.update_run_fields(
        run_id,
        name=(inp.name if inp.name is not None else run.get("name")),
        current_bid=(inp.current_bid if inp.current_bid is not None else run.get("current_bid")),
        buyers_premium_pct=(inp.buyers_premium_pct if inp.buyers_premium_pct is not None else run.get("buyers_premium_pct")),
        buyers_premium_fixed=(inp.buyers_premium_fixed if inp.buyers_premium_fixed is not None else run.get("buyers_premium_fixed")),
        inbound_freight=(inp.inbound_freight if inp.inbound_freight is not None else run.get("inbound_freight")),
        tax_fees=(inp.tax_fees if inp.tax_fees is not None else run.get("tax_fees")),
        allocation_method=(inp.allocation_method if inp.allocation_method is not None else run.get("allocation_method")),
    )
    if not out:
        raise HTTPException(status_code=500, detail="run_patch_failed")
    audit_store.log_event(
        uid,
        "run_patched",
        {
            "run_id": run_id,
            "name": out.get("name"),
            "current_bid": out.get("current_bid"),
            "all_in_cost": out.get("all_in_cost"),
            "allocation_method": out.get("allocation_method"),
        },
    )
    return out


@app.get("/runs")
def list_runs(limit: int = Query(default=20), authorization: Optional[str] = Header(default=None)):
    u = _auth_db_user(authorization)
    uid = str(u.get("id") or "")
    ent = _effective_entitlements(str(u.get("plan") or "FREE"))
    raw_limit = max(1, int(limit))
    read_n = raw_limit if ent.plan == "PRO" else min(raw_limit, ent.max_history)
    runs = runs_store.list_runs_for_user(uid, limit=max(read_n, ent.max_history + 1))
    pruned = False
    if ent.plan == "FREE" and len(runs) > ent.max_history:
        pruned = True
        runs = runs[: ent.max_history]
    return {"runs": runs[:read_n], "plan": ent.plan, "pruned": pruned}


@app.get("/runs/{run_id}/meta")
def get_run_meta(run_id: str, last_minutes: int = Query(default=60), authorization: Optional[str] = Header(default=None)):
    u = _auth_db_user(authorization)
    uid = str(u.get("id") or "")
    run = runs_store.get_run_for_user(run_id, uid)
    if not run:
        raise HTTPException(status_code=404, detail="run_not_found")
    meta = runs_store.get_run_meta(run_id)
    if not meta:
        raise HTTPException(status_code=404, detail="run_not_found")
    minutes = max(1, min(24 * 60, int(last_minutes)))
    m = comps_request_log.summarize(last_minutes=minutes)
    return {
        "run_id": meta["run_id"],
        "name": meta.get("name"),
        "updated_at_utc": meta.get("updated_at_utc"),
        "last_report_at_utc": meta.get("last_report_at_utc"),
        "comps_summary": {
            "last_minutes": minutes,
            "total": int(m.get("total") or 0),
            "cached_rate": m.get("cache_hit_rate"),
            "statuses_count": dict(m.get("counts") or {}),
        },
        "guardrails": _comps_guardrails_snapshot(user_id=uid),
    }


@app.post("/runs/{run_id}/manifest")
async def upload_manifest_for_run(
    run_id: str,
    file: UploadFile = File(...),
    auto_pick: bool = Query(default=True),
    authorization: Optional[str] = Header(default=None),
):
    u = _auth_db_user(authorization)
    uid = str(u.get("id") or "")
    ent = _effective_entitlements(str(u.get("plan") or "FREE"))
    run = runs_store.get_run_for_user(run_id, uid)
    if not run:
        raise HTTPException(status_code=404, detail="run_not_found")

    data = await file.read()
    filename = str(file.filename or run.get("manifest_filename") or "uploaded.csv")
    manifest = parse_manifest_csv_bytes(data, filename=filename)
    lines = _canonicalize_manifest_lines(list(manifest.lines))
    max_lines_allowed = int(run.get("max_lines_allowed") or 25)
    capped_lines, truncated = truncate_product_lines(lines, max_lines_allowed)
    line_ids = runs_store.replace_run_lines(run_id, capped_lines)

    if truncated:
        audit_store.log_event(uid, "manifest_truncated", {"run_id": run_id, "truncated_to": max_lines_allowed, "filename": filename})

    audit_store.log_event(
        uid,
        "manifest_uploaded",
        {
            "run_id": run_id,
            "filename": filename,
            "line_count": len(capped_lines),
            "row_errors_count": len(manifest.row_errors),
            "truncated": truncated,
        },
    )

    memory_applied = 0
    memory_suggested = 0
    keys = [l.canonical_key for l in capped_lines if not l.is_non_product]
    saved_map = resolution_store.apply_to_keys(uid, keys) if ent.can_save_resolutions else {}
    settings = _get_user_settings(uid) if ent.can_save_resolutions else {"memory_mode": "AUTO_WHEN_SAFE", "memory_confidence_threshold": 0.85}
    memory_threshold = _norm_memory_threshold(settings.get("memory_confidence_threshold"))
    picks: List[Optional[Dict[str, Any]]] = [None] * len(capped_lines)

    unresolved_lines: List[ManifestLine] = []
    unresolved_idx: List[int] = []
    for i, line in enumerate(capped_lines):
        mem = saved_map.get(line.canonical_key)
        if mem and mem.get("chosen_variant_key"):
            cards, meta = build_variant_cards_for_line(
                line,
                comps_adapter,
                max_queries=3,
                min_comps=20,
                timeout_seconds=15.0,
                max_variants=6,
                user_id=uid,
            )
            safe, reason = memory_safe_to_apply(
                saved_variant_key=str(mem.get("chosen_variant_key") or ""),
                variant_cards=cards,
                confidence_threshold=memory_threshold,
                variant_fetch_error=bool(meta.get("errors")),
            )
            behavior = _norm_memory_mode(str(mem.get("behavior") or settings.get("memory_mode")))
            apply_now = bool(safe and behavior == "AUTO_WHEN_SAFE")
            picks[i] = _pick_from_memory(
                line,
                mem,
                applied=apply_now,
                reason=(reason if apply_now else ("suggest_only" if behavior == "SUGGEST" else reason)),
            )
            if apply_now:
                memory_applied += 1
            else:
                memory_suggested += 1
        else:
            unresolved_lines.append(line)
            unresolved_idx.append(i)

    if auto_pick:
        auto_picks = autopick_lines_for_run(
            lines=unresolved_lines,
            adapter=comps_adapter,
            user_id=uid,
            auto_pick_mode=str(run.get("auto_pick_mode") or "standard"),
        )
        for idx, pick in zip(unresolved_idx, auto_picks):
            picks[idx] = pick
        audit_store.log_event(
            uid,
            "autopick_completed",
            {
                "run_id": run_id,
                "line_count": len(capped_lines),
                "mode": run.get("auto_pick_mode"),
                "memory_applied": memory_applied,
                "memory_suggested": memory_suggested,
            },
        )

    for line_id, pick in zip(line_ids, picks):
        if pick is None:
            continue
        debug_meta = dict(pick.get("debug_meta") or {})
        debug_meta["status"] = pick.get("status")
        debug_meta["comps_price"] = pick.get("comps_price")
        debug_meta["n_sold"] = pick.get("n_sold")
        debug_meta["confidence"] = pick.get("confidence")
        debug_meta["condition_bucket"] = pick.get("condition_bucket")
        runs_store.upsert_selection(
            run_id=run_id,
            line_id=line_id,
            variant_key=pick.get("variant_key"),
            pricing_mode=str(pick.get("pricing_mode") or "median"),
            custom_price=pick.get("custom_price"),
            condition_override=(pick.get("condition_bucket") if pick.get("source") == "MEMORY" else None),
            is_auto_picked=bool(pick.get("is_auto_picked", False)),
            source=str(pick.get("source") or "AUTO"),
            memory_applied=bool(pick.get("memory_applied", True)),
            memory_reason=pick.get("memory_reason"),
            warnings=list(pick.get("warnings") or []),
            debug_meta=debug_meta,
        )

    runs_store.update_run_manifest_metadata(
        run_id,
        manifest_filename=filename,
        line_count=len(capped_lines),
        extra={
            "row_errors_count": len(manifest.row_errors),
            "truncated": truncated,
            "truncated_to": (max_lines_allowed if truncated else None),
            "detected_mapping": mapping_to_dict(manifest.mapping),
        },
    )

    rows = runs_store.list_lines_with_selections(run_id)
    lines_dto = [line_row_to_dto(r) for r in rows]
    return {
        "run_id": run_id,
        "manifest_filename": filename,
        "detected_mapping": mapping_to_dict(manifest.mapping),
        "row_errors_count": len(manifest.row_errors),
        "truncated": truncated,
        "truncated_to": (max_lines_allowed if truncated else None),
        "memory_applied": memory_applied,
        "memory_suggested": memory_suggested,
        "lines": lines_dto,
    }


@app.get("/runs/{run_id}/lines")
def get_run_lines(run_id: str, authorization: Optional[str] = Header(default=None)):
    p = _auth_user(authorization)
    uid = str(p.get("user_id") or "")
    run = runs_store.get_run_for_user(run_id, uid)
    if not run:
        raise HTTPException(status_code=404, detail="run_not_found")
    rows = runs_store.list_lines_with_selections(run_id)
    lines_dto = [line_row_to_dto(r) for r in rows]
    return {"lines": lines_dto, "summary": summarize_lines(lines_dto)}


@app.get("/memory/resolutions")
def list_memory_resolutions(
    q: Optional[str] = Query(default=None),
    limit: int = Query(default=50),
    offset: int = Query(default=0),
    authorization: Optional[str] = Header(default=None),
):
    u = _auth_db_user(authorization)
    uid = str(u.get("id") or "")
    ent = _effective_entitlements(str(u.get("plan") or "FREE"))
    if not ent.can_save_resolutions:
        raise HTTPException(status_code=403, detail="memory_requires_pro")
    items, total = resolution_store.list_for_user(uid, q=q, limit=limit, offset=offset)
    return {"items": [_memory_to_dto(i) for i in items], "total": int(total)}


@app.post("/memory/resolutions")
def upsert_memory_resolution(inp: MemoryResolutionIn, authorization: Optional[str] = Header(default=None)):
    u = _auth_db_user(authorization)
    uid = str(u.get("id") or "")
    ent = _effective_entitlements(str(u.get("plan") or "FREE"))
    if not ent.can_save_resolutions:
        raise HTTPException(status_code=403, detail="memory_requires_pro")

    ck = str(inp.canonical_key or "").strip()
    vk = str(inp.chosen_variant_key or "").strip()
    pm = str(inp.pricing_mode or "median").strip().lower()
    if not ck or not vk:
        raise HTTPException(status_code=400, detail="canonical_key_and_variant_required")
    if pm not in ("median", "conservative", "custom"):
        raise HTTPException(status_code=400, detail="invalid_pricing_mode")
    cp = inp.custom_price
    if pm == "custom":
        if cp is None or float(cp) <= 0:
            raise HTTPException(status_code=400, detail="custom_price_required_for_custom_mode")
    else:
        cp = None

    meta = {
        "condition_override": _normalize_condition_override(inp.condition_override),
        "note": (inp.note or "").strip() or None,
        "memory_version": "v1",
    }
    behavior = _norm_memory_mode(inp.behavior)
    resolution_store.upsert(
        user_id=uid,
        canonical_key=ck,
        chosen_variant_key=vk,
        pricing_mode=pm,
        custom_price=cp,
        behavior=behavior,
        meta=meta,
    )
    item = resolution_store.get(uid, ck)
    return {
        "ok": True,
        "item": _memory_to_dto(
            item
            or {
                "canonical_key": ck,
                "chosen_variant_key": vk,
                "pricing_mode": pm,
                "custom_price": cp,
                "behavior": behavior,
                "meta": meta,
            }
        ),
    }


@app.delete("/memory/resolutions/{canonical_key:path}")
def delete_memory_resolution(canonical_key: str, authorization: Optional[str] = Header(default=None)):
    u = _auth_db_user(authorization)
    uid = str(u.get("id") or "")
    ent = _effective_entitlements(str(u.get("plan") or "FREE"))
    if not ent.can_save_resolutions:
        raise HTTPException(status_code=403, detail="memory_requires_pro")
    deleted = resolution_store.delete(uid, canonical_key)
    return {"ok": bool(deleted)}


@app.post("/runs/{run_id}/apply_memory")
def apply_memory_to_run(
    run_id: str,
    inp: ApplyMemoryIn,
    authorization: Optional[str] = Header(default=None),
):
    p = _auth_user(authorization)
    uid = str(p.get("user_id") or "")
    run = runs_store.get_run_for_user(run_id, uid)
    if not run:
        raise HTTPException(status_code=404, detail="run_not_found")
    rows = runs_store.list_lines_with_selections(run_id)
    keys = [str(r.get("canonical_key") or "") for r in rows if not bool(r.get("is_non_product"))]
    saved = resolution_store.apply_to_keys(uid, keys)
    applied = 0
    skipped = 0
    for row in rows:
        if bool(row.get("is_non_product")):
            continue
        sel = row.get("selection") or {}
        if not bool(inp.apply_to_all_lines) and bool(sel.get("variant_key")):
            skipped += 1
            continue
        src = str(sel.get("source") or "AUTO").upper()
        has_user_edit = src == "USER" and bool(sel.get("variant_key"))
        if has_user_edit:
            skipped += 1
            continue
        mem = saved.get(str(row.get("canonical_key") or ""))
        if not mem or not mem.get("chosen_variant_key"):
            skipped += 1
            continue
        line = _manifest_line_from_row(row)
        pick = _pick_from_memory(line, mem, applied=True, reason="applied_by_manual_memory_run")
        debug_meta = dict(pick.get("debug_meta") or {})
        debug_meta["status"] = pick.get("status")
        debug_meta["comps_price"] = pick.get("comps_price")
        debug_meta["n_sold"] = pick.get("n_sold")
        debug_meta["confidence"] = pick.get("confidence")
        debug_meta["condition_bucket"] = pick.get("condition_bucket")
        runs_store.upsert_selection(
            run_id=run_id,
            line_id=str(row.get("line_id") or ""),
            variant_key=pick.get("variant_key"),
            pricing_mode=str(pick.get("pricing_mode") or "median"),
            custom_price=pick.get("custom_price"),
            condition_override=(pick.get("condition_bucket") if pick.get("source") == "MEMORY" else None),
            is_auto_picked=True,
            source="MEMORY",
            memory_applied=True,
            memory_reason=pick.get("memory_reason"),
            warnings=list(pick.get("warnings") or []),
            debug_meta=debug_meta,
        )
        applied += 1
    audit_store.log_event(uid, "memory_applied_to_run", {"run_id": run_id, "applied": applied, "skipped": skipped, "apply_to_all_lines": bool(inp.apply_to_all_lines)})
    return {"applied": applied, "skipped": skipped}


@app.patch("/runs/{run_id}/lines/{line_id}")
def patch_run_line(
    run_id: str,
    line_id: str,
    inp: PatchRunLineIn,
    authorization: Optional[str] = Header(default=None),
):
    p = _auth_user(authorization)
    uid = str(p.get("user_id") or "")
    db_user = _auth_db_user(authorization)
    ent = _effective_entitlements(str(db_user.get("plan") or "FREE"))
    run = runs_store.get_run_for_user(run_id, uid)
    if not run:
        raise HTTPException(status_code=404, detail="run_not_found")
    row = runs_store.get_line_with_selection(run_id, line_id)
    if not row:
        raise HTTPException(status_code=404, detail="line_not_found")

    sel = row.get("selection") or {}
    pricing_mode = str(sel.get("pricing_mode") or "median")
    custom_price = sel.get("custom_price")
    variant_key = sel.get("variant_key")
    condition_override = sel.get("condition_override")
    warnings = list(sel.get("warnings") or [])
    debug_meta = dict(sel.get("debug_meta") or {})
    prior_source = str(sel.get("source") or "AUTO").upper()
    memory_applied = bool(sel.get("memory_applied", True))
    memory_reason = sel.get("memory_reason")

    if inp.clear_selection:
        variant_key = None
        custom_price = None
    else:
        if inp.variant_key is not None:
            variant_key = inp.variant_key
        if inp.pricing_mode is not None:
            pricing_mode = str(inp.pricing_mode).strip().lower()
            if pricing_mode not in ("median", "conservative", "custom"):
                raise HTTPException(status_code=400, detail="invalid_pricing_mode")
        if inp.custom_price is not None or pricing_mode == "custom":
            custom_price = inp.custom_price
        if pricing_mode == "custom":
            if custom_price is None or float(custom_price) <= 0:
                raise HTTPException(status_code=400, detail="custom_price_required_for_custom_mode")
        elif inp.custom_price is not None:
            custom_price = None

    if inp.condition_override is not None:
        condition_override = _normalize_condition_override(inp.condition_override)

    if bool(inp.confirm_suggested) and prior_source == "MEMORY" and variant_key:
        memory_applied = True
        memory_reason = "confirmed_by_user"
        debug_meta["status"] = "USER"

    stats_summary = debug_meta.get("stats_summary") if isinstance(debug_meta.get("stats_summary"), dict) else {}
    comps_price = _compute_price_from_mode(stats_summary, pricing_mode, custom_price)
    debug_meta["comps_price"] = comps_price
    if not bool(inp.confirm_suggested):
        debug_meta["status"] = _status_from_row_and_selection(row, variant_key)
    if condition_override:
        debug_meta["condition_bucket"] = condition_override

    runs_store.upsert_selection(
        run_id=run_id,
        line_id=line_id,
        variant_key=variant_key,
        pricing_mode=pricing_mode,
        custom_price=custom_price,
        condition_override=condition_override,
        is_auto_picked=False,
        source="USER",
        memory_applied=memory_applied,
        memory_reason=memory_reason,
        warnings=warnings,
        debug_meta=debug_meta,
    )
    if bool(inp.save_for_future) and variant_key:
        if not ent.can_save_resolutions:
            raise HTTPException(status_code=403, detail="memory_requires_pro")
        mem_meta = {
            "condition_override": condition_override,
            "note": None,
            "memory_version": "v1",
            "saved_from": "run_patch",
        }
        resolution_store.upsert(
            user_id=uid,
            canonical_key=str(row.get("canonical_key") or ""),
            chosen_variant_key=str(variant_key),
            pricing_mode=pricing_mode,
            custom_price=custom_price,
            behavior=_norm_memory_mode(_get_user_settings(uid).get("memory_mode")),
            meta=mem_meta,
        )
    updated = runs_store.get_line_with_selection(run_id, line_id)
    if not updated:
        raise HTTPException(status_code=500, detail="line_update_failed")
    return {"ok": True, "line": line_row_to_dto(updated)}


@app.patch("/runs/{run_id}/lines:batch")
def patch_run_lines_batch(
    run_id: str,
    inp: BatchPatchIn,
    authorization: Optional[str] = Header(default=None),
):
    p = _auth_user(authorization)
    uid = str(p.get("user_id") or "")
    run = runs_store.get_run_for_user(run_id, uid)
    if not run:
        raise HTTPException(status_code=404, detail="run_not_found")
    updated: List[Dict[str, Any]] = []
    errors: List[Dict[str, Any]] = []
    for u in inp.updates[:200]:
        line_id = (u.line_id or "").strip()
        if not line_id:
            errors.append({"line_id": line_id, "error": "line_id_required"})
            continue
        try:
            out = patch_run_line(
                run_id=run_id,
                line_id=line_id,
                inp=PatchRunLineIn(
                    variant_key=u.variant_key,
                    pricing_mode=u.pricing_mode,
                    custom_price=u.custom_price,
                    condition_override=u.condition_override,
                    clear_selection=u.clear_selection,
                    save_for_future=u.save_for_future,
                    confirm_suggested=u.confirm_suggested,
                ),
                authorization=authorization,
            )
            updated.append(out["line"])
        except HTTPException as e:
            errors.append({"line_id": line_id, "error": str(e.detail)})
        except Exception as e:  # pragma: no cover
            errors.append({"line_id": line_id, "error": f"{type(e).__name__}:{e}"})
    return {"updated": updated, "errors": errors}


@app.post("/runs/{run_id}/bulk/fill_unit_cost")
def bulk_fill_unit_cost(
    run_id: str,
    inp: BulkFillUnitCostIn,
    authorization: Optional[str] = Header(default=None),
):
    p = _auth_user(authorization)
    uid = str(p.get("user_id") or "")
    run = runs_store.get_run_for_user(run_id, uid)
    if not run:
        raise HTTPException(status_code=404, detail="run_not_found")

    mode = str(inp.mode or "all_missing").strip().lower()
    if mode not in {"all_missing", "filtered_missing"}:
        raise HTTPException(status_code=400, detail="invalid_mode")
    try:
        value = float(inp.value)
    except Exception:
        raise HTTPException(status_code=400, detail="invalid_value")
    if value <= 0:
        raise HTTPException(status_code=400, detail="value_must_be_positive")

    rows_before = runs_store.list_lines_with_selections(run_id)
    target_ids: Optional[List[str]] = None
    candidate_ids: Optional[set[str]] = None
    if mode == "filtered_missing":
        dtos = [line_row_to_dto(r) for r in rows_before]
        allowed_statuses = {str(x).upper() for x in ((inp.filter.only_statuses if inp.filter else None) or [])}
        only_product_rows = True if inp.filter is None else bool(inp.filter.only_product_rows)
        target_ids = []
        for d in dtos:
            has_missing = d.get("unit_cost") in (None, 0) and int(d.get("qty") or 0) > 0
            if not has_missing:
                continue
            if only_product_rows and bool(d.get("is_non_product")):
                continue
            if allowed_statuses and str(d.get("status") or "").upper() not in allowed_statuses:
                continue
            target_ids.append(str(d.get("line_id") or ""))
        candidate_ids = set(target_ids)
    else:
        candidate_ids = {
            str(r.get("line_id") or "")
            for r in rows_before
            if (r.get("unit_cost") in (None, 0) and int(r.get("qty") or 0) > 0)
        }

    changed = runs_store.bulk_fill_unit_cost(run_id=run_id, value=value, only_line_ids=target_ids)
    rows_after = runs_store.list_lines_with_selections(run_id)
    lines_dto = [line_row_to_dto(r) for r in rows_after]
    updated = [
        l
        for l in lines_dto
        if str(l.get("line_id") or "") in (candidate_ids or set()) and l.get("unit_cost") not in (None, 0)
    ]
    audit_store.log_event(
        uid,
        "bulk_fill_unit_cost",
        {"run_id": run_id, "mode": mode, "value": value, "changed": changed},
    )
    return {"count": int(changed), "lines": updated}


@app.get("/runs/{run_id}/report")
def get_run_report(
    run_id: str,
    allow_partial: bool = Query(default=True),
    authorization: Optional[str] = Header(default=None),
):
    p = _auth_user(authorization)
    uid = str(p.get("user_id") or "")
    run = runs_store.get_run_for_user(run_id, uid)
    if not run:
        raise HTTPException(status_code=404, detail="run_not_found")
    rows = runs_store.list_lines_with_selections(run_id)
    report, summary, computed = _get_or_compute_run_artifact(run, rows, allow_partial=bool(allow_partial))
    summary["updated_at_utc"] = computed
    return {"report": report, "summary": summary}


@app.get("/runs/{run_id}")
def get_run_detail(run_id: str, authorization: Optional[str] = Header(default=None)):
    u = _auth_db_user(authorization)
    uid = str(u.get("id") or "")
    run = runs_store.get_run_for_user(run_id, uid)
    if not run:
        raise HTTPException(status_code=404, detail="run_not_found")
    rows = runs_store.list_lines_with_selections(run_id)
    lines_dto = [line_row_to_dto(r) for r in rows]
    report, summary, computed = _get_or_compute_run_artifact(run, rows, allow_partial=True)
    summary["updated_at_utc"] = computed
    return {"run": run, "lines": lines_dto, "report": report, "summary": summary}


@app.post("/runs/{run_id}/share")
def create_run_share(run_id: str, ttl_days: Optional[int] = None, authorization: Optional[str] = Header(default=None)):
    u = _auth_db_user(authorization)
    uid = str(u.get("id") or "")
    ent = _effective_entitlements(str(u.get("plan") or "FREE"))
    if not ent.can_share_full:
        raise HTTPException(status_code=403, detail="share_requires_pro")
    run = runs_store.get_run_for_user(run_id, uid)
    if not run:
        raise HTTPException(status_code=404, detail="run_not_found")
    rows = runs_store.list_lines_with_selections(run_id)
    _get_or_compute_run_artifact(run, rows, allow_partial=True)
    ttl = int(ttl_days) if ttl_days is not None else int(ent.share_ttl_days)
    if ttl < 1:
        ttl = int(ent.share_ttl_days)
    rec = share_store.create_token(run_id=run_id, user_id=uid, ttl_days=ttl, access_mode="full")
    return {"token": rec["token"], "url_path": f"/share/{rec['token']}", "expires_at_utc": rec["expires_at_utc"]}


@app.post("/runs/{run_id}/share_preview")
def create_run_share_preview(run_id: str, authorization: Optional[str] = Header(default=None)):
    u = _auth_db_user(authorization)
    uid = str(u.get("id") or "")
    ent = _effective_entitlements(str(u.get("plan") or "FREE"))
    if not ent.can_share_preview:
        raise HTTPException(status_code=403, detail="share_preview_not_allowed")
    run = runs_store.get_run_for_user(run_id, uid)
    if not run:
        raise HTTPException(status_code=404, detail="run_not_found")
    rows = runs_store.list_lines_with_selections(run_id)
    _get_or_compute_run_artifact(run, rows, allow_partial=True)
    rec = share_store.create_token(run_id=run_id, user_id=uid, ttl_days=3, access_mode="preview")
    return {"token": rec["token"], "url_path": f"/share/{rec['token']}", "expires_at_utc": rec["expires_at_utc"]}


@app.get("/share/{token}")
def load_shared_run(token: str):
    rec = share_store.get_token(token)
    if not rec or share_store.is_expired(rec):
        raise HTTPException(status_code=404, detail="share_not_found")
    run_id = str(rec.get("run_id") or "")
    artifact_row = runs_store.get_run_artifact(run_id)
    if not artifact_row:
        raise HTTPException(status_code=404, detail="artifact_not_found")
    con_run = runs_store.get_run_for_user(run_id, str(rec.get("user_id") or ""))
    rows = runs_store.list_lines_with_selections(run_id)
    lines_dto = [line_row_to_dto(r) for r in rows]
    safe_lines_full = [
        {
            "order_index": l["order_index"],
            "row_index": l["row_index"],
            "raw_title": l["raw_title"],
            "qty": l["qty"],
            "unit_cost": l["unit_cost"],
            "status": l["status"],
            "selected": l["selected"],
            "derived": l["derived"],
        }
        for l in lines_dto
    ]
    mode = str(rec.get("access_mode") or "full").strip().lower()
    is_preview = mode == "preview"
    safe_lines = safe_lines_full[: int(FREE_PREVIEW_LINES)] if is_preview else safe_lines_full
    preview_note = (
        f"Preview share limited to first {int(FREE_PREVIEW_LINES)} lines. Upgrade to PRO for full share."
        if is_preview
        else None
    )
    artifact = artifact_row.get("artifact") if isinstance(artifact_row, dict) else {}
    return {
        "run_summary": {
            "manifest_filename": (con_run or {}).get("manifest_filename"),
            "created_at_utc": (con_run or {}).get("created_at_utc"),
        },
        "report": (artifact or {}).get("report"),
        "lines": safe_lines,
        "expires_at_utc": rec["expires_at_utc"],
        "watermark": bool(is_preview),
        "preview_mode": bool(is_preview),
        "preview_note": preview_note,
    }


@app.get("/runs/{run_id}/export.csv")
def export_run_csv_endpoint(run_id: str, authorization: Optional[str] = Header(default=None)):
    u = _auth_db_user(authorization)
    uid = str(u.get("id") or "")
    ent = _effective_entitlements(str(u.get("plan") or "FREE"))
    if not ent.can_export_csv:
        raise HTTPException(status_code=403, detail="csv_export_requires_pro")
    run = runs_store.get_run_for_user(run_id, uid)
    if not run:
        raise HTTPException(status_code=404, detail="run_not_found")
    rows = runs_store.list_lines_with_selections(run_id)
    report, summary, computed = _get_or_compute_run_artifact(run, rows, allow_partial=True)
    csv_text = export_run_csv(report, computed_at_utc=computed)
    return PlainTextResponse(
        content=csv_text,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="pma_{run_id}.csv"'},
    )


@app.get("/runs/{run_id}/export.pdf")
def export_run_pdf_endpoint(run_id: str, authorization: Optional[str] = Header(default=None)):
    u = _auth_db_user(authorization)
    uid = str(u.get("id") or "")
    ent = _effective_entitlements(str(u.get("plan") or "FREE"))
    if not ent.can_export_pdf:
        raise HTTPException(status_code=403, detail="pdf_export_requires_pro")
    run = runs_store.get_run_for_user(run_id, uid)
    if not run:
        raise HTTPException(status_code=404, detail="run_not_found")
    rows = runs_store.list_lines_with_selections(run_id)
    report, summary, computed = _get_or_compute_run_artifact(run, rows, allow_partial=True)
    pdf = export_run_pdf(report, computed_at_utc=computed)
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="pma_{run_id}.pdf"'},
    )


@app.get("/runs/{run_id}/debug_bundle")
def export_run_debug_bundle(run_id: str, authorization: Optional[str] = Header(default=None)):
    u = _auth_db_user(authorization)
    uid = str(u.get("id") or "")
    run_any = runs_store.get_run_by_id(run_id)
    if not run_any:
        raise HTTPException(status_code=404, detail="run_not_found")
    owner_id = str(run_any.get("user_id") or "")
    is_owner = owner_id == uid
    if not is_owner:
        _auth_admin(authorization)

    rows = runs_store.list_lines_with_selections(run_id)
    lines_dto = [line_row_to_dto(r) for r in rows]
    report, summary, _computed = _get_or_compute_run_artifact(run_any, rows, allow_partial=True)
    artifact_row = runs_store.get_run_artifact(run_id)
    bundle = build_debug_bundle_bytes(
        app_db_path=DB_PATH,
        comps_db_path=comps_adapter.db_path,
        run=run_any,
        lines_dto=lines_dto,
        report={"report": report, "summary": summary},
        artifact=(artifact_row.get("artifact") if isinstance(artifact_row, dict) else None),
        admin_enabled=ENABLE_ADMIN,
    )
    audit_store.log_event(uid, "run_debug_bundle_exported", {"run_id": run_id, "as_admin": (not is_owner)})
    return Response(
        content=bundle,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="pma_debug_{run_id}.zip"'},
    )


@app.post("/runs/{run_id}/lines/{line_id}/variants")
def get_run_line_variants(
    run_id: str,
    line_id: str,
    inp: RunLineVariantsIn,
    authorization: Optional[str] = Header(default=None),
):
    p = _auth_user(authorization)
    uid = str(p.get("user_id") or "")
    run = runs_store.get_run_for_user(run_id, uid)
    if not run:
        raise HTTPException(status_code=404, detail="run_not_found")
    row = runs_store.get_line_with_selection(run_id, line_id)
    if not row:
        raise HTTPException(status_code=404, detail="line_not_found")

    line = _manifest_line_from_row(row)
    if line.is_non_product:
        return {
            "line_id": line_id,
            "canonical_key": line.canonical_key,
            "raw_title": line.raw_title,
            "variants": [],
            "meta": {
                "comps_count": 0,
                "queries_used": [],
                "query_winner": None,
                "queries_attempted_count": 0,
                "comps_source": "live",
                "duration_ms": 0,
                "excluded_counts": {"bundle": 0, "parts": 0, "noisy": 0},
                "cached": False,
                "warnings": [],
                "error": "non_product",
            },
        }

    try:
        cards, meta = build_variant_cards_for_line(
            line,
            comps_adapter,
            max_queries=6,
            min_comps=20,
            timeout_seconds=15.0,
            max_variants=max(1, int(inp.max_variants)),
            user_id=uid,
        )
        variants = variant_candidates_to_dtos(
            cards,
            auto_pick_mode=str(run.get("auto_pick_mode") or "standard"),
            max_examples=max(1, int(inp.max_examples)),
        )
        warnings = list(meta.get("warnings") or [])
        cached = any(("cache" in str(w).lower() or "stale" in str(w).lower()) for w in warnings)
        return {
            "line_id": line_id,
            "canonical_key": line.canonical_key,
            "raw_title": line.raw_title,
            "variants": variants,
            "meta": {
                "comps_count": int(meta.get("comps_count") or 0),
                "queries_used": list(meta.get("queries_used") or []),
                "query_winner": meta.get("query_winner"),
                "queries_attempted_count": int(meta.get("queries_attempted_count") or 0),
                "comps_source": str(meta.get("comps_source") or ("cache" if cached else "live")),
                "duration_ms": int(meta.get("duration_ms") or 0),
                "excluded_counts": dict(meta.get("excluded_counts") or {}),
                "cached": bool(cached),
                "warnings": warnings,
                "error": (None if variants else (";".join(list(meta.get("errors") or [])) or None)),
            },
        }
    except Exception as e:
        return {
            "line_id": line_id,
            "canonical_key": line.canonical_key,
            "raw_title": line.raw_title,
            "variants": [],
            "meta": {
                "comps_count": 0,
                "queries_used": [],
                "query_winner": None,
                "queries_attempted_count": 0,
                "comps_source": "live",
                "duration_ms": 0,
                "excluded_counts": {"bundle": 0, "parts": 0, "noisy": 0},
                "cached": False,
                "warnings": [],
                "error": f"{type(e).__name__}:{e}",
            },
        }
