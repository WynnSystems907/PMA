import { AlertTriangle, CircleDot, DollarSign } from "lucide-react";

type RailBadgesProps = {
  side: "left" | "right";
  needsReview?: number;
  missingCost?: number;
  decision?: "buy" | "no_buy" | "incomplete" | string | null;
  assumptionsChanged?: boolean;
};

function decisionLabel(decision: RailBadgesProps["decision"]): string {
  const d = String(decision || "").toLowerCase();
  if (d === "buy") return "YES";
  if (d === "no_buy") return "NO";
  return "-";
}

export function RailBadges({ side, needsReview = 0, missingCost = 0, decision = null, assumptionsChanged = false }: RailBadgesProps) {
  if (side === "left") {
    if (!assumptionsChanged) return null;
    return (
      <span
        className="inline-flex h-4 min-w-4 items-center justify-center rounded-full bg-amber-100 px-1 text-[10px] font-semibold text-amber-800"
        title="Assumptions modified"
        aria-label="Assumptions modified"
      >
        <CircleDot className="h-3 w-3" />
      </span>
    );
  }

  const showNeeds = needsReview > 0;
  const showMissing = missingCost > 0;
  const showDecision = decision !== null && decision !== undefined;
  if (!showNeeds && !showMissing && !showDecision) return null;

  return (
    <>
      {showNeeds ? (
        <span
          className="inline-flex h-5 min-w-5 items-center justify-center rounded-full bg-rose-100 px-1 text-[10px] font-semibold text-rose-700"
          title={`Needs review: ${needsReview}`}
          aria-label={`Needs review: ${needsReview}`}
        >
          <AlertTriangle className="mr-0.5 h-3 w-3" />
          {needsReview}
        </span>
      ) : null}
      {showMissing ? (
        <span
          className="inline-flex h-5 min-w-5 items-center justify-center rounded-full bg-amber-100 px-1 text-[10px] font-semibold text-amber-800"
          title={`Missing cost: ${missingCost}`}
          aria-label={`Missing cost: ${missingCost}`}
        >
          <DollarSign className="mr-0.5 h-3 w-3" />
          {missingCost}
        </span>
      ) : null}
      {showDecision ? (
        <span
          className="inline-flex h-5 min-w-5 items-center justify-center rounded border border-slate-300 bg-slate-50 px-1 text-[10px] font-semibold text-slate-700"
          title={`Decision: ${String(decision || "incomplete")}`}
          aria-label={`Decision: ${String(decision || "incomplete")}`}
        >
          {decisionLabel(decision)}
        </span>
      ) : null}
    </>
  );
}
