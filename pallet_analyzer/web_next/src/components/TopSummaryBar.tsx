import { Button } from "@/components/ui/button";

type TopSummaryBarProps = {
  resolved: number;
  totalProduct: number;
  needsReview: number;
  missingCost: number;
  nonProduct: number;
  memoryApplied: number;
  memorySuggested: number;
  deltaVsMaxBid?: number | null;
  onStartReviewQueue: () => void;
};

export function TopSummaryBar({
  resolved,
  totalProduct,
  needsReview,
  missingCost,
  nonProduct,
  memoryApplied,
  memorySuggested,
  deltaVsMaxBid,
  onStartReviewQueue
}: TopSummaryBarProps) {
  const deltaLabel =
    deltaVsMaxBid == null ? "—" : deltaVsMaxBid > 0 ? `$${deltaVsMaxBid.toFixed(2)} over max bid` : `$${Math.abs(deltaVsMaxBid).toFixed(2)} under max bid`;
  return (
    <div className="sticky top-0 z-20 rounded border border-slate-200 bg-white p-3">
      <div className="flex flex-wrap items-center gap-3 text-xs text-slate-700">
        <span>Resolved: <strong>{resolved}/{totalProduct}</strong></span>
        <span>Needs review: <strong>{needsReview}</strong></span>
        <span>Missing cost: <strong>{missingCost}</strong></span>
        <span>Non-product: <strong>{nonProduct}</strong></span>
        <span>Memory: applied <strong>{memoryApplied}</strong>, suggested <strong>{memorySuggested}</strong></span>
        <span title="Delta = Current all-in cost − Recommended max bid">Bid delta: <strong>{deltaLabel}</strong></span>
        {needsReview > 0 ? (
          <Button size="sm" onClick={onStartReviewQueue}>Start Review Queue</Button>
        ) : null}
      </div>
    </div>
  );
}
