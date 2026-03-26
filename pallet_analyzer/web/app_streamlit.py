from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from dataclasses import asdict, is_dataclass, replace
from typing import Any, Dict, List, Optional

import streamlit as st

from pma.api.export import profit_report_to_csv
from pma.api.pipeline import (
    apply_resolutions,
    build_variant_cards_for_line,
    build_variants_index,
    compute_decision_report,
    count_resolved_lines,
    merge_resolutions,
    summarize_variant_card,
)
from pma.api.share_store import ShareStore
from pma.audit.store import AuditStore
from pma.billing.entitlements import Entitlements, get_entitlements
from pma.comps.scout_ebay_adapter import ScoutEbayCompsAdapter
from pma.manifest.parser import parse_manifest_csv_bytes
from pma.pricing.max_bid import BidPolicy
from pma.pricing.profit import ProfitConfig
from pma.resolution.canonical_key import canonical_key_for_line
from pma.resolution.store import ResolutionStore


st.set_page_config(page_title="Pallet Manifest Analyzer (PMA)", layout="wide")

API_BASE = os.getenv("PMA_API_BASE_URL", "http://localhost:8000")
MAX_FREE_LINES = int(os.getenv("PMA_MAX_FREE_LINES", "25"))
WATERMARK_TEXT = os.getenv("PMA_WATERMARK_TEXT", "PMA DEMO")
DB_PATH = os.getenv("PMA_DB_PATH", ".cache/pma/app.sqlite3")
AUTO_PICK_THRESHOLD = float(os.getenv("PMA_AUTO_PICK_THRESHOLD", "0.80"))


def _api_request(method: str, path: str, payload: Optional[Dict[str, Any]] = None, token: Optional[str] = None):
    url = API_BASE.rstrip("/") + path
    data = None
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            raw = resp.read().decode("utf-8")
            return True, json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        try:
            body = e.read().decode("utf-8")
            parsed = json.loads(body) if body else {"detail": str(e)}
        except Exception:
            parsed = {"detail": str(e)}
        return False, parsed
    except Exception as e:
        return False, {"detail": f"{type(e).__name__}:{e}"}


def _to_jsonable(obj: Any) -> Any:
    if is_dataclass(obj):
        return {k: _to_jsonable(v) for k, v in asdict(obj).items()}
    if isinstance(obj, dict):
        return {str(k): _to_jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_to_jsonable(v) for v in obj]
    return obj


def _effective_entitlements(plan: str) -> Entitlements:
    ent = get_entitlements(plan)
    if ent.plan == "FREE":
        return replace(ent, max_lines=MAX_FREE_LINES)
    return ent


def _ensure_lines_have_canonical_key(lines):
    out = []
    for l in lines:
        ck = canonical_key_for_line(l)
        out.append(
            l.__class__(
                row_index=l.row_index,
                raw_title=l.raw_title,
                normalized_title=l.normalized_title,
                canonical_key=ck,
                qty=l.qty,
                unit_cost=l.unit_cost,
                line_total=l.line_total,
                is_bundle=l.is_bundle,
                is_non_product=l.is_non_product,
                flags=l.flags,
            )
        )
    return out


def _derive_unit_cost(line) -> Optional[float]:
    if line.unit_cost is not None:
        return float(line.unit_cost)
    if line.line_total is not None and line.qty > 0:
        return float(line.line_total) / float(line.qty)
    return None


def _confidence_label(v: Optional[float]) -> str:
    if v is None:
        return "N/A"
    if v >= 0.80:
        return "High"
    if v >= 0.50:
        return "Med"
    return "Low"


def _refresh_variants_index() -> None:
    all_cards = []
    for cs in st.session_state.variant_cards_cache.values():
        all_cards.extend(cs)
    st.session_state.variants_index = build_variants_index(all_cards)


