"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useRouter } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { AutosaveIndicator } from "@/components/AutosaveIndicator";
import { BulkTools } from "@/components/BulkTools";
import { CompsHealthBanner } from "@/components/CompsHealthBanner";
import { LinesTable } from "@/components/LinesTable";
import { MemoryManager } from "@/components/MemoryManager";
import { OnboardingTour } from "@/components/OnboardingTour";
import { ReportPanel } from "@/components/ReportPanel";
import { ReceiptAndBillingLinks } from "@/components/ReceiptAndBillingLinks";
import { ReviewQueue } from "@/components/ReviewQueue";
import { RunNameEditor } from "@/components/RunNameEditor";
import { SampleManifestCTA } from "@/components/SampleManifestCTA";
import { SharePreviewModal } from "@/components/SharePreviewModal";
import { Sidebar } from "@/components/Sidebar";
import { TopSummaryBar } from "@/components/TopSummaryBar";
import { UploadCard } from "@/components/UploadCard";
import { UpgradeBanner } from "@/components/UpgradeBanner";
import { VariantModal } from "@/components/VariantModal";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import {
  apiBulkFillUnitCost,
  apiBillingCheckout,
  apiBillingPortal,
  apiBillingStatus,
  apiCreateRun,
  apiDeleteMemory,
  apiCreateShare,
  apiCreateSharePreview,
  apiDownloadDebugBundle,
  apiDownloadRunCsv,
  apiDownloadRunPdf,
  apiGetMeSettings,
  apiGetRunMeta,
  apiPatchMeSettings,
  apiListMemory,
  apiGetRunDetail,
  apiGetRunLineVariants,
  apiGetRunLines,
  apiPatchRunLinesBatch,
  apiGetRunReport,
  apiUpsertMemory,
  apiListRuns,
  apiPatchRun,
  apiPatchRunLine,
  apiUploadManifest,
  type ApiError,
  type MeResponse
} from "@/lib/api";
import { clearToken, fetchMe } from "@/lib/auth";
import { hasSeenOnboarding, markOnboardingSeen, resetOnboardingSeen } from "@/lib/onboardingState";
import { useLocalStorageState } from "@/lib/useLocalStorageState";
import { clearStoredRunId, getStoredRunId, setStoredRunId } from "@/lib/runState";
import type {
  AutoPickMode,
  ManifestUploadResponse,
  PatchRunLineRequest,
  ResolutionDTO,
  RunMetaResponse,
  RunHistoryItem,
  RunLineDTO,
  RunLineVariantsResponse,
  RunReportResponse,
  RunBidConfig,
  UserSettings,
  BillingStatusResponse,
  VariantCardDTO
} from "@/lib/types";

function isAuthError(err: unknown): boolean {
  return typeof err === "object" && err !== null && "status" in err && (err as ApiError).status === 401;
}

function errorMessage(err: unknown): string {
  if (typeof err === "object" && err !== null && "detail" in err) {
    return String((err as ApiError).detail);
  }
  return "Unexpected error";
}

function conditionFromVariantCard(card: VariantCardDTO): "new" | "used" | "refurbished" | "for_parts" | "unknown" | null {
  const label = `${card.label} ${card.variant_key}`.toLowerCase();
  if (label.includes("for_parts") || label.includes("for parts")) {
    return "for_parts";
  }
  if (label.includes("refurb")) {
    return "refurbished";
  }
  if (label.includes("new")) {
    return "new";
  }
  if (label.includes("used") || label.includes("open box")) {
    return "used";
  }
  return "unknown";
}

function runToBidConfig(run: Record<string, unknown> | null | undefined): RunBidConfig {
  return {
    current_bid: typeof run?.current_bid === "number" ? run.current_bid : null,
    buyers_premium_pct: typeof run?.buyers_premium_pct === "number" ? run.buyers_premium_pct : 0,
    buyers_premium_fixed: typeof run?.buyers_premium_fixed === "number" ? run.buyers_premium_fixed : 0,
    inbound_freight: typeof run?.inbound_freight === "number" ? run.inbound_freight : 0,
    tax_fees: typeof run?.tax_fees === "number" ? run.tax_fees : 0,
    all_in_cost: typeof run?.all_in_cost === "number" ? run.all_in_cost : null,
    allocation_method: run?.allocation_method === "equal_per_unit" ? "equal_per_unit" : "resale_weighted"
  };
}

