import { Button } from "@/components/ui/button";

type SampleManifestCTAProps = {
  disabled?: boolean;
  onUseSample: () => void;
};

export function SampleManifestCTA({ disabled, onUseSample }: SampleManifestCTAProps) {
  return (
    <div className="rounded-md border border-slate-200 bg-slate-50 p-3 text-sm">
      <div className="font-medium">Need a quick demo?</div>
      <p className="mt-1 text-xs text-slate-600">Use a built-in sample manifest and jump straight to review queue.</p>
      <Button size="sm" className="mt-2" variant="secondary" onClick={onUseSample} disabled={disabled}>
        Try sample manifest
      </Button>
    </div>
  );
}
