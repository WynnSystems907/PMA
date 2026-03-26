import { useMemo, useState } from "react";

import { Button } from "@/components/ui/button";

type RunNameEditorProps = {
  runId: string | null;
  name?: string | null;
  createdAt?: string | null;
  onSave: (nextName: string) => Promise<void> | void;
};

function defaultName(createdAt?: string | null): string {
  if (!createdAt) return "Untitled run";
  const d = new Date(createdAt);
  if (Number.isNaN(d.getTime())) return "Untitled run";
  return `Untitled run ${d.toLocaleString()}`;
}

export function RunNameEditor({ runId, name, createdAt, onSave }: RunNameEditorProps) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState("");
  const shown = useMemo(() => (name && name.trim() ? name.trim() : defaultName(createdAt)), [createdAt, name]);

  if (!runId) return null;

  if (!editing) {
    return (
      <div className="flex items-center gap-2">
        <h2 className="truncate text-lg font-semibold text-slate-900">{shown}</h2>
        <Button
          size="sm"
          variant="secondary"
          onClick={() => {
            setDraft(name?.trim() || "");
            setEditing(true);
          }}
        >
          Rename
        </Button>
      </div>
    );
  }

  return (
    <div className="flex items-center gap-2">
      <input
        className="h-9 w-full min-w-0 rounded border border-slate-300 px-2 text-sm"
        value={draft}
        onChange={(e) => setDraft(e.target.value)}
        placeholder="Run name"
      />
      <Button
        size="sm"
        onClick={async () => {
          const next = draft.trim();
          if (!next) return;
          await onSave(next);
          setEditing(false);
        }}
      >
        Save
      </Button>
      <Button size="sm" variant="secondary" onClick={() => setEditing(false)}>
        Cancel
      </Button>
    </div>
  );
}