export default function HomePage() {
  const router = useRouter();
  const [me, setMe] = useState<MeResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [runId, setRunId] = useState<string | null>(null);
  const [autoPickMode, setAutoPickMode] = useState<AutoPickMode>("standard");
  const [runs, setRuns] = useState<RunHistoryItem[]>([]);
  const [historyPruned, setHistoryPruned] = useState(false);
  const [lines, setLines] = useState<RunLineDTO[]>([]);
  const [uploadState, setUploadState] = useState<ManifestUploadResponse | null>(null);
  const [uploading, setUploading] = useState(false);
  const [showOnlyNeedsReview, setShowOnlyNeedsReview] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [info, setInfo] = useState<string | null>(null);
  const [reportResponse, setReportResponse] = useState<RunReportResponse | null>(null);
  const [shareUrl, setShareUrl] = useState<string | null>(null);
  const [shareExpiresAt, setShareExpiresAt] = useState<string | null>(null);
  const [focusLineId, setFocusLineId] = useState<string | null>(null);
  const [reviewCursor, setReviewCursor] = useState(0);
  const [editedLineIds, setEditedLineIds] = useState<Set<string>>(new Set());
  const [variantLine, setVariantLine] = useState<RunLineDTO | null>(null);
  const [variantModalOpen, setVariantModalOpen] = useState(false);
  const [variantModalLoading, setVariantModalLoading] = useState(false);
  const [variantData, setVariantData] = useState<RunLineVariantsResponse | null>(null);
  const [memoryItems, setMemoryItems] = useState<ResolutionDTO[]>([]);
  const [memoryTotal, setMemoryTotal] = useState(0);
  const [memoryLoading, setMemoryLoading] = useState(false);
  const [settings, setSettings] = useState<UserSettings>({ memory_mode: "AUTO_WHEN_SAFE", memory_confidence_threshold: 0.85 });
  const [viewMode, setViewMode] = useState<"table" | "queue">("table");
  const [queueIndex, setQueueIndex] = useState(0);
  const [allowPartial, setAllowPartial] = useState(true);
  const [runMeta, setRunMeta] = useState<RunMetaResponse | null>(null);
  const [savePending, setSavePending] = useState(false);
  const [billingStatus, setBillingStatus] = useState<BillingStatusResponse | null>(null);
  const [onboardingOpen, setOnboardingOpen] = useState(false);
  const [sharePreviewOpen, setSharePreviewOpen] = useState(false);
  const [minItemRoiPct, setMinItemRoiPct] = useLocalStorageState<number>("pma_ui_min_item_roi_pct", 20);
  const [roiFilterBelowTarget, setRoiFilterBelowTarget] = useLocalStorageState<boolean>("pma_ui_roi_filter_below", false);
  const [roiFilterNearTarget, setRoiFilterNearTarget] = useLocalStorageState<boolean>("pma_ui_roi_filter_near", false);
  const [bidConfig, setBidConfig] = useState<RunBidConfig>({
    current_bid: null,
    buyers_premium_pct: 0,
    buyers_premium_fixed: 0,
    inbound_freight: 0,
    tax_fees: 0,
    all_in_cost: null,
    allocation_method: "resale_weighted"
  });

  const patchTimers = useRef<Map<string, ReturnType<typeof setTimeout>>>(new Map());
  const lastStableLines = useRef<Map<string, RunLineDTO>>(new Map());
  const reportTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const metaPollTimer = useRef<ReturnType<typeof setInterval> | null>(null);
  const runPatchTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  const logoutToLogin = useCallback(() => {
    clearToken();
    clearStoredRunId();
    router.replace("/login");
  }, [router]);

  const refreshHistory = useCallback(async () => {
    try {
      const out = await apiListRuns(20);
      setRuns(out.runs);
      setHistoryPruned(out.pruned);
    } catch (err) {
      if (isAuthError(err)) {
        logoutToLogin();
        return;
      }
      setError(errorMessage(err));
    }
  }, [logoutToLogin]);

  const refreshMemory = useCallback(
    async (q?: string) => {
      setMemoryLoading(true);
      try {
        const out = await apiListMemory({ q, limit: 50, offset: 0 });
        setMemoryItems(out.items);
        setMemoryTotal(out.total);
      } catch (err) {
        if (isAuthError(err)) {
          logoutToLogin();
          return;
        }
        setError(errorMessage(err));
      } finally {
        setMemoryLoading(false);
      }
    },
    [logoutToLogin]
  );

  const refreshSettings = useCallback(async () => {
    try {
      const s = await apiGetMeSettings();
      setSettings(s);
    } catch (err) {
      if (isAuthError(err)) {
        logoutToLogin();
        return;
      }
      setError(errorMessage(err));
    }
  }, [logoutToLogin]);

  const refreshBillingStatus = useCallback(async () => {
    try {
      const s = await apiBillingStatus();
      setBillingStatus(s);
    } catch (err) {
      if (isAuthError(err)) {
        logoutToLogin();
      }
    }
  }, [logoutToLogin]);

  const refreshReport = useCallback(
    async (rid: string, partial: boolean) => {
      try {
        const rep = await apiGetRunReport(rid, partial);
        setReportResponse(rep);
      } catch (err) {
        if (isAuthError(err)) {
          logoutToLogin();
          return;
        }
        setError(errorMessage(err));
      }
    },
    [logoutToLogin]
  );

  const refreshRunMeta = useCallback(
    async (rid: string) => {
      try {
        const m = await apiGetRunMeta(rid, 60);
        setRunMeta(m);
        setSavePending(false);
      } catch (err) {
        if (isAuthError(err)) {
          logoutToLogin();
          return;
        }
      }
    },
    [logoutToLogin]
  );

  const scheduleReportRefresh = useCallback(
    (rid: string) => {
      if (reportTimer.current) {
        clearTimeout(reportTimer.current);
      }
      reportTimer.current = setTimeout(() => {
        void refreshReport(rid, allowPartial);
      }, 300);
    },
    [allowPartial, refreshReport]
  );

  const ensureRun = useCallback(
    async (mode: AutoPickMode, forceNew: boolean): Promise<string> => {
      if (!forceNew) {
        const existing = getStoredRunId();
        if (existing) {
          try {
            const detail = await apiGetRunDetail(existing);
            setLines(detail.lines);
            setReportResponse({ report: detail.report, summary: detail.summary });
            setRunId(existing);
            setBidConfig(runToBidConfig(detail.run));
            await refreshRunMeta(existing);
            return existing;
          } catch (err) {
            if (isAuthError(err)) {
              logoutToLogin();
              throw err;
            }
            clearStoredRunId();
          }
        }
      }

      const created = await apiCreateRun(mode);
      setStoredRunId(created.run_id);
      setRunId(created.run_id);
      setLines([]);
      setReportResponse(null);
      setBidConfig({
        current_bid: null,
        buyers_premium_pct: 0,
        buyers_premium_fixed: 0,
        inbound_freight: 0,
        tax_fees: 0,
        all_in_cost: null,
        allocation_method: "resale_weighted"
      });
      setRunMeta({
        run_id: created.run_id,
        name: created.name ?? null,
        updated_at_utc: created.created_at_utc,
        last_report_at_utc: null,
        comps_summary: { last_minutes: 60, total: 0, cached_rate: null, statuses_count: {} },
        guardrails: { rate_limited: false, breaker_open: false, retry_after_seconds: null }
      });
      await refreshHistory();
      return created.run_id;
    },
    [logoutToLogin, refreshHistory, refreshRunMeta]
  );

  useEffect(() => {
    let mounted = true;
    (async () => {
      const user = await fetchMe();
      if (!mounted) {
        return;
      }
      if (!user) {
        logoutToLogin();
        return;
      }
      setMe(user);
      await refreshSettings();
      await refreshBillingStatus();
      await refreshHistory();
      if ((user.plan || "FREE").toUpperCase() === "PRO") {
        await refreshMemory();
      }
      try {
        await ensureRun("standard", false);
      } catch (err) {
        if (!mounted) {
          return;
        }
        setError(errorMessage(err));
        setLoading(false);
        return;
      }
      if (!hasSeenOnboarding(user.user_id)) {
        setOnboardingOpen(true);
      }
      if (mounted) {
        setLoading(false);
      }
    })();
    return () => {
      mounted = false;
      for (const t of patchTimers.current.values()) {
        clearTimeout(t);
      }
      if (reportTimer.current) {
        clearTimeout(reportTimer.current);
      }
      if (metaPollTimer.current) {
        clearInterval(metaPollTimer.current);
      }
      if (runPatchTimer.current) {
        clearTimeout(runPatchTimer.current);
      }
    };
  }, [ensureRun, logoutToLogin, refreshBillingStatus, refreshHistory, refreshMemory, refreshSettings]);

  useEffect(() => {
    const m = new Map<string, RunLineDTO>();
    for (const line of lines) {
      m.set(line.line_id, line);
    }
    lastStableLines.current = m;
  }, [lines]);

  const onSelectRun = useCallback(
    async (selectedRunId: string) => {
      try {
        const detail = await apiGetRunDetail(selectedRunId);
        setStoredRunId(selectedRunId);
        setRunId(selectedRunId);
        setLines(detail.lines);
        setReportResponse({ report: detail.report, summary: detail.summary });
        setBidConfig(runToBidConfig(detail.run));
        await refreshRunMeta(selectedRunId);
        setUploadState(null);
        setEditedLineIds(new Set());
      } catch (err) {
        if (isAuthError(err)) {
          logoutToLogin();
          return;
        }
        setError(errorMessage(err));
      }
    },
    [logoutToLogin, refreshRunMeta]
  );

  const onNewRun = useCallback(async () => {
    setError(null);
    clearStoredRunId();
    setEditedLineIds(new Set());
    setShareUrl(null);
    setShareExpiresAt(null);
    try {
      await ensureRun(autoPickMode, true);
    } catch (err) {
      setError(errorMessage(err));
    }
  }, [autoPickMode, ensureRun]);

  const onRenameRun = useCallback(
    async (nextName: string) => {
      if (!runId) return;
      try {
        setSavePending(true);
        await apiPatchRun(runId, { name: nextName });
        await refreshHistory();
        await refreshRunMeta(runId);
      } catch (err) {
        if (isAuthError(err)) {
          logoutToLogin();
          return;
        }
        setError(errorMessage(err));
      }
    },
    [logoutToLogin, refreshHistory, refreshRunMeta, runId]
  );

  const onPatchBidConfig = useCallback(
    (patch: Partial<RunBidConfig>) => {
      if (!runId) return;
      setBidConfig((prev) => ({ ...prev, ...patch }));
      setSavePending(true);
      if (runPatchTimer.current) {
        clearTimeout(runPatchTimer.current);
      }
      runPatchTimer.current = setTimeout(async () => {
        try {
          const out = await apiPatchRun(runId, patch);
          setBidConfig((prev) => ({
            ...prev,
            current_bid: out.current_bid,
            buyers_premium_pct: out.buyers_premium_pct ?? 0,
            buyers_premium_fixed: out.buyers_premium_fixed ?? 0,
            inbound_freight: out.inbound_freight ?? 0,
            tax_fees: out.tax_fees ?? 0,
            all_in_cost: out.all_in_cost,
            allocation_method: out.allocation_method
          }));
          scheduleReportRefresh(runId);
          await refreshRunMeta(runId);
        } catch (err) {
          if (isAuthError(err)) {
            logoutToLogin();
            return;
          }
          setError(errorMessage(err));
          setSavePending(false);
        }
      }, 320);
    },
    [logoutToLogin, refreshRunMeta, runId, scheduleReportRefresh]
  );

  const onUpload = useCallback(
    async (file: File) => {
      if (!runId) {
        setError("Run not initialized yet.");
        return;
      }
      setUploading(true);
      setError(null);
      setInfo(null);
      try {
        const resp = await apiUploadManifest(runId, file, true);
        setUploadState(resp);
        setLines(resp.lines);
        setEditedLineIds(new Set());
        setShareUrl(null);
        setShareExpiresAt(null);
        if ((resp.memory_applied ?? 0) > 0 || (resp.memory_suggested ?? 0) > 0) {
          setInfo(`Applied memory to ${resp.memory_applied ?? 0}, suggested ${resp.memory_suggested ?? 0}.`);
        }
        scheduleReportRefresh(runId);
        await refreshRunMeta(runId);
        await refreshHistory();
      } catch (err) {
        if (isAuthError(err)) {
          logoutToLogin();
          return;
        }
        setError(errorMessage(err));
      } finally {
        setUploading(false);
      }
    },
    [logoutToLogin, refreshHistory, refreshRunMeta, runId, scheduleReportRefresh]
  );

  const applyPatchOptimistic = useCallback(
    (lineId: string, patch: PatchRunLineRequest) => {
      if (!runId) {
        return;
      }
      setLines((prev) =>
        prev.map((line) => {
          if (line.line_id !== lineId) {
            return line;
          }
          return {
            ...line,
            selected: {
              ...line.selected,
              variant_key: patch.variant_key !== undefined ? patch.variant_key : line.selected.variant_key,
              pricing_mode: patch.pricing_mode ?? line.selected.pricing_mode,
              custom_price: patch.custom_price !== undefined ? patch.custom_price : line.selected.custom_price,
              condition_override:
                patch.condition_override !== undefined ? patch.condition_override : line.selected.condition_override ?? null
            }
          };
        })
      );

      setEditedLineIds((prev) => {
        const next = new Set(prev);
        next.add(lineId);
        return next;
      });
      setSavePending(true);

      const prior = patchTimers.current.get(lineId);
      if (prior) {
        clearTimeout(prior);
      }
      const timer = setTimeout(async () => {
        try {
          const out = await apiPatchRunLine(runId, lineId, patch);
          setLines((prev) => prev.map((line) => (line.line_id === lineId ? out.line : line)));
          scheduleReportRefresh(runId);
          await refreshRunMeta(runId);
          await refreshHistory();
        } catch (err) {
          if (isAuthError(err)) {
            logoutToLogin();
            return;
          }
          setError(errorMessage(err));
          const fallback = lastStableLines.current.get(lineId);
          if (fallback) {
            setLines((prev) => prev.map((line) => (line.line_id === lineId ? fallback : line)));
          }
          setSavePending(false);
        }
      }, 320);
      patchTimers.current.set(lineId, timer);
    },
    [logoutToLogin, refreshHistory, refreshRunMeta, runId, scheduleReportRefresh]
  );

  const openVariantsModal = useCallback(
    async (line: RunLineDTO) => {
      if (!runId) {
        return;
      }
      setVariantLine(line);
      setVariantData(null);
      setVariantModalOpen(true);
      setVariantModalLoading(true);
      try {
        const out = await apiGetRunLineVariants(runId, line.line_id, { max_variants: 6, max_examples: 5 });
        setVariantData(out);
      } catch (err) {
        if (isAuthError(err)) {
          logoutToLogin();
          return;
        }
        setError(errorMessage(err));
      } finally {
        setVariantModalLoading(false);
      }
    },
    [logoutToLogin, runId]
  );

  const applyVariantChoice = useCallback(
    async (card: VariantCardDTO, applySimilar: boolean, saveForFuture: boolean, memoryBehavior: "SUGGEST" | "AUTO_WHEN_SAFE") => {
      if (!runId || !variantLine) {
        return;
      }
      const mode = card.default_pricing_mode;
      const condition = conditionFromVariantCard(card);
      const similar = lines.filter((l) => !l.is_non_product && l.canonical_key === variantLine.canonical_key);
      const targets = applySimilar ? similar.slice(0, 25) : [variantLine];
      if (applySimilar && similar.length > 25) {
        setError("Bulk apply limited to first 25 similar rows.");
      }

      if (targets.length > 1) {
        try {
          setSavePending(true);
          const out = await apiPatchRunLinesBatch(runId, {
            updates: targets.map((target) => ({
              line_id: target.line_id,
              variant_key: card.variant_key,
              pricing_mode: mode,
              custom_price: null,
              condition_override: condition,
              save_for_future: false
            }))
          });
          if (out.errors.length) {
            setError(`Batch apply had ${out.errors.length} row errors.`);
          }
          if (out.updated.length) {
            const byId = new Map(out.updated.map((u) => [u.line_id, u]));
            setLines((prev) => prev.map((l) => byId.get(l.line_id) ?? l));
            setEditedLineIds((prev) => {
              const next = new Set(prev);
              out.updated.forEach((u) => next.add(u.line_id));
              return next;
            });
          }
          await refreshRunMeta(runId);
        } catch (err) {
          if (isAuthError(err)) {
            logoutToLogin();
            return;
          }
          setError(errorMessage(err));
        }
      } else {
        const target = targets[0];
        try {
          setSavePending(true);
          const out = await apiPatchRunLine(runId, target.line_id, {
            variant_key: card.variant_key,
            pricing_mode: mode,
            custom_price: null,
            condition_override: condition,
            save_for_future: false
          });
          setLines((prev) => prev.map((l) => (l.line_id === target.line_id ? out.line : l)));
          setEditedLineIds((prev) => new Set(prev).add(target.line_id));
          await refreshRunMeta(runId);
        } catch (err) {
          if (isAuthError(err)) {
            logoutToLogin();
            return;
          }
          setError(errorMessage(err));
        }
      }
      if (saveForFuture) {
        try {
          await apiUpsertMemory({
            canonical_key: variantLine.canonical_key,
            chosen_variant_key: card.variant_key,
            pricing_mode: mode,
            custom_price: null,
            condition_override: condition,
            behavior: memoryBehavior,
            note: null
          });
          setInfo("Saved for future manifests.");
          await refreshMemory();
        } catch (err) {
          if (isAuthError(err)) {
            logoutToLogin();
            return;
          }
          setError(errorMessage(err));
        }
      }
      scheduleReportRefresh(runId);
      await refreshHistory();
      setVariantModalOpen(false);
    },
    [lines, logoutToLogin, refreshHistory, refreshMemory, refreshRunMeta, runId, scheduleReportRefresh, variantLine]
  );

  const onExportCsv = useCallback(() => {
    (async () => {
      if (!runId) {
        return;
      }
      try {
        const blob = await apiDownloadRunCsv(runId);
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = `pma_${runId}.csv`;
        a.click();
        URL.revokeObjectURL(url);
      } catch (err) {
        setError(errorMessage(err));
      }
    })();
  }, [runId]);

  const onExportPdf = useCallback(() => {
    (async () => {
      if (!runId) {
        return;
      }
      try {
        const blob = await apiDownloadRunPdf(runId);
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = `pma_${runId}.pdf`;
        a.click();
        URL.revokeObjectURL(url);
      } catch (err) {
        setError(errorMessage(err));
      }
    })();
  }, [runId]);

  const onDownloadDebugBundle = useCallback(() => {
    (async () => {
      if (!runId) return;
      try {
        const blob = await apiDownloadDebugBundle(runId);
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = `pma_debug_${runId}.zip`;
        a.click();
        URL.revokeObjectURL(url);
      } catch (err) {
        setError(errorMessage(err));
      }
    })();
  }, [runId]);

  const onShare = useCallback(async () => {
    if (!runId) {
      return;
    }
    try {
      const out = await apiCreateShare(runId);
      const origin = window.location.origin;
      setShareUrl(`${origin}${out.url_path}`);
      setShareExpiresAt(out.expires_at_utc);
    } catch (err) {
      if (isAuthError(err)) {
        logoutToLogin();
        return;
      }
      setError(errorMessage(err));
    }
  }, [logoutToLogin, runId]);

  const onSharePreview = useCallback(async () => {
    if (!runId) {
      return;
    }
    try {
      const out = await apiCreateSharePreview(runId);
      const origin = window.location.origin;
      setShareUrl(`${origin}${out.url_path}`);
      setShareExpiresAt(out.expires_at_utc);
      setSharePreviewOpen(true);
    } catch (err) {
      if (isAuthError(err)) {
        logoutToLogin();
        return;
      }
      setError(errorMessage(err));
    }
  }, [logoutToLogin, runId]);

  const onUpgrade = useCallback(async () => {
    try {
      const out = await apiBillingCheckout();
      window.location.href = out.url;
    } catch (err) {
      setError(errorMessage(err));
    }
  }, []);

  const onManageBilling = useCallback(async () => {
    try {
      const out = await apiBillingPortal();
      window.open(out.url, "_blank", "noopener,noreferrer");
    } catch (err) {
      setError(errorMessage(err));
    }
  }, []);

  const onUseSampleManifest = useCallback(async () => {
    if (!runId) return;
    setUploading(true);
    setError(null);
    try {
      const r = await fetch("/sample_manifest.csv", { cache: "no-store" });
      if (!r.ok) throw new Error("sample_manifest_missing");
      const txt = await r.text();
      const file = new File([txt], "sample_manifest.csv", { type: "text/csv" });
      const resp = await apiUploadManifest(runId, file, true);
      setUploadState(resp);
      setLines(resp.lines);
      setViewMode("queue");
      setQueueIndex(0);
      scheduleReportRefresh(runId);
      await refreshRunMeta(runId);
      await refreshHistory();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setUploading(false);
    }
  }, [refreshHistory, refreshRunMeta, runId, scheduleReportRefresh]);

  const onSaveChoice = useCallback(
    async (line: RunLineDTO) => {
      if (!line.selected.variant_key) {
        return;
      }
      try {
        await apiUpsertMemory({
          canonical_key: line.canonical_key,
          chosen_variant_key: line.selected.variant_key,
          pricing_mode: line.selected.pricing_mode,
          custom_price: line.selected.custom_price,
          condition_override: line.selected.condition_override ?? null,
          behavior: settings.memory_mode,
          note: null
        });
        setInfo("Saved choice for future manifests.");
        await refreshMemory();
      } catch (err) {
        if (isAuthError(err)) {
          logoutToLogin();
          return;
        }
        setError(errorMessage(err));
      }
    },
    [logoutToLogin, refreshMemory, settings.memory_mode]
  );

  const onDeleteMemory = useCallback(
    async (canonicalKey: string) => {
      try {
        await apiDeleteMemory(canonicalKey);
        setInfo("Removed saved memory.");
        await refreshMemory();
      } catch (err) {
        if (isAuthError(err)) {
          logoutToLogin();
          return;
        }
        setError(errorMessage(err));
      }
    },
    [logoutToLogin, refreshMemory]
  );

  const onConfirmSuggested = useCallback(
    async (line: RunLineDTO) => {
      if (!runId) return;
      try {
        setSavePending(true);
        const out = await apiPatchRunLine(runId, line.line_id, { confirm_suggested: true });
        setLines((prev) => prev.map((l) => (l.line_id === line.line_id ? out.line : l)));
        scheduleReportRefresh(runId);
        await refreshRunMeta(runId);
      } catch (err) {
        if (isAuthError(err)) {
          logoutToLogin();
          return;
        }
        setError(errorMessage(err));
      }
    },
    [logoutToLogin, refreshRunMeta, runId, scheduleReportRefresh]
  );

  const onMarkUnknown = useCallback(
    async (line: RunLineDTO) => {
      if (!runId) return;
      try {
        setSavePending(true);
        const out = await apiPatchRunLine(runId, line.line_id, { clear_selection: true, condition_override: "unknown" });
        setLines((prev) => prev.map((l) => (l.line_id === line.line_id ? out.line : l)));
        scheduleReportRefresh(runId);
        await refreshRunMeta(runId);
      } catch (err) {
        if (isAuthError(err)) {
          logoutToLogin();
          return;
        }
        setError(errorMessage(err));
      }
    },
    [logoutToLogin, refreshRunMeta, runId, scheduleReportRefresh]
  );

  const onBulkFillUnitCost = useCallback(
    async (opts: { mode: "all_missing" | "filtered_missing"; value: number; onlyNeedsReview: boolean }) => {
      if (!runId) return;
      try {
        setSavePending(true);
        const out = await apiBulkFillUnitCost(runId, {
          mode: opts.mode,
          value: opts.value,
          filter: opts.mode === "filtered_missing" ? { only_statuses: ["NEEDS_REVIEW", "MEMORY_SUGGESTED", "NO_COMPS", "MISSING_COST"], only_product_rows: true } : undefined
        });
        if (out.lines.length > 0) {
          const byId = new Map(out.lines.map((l) => [l.line_id, l]));
          setLines((prev) => prev.map((line) => byId.get(line.line_id) ?? line));
        } else {
          const refreshed = await apiGetRunLines(runId);
          setLines(refreshed.lines);
        }
        setInfo(`Filled unit cost for ${out.count} rows.`);
        scheduleReportRefresh(runId);
        await refreshRunMeta(runId);
      } catch (err) {
        if (isAuthError(err)) {
          logoutToLogin();
          return;
        }
        setError(errorMessage(err));
      }
    },
    [logoutToLogin, refreshRunMeta, runId, scheduleReportRefresh]
  );

  const onChangeMemoryMode = useCallback(
    async (mode: "SUGGEST" | "AUTO_WHEN_SAFE") => {
      setSettings((prev) => ({ ...prev, memory_mode: mode }));
      try {
        const out = await apiPatchMeSettings({ memory_mode: mode });
        setSettings(out);
      } catch (err) {
        if (isAuthError(err)) {
          logoutToLogin();
          return;
        }
        setError(errorMessage(err));
      }
    },
    [logoutToLogin]
  );

  const onChangeMemoryThreshold = useCallback(
    async (value: number) => {
      const clipped = Math.max(0.7, Math.min(0.95, value));
      setSettings((prev) => ({ ...prev, memory_confidence_threshold: clipped }));
      try {
        const out = await apiPatchMeSettings({ memory_confidence_threshold: clipped });
        setSettings(out);
      } catch (err) {
        if (isAuthError(err)) {
          logoutToLogin();
          return;
        }
        setError(errorMessage(err));
      }
    },
    [logoutToLogin]
  );

  const needsReviewRows = useMemo(
    () => lines.filter((l) => l.status === "NEEDS_REVIEW" || l.status === "MEMORY_SUGGESTED" || l.status === "NO_COMPS" || l.status === "MISSING_COST"),
    [lines]
  );
  const roiByLineId = useMemo(() => {
    const out = new Map<string, { roi: number | null; profit: number | null; expected_sale_price: number | null }>();
    const rows = reportResponse?.report?.line_outcomes || [];
    for (const lo of rows) {
      const id = String(lo.line_id || "").trim();
      if (!id) continue;
      out.set(id, {
        roi: lo.roi ?? null,
        profit: lo.profit ?? null,
        expected_sale_price: lo.expected_sale_price ?? null
      });
    }
    return out;
  }, [reportResponse]);
  const costBasisByLineId = useMemo(() => {
    const out = new Map<string, "manifest" | "allocated" | "none">();
    for (const line of lines) {
      if (line.unit_cost == null) {
        out.set(line.line_id, "none");
      } else {
        out.set(line.line_id, "manifest");
      }
    }
    const rows = reportResponse?.report?.line_rows || [];
    for (const row of rows) {
      const id = String(row?.line_id || "").trim();
      if (!id) continue;
      const raw = String(row?.cost_basis || "").toLowerCase();
      if (raw === "allocated") out.set(id, "allocated");
      else if (raw === "manifest") out.set(id, "manifest");
      else if (raw === "none") out.set(id, "none");
    }
    return out;
  }, [lines, reportResponse]);
  const missingCostRows = useMemo(() => lines.filter((l) => l.status === "MISSING_COST"), [lines]);
  const needsReviewCount = needsReviewRows.length;
  const productLines = useMemo(() => lines.filter((l) => !l.is_non_product), [lines]);
  const nonProductCount = useMemo(() => lines.filter((l) => l.status === "NON_PRODUCT").length, [lines]);
  const memoryAppliedCount = useMemo(() => lines.filter((l) => l.status === "MEMORY_APPLIED").length, [lines]);
  const memorySuggestedCount = useMemo(() => lines.filter((l) => l.status === "MEMORY_SUGGESTED").length, [lines]);
  const resolvedCount = useMemo(
    () =>
      productLines.filter(
        (l) =>
          !!l.selected.variant_key &&
          !(l.selected.source === "MEMORY" && l.selected.memory_applied === false)
      ).length,
    [productLines]
  );

  const goToNextReview = useCallback(() => {
    if (!needsReviewRows.length) {
      return;
    }
    const idx = reviewCursor % needsReviewRows.length;
    const line = needsReviewRows[idx];
    setFocusLineId(line.line_id);
    setReviewCursor((v) => v + 1);
  }, [needsReviewRows, reviewCursor]);

  const startReviewQueue = useCallback(() => {
    setViewMode("queue");
    setQueueIndex(0);
  }, []);

  const queueNext = useCallback(() => setQueueIndex((v) => Math.min(v + 1, Math.max(0, needsReviewRows.length - 1))), [needsReviewRows.length]);
  const queuePrev = useCallback(() => setQueueIndex((v) => Math.max(0, v - 1)), []);
  const queueSkip = useCallback(() => queueNext(), [queueNext]);

  useEffect(() => {
    if (!runId) return;
    void refreshReport(runId, allowPartial);
  }, [allowPartial, refreshReport, runId]);

  useEffect(() => {
    if (typeof window === "undefined") return;
    const qp = new URLSearchParams(window.location.search);
    const checkout = qp.get("checkout");
    if (!checkout) return;
    if (checkout === "success") {
      setInfo("Checkout complete. Refreshing billing status...");
      void refreshBillingStatus();
      void fetchMe().then((u) => {
        if (u) setMe(u);
      });
    }
  }, [refreshBillingStatus]);

  useEffect(() => {
    if (!runId) return;
    void refreshRunMeta(runId);
    if (metaPollTimer.current) {
      clearInterval(metaPollTimer.current);
    }
    metaPollTimer.current = setInterval(() => {
      void refreshRunMeta(runId);
    }, 30_000);
    return () => {
      if (metaPollTimer.current) {
        clearInterval(metaPollTimer.current);
      }
      metaPollTimer.current = null;
    };
  }, [refreshRunMeta, runId]);

  useEffect(() => {
    if (viewMode !== "queue") return;
    const onKey = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement | null)?.tagName?.toLowerCase();
      if (tag === "input" || tag === "textarea" || tag === "select") return;
      if (!needsReviewRows.length) return;
      const cur = needsReviewRows[Math.max(0, Math.min(queueIndex, needsReviewRows.length - 1))];
      if (!cur) return;
      const k = e.key.toLowerCase();
      if (k === "j" || e.key === "ArrowDown") {
        e.preventDefault();
        queueNext();
      } else if (k === "k" || e.key === "ArrowUp") {
        e.preventDefault();
        queuePrev();
      } else if (k === "v") {
        e.preventDefault();
        void openVariantsModal(cur);
      } else if (k === "enter") {
        e.preventDefault();
        void onConfirmSuggested(cur);
      } else if (k === "s") {
        e.preventDefault();
        queueSkip();
      } else if (k === "u") {
        e.preventDefault();
        void onMarkUnknown(cur);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [needsReviewRows, onConfirmSuggested, onMarkUnknown, openVariantsModal, queueIndex, queueNext, queuePrev, queueSkip, viewMode]);

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center p-6">
        <Card className="w-full max-w-md">
          <CardContent className="p-6 text-sm text-slate-600">Loading workspace...</CardContent>
        </Card>
      </div>
    );
  }

  const canExport = (me?.plan || "FREE").toUpperCase() === "PRO";
  const canShare = canExport;
  const canSharePreview = true;

  return (
    <AppShell
      email={me?.email}
      plan={me?.plan}
      railIndicators={{
        needsReview: needsReviewCount,
        missingCost: missingCostRows.length,
        decision: reportResponse?.report?.decision ?? null,
        assumptionsChanged: false
      }}
      sidebar={(shell) => (
        <Sidebar
          autoPickMode={autoPickMode}
          onChangeAutoPickMode={setAutoPickMode}
          onNewRun={onNewRun}
          runs={runs}
          onSelectRun={onSelectRun}
          historyPruned={historyPruned}
          memoryMode={settings.memory_mode}
          memoryThreshold={settings.memory_confidence_threshold}
          canEditMemorySettings={canExport}
          onChangeMemoryMode={(mode) => void onChangeMemoryMode(mode)}
          onChangeMemoryThreshold={(value) => void onChangeMemoryThreshold(value)}
          minItemRoiPct={minItemRoiPct}
          onChangeMinItemRoiPct={(value) => setMinItemRoiPct(Math.max(0, Math.min(100, Number(value || 0))))}
          roiFilterBelowTarget={roiFilterBelowTarget}
          roiFilterNearTarget={roiFilterNearTarget}
          onToggleRoiFilterBelowTarget={setRoiFilterBelowTarget}
          onToggleRoiFilterNearTarget={setRoiFilterNearTarget}
          bidConfig={bidConfig}
          onPatchBidConfig={onPatchBidConfig}
          bulkToolsSection={<BulkTools lines={lines} onApplyFill={onBulkFillUnitCost} busy={savePending} />}
          memorySection={
            <MemoryManager
              canManage={canExport}
              items={memoryItems}
              total={memoryTotal}
              loading={memoryLoading}
              onSearch={(q) => void refreshMemory(q)}
              onDelete={(canonicalKey) => void onDeleteMemory(canonicalKey)}
            />
          }
          onCollapse={shell.toggleLeft}
        />
      )}
      report={(shell) => (
        <ReportPanel
          reportResponse={reportResponse}
          canExport={canExport}
          canShare={canShare}
          canSharePreview={canSharePreview}
          onExportCsv={onExportCsv}
          onExportPdf={onExportPdf}
          onShare={onShare}
          onSharePreview={onSharePreview}
          shareUrl={shareUrl}
          shareExpiresAt={shareExpiresAt}
          allowPartial={allowPartial}
          onToggleAllowPartial={setAllowPartial}
          onJumpReview={() => {
            setViewMode("queue");
            setQueueIndex(0);
          }}
          onJumpMissingCost={() => {
            const first = missingCostRows[0];
            if (first) {
              setViewMode("table");
              setFocusLineId(first.line_id);
            }
          }}
          onCollapse={shell.toggleRight}
          bidConfig={bidConfig}
        />
      )}
      main={
        <>
          <OnboardingTour
            open={onboardingOpen}
            onDismiss={() => {
              if (me?.user_id) {
                markOnboardingSeen(me.user_id);
              }
              setOnboardingOpen(false);
            }}
          />
          <UpgradeBanner plan={(me?.plan || "FREE").toUpperCase() as "FREE" | "PRO"} billing={billingStatus} onUpgrade={onUpgrade} onManageBilling={onManageBilling} />
          <ReceiptAndBillingLinks />
          <Card>
            <CardContent className="flex flex-wrap items-center justify-between gap-3 py-4">
              <RunNameEditor
                runId={runId}
                name={runMeta?.name}
                createdAt={runs.find((r) => r.run_id === runId)?.created_at_utc ?? null}
                onSave={onRenameRun}
              />
              <div className="flex items-center gap-2">
                <AutosaveIndicator saving={savePending} updatedAtUtc={runMeta?.updated_at_utc ?? reportResponse?.summary?.updated_at_utc ?? null} />
                <Button size="sm" variant="secondary" onClick={onDownloadDebugBundle} disabled={!runId}>
                  Debug bundle
                </Button>
                <Button
                  size="sm"
                  variant="secondary"
                  onClick={() => {
                    if (me?.user_id) {
                      resetOnboardingSeen(me.user_id);
                      setOnboardingOpen(true);
                    }
                  }}
                >
                  Restart tour
                </Button>
              </div>
            </CardContent>
          </Card>
          <CompsHealthBanner meta={runMeta} />
          {error ? <Alert>{error}</Alert> : null}
          {info ? <Alert>{info}</Alert> : null}
          {uploadState?.truncated ? (
            <Alert>
              FREE plan limited to {uploadState.truncated_to} lines. Showing first {uploadState.truncated_to} product lines. Upgrade for
              full manifest.
            </Alert>
          ) : null}
          {(uploadState?.memory_applied || uploadState?.memory_suggested) ? (
            <Alert>
              Applied memory to {uploadState?.memory_applied ?? 0} items, suggested for {uploadState?.memory_suggested ?? 0} (needs
              review).
            </Alert>
          ) : null}
          <UploadCard runId={runId} onUpload={onUpload} loading={uploading} />
          <SampleManifestCTA disabled={uploading || !runId} onUseSample={onUseSampleManifest} />
          <TopSummaryBar
            resolved={resolvedCount}
            totalProduct={productLines.length}
            needsReview={needsReviewCount}
            missingCost={missingCostRows.length}
            nonProduct={nonProductCount}
            memoryApplied={memoryAppliedCount}
            memorySuggested={memorySuggestedCount}
            deltaVsMaxBid={reportResponse?.report?.current_bid_summary?.delta_vs_max_bid ?? null}
            onStartReviewQueue={startReviewQueue}
          />
          <Card>
            <CardContent className="flex items-center justify-between py-4">
              <div className="text-sm text-slate-600">
                Rows: {lines.length} | Needs review: {needsReviewCount} | Resolved: {resolvedCount}/{productLines.length}
              </div>
              <div className="flex items-center gap-3">
                <div className="flex items-center gap-1 rounded border border-slate-200 p-1">
                  <Button size="sm" variant={viewMode === "table" ? "default" : "secondary"} onClick={() => setViewMode("table")}>
                    Table view
                  </Button>
                  <Button size="sm" variant={viewMode === "queue" ? "default" : "secondary"} onClick={() => setViewMode("queue")}>
                    Review queue
                  </Button>
                </div>
                <label className="inline-flex items-center gap-2 text-sm text-slate-700">
                  <input
                    type="checkbox"
                    checked={showOnlyNeedsReview}
                    onChange={(e) => setShowOnlyNeedsReview(e.target.checked)}
                    className="h-4 w-4 rounded border-slate-300"
                  />
                  Show only Needs Review
                </label>
                <Button variant="secondary" size="sm" onClick={goToNextReview} disabled={needsReviewRows.length === 0}>
                  Next review
                </Button>
              </div>
            </CardContent>
          </Card>
          {lines.length > 0 && viewMode === "table" ? (
            <LinesTable
              lines={lines}
              showOnlyNeedsReview={showOnlyNeedsReview}
              showOnlyRoiBelowTarget={roiFilterBelowTarget}
              showOnlyRoiNearTarget={roiFilterNearTarget}
              minItemRoiPct={minItemRoiPct}
              roiByLineId={roiByLineId}
              costBasisByLineId={costBasisByLineId}
              editedLineIds={editedLineIds}
              focusLineId={focusLineId}
              canSaveMemory={canExport}
              onPatchedEdit={applyPatchOptimistic}
              onOpenVariants={openVariantsModal}
              onSaveChoice={onSaveChoice}
              onConfirmSuggested={onConfirmSuggested}
            />
          ) : null}
          {viewMode === "queue" ? (
            <ReviewQueue
              queue={needsReviewRows}
              index={queueIndex}
              onPrev={queuePrev}
              onNext={queueNext}
              onSkip={queueSkip}
              onConfirm={onConfirmSuggested}
              onMarkUnknown={onMarkUnknown}
              onOpenVariants={openVariantsModal}
            />
          ) : null}
          <VariantModal
            open={variantModalOpen}
            loading={variantModalLoading}
            line={variantLine}
            data={variantData}
            canSaveMemory={canExport}
            defaultMemoryMode={settings.memory_mode}
            onConfirmSuggested={variantLine ? () => onConfirmSuggested(variantLine) : undefined}
            onClose={() => setVariantModalOpen(false)}
            onApply={applyVariantChoice}
          />
          <SharePreviewModal open={sharePreviewOpen} url={shareUrl} expiresAt={shareExpiresAt} onClose={() => setSharePreviewOpen(false)} />
        </>
      }
    />
  );
}