def _session_set_selection(canonical_key: str, variant_key: str, pricing_mode: str, custom_price: Optional[float]) -> None:
    st.session_state.session_resolved_map[canonical_key] = {
        "canonical_key": canonical_key,
        "chosen_variant_key": variant_key,
        "pricing_mode": pricing_mode,
        "custom_price": custom_price,
        "meta": {"picked_from": "session_ui"},
    }


def _selected_variant(canonical_key: str):
    resolved = st.session_state.effective_resolved_map.get(canonical_key) or {}
    vk = resolved.get("chosen_variant_key")
    if not vk:
        return None, resolved
    return st.session_state.variants_index.get(vk), resolved


def _reset_run_state() -> None:
    st.session_state.manifest = None
    st.session_state.manifest_lines = []
    st.session_state.saved_resolved_map = {}
    st.session_state.session_resolved_map = {}
    st.session_state.effective_resolved_map = {}
    st.session_state.variant_cards_cache = {}
    st.session_state.variants_index = {}
    st.session_state.debug_meta = {}
    st.session_state.report = None


share_store = ShareStore()
share = st.query_params.get("share", "")
if share:
    payload = share_store.load_report(str(share))
    st.title("PMA Shared Report")
    if not payload:
        st.error("Share link not found.")
        st.stop()
    st.json(payload)
    st.stop()

if "adapter" not in st.session_state:
    st.session_state.adapter = ScoutEbayCompsAdapter()
if "store" not in st.session_state:
    st.session_state.store = ResolutionStore()
if "audit" not in st.session_state:
    st.session_state.audit = AuditStore(DB_PATH)

adapter: ScoutEbayCompsAdapter = st.session_state.adapter
store: ResolutionStore = st.session_state.store
audit: AuditStore = st.session_state.audit

st.session_state.setdefault("manifest", None)
st.session_state.setdefault("manifest_lines", [])
st.session_state.setdefault("saved_resolved_map", {})
st.session_state.setdefault("session_resolved_map", {})
st.session_state.setdefault("effective_resolved_map", {})
st.session_state.setdefault("variant_cards_cache", {})
st.session_state.setdefault("variants_index", {})
st.session_state.setdefault("debug_meta", {})
st.session_state.setdefault("profit_cfg", asdict(ProfitConfig()))
st.session_state.setdefault("bid_policy", asdict(BidPolicy()))
st.session_state.setdefault("report", None)
st.session_state.setdefault("auth_token", None)
st.session_state.setdefault("auth_user", {"user_id": "guest", "email": "guest", "plan": "FREE"})

deep_token = st.query_params.get("token", "")
if deep_token and not st.session_state.get("auth_token"):
    st.session_state.auth_token = str(deep_token)

st.sidebar.subheader("Account")
if st.session_state.get("auth_token"):
    ok, me_payload = _api_request("GET", "/me", token=st.session_state["auth_token"])
    if ok:
        st.session_state.auth_user = me_payload
    else:
        st.sidebar.warning("Session invalid or API unavailable. Using FREE mode.")

with st.sidebar.expander("Login / Register", expanded=not bool(st.session_state.get("auth_token"))):
    auth_tab = st.radio("Mode", ["Login", "Register"], horizontal=True)
    email = st.text_input("Email", key="auth_email")
    password = st.text_input("Password", type="password", key="auth_password")
    if st.button(auth_tab):
        path = "/auth/login" if auth_tab == "Login" else "/auth/register"
        ok, payload = _api_request("POST", path, payload={"email": email, "password": password})
        if ok and payload.get("token"):
            st.session_state.auth_token = payload["token"]
            ok_me, me_payload = _api_request("GET", "/me", token=st.session_state.auth_token)
            if ok_me:
                st.session_state.auth_user = me_payload
            st.sidebar.success(f"{auth_tab} successful")
            st.rerun()
        else:
            st.sidebar.error(str(payload.get("detail") or f"{auth_tab} failed"))

if st.sidebar.button("Logout"):
    st.session_state.auth_token = None
    st.session_state.auth_user = {"user_id": "guest", "email": "guest", "plan": "FREE"}
    _reset_run_state()
    st.rerun()

