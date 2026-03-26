type CostBasis = "manifest" | "allocated" | "none";

type CostBasisChipProps = {
  basis: CostBasis;
};

export function CostBasisChip({ basis }: CostBasisChipProps) {
  if (basis === "manifest") {
    return (
      <span
        className="inline-flex items-center rounded-full border border-slate-300 bg-slate-100 px-2 py-0.5 text-[10px] font-medium text-slate-700"
        title="Manifest: cost provided by manifest (or derived from line total)."
      >
        Manifest
      </span>
    );
  }
  if (basis === "allocated") {
    return (
      <span
        className="inline-flex items-center rounded-full border border-sky-300 bg-sky-50 px-2 py-0.5 text-[10px] font-medium text-sky-700"
        title="Allocated: cost allocated from your current all-in bid."
      >
        Allocated
      </span>
    );
  }
  return (
    <span
      className="inline-flex items-center rounded-full border border-slate-200 bg-white px-2 py-0.5 text-[10px] font-medium text-slate-500"
      title="—: cost missing; ROI/profit may be unavailable."
    >
      —
    </span>
  );
}
