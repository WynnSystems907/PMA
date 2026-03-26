"use client";

import { useEffect, useState } from "react";

import { Alert } from "@/components/ui/alert";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { apiGetAdminDiag, apiGetAdminGuardrails, apiGetAdminMetrics, type ApiError } from "@/lib/api";
import type { AdminDiagResponse, AdminGuardrailsResponse, AdminMetricsResponse } from "@/lib/types";

function errMsg(err: unknown): string {
  if (typeof err === "object" && err !== null && "detail" in err) {
    return String((err as ApiError).detail);
  }
  return "Unexpected error";
}

export default function AdminPage() {
  const [metrics, setMetrics] = useState<AdminMetricsResponse | null>(null);
  const [guardrails, setGuardrails] = useState<AdminGuardrailsResponse | null>(null);
  const [diag, setDiag] = useState<AdminDiagResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    (async () => {
      try {
        const [m, g, d] = await Promise.all([apiGetAdminMetrics(60), apiGetAdminGuardrails(), apiGetAdminDiag()]);
        setMetrics(m);
        setGuardrails(g);
        setDiag(d);
      } catch (err) {
        setError(errMsg(err));
      }
    })();
  }, []);

  return (
    <div className="mx-auto flex w-full max-w-6xl flex-col gap-4 p-6">
      <h1 className="text-2xl font-semibold">Admin Metrics</h1>
      {error ? <Alert>{error}</Alert> : null}
      <Card>
        <CardHeader>
          <CardTitle>Metrics (last 60m)</CardTitle>
        </CardHeader>
        <CardContent>
          <pre className="overflow-x-auto text-xs">{JSON.stringify(metrics, null, 2)}</pre>
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>Guardrails</CardTitle>
        </CardHeader>
        <CardContent>
          <pre className="overflow-x-auto text-xs">{JSON.stringify(guardrails, null, 2)}</pre>
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>Diagnostics</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4 text-sm">
          <div className="grid gap-2 md:grid-cols-2">
            <div>
              <div className="text-xs text-muted-foreground">DB path</div>
              <div className="break-all font-mono text-xs">{diag?.db_path ?? "—"}</div>
            </div>
            <div>
              <div className="text-xs text-muted-foreground">Cache path</div>
              <div className="break-all font-mono text-xs">{diag?.cache_path ?? "—"}</div>
            </div>
            <div>
              <div className="text-xs text-muted-foreground">Schema version</div>
              <div className="font-mono text-xs">{diag?.schema_version ?? "—"}</div>
            </div>
            <div>
              <div className="text-xs text-muted-foreground">Cache hit rate (60m)</div>
              <div className="font-mono text-xs">{diag?.cache_hit_rate_last_60m ?? "—"}</div>
            </div>
            <div>
              <div className="text-xs text-muted-foreground">App version</div>
              <div className="font-mono text-xs">{diag?.version?.app_version ?? "—"}</div>
            </div>
            <div>
              <div className="text-xs text-muted-foreground">Build ref</div>
              <div className="font-mono text-xs">{diag?.version?.build_ref ?? "—"}</div>
            </div>
            <div>
              <div className="text-xs text-muted-foreground">Admin enabled</div>
              <div className="font-mono text-xs">{String(diag?.flags?.PMA_ENABLE_ADMIN ?? false)}</div>
            </div>
            <div>
              <div className="text-xs text-muted-foreground">Breaker open</div>
              <div className="font-mono text-xs">{String(diag?.comps_guardrails?.breaker?.is_open ?? false)}</div>
            </div>
          </div>
          <details>
            <summary className="cursor-pointer text-xs text-muted-foreground">Raw diagnostics JSON</summary>
            <pre className="mt-2 overflow-x-auto text-xs">{JSON.stringify(diag, null, 2)}</pre>
          </details>
        </CardContent>
      </Card>
    </div>
  );
}