plan = str((st.session_state.auth_user or {}).get("plan", "FREE")).upper()
ent = _effective_entitlements(plan)
user_id = str(st.session_state.auth_user.get("user_id", "local"))

st.sidebar.write(f"Plan: **{ent.plan}**")
if ent.plan == "FREE" and st.sidebar.button("Upgrade to PRO"):
    if not st.session_state.get("auth_token"):
        st.sidebar.warning("Please login first.")
    else:
        ok, payload = _api_request("POST", "/billing/checkout", token=st.session_state["auth_token"])
        if ok and payload.get("url"):
            st.sidebar.markdown(f"[Open Stripe Checkout]({payload['url']})")
        else:
            st.sidebar.error(str(payload.get("detail") or "Checkout failed"))

st.sidebar.subheader("Assumptions")
fees_pct = st.sidebar.number_input("Fees %", min_value=0.0, max_value=0.5, value=float(st.session_state.profit_cfg["fees_pct"]), step=0.01)
returns_pct = st.sidebar.number_input(
    "Returns allowance %",
    min_value=0.0,
    max_value=0.5,
    value=float(st.session_state.profit_cfg["returns_allowance_pct"]),
    step=0.01,
)
fixed_cost = st.sidebar.number_input(
    "Fixed cost per item",
    min_value=0.0,
    value=float(st.session_state.profit_cfg["fixed_cost_per_item"]),
    step=1.0,
)
edit_shipping = st.sidebar.toggle("Edit shipping tiers (MVP)", value=False)
shipping_tiers = tuple(ProfitConfig().shipping_tiers)
if edit_shipping:
    st.sidebar.caption("Using default deterministic tiers in this MVP build.")

st.sidebar.subheader("Bid Policy")
min_profit_total = st.sidebar.number_input(
    "Min profit total",
    min_value=0.0,
    value=float(st.session_state.bid_policy["min_profit_total"]),
    step=25.0,
)
min_roi_avg = st.sidebar.number_input(
    "Min avg ROI (0 disables)",
    min_value=0.0,
    value=float(st.session_state.bid_policy["min_roi_avg"] or 0.0),
    step=0.05,
)
min_pass_rate = st.sidebar.slider(
    "Min pass rate lines",
    0.0,
    1.0,
    float(st.session_state.bid_policy["min_pass_rate_lines"]),
    0.05,
)
allow_partial = st.sidebar.checkbox("Allow partial", value=bool(st.session_state.bid_policy["allow_partial"]))

st.session_state.profit_cfg = {
    "fees_pct": fees_pct,
    "fixed_cost_per_item": fixed_cost,
    "returns_allowance_pct": returns_pct,
    "shipping_tiers": shipping_tiers,
}
st.session_state.bid_policy = {
    "min_profit_total": min_profit_total,
    "min_roi_avg": (None if min_roi_avg == 0.0 else min_roi_avg),
    "min_roi_per_line": float(st.session_state.bid_policy["min_roi_per_line"]),
    "min_pass_rate_lines": float(min_pass_rate),
    "allow_partial": bool(allow_partial),
}

st.sidebar.subheader("Session")
if st.sidebar.button("New run / reset"):
    _reset_run_state()
    st.rerun()

with st.sidebar.expander("Help (?)"):
    st.write("Upload CSV manifests. PMA maps columns and normalizes titles automatically.")
    st.write("Confidence combines support, price tightness, and manifest alignment.")
    st.write("FREE: session-only picks. PRO: save picks for future manifests.")

hdr_a, hdr_b = st.columns([3, 1])
with hdr_a:
    st.title("Pallet Manifest Analyzer (PMA)")
    st.caption("by Wynn Systems")
with hdr_b:
    st.metric("Plan", ent.plan)
    if ent.plan == "FREE" and st.button("Upgrade", key="upgrade_header"):
        if not st.session_state.get("auth_token"):
            st.warning("Please login first.")
        else:
            ok, payload = _api_request("POST", "/billing/checkout", token=st.session_state["auth_token"])
            if ok and payload.get("url"):
                st.markdown(f"[Open Stripe Checkout]({payload['url']})")
            else:
                st.error(str(payload.get("detail") or "Checkout failed"))

