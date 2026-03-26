export type RoiBand = "green" | "yellow" | "red" | "gray";

export function getRoiBand(roi: number | null | undefined, minPct: number): RoiBand {
  if (roi === null || roi === undefined || Number.isNaN(roi)) return "gray";
  const target = Math.max(0, Number(minPct || 0) / 100);
  const nearFloor = Math.max(0, target - 0.05);
  if (roi >= target) return "green";
  if (roi >= nearFloor) return "yellow";
  return "red";
}
