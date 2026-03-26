import type { RunLineStatus } from "@/lib/types";
import { memo } from "react";

const LABELS: Record<RunLineStatus, string> = {
  AUTO: "Auto",
  USER: "User",
  MEMORY_APPLIED: "Memory applied",
  MEMORY_SUGGESTED: "Memory suggested",
  NEEDS_REVIEW: "Needs review",
  MISSING_COST: "Missing cost",
  NON_PRODUCT: "Non-product",
  NO_COMPS: "No comps"
};

const CLASSES: Record<RunLineStatus, string> = {
  AUTO: "bg-emerald-100 text-emerald-800 border-emerald-200",
  USER: "bg-cyan-100 text-cyan-900 border-cyan-200",
  MEMORY_APPLIED: "bg-blue-100 text-blue-800 border-blue-200",
  MEMORY_SUGGESTED: "bg-indigo-100 text-indigo-900 border-indigo-200",
  NEEDS_REVIEW: "bg-amber-100 text-amber-900 border-amber-200",
  MISSING_COST: "bg-rose-100 text-rose-900 border-rose-200",
  NON_PRODUCT: "bg-slate-100 text-slate-700 border-slate-200",
  NO_COMPS: "bg-orange-100 text-orange-900 border-orange-200"
};

type StatusChipProps = {
  status: RunLineStatus;
  edited?: boolean;
  memory?: boolean;
};

export const StatusChip = memo(function StatusChip({ status, edited = false, memory = false }: StatusChipProps) {
  return (
    <span className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-xs font-medium ${CLASSES[status]}`}>
      {LABELS[status]}
      {memory ? <span className="rounded bg-blue-200 px-1 text-[10px] text-blue-900">MEMORY</span> : null}
      {edited ? <span className="rounded bg-slate-200 px-1 text-[10px] text-slate-700">User Edited</span> : null}
    </span>
  );
});
