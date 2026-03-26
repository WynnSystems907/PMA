import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import type { RunReportResponse } from "@/lib/types";
import { WatermarkBadge } from "@/components/WatermarkBadge";
import type { RunBidConfig } from "@/lib/types";

type ReportPanelProps = {
  reportResponse: RunReportResponse | null;
  canExport: boolean;
  canShare: boolean;
  canSharePreview?: boolean;
  onExportCsv: () => void;
  onExportPdf: () => void;
  onShare: () => void;
  onSharePreview?: () => void;
  shareUrl: string | null;
  shareExpiresAt: string | null;
  allowPartial: boolean;
  onToggleAllowPartial: (v: boolean) => void;
  onJumpReview: () => void;
  onJumpMissingCost: () => void;
  onCollapse?: () => void;
  bidConfig?: RunBidConfig | null;
};

function fmtMoney(v: number | null): string {
  if (v === null || Number.isNaN(v)) {
    return "-";
  }
  return `$${v.toFixed(2)}`;
}

function fmtPct(v: number | null): string {
  if (v === null || Number.isNaN(v)) {
    return "-";
  }
  return `${(v * 100).toFixed(1)}%`;
}

export function ReportPanel({
  reportResponse,
  canExport,
  canShare,
  canSharePreview,
  onExportCsv,
  onExportPdf,
  onShare,
  onSharePreview,
  shareUrl,
  shareExpiresAt,
  allowPartial,
  onToggleAllowPartial,
  onJumpReview,
  onJumpMissingCost,
  onCollapse,
  bidConfig
}: ReportPanelProps) {
  const r = reportResponse?.report ?? null;
  const s = reportResponse?.summary ?? null;
  const incomplete = r?.decision === "incomplete";
  const bidSummary = r?.current_bid_summary;
  const allocSummary = r?.allocation_summary;
  const delta = bidSummary?.delta_vs_max_bid ?? null;
  const deltaText = delta == null ? "—" : delta > 0 ? `$${delta.toFixed(2)} over max bid` : `$${Math.abs(delta).toFixed(2)} under max bid`;
  const maxBid = r?.recommended_max_bid ?? null;
  const currentAllIn = bidSummary?.all_in_cost ?? bidConfig?.all_in_cost ?? null;
  return (
    <Card className="h-full">
      <CardHeader className="relative">
        <CardTitle>Decision Panel</CardTitle>
        <CardDescription>Live run-level pricing summary.</CardDescription>
        {onCollapse ? (
          <button
            type="button"
            className="absolute left-4 top-4 rounded border border-slate-200 px-2 py-1 text-xs text-slate-600 hover:bg-slate-50 focus-visible:ring-2 focus-visible:ring-sky-400"
            onClick={onCollapse}
            aria-label="Collapse decision panel"
            title="Collapse decision panel (Shift+])"
          >
            Collapse
          </button>
        ) : null}
        <WatermarkBadge visible={!canExport} />
      </CardHeader>
      <CardContent className="space-y-2 text-sm text-slate-700">
        <p>
          Decision: <strong>{r?.decision ?? "-"}</strong>
        </p>
        <p>
          Recommended Max Bid: <strong>{fmtMoney(r?.recommended_max_bid ?? null)}</strong>
        </p>
        <p>
          Total Expected Profit: <strong>{fmtMoney(r?.total_expected_profit ?? null)}</strong>
        </p>
        <p>
          Avg ROI: <strong>{fmtPct(r?.avg_roi ?? null)}</strong>
        </p>
        <p>
          Pass Rate: <strong>{fmtPct(r?.pass_rate ?? null)}</strong>
        </p>
        <p>
          Resolved: <strong>{s ? `${s.resolved_lines}/${s.total_product_lines}` : "-"}</strong>
        </p>
        <div className="rounded-md border border-slate-200 bg-slate-50 p-2 text-xs text-slate-700">
          <div className="mb-1 font-medium">At current bid</div>
          <p>Current all-in cost: <strong>{fmtMoney(currentAllIn)}</strong></p>
          <p>Recommended max bid: <strong>{fmtMoney(maxBid)}</strong></p>
          <p>Profit at bid: <strong>{fmtMoney(bidSummary?.profit_at_bid ?? null)}</strong></p>
          <p>Avg ROI at bid: <strong>{fmtPct(bidSummary?.roi_at_bid ?? null)}</strong></p>
          <p
            title={
              delta == null
                ? "Delta = Current all-in cost − Recommended max bid. Resolve costs/variants to compute delta."
                : delta > 0
                ? "Delta = Current all-in cost − Recommended max bid. You are paying more than the model's max bid recommendation."
                : "Delta = Current all-in cost − Recommended max bid."
            }
          >
            Delta vs max bid: <strong>{deltaText}</strong>
          </p>
          {allocSummary ? (
            <p className="text-slate-600">
              Allocation: {allocSummary.method} | allocated {allocSummary.allocated_lines}, excluded unresolved {allocSummary.excluded_unresolved}
            </p>
          ) : null}
          {(bidSummary?.all_in_cost == null && s && s.missing_cost > 0) ? (
            <p className="text-amber-700">Enter bid to compute ROI for missing-cost items.</p>
          ) : null}
        </div>
        {incomplete ? (
          <div className="space-y-2 rounded-md border border-amber-200 bg-amber-50 p-2 text-amber-900">
            <p>Resolve blockers to compute max bid.</p>
            <p className="text-xs">
              Needs review: <strong>{s?.needs_review ?? 0}</strong> | Missing cost: <strong>{s?.missing_cost ?? 0}</strong>
            </p>
            <div className="flex gap-2">
              <Button size="sm" variant="secondary" onClick={onJumpReview}>
                Jump to review
              </Button>
              <Button size="sm" variant="secondary" onClick={onJumpMissingCost}>
                Jump missing cost
              </Button>
            </div>
          </div>
        ) : null}
        <label className="inline-flex items-center gap-2 text-xs text-slate-700">
          <input type="checkbox" checked={allowPartial} onChange={(e) => onToggleAllowPartial(e.target.checked)} className="h-4 w-4" />
          Allow partial report (uses resolved subset)
        </label>
        <div className="rounded-md border border-slate-200 bg-slate-50 p-2 text-xs text-slate-600">
          <div className="mb-1 font-medium">Assumptions (compact)</div>
          <div className="flex gap-2">
            <input className="h-8 w-20 rounded border border-slate-300 px-2" defaultValue="13%" />
            <input className="h-8 w-20 rounded border border-slate-300 px-2" defaultValue="3%" />
            <input className="h-8 w-24 rounded border border-slate-300 px-2" defaultValue="$0 fixed" />
            <Button size="sm" variant="secondary">Reset defaults</Button>
          </div>
        </div>
        {r?.reasons?.length ? (
          <div className="space-y-1">
            <p className="font-medium">Reasons</p>
            {r.reasons.slice(0, 4).map((reason, idx) => (
              <p key={`${idx}-${reason}`} className="text-xs text-slate-600">
                - {reason}
              </p>
            ))}
          </div>
        ) : null}
        <div className="space-y-2 pt-2">
          <div className="flex gap-2">
            <Button size="sm" variant="secondary" onClick={onExportCsv} disabled={!canExport}>
              Export CSV
            </Button>
            <Button size="sm" variant="secondary" onClick={onExportPdf} disabled={!canExport}>
              Export PDF
            </Button>
            {canShare ? (
              <Button size="sm" onClick={onShare}>
                Share
              </Button>
            ) : (
              <Button size="sm" variant="secondary" onClick={onSharePreview} disabled={!canSharePreview}>
                Share Preview
              </Button>
            )}
          </div>
          {!canExport || !canShare ? <p className="text-xs text-amber-700">Upgrade to PRO to unlock full export/share.</p> : null}
          {shareUrl ? (
            <div className="rounded-md border border-slate-200 bg-slate-50 p-2 text-xs">
              <p>Share link: {shareUrl}</p>
              {shareExpiresAt ? <p>Expires: {shareExpiresAt}</p> : null}
            </div>
          ) : null}
        </div>
      </CardContent>
    </Card>
  );
}

