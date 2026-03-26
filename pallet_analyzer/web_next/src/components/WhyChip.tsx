type WhyChipProps = {
  why?: string;
};

export function WhyChip({ why }: WhyChipProps) {
  const raw = (why || "").trim();
  const text =
    raw === "low_support" ? "Low support" :
    raw === "bundle_heavy" ? "Bundle heavy" :
    raw === "mixed_attributes" ? "Mixed attributes" :
    raw === "low_confidence" ? "Low confidence" :
    raw === "no_comps" ? "No comps" :
    raw === "missing_cost" ? "Missing cost" :
    raw || "Review";
  return (
    <span title={text} className="inline-flex max-w-[220px] truncate rounded border border-slate-200 bg-slate-50 px-2 py-0.5 text-[11px] text-slate-700">
      {text}
    </span>
  );
}
