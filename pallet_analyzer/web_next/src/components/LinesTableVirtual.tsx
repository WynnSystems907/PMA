import { useEffect, useMemo, useRef, useState } from "react";

import { RowRenderer, ROW_GRID_TEMPLATE, ROW_HEIGHT } from "@/components/RowRenderer";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { PatchRunLineRequest, RunLineDTO } from "@/lib/types";

const OVERSCAN = 10;

type LinesTableVirtualProps = {
  lines: RunLineDTO[];
  allRowsCount: number;
  showOnlyNeedsReview: boolean;
  roiFilterActive?: boolean;
  roiByLineId?: Map<string, { roi: number | null; profit: number | null; expected_sale_price: number | null }>;
  costBasisByLineId?: Map<string, "manifest" | "allocated" | "none">;
  minItemRoiPct?: number;
  editedLineIds: Set<string>;
  focusLineId: string | null;
  canSaveMemory: boolean;
  onPatchedEdit: (lineId: string, patch: PatchRunLineRequest) => void;
  onOpenVariants: (line: RunLineDTO) => void;
  onSaveChoice: (line: RunLineDTO) => void;
  onConfirmSuggested: (line: RunLineDTO) => void;
};

export function LinesTableVirtual({
  lines,
  allRowsCount,
  showOnlyNeedsReview,
  roiFilterActive = false,
  roiByLineId,
  costBasisByLineId,
  minItemRoiPct = 20,
  editedLineIds,
  focusLineId,
  canSaveMemory,
  onPatchedEdit,
  onOpenVariants,
  onSaveChoice,
  onConfirmSuggested
}: LinesTableVirtualProps) {
  const scrollRef = useRef<HTMLDivElement | null>(null);
  const [scrollTop, setScrollTop] = useState(0);
  const [viewportHeight, setViewportHeight] = useState(560);

  const totalHeight = lines.length * ROW_HEIGHT;
  const visibleCount = Math.ceil(viewportHeight / ROW_HEIGHT);
  const startIndex = Math.max(0, Math.floor(scrollTop / ROW_HEIGHT) - OVERSCAN);
  const endIndex = Math.min(lines.length, startIndex + visibleCount + OVERSCAN * 2);
  const windowed = useMemo(() => lines.slice(startIndex, endIndex), [lines, startIndex, endIndex]);

  useEffect(() => {
    const el = scrollRef.current;
    if (!el) return;
    const onScroll = () => setScrollTop(el.scrollTop);
    onScroll();
    el.addEventListener("scroll", onScroll, { passive: true });
    const ro = new ResizeObserver((entries) => {
      const h = entries[0]?.contentRect?.height;
      if (h) setViewportHeight(Math.max(200, Math.floor(h)));
    });
    ro.observe(el);
    return () => {
      el.removeEventListener("scroll", onScroll);
      ro.disconnect();
    };
  }, []);

  useEffect(() => {
    if (!focusLineId || !scrollRef.current) return;
    const idx = lines.findIndex((l) => l.line_id === focusLineId);
    if (idx < 0) return;
    const target = Math.max(0, idx * ROW_HEIGHT - Math.floor(viewportHeight / 2) + Math.floor(ROW_HEIGHT / 2));
    scrollRef.current.scrollTo({ top: target, behavior: "smooth" });
  }, [focusLineId, lines, viewportHeight]);

  return (
    <Card>
      <CardHeader>
        <CardTitle>Manifest Lines</CardTitle>
      </CardHeader>
      <CardContent className="space-y-2">
        <div className="text-xs text-slate-500">
          {showOnlyNeedsReview || roiFilterActive ? `Showing ${lines.length} / ${allRowsCount} rows` : `Showing ${lines.length} rows`}
        </div>
        <div className="overflow-x-auto">
          <div className="min-w-[1500px] rounded border border-slate-200">
            <div
              className="sticky top-0 z-10 grid h-10 items-center border-b border-slate-200 bg-slate-50 px-2 text-[11px] uppercase tracking-wide text-slate-600"
              style={{ gridTemplateColumns: ROW_GRID_TEMPLATE }}
            >
              <div>!</div>
              <div>Order</div>
              <div>Item</div>
              <div>Qty</div>
              <div>Unit Cost</div>
              <div>Cost basis</div>
              <div>Comps Price</div>
              <div>N sold</div>
              <div>Condition</div>
              <div>Confidence</div>
              <div>ROI</div>
              <div>Status</div>
              <div>Why</div>
              <div>Variants</div>
              <div>Edit</div>
              <div>Memory</div>
              <div>Confirm</div>
            </div>
            <div ref={scrollRef} className="relative h-[65vh] overflow-y-auto">
              <div style={{ height: totalHeight, position: "relative" }}>
                <div style={{ position: "absolute", top: startIndex * ROW_HEIGHT, left: 0, right: 0 }}>
                  {windowed.map((line) => (
                    <RowRenderer
                      key={line.line_id}
                      line={line}
                      edited={editedLineIds.has(line.line_id)}
                      roi={roiByLineId?.get(line.line_id)?.roi ?? null}
                      costBasis={costBasisByLineId?.get(line.line_id) ?? "none"}
                      minItemRoiPct={minItemRoiPct}
                      canSaveMemory={canSaveMemory}
                      onPatchedEdit={onPatchedEdit}
                      onOpenVariants={onOpenVariants}
                      onSaveChoice={onSaveChoice}
                      onConfirmSuggested={onConfirmSuggested}
                    />
                  ))}
                </div>
              </div>
            </div>
          </div>
        </div>
      </CardContent>
    </Card>
  );
}
