import type {
  AutoPickMode,
  ManifestUploadResponse,
  BatchPatchRequest,
  BatchPatchResponse,
  MemoryListResponse,
  MemoryUpsertRequest,
  PatchRunLineRequest,
  PatchRunLineResponse,
  RunDetailResponse,
  RunsListResponse,
  ShareCreateResponse,
  ShareViewResponse,
  RunCreateResponse,
  RunMetaResponse,
  RunLineVariantsResponse,
  UserSettings,
  RunLinesResponse,
  RunReportResponse,
  BulkFillUnitCostRequest,
  BulkFillUnitCostResponse,
  AdminMetricsResponse,
  AdminGuardrailsResponse,
  AdminDiagResponse,
  BillingStatusResponse,
  PatchRunRequest
} from "@/lib/types";

export type ApiError = {
  detail: string;
  status?: number;
};

export type LoginResponse = {
  token: string;
};

export type MeResponse = {
  user_id: string;
  email: string;
  plan: "FREE" | "PRO";
};

const API_BASE = process.env.NEXT_PUBLIC_PMA_API_BASE_URL || "http://localhost:8000";

function getBrowserToken(): string | null {
  if (typeof window === "undefined") {
    return null;
  }
  return window.localStorage.getItem("pma_token");
}

async function request<T>(path: string, init: RequestInit = {}, explicitToken?: string): Promise<T> {
  const headers = new Headers(init.headers || {});
  const isFormData = typeof FormData !== "undefined" && init.body instanceof FormData;
  if (!isFormData) {
    headers.set("Content-Type", "application/json");
  }
  const token = explicitToken || getBrowserToken();
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers,
    cache: "no-store"
  });

  let data: unknown = {};
  const raw = await res.text();
  if (raw) {
    try {
      data = JSON.parse(raw);
    } catch {
      data = { detail: raw };
    }
  }

  if (!res.ok) {
    const msg = typeof data === "object" && data && "detail" in data ? String((data as { detail?: unknown }).detail) : `HTTP ${res.status}`;
    const err: ApiError = { detail: msg, status: res.status };
    throw err;
  }

  return data as T;
}

async function requestBlob(path: string, init: RequestInit = {}, explicitToken?: string): Promise<Blob> {
  const headers = new Headers(init.headers || {});
  const token = explicitToken || getBrowserToken();
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  const res = await fetch(`${API_BASE}${path}`, { ...init, headers, cache: "no-store" });
  if (!res.ok) {
    const raw = await res.text();
    let detail = raw || `HTTP ${res.status}`;
    try {
      const parsed = JSON.parse(raw);
      if (parsed && typeof parsed.detail !== "undefined") {
        detail = String(parsed.detail);
      }
    } catch {}
    throw { detail, status: res.status } as ApiError;
  }
  return res.blob();
}

export function apiRegister(email: string, password: string): Promise<LoginResponse> {
  return request<LoginResponse>("/auth/register", {
    method: "POST",
    body: JSON.stringify({ email, password })
  });
}

export function apiLogin(email: string, password: string): Promise<LoginResponse> {
  return request<LoginResponse>("/auth/login", {
    method: "POST",
    body: JSON.stringify({ email, password })
  });
}

export function apiMe(token?: string): Promise<MeResponse> {
  return request<MeResponse>("/me", { method: "GET" }, token);
}

export function apiGetMeSettings(): Promise<UserSettings> {
  return request<UserSettings>("/me/settings", { method: "GET" });
}

export function apiPatchMeSettings(body: Partial<UserSettings>): Promise<UserSettings> {
  return request<UserSettings>("/me/settings", {
    method: "PATCH",
    body: JSON.stringify(body)
  });
}

export function apiCreateRun(autoPickMode: AutoPickMode = "standard"): Promise<RunCreateResponse> {
  return request<RunCreateResponse>("/runs", {
    method: "POST",
    body: JSON.stringify({
      assumptions: { version: "assumptions_v1" },
      auto_pick_mode: autoPickMode
    })
  });
}

