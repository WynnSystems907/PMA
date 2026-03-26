import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { RunLineDTO } from "@/lib/types";

type ReviewQueueProps = {
  queue: RunLineDTO[];
  index: number;
  onPrev: () => void;
  onNext: () => void;
  onSkip: () => void;
  onConfirm: (line: RunLineDTO) => void;
  onMarkUnknown: (line: RunLineDTO) => void;
  onOpenVariants: (line: RunLineDTO) => void;
};

function fmtMoney(v: number | null): string {
  if (v === null || Number.isNaN(v)) return "-";
  return `$${v.toFixed(2)}`;
}

export function ReviewQueue({
  queue,
  index,
  onPrev,
  onNext,
  onSkip,
  onConfirm,
  onMarkUnknown,
  onOpenVariants
}: ReviewQueueProps) {
  if (!queue.length) {
    return (
      <Card>
        <CardContent className="p-4 text-sm text-slate-600">No items in review queue.</CardContent>
      </Card>
    );
  }
  const i = Math.max(0, Math.min(index, queue.length - 1));
  const line = queue[i];
  return (
    <Card>
      <CardHeader>
        <CardTitle>Review Queue {i + 1}/{queue.length}</CardTitle>
      </CardHeader>
      <CardContent className="space-y-3 text-sm">
        <div className="font-medium">{line.raw_title}</div>
        <div className="text-slate-600">
          Qty {line.qty} | Unit cost {fmtMoney(line.unit_cost)} | Status {line.status}
        </div>
        <div className="text-slate-600">Why: {line.why || "Needs review"}</div>
        <div className="flex flex-wrap gap-2">
          <Button size="sm" variant="secondary" onClick={() => onOpenVariants(line)}>Variants</Button>
          <Button size="sm" variant="secondary" onClick={() => onConfirm(line)}>Confirm</Button>
          <Button size="sm" variant="secondary" onClick={() => onMarkUnknown(line)}>Mark Unknown</Button>
          <Button size="sm" variant="secondary" onClick={onSkip}>Skip</Button>
        </div>
        <div className="flex gap-2">
          <Button size="sm" variant="secondary" onClick={onPrev} disabled={i <= 0}>Prev</Button>
          <Button size="sm" variant="secondary" onClick={onNext} disabled={i >= queue.length - 1}>Next</Button>
        </div>
        <div className="text-xs text-slate-500">Shortcuts: J/K or arrows navigate, V variants, Enter confirm, S skip, U mark unknown.</div>
      </CardContent>
    </Card>
  );
}
