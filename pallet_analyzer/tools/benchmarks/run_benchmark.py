from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import time
from pathlib import Path
from typing import Any, Dict, List, Tuple

from fastapi.testclient import TestClient

from pma.domain.models import CompExample, CompStats, VariantCandidate


def _det_variant_for_title(title: str) -> VariantCandidate:
    low = (title or "").lower()
    h = int(hashlib.sha256(low.encode("utf-8")).hexdigest()[:8], 16)
    conf = 0.90 if any(k in low for k in ("iphone", "ipad", "galaxy", "pixel")) else 0.72
    conf = conf - (0.10 if "ambig" in low or "unknown" in low else 0.0)
    n = 18 if conf >= 0.85 else 7
    median = 120.0 + float(h % 80)
    stats = CompStats(
        median=median,
        p25=median * 0.9,
        p75=median * 1.1,
        n=n,
        examples=(CompExample(title="stub-comp", price=median, sold_date=None),),
    )
    return VariantCandidate(
        variant_key=("wifi_128gb_locked_or_unknown_used_single_clean" if conf >= 0.80 else "other_noisy"),
        label="Stub Variant",
        confidence=max(0.0, min(1.0, conf)),
        stats=stats,
        reason="offline_stub",
    )


def _patch_offline_stubs(main_module) -> None:
    class _FakeAdapter:
        def __init__(self, db_path):
            self.db_path = db_path
            self.breaker_name = "ebay_sold_comps"
            self.user_rpm = 30
            self.global_rpm = 120

    def fake_build_variant_cards_for_line(line, adapter, **kwargs):  # noqa: ANN001
        card = _det_variant_for_title(line.raw_title)
        return [card], {
            "query_plan": {},
            "queries_used": ["stub query"],
            "queries_attempted_count": 1,
            "query_winner": "stub query",
            "winner_reason": "offline_stub",
            "comps_source": "cache",
            "comps_count": int(card.stats.n),
            "excluded_counts": {"bundle": 0, "parts": 0, "noisy": (int(card.stats.n) if card.variant_key == "other_noisy" else 0)},
            "duration_ms": 2,
            "errors": [],
            "warnings": [],
        }

    import pma.runs.autopick as autopick

    main_module.comps_adapter = _FakeAdapter(getattr(main_module.comps_adapter, "db_path", ".cache/pma/comps.sqlite3"))
    main_module.build_variant_cards_for_line = fake_build_variant_cards_for_line
    autopick.pipeline.build_variant_cards_for_line = fake_build_variant_cards_for_line


def _iter_csv_files(manifests_path: Path) -> List[Path]:
    if manifests_path.is_file() and manifests_path.suffix.lower() == ".zip":
        import zipfile

        out_dir = manifests_path.parent / f"{manifests_path.stem}_unzipped"
        out_dir.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(manifests_path, "r") as zf:
            zf.extractall(out_dir)
        root = out_dir
    else:
        root = manifests_path
    files = sorted([p for p in root.rglob("*.csv") if p.is_file()], key=lambda p: p.name.lower())
    return files


