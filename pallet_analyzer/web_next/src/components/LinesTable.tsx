import { useMemo } from "react";

import { LinesTableVirtual } from "@/components/LinesTableVirtual";
import { getRoiBand } from "@/lib/roiColor";
import type { PatchRunLineRequest, RunLineDTO } from "@/lib/types";

type LinesTableProps = {
  lines: RunLineDTO[];
  showOnlyNeedsReview: boolean;
  showOnlyRoiBelowTarget?: boolean;
  showOnlyRoiNearTarget?: boolean;
  minItemRoiPct?: number;
  roiByLineId?: Map<string, { roi: number | null; profit: number | null; expected_sale_price: number | null }>;
  costBasisByLineId?: Map<string, "manifest" | "allocated" | "none">;
  editedLineIds: Set<string>;
  focusLineId: string | null;
  canSaveMemory: boolean;
  onPatchedEdit: (lineId: string, patch: PatchRunLineRequest) => void;
  onOpenVariants: (line: RunLineDTO) => void;
  onSaveChoice: (line: RunLineDTO) => void;
  onConfirmSuggested: (line: RunLineDTO) => void;
};

export function LinesTable({
  lines,
  showOnlyNeedsReview,
  showOnlyRoiBelowTarget = false,
  showOnlyRoiNearTarget = false,
  minItemRoiPct = 20,
  roiByLineId,
  costBasisByLineId,
  editedLineIds,
  focusLineId,
  canSaveMemory,
  onPatchedEdit,
  onOpenVariants,
  onSaveChoice,
  onConfirmSuggested
  }: LinesTableProps) {
  const filtered = useMemo(() => {
    let out = showOnlyNeedsReview
      ? lines.filter(
          (line) =>
            line.status === "NEEDS_REVIEW" ||
            line.status === "MEMORY_SUGGESTED" ||
            line.status === "NO_COMPS" ||
            line.status === "MISSING_COST"
        )
      : lines;
    if (showOnlyRoiBelowTarget || showOnlyRoiNearTarget) {
      out = out.filter((line) => {
        const roi = roiByLineId?.get(line.line_id)?.roi ?? null;
        const band = getRoiBand(roi, minItemRoiPct);
        if (showOnlyRoiBelowTarget && showOnlyRoiNearTarget) {
          return band === "red" || band === "yellow";
        }
        if (showOnlyRoiBelowTarget && band !== "red") return false;
        if (showOnlyRoiNearTarget && band !== "yellow") return false;
        return true;
      });
    }
    return out;
  }, [lines, showOnlyNeedsReview, showOnlyRoiBelowTarget, showOnlyRoiNearTarget, roiByLineId, minItemRoiPct]);

  return (
    <LinesTableVirtual
      lines={filtered}
      allRowsCount={lines.length}
      showOnlyNeedsReview={showOnlyNeedsReview}
      roiFilterActive={Boolean(showOnlyRoiBelowTarget || showOnlyRoiNearTarget)}
      roiByLineId={roiByLineId}
      costBasisByLineId={costBasisByLineId}
      minItemRoiPct={minItemRoiPct}
      editedLineIds={editedLineIds}
      focusLineId={focusLineId}
      canSaveMemory={canSaveMemory}
      onPatchedEdit={onPatchedEdit}
      onOpenVariants={onOpenVariants}
      onSaveChoice={onSaveChoice}
      onConfirmSuggested={onConfirmSuggested}
    />
  );
}
