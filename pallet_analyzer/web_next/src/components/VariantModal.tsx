import { useEffect, useMemo, useState } from "react";

import { ProvenancePopover } from "@/components/ProvenancePopover";
import { VariantCard } from "@/components/VariantCard";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Dialog, DialogBody, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import type { RunLineDTO, RunLineVariantsResponse, VariantCardDTO } from "@/lib/types";

type VariantModalProps = {
  open: boolean;
  loading: boolean;
  line: RunLineDTO | null;
  data: RunLineVariantsResponse | null;
  canSaveMemory: boolean;
  defaultMemoryMode: "SUGGEST" | "AUTO_WHEN_SAFE";
  onConfirmSuggested?: () => void;
  onClose: () => void;
  onApply: (
    card: VariantCardDTO,
    applySimilar: boolean,
    saveForFuture: boolean,
    memoryBehavior: "SUGGEST" | "AUTO_WHEN_SAFE"
  ) => void;
};

export function VariantModal({
  open,
  loading,
  line,
  data,
  canSaveMemory,
  defaultMemoryMode,
  onConfirmSuggested,
  onClose,
  onApply
}: VariantModalProps) {
  const [applySimilar, setApplySimilar] = useState(false);
  const [saveForFuture, setSaveForFuture] = useState(false);
  const [memoryBehavior, setMemoryBehavior] = useState<"SUGGEST" | "AUTO_WHEN_SAFE">(defaultMemoryMode);
  const [tab, setTab] = useState<"single" | "bundle" | "other">("single");
  const variants = useMemo(() => data?.variants ?? [], [data]);
  const recommended = useMemo(() => {
    const ranked = [...variants].sort((a, b) => {
      const an = a.flags.includes("bundle") || a.flags.includes("noisy") ? 1 : 0;
      const bn = b.flags.includes("bundle") || b.flags.includes("noisy") ? 1 : 0;
      if (an !== bn) return an - bn;
      if (a.confidence !== b.confidence) return b.confidence - a.confidence;
      return b.n - a.n;
    });
    return ranked[0] ?? null;
  }, [variants]);
  const filtered = useMemo(() => {
    if (tab === "bundle") return variants.filter((v) => v.flags.includes("bundle"));
    if (tab === "other") return variants.filter((v) => v.flags.includes("noisy") || v.variant_key === "other_noisy");
    return variants.filter((v) => !v.flags.includes("bundle") && !v.flags.includes("noisy") && v.variant_key !== "other_noisy");
  }, [variants, tab]);

  useEffect(() => {
    if (open) {
      setApplySimilar(false);
      setSaveForFuture(false);
      setMemoryBehavior(defaultMemoryMode);
      setTab("single");
    }
  }, [open, line?.line_id, defaultMemoryMode]);

  return (
    <Dialog open={open} onClose={onClose}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Variants</DialogTitle>
          <DialogDescription>
            {line?.raw_title ?? "—"} | {line?.canonical_key ?? "—"}
          </DialogDescription>
        </DialogHeader>
        <DialogBody className="space-y-3">
          {loading ? <p className="text-sm text-slate-600">Loading variants...</p> : null}
          {data?.meta?.warnings?.length ? <Alert>{data.meta.warnings.slice(0, 2).join(" | ")}</Alert> : null}
          {data?.meta?.error ? <Alert>{data.meta.error}</Alert> : null}
          {data?.meta ? (
            <div className="rounded border border-slate-200 bg-slate-50 p-2 text-xs text-slate-700">
              Source: {data.meta.comps_source || (data.meta.cached ? "cache" : "live")}
              <ProvenancePopover
                queryWinner={data.meta.query_winner ?? null}
                attempts={data.meta.queries_attempted_count}
                compsSource={data.meta.comps_source}
                excludedCounts={data.meta.excluded_counts ?? null}
                durationMs={data.meta.duration_ms}
              />
            </div>
          ) : null}
          {recommended ? (
            <div className="rounded border border-emerald-200 bg-emerald-50 p-2 text-xs">
              <div className="font-medium text-emerald-900">Recommended</div>
              <div>{recommended.label} | conf {recommended.confidence.toFixed(2)} | n {recommended.n}</div>
            </div>
          ) : null}
          <div className="flex gap-2">
            <Button size="sm" variant={tab === "single" ? "default" : "secondary"} onClick={() => setTab("single")}>
              Single
            </Button>
            <Button size="sm" variant={tab === "bundle" ? "default" : "secondary"} onClick={() => setTab("bundle")}>
              Bundles
            </Button>
            <Button size="sm" variant={tab === "other" ? "default" : "secondary"} onClick={() => setTab("other")}>
              Other
            </Button>
          </div>
          <label className="inline-flex items-center gap-2 text-sm text-slate-700">
            <input type="checkbox" checked={applySimilar} onChange={(e) => setApplySimilar(e.target.checked)} className="h-4 w-4" />
            Apply to similar items in this run
          </label>
          <label className="inline-flex items-center gap-2 text-sm text-slate-700">
            <input
              type="checkbox"
              checked={saveForFuture}
              onChange={(e) => setSaveForFuture(e.target.checked)}
              className="h-4 w-4"
              disabled={!canSaveMemory}
            />
            Save this choice for future manifests {canSaveMemory ? "" : "(PRO)"}
          </label>
          {saveForFuture ? (
            <label className="block text-sm text-slate-700">
              Memory behavior
              <select
                className="mt-1 h-9 w-full rounded-md border border-slate-300 bg-white px-2 text-sm"
                value={memoryBehavior}
                onChange={(e) => setMemoryBehavior(e.target.value as "SUGGEST" | "AUTO_WHEN_SAFE")}
              >
                <option value="AUTO_WHEN_SAFE">Auto-apply when safe (recommended)</option>
                <option value="SUGGEST">Suggest only</option>
              </select>
            </label>
          ) : null}
          <div className="grid grid-cols-1 gap-3">
            {filtered.map((v) => (
              <VariantCard key={v.variant_key} card={v} onApply={(card) => onApply(card, applySimilar, saveForFuture, memoryBehavior)} />
            ))}
          </div>
          {!loading && filtered.length === 0 ? <p className="text-sm text-slate-600">No variants in this view.</p> : null}
        </DialogBody>
        <DialogFooter className="flex justify-end gap-2">
          {line?.status === "MEMORY_SUGGESTED" ? (
            <Button variant="secondary" onClick={onConfirmSuggested}>
              Confirm suggested memory
            </Button>
          ) : null}
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
