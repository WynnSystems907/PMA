type ProvenancePopoverProps = {
  queryWinner?: string | null;
  attempts?: number;
  compsSource?: string;
  excludedCounts?: { bundle?: number; parts?: number; noisy?: number } | null;
  durationMs?: number;
};

export function ProvenancePopover({
  queryWinner,
  attempts,
  compsSource,
  excludedCounts,
  durationMs
}: ProvenancePopoverProps) {
  const src = compsSource || "-";
  return (
    <span
      title={`winner=${queryWinner || "-"} | attempts=${attempts ?? 0} | source=${src} | excluded(bundle/parts/noisy)=${excludedCounts?.bundle ?? 0}/${excludedCounts?.parts ?? 0}/${excludedCounts?.noisy ?? 0} | duration_ms=${durationMs ?? 0}`}
      className="ml-1 inline-flex h-4 w-4 items-center justify-center rounded-full border border-slate-300 bg-slate-50 text-[10px] text-slate-700"
    >
      i
    </span>
  );
}

