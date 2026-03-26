import { ChevronLeft, ChevronRight, PanelLeft, PanelRight } from "lucide-react";
import type { ReactNode } from "react";

import { Button } from "@/components/ui/button";

type CollapsibleRailProps = {
  side: "left" | "right";
  onExpand: () => void;
  ariaLabel?: string;
  children?: ReactNode;
};

export function CollapsibleRail({ side, onExpand, ariaLabel, children }: CollapsibleRailProps) {
  const isLeft = side === "left";
  const label = ariaLabel ?? (isLeft ? "Expand settings panel" : "Expand decision panel");
  return (
    <div className="flex h-full w-[52px] flex-col items-center rounded-lg border border-slate-200 bg-white py-3 shadow-sm transition-all">
      <Button
        type="button"
        variant="ghost"
        size="sm"
        onClick={onExpand}
        aria-label={label}
        title={label}
        className="h-9 w-9 rounded-full p-0 focus-visible:ring-2 focus-visible:ring-sky-400"
      >
        {isLeft ? <PanelLeft className="h-4 w-4" /> : <PanelRight className="h-4 w-4" />}
        {isLeft ? <ChevronRight className="h-3 w-3" /> : <ChevronLeft className="h-3 w-3" />}
      </Button>
      {children ? <div className="mt-2 flex w-full flex-col items-center gap-1">{children}</div> : null}
    </div>
  );
}
