import { useMemo, useState } from "react";

import { Button } from "@/components/ui/button";
import type { RunLineDTO } from "@/lib/types";

type BulkToolsProps = {
  lines: RunLineDTO[];
  onApplyFill: (opts: { mode: "all_missing" | "filtered_missing"; value: number; onlyNeedsReview: boolean }) => Promise<void> | void;
  busy?: boolean;
};

export function BulkTools({ lines, onApplyFill, busy = false }: BulkToolsProps) {
  const [value, setValue] = useState("10");
  const [onlyNeedsReview, setOnlyNeedsReview] = useState(false);
  const missingAll = useMemo(
    () => lines.filter((l) => !l.is_non_product && (l.unit_cost == null || l.unit_cost <= 0) && l.qty > 0).length,
    [lines]
  );
  const missingFiltered = useMemo(
    () =>
      lines.filter(
        (l) =>
          !l.is_non_product &&
          (l.unit_cost == null || l.unit_cost <= 0) &&
          l.qty > 0 &&
          (l.status === "NEEDS_REVIEW" || l.status === "MEMORY_SUGGESTED" || l.status === "NO_COMPS" || l.status === "MISSING_COST")
      ).length,
    [lines]
  );
  const targetCount = onlyNeedsReview ? missingFiltered : missingAll;

  return (
    <div className="space-y-2 rounded border border-slate-200 p-2">
      <p className="text-xs font-semibold uppercase text-slate-500">Bulk tools</p>
      <label className="block text-xs text-slate-700">
        Fill missing unit cost
        <input
          type="number"
          min={0.01}
          step={0.01}
          value={value}
          onChange={(e) => setValue(e.target.value)}
          className="mt-1 h-8 w-full rounded border border-slate-300 px-2 text-sm"
        />
      </label>
      <label className="inline-flex items-center gap-2 text-xs text-slate-700">
        <input type="checkbox" checked={onlyNeedsReview} onChange={(e) => setOnlyNeedsReview(e.target.checked)} className="h-4 w-4" />
        Apply only to Needs Review rows
      </label>
      <p className="text-xs text-slate-500">Will affect about {targetCount} rows.</p>
      <Button
        size="sm"
        variant="secondary"
        disabled={busy || targetCount <= 0}
        onClick={async () => {
          const n = Number(value);
          if (!Number.isFinite(n) || n <= 0) return;
          await onApplyFill({
            mode: onlyNeedsReview ? "filtered_missing" : "all_missing",
            value: n,
            onlyNeedsReview,
          });
        }}
      >
        Apply
      </Button>
    </div>
  );
}

