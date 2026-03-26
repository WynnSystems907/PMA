import type { RoiBand } from "@/lib/roiColor";

function fmtPct(roi: number | null | undefined): string {
  if (roi === null || roi === undefined || Number.isNaN(roi)) return "—";
  return `${(roi * 100).toFixed(0)}%`;
}

const bandCls: Record<RoiBand, string> = {
  green: "bg-emerald-100 text-emerald-800 border-emerald-200",
  yellow: "bg-amber-100 text-amber-800 border-amber-200",
  red: "bg-rose-100 text-rose-800 border-rose-200",
  gray: "bg-slate-100 text-slate-600 border-slate-200"
};

export function RoiBadge({ roi, band }: { roi: number | null | undefined; band: RoiBand }) {
  const display = fmtPct(roi);
  const precise = roi == null || Number.isNaN(roi) ? "—" : `${(roi * 100).toFixed(1)}%`;
  return (
    <span
      className={`inline-flex h-6 min-w-[46px] items-center justify-center rounded border px-1 text-[11px] font-semibold ${bandCls[band]}`}
      title={`Per-item ROI (post fees/returns): ${precise}`}
      aria-label={`Per-item ROI (post fees/returns): ${precise}`}
    >
      {display}
    </span>
  );
}
