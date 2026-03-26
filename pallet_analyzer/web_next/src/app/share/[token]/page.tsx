"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";

import { apiGetShare } from "@/lib/api";
import type { ShareViewResponse } from "@/lib/types";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

function fmtMoney(v: number | null): string {
  if (v === null || Number.isNaN(v)) {
    return "-";
  }
  return `$${v.toFixed(2)}`;
}

export default function SharePage() {
  const params = useParams<{ token: string }>();
  const [data, setData] = useState<ShareViewResponse | null>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    const token = String(params?.token || "");
    if (!token) {
      setErr("Missing share token.");
      return;
    }
    apiGetShare(token)
      .then(setData)
      .catch((e) => setErr(String((e as { detail?: unknown }).detail || "Share not found")));
  }, [params]);

  if (err) {
    return <main className="p-6 text-sm text-rose-700">{err}</main>;
  }
  if (!data) {
    return <main className="p-6 text-sm text-slate-600">Loading shared report...</main>;
  }

  const r = data.report;
  return (
    <main className="mx-auto max-w-5xl space-y-4 p-4">
      <h1 className="text-xl font-semibold">Pallet Manifest Analyzer</h1>
      <p className="text-sm text-slate-600">by Wynn Systems (read-only shared view)</p>
      {data.watermark ? (
        <div className="rounded border border-amber-300 bg-amber-50 px-2 py-1 text-xs text-amber-800">PMA Preview by Wynn Systems</div>
      ) : null}
      {data.preview_note ? <p className="text-xs text-slate-600">{data.preview_note}</p> : null}
      <Card>
        <CardHeader>
          <CardTitle>Summary</CardTitle>
        </CardHeader>
        <CardContent className="space-y-1 text-sm">
          <p>Decision: {r.decision}</p>
          <p>Max Bid: {fmtMoney(r.recommended_max_bid)}</p>
          <p>Total Profit: {fmtMoney(r.total_expected_profit)}</p>
          <p>Avg ROI: {r.avg_roi ?? "-"}</p>
          <p>Pass Rate: {r.pass_rate ?? "-"}</p>
          <p>Expires: {data.expires_at_utc}</p>
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>Lines</CardTitle>
        </CardHeader>
        <CardContent className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-xs text-slate-500">
                <th>#</th>
                <th>Item</th>
                <th>Qty</th>
                <th>Unit Cost</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {data.lines.map((l) => (
                <tr key={`${l.order_index}-${l.raw_title}`} className="border-t border-slate-100">
                  <td>{l.order_index + 1}</td>
                  <td>{l.raw_title}</td>
                  <td>{l.qty}</td>
                  <td>{fmtMoney(l.unit_cost)}</td>
                  <td>{l.status}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </CardContent>
      </Card>
    </main>
  );
}