export function apiPatchRun(
  runId: string,
  body: PatchRunRequest
): Promise<{
  run_id: string;
  name: string | null;
  current_bid: number | null;
  buyers_premium_pct: number | null;
  buyers_premium_fixed: number | null;
  inbound_freight: number | null;
  tax_fees: number | null;
  all_in_cost: number | null;
  allocation_method: "resale_weighted" | "equal_per_unit";
  updated_at_utc: string;
}> {
  return request<{
    run_id: string;
    name: string | null;
    current_bid: number | null;
    buyers_premium_pct: number | null;
    buyers_premium_fixed: number | null;
    inbound_freight: number | null;
    tax_fees: number | null;
    all_in_cost: number | null;
    allocation_method: "resale_weighted" | "equal_per_unit";
    updated_at_utc: string;
  }>(`/runs/${encodeURIComponent(runId)}`, {
    method: "PATCH",
    body: JSON.stringify(body)
  });
}

export function apiGetRunMeta(runId: string, lastMinutes = 60): Promise<RunMetaResponse> {
  const m = Math.max(1, Math.min(24 * 60, Math.trunc(lastMinutes)));
  return request<RunMetaResponse>(`/runs/${encodeURIComponent(runId)}/meta?last_minutes=${m}`, { method: "GET" });
}

export function apiUploadManifest(runId: string, file: File, autoPick = true): Promise<ManifestUploadResponse> {
  const form = new FormData();
  form.append("file", file);
  return request<ManifestUploadResponse>(`/runs/${encodeURIComponent(runId)}/manifest?auto_pick=${autoPick ? "true" : "false"}`, {
    method: "POST",
    body: form
  });
}

export function apiGetRunLines(runId: string): Promise<RunLinesResponse> {
  return request<RunLinesResponse>(`/runs/${encodeURIComponent(runId)}/lines`, { method: "GET" });
}

export function apiPatchRunLine(runId: string, lineId: string, body: PatchRunLineRequest): Promise<PatchRunLineResponse> {
  return request<PatchRunLineResponse>(`/runs/${encodeURIComponent(runId)}/lines/${encodeURIComponent(lineId)}`, {
    method: "PATCH",
    body: JSON.stringify(body)
  });
}

export function apiPatchRunLinesBatch(runId: string, body: BatchPatchRequest): Promise<BatchPatchResponse> {
  return request<BatchPatchResponse>(`/runs/${encodeURIComponent(runId)}/lines:batch`, {
    method: "PATCH",
    body: JSON.stringify(body)
  });
}

export function apiGetRunReport(runId: string, allowPartial = true): Promise<RunReportResponse> {
  return request<RunReportResponse>(
    `/runs/${encodeURIComponent(runId)}/report?allow_partial=${allowPartial ? "true" : "false"}`,
    {
      method: "GET"
    }
  );
}

export function apiBulkFillUnitCost(runId: string, body: BulkFillUnitCostRequest): Promise<BulkFillUnitCostResponse> {
  return request<BulkFillUnitCostResponse>(`/runs/${encodeURIComponent(runId)}/bulk/fill_unit_cost`, {
    method: "POST",
    body: JSON.stringify(body)
  });
}

export function apiGetAdminMetrics(lastMinutes = 1440): Promise<AdminMetricsResponse> {
  const m = Math.max(1, Math.min(10080, Math.trunc(lastMinutes)));
  return request<AdminMetricsResponse>(`/admin/metrics?last_minutes=${m}`, { method: "GET" });
}

export function apiGetAdminGuardrails(): Promise<AdminGuardrailsResponse> {
  return request<AdminGuardrailsResponse>("/admin/guardrails", { method: "GET" });
}

export function apiGetAdminDiag(): Promise<AdminDiagResponse> {
  return request<AdminDiagResponse>("/admin/diag", { method: "GET" });
}

