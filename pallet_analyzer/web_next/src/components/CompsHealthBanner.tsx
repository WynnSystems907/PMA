import type { RunMetaResponse } from "@/lib/types";

type CompsHealthBannerProps = {
  meta: RunMetaResponse | null;
};

function pct(v: number | null): string {
  if (v === null || Number.isNaN(v)) return "-";
  return `${(v * 100).toFixed(0)}%`;
}

export function CompsHealthBanner({ meta }: CompsHealthBannerProps) {
  if (!meta) return null;
  const g = meta.guardrails;
  const degraded = g.rate_limited || g.breaker_open;
  if (!degraded && meta.comps_summary.total === 0) return null;

  return (
    <div className={`rounded border px-3 py-2 text-xs ${degraded ? "border-amber-300 bg-amber-50 text-amber-900" : "border-slate-200 bg-slate-50 text-slate-700"}`}>
      <div className="flex flex-wrap items-center gap-3">
        {g.rate_limited ? <span>Rate limited, using cached comps{g.retry_after_seconds ? ` (~${Math.ceil(g.retry_after_seconds)}s)` : ""}.</span> : null}
        {g.breaker_open ? <span>eBay fetch paused (breaker open), using cached comps.</span> : null}
        <span>Cache hit rate (60m): {pct(meta.comps_summary.cached_rate)}</span>
      </div>
    </div>
  );
}