st.subheader("Upload Manifest")
up = st.file_uploader("CSV only", type=["csv"])
if st.button("Run analysis", type="primary", disabled=up is None):
    if up is None:
        st.warning("Choose a CSV file first.")
    else:
        manifest = parse_manifest_csv_bytes(up.getvalue(), filename=up.name)
        lines = _ensure_lines_have_canonical_key(list(manifest.lines))
        st.session_state.manifest = manifest
        st.session_state.manifest_lines = lines
        st.session_state.variant_cards_cache = {}
        st.session_state.variants_index = {}
        st.session_state.session_resolved_map = {}
        st.session_state.debug_meta = {}

        saved = apply_resolutions(lines, store, user_id=user_id)
        st.session_state.saved_resolved_map = saved
        st.session_state.effective_resolved_map = merge_resolutions(saved, st.session_state.session_resolved_map)
        st.success(f"Parsed {len(lines)} lines (errors: {len(manifest.row_errors)}).")

lines = st.session_state.manifest_lines
if not lines:
    st.info("Upload a CSV and click 'Run analysis' to begin.")
    st.stop()

product_lines = [l for l in lines if not l.is_non_product]
if len(product_lines) > ent.max_lines:
    st.error(f"{ent.plan} plan supports up to {ent.max_lines} product lines. Upgrade to PRO.")
    st.stop()

manifest = st.session_state.manifest
if manifest is not None:
    with st.expander("Detected mapping and parse notes"):
        st.write("Mapping:", manifest.mapping)
        if manifest.row_errors:
            st.write("Row errors:", manifest.row_errors)

st.session_state.saved_resolved_map = apply_resolutions(lines, store, user_id=user_id)
st.session_state.effective_resolved_map = merge_resolutions(
    st.session_state.saved_resolved_map,
    st.session_state.session_resolved_map,
)
effective_map = st.session_state.effective_resolved_map
_refresh_variants_index()

st.subheader("Manifest Table")
table_rows = []
for line in lines:
    card, selection = _selected_variant(line.canonical_key)
    summary = summarize_variant_card(card) if card else {}
    unit_cost = _derive_unit_cost(line)
    mode = selection.get("pricing_mode") if isinstance(selection, dict) else None
    table_rows.append(
        {
            "Line #": line.row_index,
            "Item": line.raw_title,
            "Qty": line.qty,
            "Unit Cost": unit_cost,
            "Cost Warn": "missing_cost" if unit_cost is None else "",
            "Selected Comps Price": summary.get("price"),
            "Pricing Mode": mode or "-",
            "N Sold": summary.get("n", 0),
            "Condition Mix": summary.get("condition", "unknown"),
            "Confidence": summary.get("confidence"),
            "Conf Label": _confidence_label(summary.get("confidence")),
            "Status": "non_product" if line.is_non_product else ("resolved" if card else "unresolved"),
        }
    )
st.dataframe(table_rows, use_container_width=True)

