import { useMemo } from "react";

type AutosaveIndicatorProps = {
  saving: boolean;
  updatedAtUtc?: string | null;
};

function relTime(iso?: string | null): string {
  if (!iso) return "Not saved yet";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "Saved";
  const delta = Math.max(0, Math.floor((Date.now() - d.getTime()) / 1000));
  if (delta < 5) return "Saved just now";
  if (delta < 60) return `Saved ${delta}s ago`;
  const m = Math.floor(delta / 60);
  if (m < 60) return `Saved ${m}m ago`;
  const h = Math.floor(m / 60);
  return `Saved ${h}h ago`;
}

export function AutosaveIndicator({ saving, updatedAtUtc }: AutosaveIndicatorProps) {
  const text = useMemo(() => (saving ? "Saving..." : relTime(updatedAtUtc)), [saving, updatedAtUtc]);
  return <div className="text-xs text-slate-600">{text}</div>;
}

