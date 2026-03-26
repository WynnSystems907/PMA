import { useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { VariantCardDTO } from "@/lib/types";

function fmtMoney(v: number | null): string {
  if (v === null || Number.isNaN(v)) return "-";
  return `$${v.toFixed(2)}`;
}

function confBand(v: number): string {
  if (v >= 0.85) return "High";
  if (v >= 0.65) return "Med";
  return "Low";
}

type VariantCardProps = {
  card: VariantCardDTO;
  onApply: (card: VariantCardDTO) => void;
};

export function VariantCard({ card, onApply }: VariantCardProps) {
  const [expanded, setExpanded] = useState(false);
  return (
    <Card>
      <CardHeader className="pb-2">
        <CardTitle className="text-sm">{card.label}</CardTitle>
      </CardHeader>
      <CardContent className="space-y-2 text-sm">
        <div className="flex flex-wrap gap-2 text-xs">
          <Badge className="border-slate-200 bg-slate-50 text-slate-700">
            conf {card.confidence.toFixed(2)} ({confBand(card.confidence)})
          </Badge>
          <Badge className="border-slate-200 bg-slate-50 text-slate-700">n {card.n}</Badge>
          {card.flags.map((f) => (
            <Badge key={f} className="border-amber-200 bg-amber-50 text-amber-900">
              {f}
            </Badge>
          ))}
        </div>
        <p>
          Median: <strong>{fmtMoney(card.median)}</strong> | Range: {fmtMoney(card.p25)} - {fmtMoney(card.p75)}
        </p>
        {card.examples.length ? (
          <div className="space-y-1 text-xs text-slate-600">
            {card.examples.slice(0, expanded ? 5 : 3).map((ex, idx) => (
              <p key={`${idx}-${ex.title}`}>- {fmtMoney(ex.price)} {ex.title}</p>
            ))}
            {card.examples.length > 3 ? (
              <button className="text-[11px] text-slate-500 underline" onClick={() => setExpanded((v) => !v)}>
                {expanded ? "Show less" : "Show more"}
              </button>
            ) : null}
          </div>
        ) : null}
        <p className="text-xs text-slate-600">{card.reason}</p>
        <Button size="sm" onClick={() => onApply(card)}>
          Apply
        </Button>
      </CardContent>
    </Card>
  );
}