export function apiDownloadDebugBundle(runId: string): Promise<Blob> {
  return requestBlob(`/runs/${encodeURIComponent(runId)}/debug_bundle`, { method: "GET" });
}

export function apiBillingCheckout(): Promise<{ url: string }> {
  return request<{ url: string }>("/billing/checkout", { method: "POST" });
}

export function apiBillingPortal(): Promise<{ url: string }> {
  return request<{ url: string }>("/billing/portal", { method: "POST" });
}

export function apiBillingStatus(): Promise<BillingStatusResponse> {
  return request<BillingStatusResponse>("/billing/status", { method: "GET" });
}

export function apiGetRunLineVariants(
  runId: string,
  lineId: string,
  body: { max_variants?: number; max_examples?: number; refresh?: boolean } = {}
): Promise<RunLineVariantsResponse> {
  return request<RunLineVariantsResponse>(`/runs/${encodeURIComponent(runId)}/lines/${encodeURIComponent(lineId)}/variants`, {
    method: "POST",
    body: JSON.stringify({
      max_variants: body.max_variants ?? 6,
      max_examples: body.max_examples ?? 5,
      refresh: body.refresh ?? false
    })
  });
}

export function apiListRuns(limit = 20): Promise<RunsListResponse> {
  return request<RunsListResponse>(`/runs?limit=${Math.max(1, limit)}`, { method: "GET" });
}

export function apiGetRunDetail(runId: string): Promise<RunDetailResponse> {
  return request<RunDetailResponse>(`/runs/${encodeURIComponent(runId)}`, { method: "GET" });
}

export function apiCreateShare(runId: string): Promise<ShareCreateResponse> {
  return request<ShareCreateResponse>(`/runs/${encodeURIComponent(runId)}/share`, { method: "POST" });
}

export function apiCreateSharePreview(runId: string): Promise<ShareCreateResponse> {
  return request<ShareCreateResponse>(`/runs/${encodeURIComponent(runId)}/share_preview`, { method: "POST" });
}

export function apiGetShare(token: string): Promise<ShareViewResponse> {
  return request<ShareViewResponse>(`/share/${encodeURIComponent(token)}`, { method: "GET" }, "");
}

export function apiDownloadRunCsv(runId: string): Promise<Blob> {
  return requestBlob(`/runs/${encodeURIComponent(runId)}/export.csv`, { method: "GET" });
}

export function apiDownloadRunPdf(runId: string): Promise<Blob> {
  return requestBlob(`/runs/${encodeURIComponent(runId)}/export.pdf`, { method: "GET" });
}

export function apiListMemory(params: { q?: string; limit?: number; offset?: number } = {}): Promise<MemoryListResponse> {
  const q = params.q ? `&q=${encodeURIComponent(params.q)}` : "";
  const limit = Math.max(1, Math.min(200, params.limit ?? 50));
  const offset = Math.max(0, params.offset ?? 0);
  return request<MemoryListResponse>(`/memory/resolutions?limit=${limit}&offset=${offset}${q}`, { method: "GET" });
}

export function apiUpsertMemory(body: MemoryUpsertRequest): Promise<{ ok: true; item: MemoryListResponse["items"][number] }> {
  return request<{ ok: true; item: MemoryListResponse["items"][number] }>("/memory/resolutions", {
    method: "POST",
    body: JSON.stringify(body)
  });
}

export function apiDeleteMemory(canonicalKey: string): Promise<{ ok: boolean }> {
  return request<{ ok: boolean }>(`/memory/resolutions/${encodeURIComponent(canonicalKey)}`, { method: "DELETE" });
}

export function apiApplyMemory(runId: string): Promise<{ applied: number; skipped: number }> {
  return request<{ applied: number; skipped: number }>(`/runs/${encodeURIComponent(runId)}/apply_memory`, {
    method: "POST",
    body: JSON.stringify({ apply_to_all_lines: true })
  });
}