def run_benchmark(
    *,
    manifests_path: Path,
    output_dir: Path,
    auto_pick_mode: str = "standard",
    allow_partial: bool = True,
    max_manifests: int | None = None,
    offline_stub: bool = True,
) -> Dict[str, Any]:
    output_dir.mkdir(parents=True, exist_ok=True)

    import importlib
    import web_api.main as main

    main = importlib.reload(main)
    if offline_stub:
        _patch_offline_stubs(main)

    client = TestClient(main.app)
    email = "bench_admin@local.test"
    reg = client.post("/auth/register", json={"email": email, "password": "bench-secret"})
    if reg.status_code != 200:
        raise RuntimeError(f"register_failed:{reg.text}")
    token = reg.json()["token"]
    hdr = {"Authorization": f"Bearer {token}"}

    files = _iter_csv_files(manifests_path)
    if max_manifests is not None:
        files = files[: max(0, int(max_manifests))]

    rows: List[Dict[str, Any]] = []
    for fp in files:
        t0 = time.perf_counter()
        cr = client.post("/runs", json={"assumptions": {"version": "assumptions_v1"}, "auto_pick_mode": auto_pick_mode}, headers=hdr)
        if cr.status_code != 200:
            continue
        run_id = cr.json()["run_id"]
        t1 = time.perf_counter()

        up = client.post(
            f"/runs/{run_id}/manifest?auto_pick=true",
            files={"file": (fp.name, fp.read_bytes(), "text/csv")},
            headers=hdr,
        )
        t2 = time.perf_counter()
        if up.status_code != 200:
            continue
        upj = up.json()

        ls = client.get(f"/runs/{run_id}/lines", headers=hdr)
        t3 = time.perf_counter()
        if ls.status_code != 200:
            continue
        lines = ls.json()["lines"]
        summary = ls.json()["summary"]

        rep = client.get(f"/runs/{run_id}/report?allow_partial={'true' if allow_partial else 'false'}", headers=hdr)
        t4 = time.perf_counter()
        if rep.status_code != 200:
            continue

        meta = client.get(f"/runs/{run_id}/meta", headers=hdr)
        comps_summary = (meta.json().get("comps_summary") if meta.status_code == 200 else {}) or {}

        src_counts = {"auto": 0, "user": 0, "memory_applied": 0, "memory_suggested": 0}
        for line in lines:
            src = str((line.get("selected") or {}).get("source") or "AUTO").upper()
            mem_applied = bool((line.get("selected") or {}).get("memory_applied", True))
            if src == "AUTO":
                src_counts["auto"] += 1
            elif src == "USER":
                src_counts["user"] += 1
            elif src == "MEMORY":
                if mem_applied:
                    src_counts["memory_applied"] += 1
                else:
                    src_counts["memory_suggested"] += 1

        rows.append(
            {
                "manifest": fp.name,
                "run_id": run_id,
                "rows_total": int(summary.get("total_lines") or 0),
                "product_rows": int(summary.get("product_lines") or 0),
                "truncated": bool(upj.get("truncated")),
                "resolved_count": int(rep.json().get("summary", {}).get("resolved_lines") or 0),
                "needs_review_count": int(summary.get("needs_review") or 0),
                "missing_cost_count": int(summary.get("missing_cost") or 0),
                "no_comps_count": sum(1 for l in lines if str(l.get("status")) == "NO_COMPS"),
                "source_auto": src_counts["auto"],
                "source_user": src_counts["user"],
                "source_memory_applied": src_counts["memory_applied"],
                "source_memory_suggested": src_counts["memory_suggested"],
                "time_create_run_ms": int((t1 - t0) * 1000),
                "time_upload_ms": int((t2 - t1) * 1000),
                "time_lines_ms": int((t3 - t2) * 1000),
                "time_report_ms": int((t4 - t3) * 1000),
                "cache_hit_rate": comps_summary.get("cached_rate"),
                "comps_statuses": comps_summary.get("statuses_count") or {},
            }
        )

    out_json = output_dir / "bench_results.json"
    out_csv = output_dir / "bench_results.csv"
    out_json.write_text(json.dumps(rows, ensure_ascii=False, sort_keys=True, indent=2), encoding="utf-8")

    fieldnames = [
        "manifest",
        "run_id",
        "rows_total",
        "product_rows",
        "truncated",
        "resolved_count",
        "needs_review_count",
        "missing_cost_count",
        "no_comps_count",
        "source_auto",
        "source_user",
        "source_memory_applied",
        "source_memory_suggested",
        "time_create_run_ms",
        "time_upload_ms",
        "time_lines_ms",
        "time_report_ms",
        "cache_hit_rate",
        "comps_statuses",
    ]
    with out_csv.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        for row in rows:
            rr = dict(row)
            rr["comps_statuses"] = json.dumps(rr["comps_statuses"], sort_keys=True, separators=(",", ":"))
            w.writerow(rr)

    summary = {
        "manifests_run": len(rows),
        "rows_total": sum(int(r["rows_total"]) for r in rows),
        "needs_review_total": sum(int(r["needs_review_count"]) for r in rows),
        "resolved_total": sum(int(r["resolved_count"]) for r in rows),
        "output_json": str(out_json),
        "output_csv": str(out_csv),
    }
    print(json.dumps(summary, sort_keys=True))
    return {"summary": summary, "rows": rows}


def main() -> None:
    ap = argparse.ArgumentParser(description="Run PMA benchmark over a manifests pack.")
    ap.add_argument("--manifests", required=True, help="Path to manifests directory or zip")
    ap.add_argument("--output-dir", default="tools/benchmarks/out", help="Output directory")
    ap.add_argument("--auto-pick-mode", default="standard", choices=["standard", "conservative", "very_conservative"])
    ap.add_argument("--allow-partial", action="store_true", default=False)
    ap.add_argument("--max-manifests", type=int, default=None)
    ap.add_argument("--offline-stub", action="store_true", default=False)
    args = ap.parse_args()

    run_benchmark(
        manifests_path=Path(args.manifests),
        output_dir=Path(args.output_dir),
        auto_pick_mode=args.auto_pick_mode,
        allow_partial=bool(args.allow_partial),
        max_manifests=args.max_manifests,
        offline_stub=bool(args.offline_stub),
    )


if __name__ == "__main__":
    main()
