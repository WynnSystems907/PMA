import { SlidersHorizontal } from "lucide-react";
import type { ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import type { RunHistoryItem } from "@/lib/types";

type SidebarProps = {
  autoPickMode: "standard" | "conservative" | "very_conservative";
  onChangeAutoPickMode: (mode: "standard" | "conservative" | "very_conservative") => void;
  onNewRun: () => void;
  runs?: RunHistoryItem[];
  onSelectRun?: (runId: string) => void;
  historyPruned?: boolean;
  memorySection?: ReactNode;
  bulkToolsSection?: ReactNode;
  memoryMode?: "SUGGEST" | "AUTO_WHEN_SAFE";
  memoryThreshold?: number;
  canEditMemorySettings?: boolean;
  onChangeMemoryMode?: (mode: "SUGGEST" | "AUTO_WHEN_SAFE") => void;
  onChangeMemoryThreshold?: (value: number) => void;
  onCollapse?: () => void;
  minItemRoiPct?: number;
  onChangeMinItemRoiPct?: (value: number) => void;
  roiFilterBelowTarget?: boolean;
  roiFilterNearTarget?: boolean;
  onToggleRoiFilterBelowTarget?: (value: boolean) => void;
  onToggleRoiFilterNearTarget?: (value: boolean) => void;
  bidConfig?: {
    current_bid: number | null;
    buyers_premium_pct: number | null;
    buyers_premium_fixed: number | null;
    inbound_freight: number | null;
    tax_fees: number | null;
    all_in_cost: number | null;
    allocation_method: "resale_weighted" | "equal_per_unit";
  };
  onPatchBidConfig?: (patch: {
    current_bid?: number | null;
    buyers_premium_pct?: number | null;
    buyers_premium_fixed?: number | null;
    inbound_freight?: number | null;
    tax_fees?: number | null;
    allocation_method?: "resale_weighted" | "equal_per_unit";
  }) => void;
};

export function Sidebar({
  autoPickMode,
  onChangeAutoPickMode,
  onNewRun,
  runs = [],
  onSelectRun,
  historyPruned = false,
  memorySection,
  memoryMode = "AUTO_WHEN_SAFE",
  memoryThreshold = 0.85,
  canEditMemorySettings = false,
  onChangeMemoryMode,
  onChangeMemoryThreshold,
  bulkToolsSection,
  onCollapse,
  minItemRoiPct = 20,
  onChangeMinItemRoiPct,
  roiFilterBelowTarget = false,
  roiFilterNearTarget = false,
  onToggleRoiFilterBelowTarget,
  onToggleRoiFilterNearTarget,
  bidConfig,
  onPatchBidConfig
}: SidebarProps) {
  return (
    <Card className="h-full">
      <CardHeader className="relative">
        <CardTitle className="flex items-center gap-2">
          <SlidersHorizontal className="h-4 w-4" />
          Settings
        </CardTitle>
        {onCollapse ? (
          <button
            type="button"
            className="absolute right-4 top-4 rounded border border-slate-200 px-2 py-1 text-xs text-slate-600 hover:bg-slate-50 focus-visible:ring-2 focus-visible:ring-sky-400"
            onClick={onCollapse}
            aria-label="Collapse settings panel"
            title="Collapse settings panel (Shift+[)"
          >
            Collapse
          </button>
        ) : null}
        <CardDescription>Assumptions and bid policy controls will live here.</CardDescription>
      </CardHeader>
      <CardContent className="space-y-2 text-sm text-slate-600">
        <p>Fees, returns, shipping tiers</p>
        <p>Min profit, min ROI, pass rate</p>
        <div className="space-y-2 pt-2">
          <p className="text-xs font-semibold uppercase text-slate-500">Pallet Bid (all-in)</p>
          <label className="block text-xs text-slate-600">
            Current bid ($)
            <input
              type="number"
              min={0}
              step={1}
              value={bidConfig?.current_bid ?? ""}
              onChange={(e) => onPatchBidConfig?.({ current_bid: e.target.value === "" ? null : Number(e.target.value) })}
              className="mt-1 h-8 w-full rounded border border-slate-300 px-2 text-xs"
            />
          </label>
          <label className="block text-xs text-slate-600">
            Buyer premium (%)
            <input
              type="number"
              min={0}
              step={0.1}
              value={((bidConfig?.buyers_premium_pct ?? 0) * 100).toString()}
              onChange={(e) =>
                onPatchBidConfig?.({
                  buyers_premium_pct:
                    e.target.value === "" ? null : Number(e.target.value) / 100
                })
              }
              className="mt-1 h-8 w-full rounded border border-slate-300 px-2 text-xs"
            />
          </label>
          <label className="block text-xs text-slate-600">
            Buyer premium (fixed $)
            <input
              type="number"
              min={0}
              step={1}
              value={bidConfig?.buyers_premium_fixed ?? ""}
              onChange={(e) => onPatchBidConfig?.({ buyers_premium_fixed: e.target.value === "" ? null : Number(e.target.value) })}
              className="mt-1 h-8 w-full rounded border border-slate-300 px-2 text-xs"
            />
          </label>
          <label className="block text-xs text-slate-600">
            Inbound freight ($)
            <input
              type="number"
              min={0}
              step={1}
              value={bidConfig?.inbound_freight ?? ""}
              onChange={(e) => onPatchBidConfig?.({ inbound_freight: e.target.value === "" ? null : Number(e.target.value) })}
              className="mt-1 h-8 w-full rounded border border-slate-300 px-2 text-xs"
            />
          </label>
          <label className="block text-xs text-slate-600">
            Tax/fees ($)
            <input
              type="number"
              min={0}
              step={1}
              value={bidConfig?.tax_fees ?? ""}
              onChange={(e) => onPatchBidConfig?.({ tax_fees: e.target.value === "" ? null : Number(e.target.value) })}
              className="mt-1 h-8 w-full rounded border border-slate-300 px-2 text-xs"
            />
          </label>
          <label className="block text-xs text-slate-600">
            Allocation method
            <select
              className="mt-1 h-8 w-full rounded border border-slate-300 bg-white px-2 text-xs text-slate-700"
              value={bidConfig?.allocation_method ?? "resale_weighted"}
              onChange={(e) => onPatchBidConfig?.({ allocation_method: e.target.value as "resale_weighted" | "equal_per_unit" })}
            >
              <option value="resale_weighted">Resale-weighted</option>
              <option value="equal_per_unit">Equal per unit</option>
            </select>
          </label>
          <p className="text-[11px] text-slate-500">All-in cost: {bidConfig?.all_in_cost != null ? `$${bidConfig.all_in_cost.toFixed(2)}` : "—"}</p>
          <p className="text-[11px] text-slate-500">Allocated costs are used only for items missing manifest cost.</p>
        </div>
        <div className="space-y-2 pt-2">
          <label htmlFor="auto-pick-mode" className="block text-xs font-semibold uppercase text-slate-500">
            Auto-pick mode
          </label>
          <select
            id="auto-pick-mode"
            className="h-9 w-full rounded-md border border-slate-300 bg-white px-2 text-sm text-slate-700"
            value={autoPickMode}
            onChange={(e) => onChangeAutoPickMode(e.target.value as "standard" | "conservative" | "very_conservative")}
          >
            <option value="standard">Standard</option>
            <option value="conservative">Conservative</option>
            <option value="very_conservative">Very conservative</option>
          </select>
          <Button variant="secondary" size="sm" onClick={onNewRun}>
            New run
          </Button>
        </div>
        <div className="space-y-2 pt-4">
          <p className="text-xs font-semibold uppercase text-slate-500">History</p>
          <div className="max-h-44 space-y-1 overflow-y-auto">
            {runs.map((r) => (
              <button
                key={r.run_id}
                className="w-full rounded border border-slate-200 bg-white px-2 py-1 text-left text-xs hover:bg-slate-50"
                onClick={() => onSelectRun?.(r.run_id)}
              >
                <p className="truncate">{r.name || r.manifest_filename || r.run_id.slice(0, 8)}</p>
                <p className="text-slate-500">{r.decision}</p>
              </button>
            ))}
            {!runs.length ? <p className="text-xs text-slate-400">No runs yet.</p> : null}
          </div>
          {historyPruned ? <p className="text-xs text-amber-700">History limited on FREE plan.</p> : null}
        </div>
        <div className="space-y-2 pt-4">
          <p className="text-xs font-semibold uppercase text-slate-500">Memory behavior</p>
          <select
            className="h-9 w-full rounded-md border border-slate-300 bg-white px-2 text-sm text-slate-700"
            value={memoryMode}
            disabled={!canEditMemorySettings}
            onChange={(e) => onChangeMemoryMode?.(e.target.value as "SUGGEST" | "AUTO_WHEN_SAFE")}
          >
            <option value="AUTO_WHEN_SAFE">Auto-apply when safe</option>
            <option value="SUGGEST">Suggest only</option>
          </select>
          <label className="block text-xs text-slate-600">
            Confidence threshold ({memoryThreshold.toFixed(2)})
            <input
              type="range"
              min={0.7}
              max={0.95}
              step={0.01}
              value={memoryThreshold}
              disabled={!canEditMemorySettings}
              onChange={(e) => onChangeMemoryThreshold?.(Number(e.target.value))}
              className="mt-1 w-full"
            />
          </label>
        </div>
        <div className="pt-2">{bulkToolsSection}</div>
        <div className="space-y-2 pt-4">
          <p className="text-xs font-semibold uppercase text-slate-500">ROI coloring</p>
          <label className="block text-xs text-slate-600">
            Min ROI per item (color)
            <input
              type="number"
              min={0}
              step={1}
              value={minItemRoiPct}
              onChange={(e) => onChangeMinItemRoiPct?.(Number(e.target.value || 0))}
              className="mt-1 h-8 w-full rounded border border-slate-300 px-2 text-xs"
            />
          </label>
          <p className="text-[11px] text-slate-500">Used for row coloring only (does not change decision policy).</p>
          <label className="flex items-center gap-2 text-xs text-slate-700">
            <input type="checkbox" checked={roiFilterBelowTarget} onChange={(e) => onToggleRoiFilterBelowTarget?.(e.target.checked)} />
            Show only below target
          </label>
          <label className="flex items-center gap-2 text-xs text-slate-700">
            <input type="checkbox" checked={roiFilterNearTarget} onChange={(e) => onToggleRoiFilterNearTarget?.(e.target.checked)} />
            Show only near target
          </label>
          <div className="rounded border border-slate-200 bg-slate-50 p-2 text-[11px] text-slate-600">
            <div className="mb-1 font-medium text-slate-700">ROI legend</div>
            <div className="flex flex-wrap items-center gap-2">
              <span className="inline-flex items-center gap-1">
                <span className="inline-block h-2 w-2 rounded-full bg-emerald-500" />
                Green = at/above target
              </span>
              <span className="inline-flex items-center gap-1">
                <span className="inline-block h-2 w-2 rounded-full bg-amber-500" />
                Yellow = within 5 pts
              </span>
              <span className="inline-flex items-center gap-1">
                <span className="inline-block h-2 w-2 rounded-full bg-rose-500" />
                Red = below target
              </span>
              <span className="inline-flex items-center gap-1">
                <span className="inline-block h-2 w-2 rounded-full bg-slate-400" />
                Gray = ROI unavailable
              </span>
            </div>
            <div className="mt-2 mb-1 font-medium text-slate-700">Cost basis legend</div>
            <div className="space-y-1">
              <div>Manifest = cost from manifest (or derived from line total)</div>
              <div>Allocated = cost allocated from your all-in bid</div>
              <div>— = cost missing (ROI unavailable)</div>
            </div>
          </div>
        </div>
        <div className="pt-4">{memorySection}</div>
      </CardContent>
    </Card>
  );
}