st.write("### Row Actions")
for line in lines:
    if line.is_non_product:
        continue
    sel_card, selection = _selected_variant(line.canonical_key)
    left, right = st.columns([4, 1])
    with left:
        st.markdown(f"**[{line.row_index}] {line.raw_title}**")
        if sel_card is not None:
            st.caption(
                f"Selected: {sel_card.label} | mode={selection.get('pricing_mode','median')} | conf={sel_card.confidence:.2f} | n={sel_card.stats.n}"
            )
        else:
            st.caption("No variant selected yet.")
    with right:
        if st.button("View / Change", key=f"open:{line.canonical_key}"):
            st.session_state[f"open_row:{line.canonical_key}"] = not st.session_state.get(f"open_row:{line.canonical_key}", False)

    if st.session_state.get(f"open_row:{line.canonical_key}", False):
        with st.container(border=True):
            if st.button("Generate variant cards", key=f"gen:{line.canonical_key}"):
                cards, meta = build_variant_cards_for_line(
                    line,
                    adapter,
                    max_queries=6,
                    min_comps=20,
                    timeout_seconds=15.0,
                    max_variants=6,
                    user_id=user_id,
                )
                st.session_state.variant_cards_cache[line.canonical_key] = cards
                st.session_state.debug_meta[line.canonical_key] = meta
                _refresh_variants_index()

                if cards and line.canonical_key not in st.session_state.session_resolved_map and line.canonical_key not in st.session_state.saved_resolved_map:
                    top = cards[0]
                    if top.confidence >= AUTO_PICK_THRESHOLD and "bundle" not in top.variant_key:
                        _session_set_selection(line.canonical_key, top.variant_key, "median", None)
                        st.success("Auto-picked top variant for this run. You can still change it.")

            meta = st.session_state.debug_meta.get(line.canonical_key, {})
            if meta:
                with st.expander("Debug meta (queries/comps/errors/warnings)"):
                    st.json(meta)

            cards = st.session_state.variant_cards_cache.get(line.canonical_key, [])
            if not cards:
                st.info("Generate variant cards for this line.")
                continue

            for card in cards:
                st.markdown(f"**{card.label}**")
                c1, c2, c3, c4 = st.columns(4)
                c1.metric("Median", card.stats.median if card.stats.median is not None else "-")
                c2.metric("P25/P75", f"{card.stats.p25} / {card.stats.p75}")
                c3.metric("N sold", card.stats.n)
                c4.metric("Confidence", f"{card.confidence:.2f} ({_confidence_label(card.confidence)})")

                for ex in card.stats.examples[:5]:
                    st.write(f"- ${ex.price:.2f} - {ex.title}")
                with st.expander("Reason"):
                    st.write(card.reason)

                mode = st.radio(
                    f"Pricing mode ({card.variant_key})",
                    options=["median", "conservative", "custom"],
                    horizontal=True,
                    key=f"mode:{line.canonical_key}:{card.variant_key}",
                )
                custom_price = None
                if mode == "custom":
                    custom_price = st.number_input(
                        f"Custom price ({card.variant_key})",
                        min_value=0.0,
                        value=float(card.stats.median or 0.0),
                        step=1.0,
                        key=f"custom:{line.canonical_key}:{card.variant_key}",
                    )

                a1, a2 = st.columns(2)
                with a1:
                    if st.button("Use for this run", key=f"use:{line.canonical_key}:{card.variant_key}"):
                        _session_set_selection(line.canonical_key, card.variant_key, mode, custom_price)
                        st.session_state.effective_resolved_map = merge_resolutions(
                            st.session_state.saved_resolved_map,
                            st.session_state.session_resolved_map,
                        )
                        st.success("Applied for current run.")

                with a2:
                    if st.button("Save for future manifests (PRO)", key=f"save:{line.canonical_key}:{card.variant_key}"):
                        if not ent.can_save_resolutions:
                            st.warning("Upgrade to PRO to save resolution memory.")
                        else:
                            store.upsert(
                                user_id=user_id,
                                canonical_key=line.canonical_key,
                                chosen_variant_key=card.variant_key,
                                pricing_mode=mode,
                                custom_price=custom_price,
                                meta={"picked_from": "home_ui"},
                            )
                            st.session_state.saved_resolved_map = apply_resolutions(lines, store, user_id=user_id)
                            st.session_state.effective_resolved_map = merge_resolutions(
                                st.session_state.saved_resolved_map,
                                st.session_state.session_resolved_map,
                            )
                            st.success("Saved to memory.")

                similar = [l for l in lines if (not l.is_non_product) and l.canonical_key != line.canonical_key]
                keys = [l.canonical_key for l in similar]
                selected = st.multiselect(
                    "Bulk apply to similar lines (this run)",
                    options=keys,
                    key=f"bulk_keys:{line.canonical_key}:{card.variant_key}",
                )
                b1, b2 = st.columns(2)
                with b1:
                    if st.button("Bulk apply (session)", key=f"bulk_session:{line.canonical_key}:{card.variant_key}"):
                        for ck in selected:
                            _session_set_selection(ck, card.variant_key, mode, custom_price)
                        st.session_state.effective_resolved_map = merge_resolutions(
                            st.session_state.saved_resolved_map,
                            st.session_state.session_resolved_map,
                        )
                        st.success(f"Applied to {len(selected)} lines for this run.")
                with b2:
                    if st.button("Bulk save (PRO)", key=f"bulk_save:{line.canonical_key}:{card.variant_key}"):
                        if not ent.can_save_resolutions:
                            st.warning("Upgrade to PRO to save bulk memory.")
                        else:
                            n = store.bulk_upsert(
                                user_id=user_id,
                                canonical_keys=selected,
                                chosen_variant_key=card.variant_key,
                                pricing_mode=mode,
                                custom_price=custom_price,
                                meta={"bulk_apply": True},
                            )
                            st.session_state.saved_resolved_map = apply_resolutions(lines, store, user_id=user_id)
                            st.session_state.effective_resolved_map = merge_resolutions(
                                st.session_state.saved_resolved_map,
                                st.session_state.session_resolved_map,
                            )
                            st.success(f"Saved {n} keys.")

            st.divider()

