import Link from "next/link";
import { Focus } from "lucide-react";

import { Button } from "@/components/ui/button";

type BrandHeaderProps = {
  email?: string;
  plan?: string;
  focusMode?: boolean;
  onToggleFocusMode?: () => void;
};

export function BrandHeader({ email, plan, focusMode = false, onToggleFocusMode }: BrandHeaderProps) {
  return (
    <header className="border-b border-slate-200 bg-white/80 backdrop-blur">
      <div className="mx-auto flex w-full max-w-[1500px] items-center justify-between px-6 py-4">
        <div>
          <h1 className="text-xl font-semibold text-brand-ink">Pallet Manifest Analyzer</h1>
          <p className="text-sm text-slate-600">by Wynn Systems</p>
        </div>
        <div className="flex items-center gap-3">
          <Button
            variant={focusMode ? "default" : "secondary"}
            size="sm"
            onClick={onToggleFocusMode}
            aria-label="Toggle focus mode"
            title="Toggle focus mode (F)"
            className="focus-visible:ring-2 focus-visible:ring-sky-400"
          >
            <Focus className="mr-1 h-4 w-4" />
            Focus
          </Button>
          {plan ? <span className="rounded-full bg-slate-100 px-3 py-1 text-xs font-medium text-slate-700">{plan}</span> : null}
          {email ? <span className="text-sm text-slate-600">{email}</span> : null}
          <Link href="/logout">
            <Button variant="secondary" size="sm">
              Logout
            </Button>
          </Link>
        </div>
      </div>
    </header>
  );
}

