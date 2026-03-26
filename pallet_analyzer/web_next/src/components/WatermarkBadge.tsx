export function WatermarkBadge({ visible }: { visible: boolean }) {
  if (!visible) return null;
  return <div className="rounded border border-amber-300 bg-amber-50 px-2 py-1 text-xs text-amber-800">PMA Preview by Wynn Systems</div>;
}
