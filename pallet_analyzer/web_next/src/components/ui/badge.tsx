import type * as React from "react";

import { cn } from "@/lib/utils";

type BadgeProps = React.HTMLAttributes<HTMLSpanElement>;

export function Badge({ className, ...props }: BadgeProps) {
  return <span className={cn("inline-flex rounded-full border px-2 py-0.5 text-xs font-medium", className)} {...props} />;
}
