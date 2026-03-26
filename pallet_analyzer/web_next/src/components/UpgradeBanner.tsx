import { Button } from "@/components/ui/button";
import type { BillingStatusResponse } from "@/lib/types";

type UpgradeBannerProps = {
  plan: "FREE" | "PRO";
  billing: BillingStatusResponse | null;
  onUpgrade: () => void;
  onManageBilling: () => void;
};

export function UpgradeBanner({ plan, billing, onUpgrade, onManageBilling }: UpgradeBannerProps) {
  const isPro = plan === "PRO";
  return (
    <div className="rounded-md border border-slate-200 bg-white p-3 text-sm">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <div className="font-medium">Plan: {plan}</div>
          {isPro && billing?.cancel_at_period_end ? (
            <p className="text-xs text-amber-700">Cancels at period end: {billing.current_period_end_utc ?? "unknown"}</p>
          ) : (
            <p className="text-xs text-slate-600">PRO unlocks full share, exports, and saved memory.</p>
          )}
        </div>
        <div className="flex gap-2">
          {!isPro ? (
            <Button size="sm" onClick={onUpgrade}>
              Upgrade to PRO
            </Button>
          ) : null}
          <Button size="sm" variant="secondary" onClick={onManageBilling}>
            Manage billing
          </Button>
        </div>
      </div>
    </div>
  );
}
