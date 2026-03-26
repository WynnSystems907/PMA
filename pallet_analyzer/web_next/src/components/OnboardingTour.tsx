import { Button } from "@/components/ui/button";

type OnboardingTourProps = {
  open: boolean;
  onDismiss: () => void;
};

export function OnboardingTour({ open, onDismiss }: OnboardingTourProps) {
  if (!open) return null;
  return (
    <div className="rounded-md border border-sky-200 bg-sky-50 p-3 text-sm text-sky-900">
      <div className="mb-2 font-medium">Quick start (2 minutes)</div>
      <ol className="list-decimal space-y-1 pl-5 text-xs">
        <li>Use sample manifest or upload your CSV.</li>
        <li>Open Review Queue and confirm a few suggested rows.</li>
        <li>Check Decision + Max Bid in the report panel.</li>
      </ol>
      <div className="mt-3 flex justify-end">
        <Button size="sm" variant="secondary" onClick={onDismiss}>
          Dismiss tour
        </Button>
      </div>
    </div>
  );
}