effective_map = st.session_state.effective_resolved_map
profit_cfg = ProfitConfig(
    fees_pct=fees_pct,
    fixed_cost_per_item=fixed_cost,
    returns_allowance_pct=returns_pct,
    shipping_tiers=shipping_tiers,
)
bid_policy = BidPolicy(
    min_profit_total=min_profit_total,
    min_roi_avg=None if min_roi_avg == 0.0 else min_roi_avg,
    min_pass_rate_lines=float(min_pass_rate),
    allow_partial=allow_partial,
)

report = compute_decision_report(
    lines,
    resolved_map=effective_map,
    variants_by_key=st.session_state.variants_index,
    profit_config=profit_cfg,
    bid_policy=bid_policy,
)
st.session_state.report = report

resolved_count, total_product = count_resolved_lines(lines, effective_map, st.session_state.variants_index)
st.subheader("Live Decision")
r1, r2, r3, r4, r5 = st.columns(5)
r1.metric("Resolved", f"{resolved_count}/{total_product}")
r2.metric("Decision", report.decision)
r3.metric("Max Bid", report.recommended_max_bid if report.recommended_max_bid is not None else "-")
r4.metric("Expected Profit", report.total_expected_profit if report.total_expected_profit is not None else "-")
r5.metric("Avg ROI", report.avg_roi if report.avg_roi is not None else "-")

if ent.watermark:
    st.warning(WATERMARK_TEXT)

if report.reasons:
    with st.expander("Reasons"):
        for r in report.reasons:
            st.write("-", r)

st.write("### Export")
csv_text = profit_report_to_csv(report)
if ent.can_export_csv:
    st.download_button("Download CSV", data=csv_text, file_name="pma_report.csv", mime="text/csv")
else:
    st.button("Download CSV (PRO only)", disabled=True)
    st.caption("Upgrade to PRO to unlock export.")

if ent.can_share:
    if st.button("Create share link"):
        payload = {"report": _to_jsonable(report)}
        token = share_store.save_report(payload)
        st.success("Share link created.")
        st.code(f"?share={token}")
else:
    st.button("Create share link (PRO only)", disabled=True)

audit.log_run(
    str(st.session_state.auth_user.get("user_id", "guest")),
    report,
    manifest_filename=getattr(st.session_state.manifest, "filename", None),
    line_count=len(lines),
)

st.divider()
st.caption("© Wynn Systems")
with st.expander("About"):
    st.write("Pallet Manifest Analyzer (PMA) by Wynn Systems.")
    st.write("Data sources: uploaded manifest CSVs and eBay sold comps via Scout collector integration.")
