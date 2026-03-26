"use client";

import { useMemo, useState } from "react";

import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { ResolutionDTO } from "@/lib/types";

type MemoryManagerProps = {
  canManage: boolean;
  items: ResolutionDTO[];
  total: number;
  loading?: boolean;
  onSearch: (q: string) => void;
  onDelete: (canonicalKey: string) => void;
};

export function MemoryManager({ canManage, items, total, loading = false, onSearch, onDelete }: MemoryManagerProps) {
  const [q, setQ] = useState("");
  const list = useMemo(() => items ?? [], [items]);

  return (
    <Card>
      <CardHeader>
        <CardTitle>Saved Memory</CardTitle>
      </CardHeader>
      <CardContent className="space-y-3">
        {!canManage ? <Alert>PRO required to save and manage memory.</Alert> : null}
        <div className="flex gap-2">
          <input
            type="text"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Search canonical key"
            className="h-9 w-full rounded-md border border-slate-300 px-2 text-sm"
            disabled={!canManage}
          />
          <Button
            variant="secondary"
            size="sm"
            onClick={() => onSearch(q)}
            disabled={!canManage}
          >
            Search
          </Button>
        </div>
        <p className="text-xs text-slate-500">Total: {total}</p>
        <div className="max-h-64 space-y-2 overflow-y-auto">
          {loading ? <p className="text-sm text-slate-500">Loading...</p> : null}
          {!loading && !list.length ? <p className="text-sm text-slate-500">No saved resolutions.</p> : null}
          {list.map((m) => (
            <div key={m.canonical_key} className="rounded border border-slate-200 p-2 text-xs">
              <p className="truncate font-medium text-slate-800">{m.canonical_key}</p>
              <p className="text-slate-600">
                {m.chosen_variant_key} | {m.pricing_mode}
              </p>
              <p className="text-slate-500">Behavior: {m.behavior === "AUTO_WHEN_SAFE" ? "Auto when safe" : "Suggest only"}</p>
              <div className="mt-2">
                <Button
                  size="sm"
                  variant="secondary"
                  onClick={() => onDelete(m.canonical_key)}
                  disabled={!canManage}
                >
                  Delete
                </Button>
              </div>
            </div>
          ))}
        </div>
      </CardContent>
    </Card>
  );
}
