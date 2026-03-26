import { memo, useCallback } from "react";

import { EditableCell } from "@/components/EditableCell";
import { ProvenancePopover } from "@/components/ProvenancePopover";
import { RoiBadge } from "@/components/RoiBadge";
import { StatusChip } from "@/components/StatusChip";
import { WhyChip } from "@/components/WhyChip";
import { CostBasisChip } from "@/components/CostBasisChip";
import { Button } from "@/components/ui/button";
import { getRoiBand } from "@/lib/roiColor";
import type { PatchRunLineRequest, RunLineDTO } from "@/lib/types";

const GRID_TEMPLATE =
  "36px 72px minmax(220px,1fr) 64px 96px 96px 106px 72px 110px 108px 70px 180px 190px 90px 300px 130px 90px";

function fmtMoney(v: number | null): string {
  if (v === null || Number.isNaN(v)) return "-";
  return `$${v.toFixed(2)}`;
}

function fmtCondition(v: RunLineDTO["derived"]["condition_bucket"]): string {
  if (!v) return "-";
  return v.replaceAll("_", " ");
}

function fmtConfidence(v: number | null): string {
  if (v === null || Number.isNaN(v)) return "-";
  return v >= 0.85 ? "High" : v >= 0.65 ? "Med" : "Low";
}

function editableConditionFromLine(line: RunLineDTO): "new" | "used" | "refurbished" | "for_parts" | "unknown" | null {
  const raw = line.selected.condition_override ?? line.derived.condition_bucket ?? "unknown";
  if (raw === "broken" || raw === "bundle") return "unknown";
  return raw;
}

type RowRendererProps = {
  line: RunLineDTO;
  edited: boolean;
  roi: number | null;
  costBasis: "manifest" | "allocated" | "none";
  minItemRoiPct: number;
  canSaveMemory: boolean;
  onPatchedEdit: (lineId: string, patch: PatchRunLineRequest) => void;
  onOpenVariants: (line: RunLineDTO) => void;
  onSaveChoice: (line: RunLineDTO) => void;
  onConfirmSuggested: (line: RunLineDTO) => void;
};

export const ROW_HEIGHT = 52;
export const ROW_GRID_TEMPLATE = GRID_TEMPLATE;

export const RowRenderer = memo(function RowRenderer({
  line,
  edited,
  roi,
  costBasis,
  minItemRoiPct,
  canSaveMemory,
  onPatchedEdit,
  onOpenVariants,
  onSaveChoice,
  onConfirmSuggested
}: RowRendererProps) {
  const onChangeCondition = useCallback(
    (next: "new" | "used" | "refurbished" | "for_parts" | "unknown" | null) => {
      onPatchedEdit(line.line_id, { condition_override: next });
    },
    [line.line_id, onPatchedEdit]
  );
  const onChangePricing = useCallback(
    (next: "median" | "conservative" | "custom") => {
      onPatchedEdit(line.line_id, { pricing_mode: next });
    },
    [line.line_id, onPatchedEdit]
  );
  const onChangeCustom = useCallback(
    (next: number | null) => {
      onPatchedEdit(line.line_id, { custom_price: next, pricing_mode: "custom" });
    },
    [line.line_id, onPatchedEdit]
  );
  const openVariants = useCallback(() => onOpenVariants(line), [line, onOpenVariants]);
  const saveChoice = useCallback(() => onSaveChoice(line), [line, onSaveChoice]);
  const confirm = useCallback(() => onConfirmSuggested(line), [line, onConfirmSuggested]);
  const needsAttention =
    line.status === "NEEDS_REVIEW" ||
    line.status === "MEMORY_SUGGESTED" ||
    line.status === "NO_COMPS" ||
    line.status === "MISSING_COST";
  const roiBand = getRoiBand(roi, minItemRoiPct);
  const roiRowBg = roiBand === "green" ? "bg-emerald-50/40" : roiBand === "yellow" ? "bg-amber-50/30" : roiBand === "red" ? "bg-rose-50/25" : "bg-white";
  const rowBg = line.status === "MISSING_COST" ? "bg-rose-50/80" : needsAttention ? "bg-amber-50/50" : roiRowBg;

  return (
    <div
      id={`line-row-${line.line_id}`}
      className={`grid items-center border-b border-slate-100 px-2 text-xs ${rowBg}`}
      style={{ gridTemplateColumns: GRID_TEMPLATE, height: ROW_HEIGHT }}
    >
      <div title={line.why || line.status} className="text-center text-sm">
        {needsAttention ? "!" : ""}
      </div>
      <div className="text-slate-700">{line.order_index + 1}</div>
      <div className="truncate pr-2 text-slate-900">{line.raw_title}</div>
      <div className="text-slate-700">{line.qty}</div>
      <div className="text-slate-700">{fmtMoney(line.unit_cost)}</div>
      <div>
        <CostBasisChip basis={costBasis} />
      </div>
      <div className="text-slate-700">{fmtMoney(line.derived.comps_price)}</div>
      <div className="text-slate-700">{line.derived.n_sold ?? "-"}</div>
      <div className="text-slate-700">{fmtCondition(line.derived.condition_bucket)}</div>
      <div className="text-slate-700" title={line.derived.confidence == null ? "-" : line.derived.confidence.toFixed(3)}>
        {fmtConfidence(line.derived.confidence)}
        <ProvenancePopover
          queryWinner={line.debug_meta?.query_winner ?? null}
          attempts={line.debug_meta?.queries_attempted_count}
          compsSource={line.debug_meta?.comps_source}
          excludedCounts={line.debug_meta?.excluded_counts ?? null}
          durationMs={line.debug_meta?.duration_ms}
        />
      </div>
      <div>
        <RoiBadge roi={roi} band={roiBand} />
      </div>
      <div>
        <StatusChip
          status={line.status}
          edited={edited}
          memory={Boolean(line.derived.resolved_by_memory || line.selected.source === "MEMORY")}
        />
      </div>
      <div>
        <WhyChip why={line.why} />
      </div>
      <div>
        {!line.is_non_product ? (
          <Button size="sm" variant="secondary" onClick={openVariants} className="h-8 px-2 text-xs">
            Variants
          </Button>
        ) : (
          <span className="text-slate-500">-</span>
        )}
      </div>
      <div>
        <EditableCell
          condition={editableConditionFromLine(line)}
          pricingMode={line.selected.pricing_mode}
          customPrice={line.selected.custom_price}
          onChangeCondition={onChangeCondition}
          onChangePricingMode={onChangePricing}
          onChangeCustomPrice={onChangeCustom}
        />
      </div>
      <div>
        {line.selected.variant_key ? (
          <Button size="sm" variant="secondary" onClick={saveChoice} disabled={!canSaveMemory} className="h-8 px-2 text-xs">
            Save {canSaveMemory ? "" : "(PRO)"}
          </Button>
        ) : (
          <span className="text-slate-500">-</span>
        )}
      </div>
      <div>
        {line.status === "MEMORY_SUGGESTED" ? (
          <Button size="sm" variant="secondary" onClick={confirm} className="h-8 px-2 text-xs">
            Confirm
          </Button>
        ) : (
          <span className="text-slate-500">-</span>
        )}
      </div>
    </div>
  );
});
