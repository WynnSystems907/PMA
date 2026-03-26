export type AutoPickMode = "standard" | "conservative" | "very_conservative";

export type RunCreateRequest = {
  assumptions: Record<string, unknown>;
  auto_pick_mode: AutoPickMode;
  manifest_filename?: string | null;
};

export type RunCreateResponse = {
  run_id: string;
  user_id: string;
  plan: "FREE" | "PRO";
  max_lines_allowed: number;
  created_at_utc: string;
  assumptions: Record<string, unknown>;
  auto_pick_mode: AutoPickMode;
  manifest_filename?: string | null;
  name?: string | null;
};

export type RunLineStatus =
  | "AUTO"
  | "USER"
  | "MEMORY_APPLIED"
  | "MEMORY_SUGGESTED"
  | "NEEDS_REVIEW"
  | "MISSING_COST"
  | "NON_PRODUCT"
  | "NO_COMPS";

export type RunLineDTO = {
  line_id: string;
  order_index: number;
  row_index: number;
  raw_title: string;
  qty: number;
  unit_cost: number | null;
  line_total: number | null;
  is_non_product: boolean;
  is_bundle: boolean;
  canonical_key: string;
  status: RunLineStatus;
  why?: string;
  selected: {
    variant_key: string | null;
    pricing_mode: "median" | "conservative" | "custom";
    custom_price: number | null;
    condition_override?: "new" | "used" | "refurbished" | "for_parts" | "unknown" | null;
    source?: "AUTO" | "MEMORY" | "USER";
    memory_applied?: boolean;
    memory_reason?: string | null;
  };
  derived: {
    comps_price: number | null;
    n_sold: number | null;
    confidence: number | null;
    condition_bucket: "new" | "used" | "refurbished" | "for_parts" | "broken" | "unknown" | "bundle" | null;
    is_auto_picked: boolean;
    resolved_by_memory?: boolean;
  };
  warnings: string[];
  debug_meta?: {
    queries_used?: string[];
    query_winner?: string | null;
    queries_attempted_count?: number;
    comps_source?: "cache" | "live" | "stale_fallback" | string;
    duration_ms?: number;
    excluded_counts?: { bundle?: number; parts?: number; noisy?: number };
    comps_count?: number;
    errors?: string[];
  } | null;
};

export type ManifestUploadResponse = {
  run_id: string;
  manifest_filename: string;
  detected_mapping: Record<string, unknown>;
  row_errors_count: number;
  truncated: boolean;
  truncated_to: number | null;
  memory_applied?: number;
  memory_suggested?: number;
  lines: RunLineDTO[];
};

export type RunLinesResponse = {
  lines: RunLineDTO[];
  summary: {
    total_lines: number;
    product_lines: number;
    needs_review: number;
    missing_cost: number;
    non_product: number;
    auto_picked: number;
  };
};

export type PatchRunLineRequest = {
  variant_key?: string | null;
  pricing_mode?: "median" | "conservative" | "custom";
  custom_price?: number | null;
  condition_override?: "new" | "used" | "refurbished" | "for_parts" | "unknown" | null;
  clear_selection?: boolean;
  save_for_future?: boolean;
  confirm_suggested?: boolean;
};

export type PatchRunLineResponse = {
  ok: true;
  line: RunLineDTO;
};

export type BatchPatchRequest = {
  updates: Array<
    PatchRunLineRequest & {
      line_id: string;
    }
  >;
};

export type BatchPatchResponse = {
  updated: RunLineDTO[];
  errors: Array<{ line_id: string; error: string }>;
};

export type ReportLineOutcomeDTO = {
  line_id: string | null;
  canonical_key: string;
  title: string;
  qty: number;
  expected_sale_price: number | null;
  profit: number | null;
  roi: number | null;
  warnings: string[];
};

export type ProfitReportDTO = {
  decision: "buy" | "no_buy" | "incomplete";
  recommended_max_bid: number | null;
  total_expected_profit: number | null;
  avg_roi: number | null;
  pass_rate: number | null;
  reasons: string[];
  line_outcomes: ReportLineOutcomeDTO[];
  line_rows?: Array<{
    line_id: string | null;
    cost_basis?: "manifest" | "allocated" | "none" | string;
  }>;
  current_bid_summary?: RunReportBidSummary;
  allocation_summary?: RunAllocationSummary;
};

export type RunReportResponse = {
  report: ProfitReportDTO;
  summary: {
    resolved_lines: number;
    total_product_lines: number;
    needs_review: number;
    missing_cost: number;
    updated_at_utc: string;
  };
};

export type RunBidConfig = {
  current_bid: number | null;
  buyers_premium_pct: number | null;
  buyers_premium_fixed: number | null;
  inbound_freight: number | null;
  tax_fees: number | null;
  all_in_cost: number | null;
  allocation_method: "resale_weighted" | "equal_per_unit";
};

export type RunHistoryItem = {
  run_id: string;
  name?: string | null;
  created_at_utc: string;
  updated_at_utc?: string;
  manifest_filename: string | null;
  total_lines: number;
  needs_review: number;
  decision: "buy" | "no_buy" | "incomplete" | string;
  total_profit: number | null;
  max_bid: number | null;
};

export type RunMetaResponse = {
  run_id: string;
  name: string | null;
  updated_at_utc: string | null;
  last_report_at_utc: string | null;
  comps_summary: {
    last_minutes: number;
    total: number;
    cached_rate: number | null;
    statuses_count: Record<string, number>;
  };
  guardrails: {
    rate_limited: boolean;
    breaker_open: boolean;
    retry_after_seconds?: number | null;
  };
};

export type AdminMetricsResponse = {
  window_minutes: number;
  run_counts: Record<string, number>;
  resolution_counts: Record<string, number>;
  status_counts: Record<string, number>;
  latency_ms: Record<string, number | null>;
  cache_hit_rate: number | null;
  guardrails: Record<string, number>;
  top_queries: Array<{ query: string; count: number }>;
  comps_status_counts: Record<string, number>;
};

export type AdminGuardrailsResponse = {
  breaker: {
    name: string;
    is_open: boolean;
    opened_until_epoch: number | null;
    cooldown_remaining_seconds: number;
    window_start_epoch: number | null;
    failure_count: number;
    last_error: string | null;
  };
  rate_limiter: {
    window_minute: number;
    global_count: number;
    top_users: Array<{ bucket: string; count: number }>;
  };
};

export type AdminDiagResponse = {
  db_path: string;
  cache_path: string;
  schema_version: string;
  comps_guardrails: AdminGuardrailsResponse;
  cache_hit_rate_last_60m: number | null;
  version: {
    app_version: string;
    build_ref: string;
  };
  flags: {
    PMA_ENABLE_ADMIN: boolean;
  };
};

export type RunsListResponse = {
  runs: RunHistoryItem[];
  plan: "FREE" | "PRO";
  pruned: boolean;
};

export type RunDetailResponse = {
  run: Record<string, unknown> & Partial<RunBidConfig> & { name?: string | null };
  lines: RunLineDTO[];
  report: ProfitReportDTO;
  summary: RunReportResponse["summary"];
};

export type RunReportBidSummary = {
  all_in_cost: number | null;
  current_bid: number | null;
  delta_vs_max_bid: number | null;
  profit_at_bid: number | null;
  roi_at_bid: number | null;
};

export type RunAllocationSummary = {
  method: "resale_weighted" | "equal_per_unit" | string;
  allocated_lines: number;
  excluded_unresolved: number;
  warnings: string[];
};

export type PatchRunRequest = {
  name?: string | null;
  current_bid?: number | null;
  buyers_premium_pct?: number | null;
  buyers_premium_fixed?: number | null;
  inbound_freight?: number | null;
  tax_fees?: number | null;
  allocation_method?: "resale_weighted" | "equal_per_unit";
};

export type ShareCreateResponse = {
  token: string;
  url_path: string;
  expires_at_utc: string;
};

export type ShareViewResponse = {
  run_summary: {
    manifest_filename: string | null;
    created_at_utc: string | null;
  };
  report: ProfitReportDTO;
  lines: Array<{
    order_index: number;
    row_index: number;
    raw_title: string;
    qty: number;
    unit_cost: number | null;
    status: string;
    selected: RunLineDTO["selected"];
    derived: RunLineDTO["derived"];
  }>;
  expires_at_utc: string;
  watermark?: boolean;
  preview_mode?: boolean;
  preview_note?: string | null;
};

export type BillingStatusResponse = {
  plan: "FREE" | "PRO";
  is_pro: boolean;
  cancel_at_period_end: boolean;
  current_period_end_utc: string | null;
};

export type VariantCardDTO = {
  variant_key: string;
  label: string;
  confidence: number;
  n: number;
  median: number | null;
  p25: number | null;
  p75: number | null;
  examples: Array<{ title: string; price: number; sold_date: string | null }>;
  reason: string;
  flags: string[];
  default_pricing_mode: "median" | "conservative";
};

export type RunLineVariantsResponse = {
  line_id: string;
  canonical_key: string;
  raw_title: string;
  variants: VariantCardDTO[];
  meta: {
    comps_count: number;
    queries_used: string[];
    query_winner?: string | null;
    queries_attempted_count?: number;
    comps_source?: "cache" | "live" | "stale_fallback" | string;
    duration_ms?: number;
    excluded_counts?: { bundle?: number; parts?: number; noisy?: number };
    cached: boolean;
    warnings: string[];
    error: string | null;
  };
};

export type ResolutionDTO = {
  canonical_key: string;
  chosen_variant_key: string;
  pricing_mode: "median" | "conservative" | "custom";
  custom_price: number | null;
  condition_override: "new" | "used" | "refurbished" | "for_parts" | "unknown" | null;
  saved_at_utc: string | null;
  behavior: "SUGGEST" | "AUTO_WHEN_SAFE";
};

export type MemoryListResponse = {
  items: ResolutionDTO[];
  total: number;
};

export type MemoryUpsertRequest = {
  canonical_key: string;
  chosen_variant_key: string;
  pricing_mode: "median" | "conservative" | "custom";
  custom_price: number | null;
  condition_override?: "new" | "used" | "refurbished" | "for_parts" | "unknown" | null;
  behavior?: "SUGGEST" | "AUTO_WHEN_SAFE";
  note?: string | null;
};

export type UserSettings = {
  memory_mode: "SUGGEST" | "AUTO_WHEN_SAFE";
  memory_confidence_threshold: number;
};

export type BulkFillUnitCostRequest = {
  mode: "all_missing" | "filtered_missing";
  value: number;
  filter?: {
    only_statuses?: RunLineStatus[];
    only_product_rows?: boolean;
  };
};

export type BulkFillUnitCostResponse = {
  count: number;
  lines: RunLineDTO[];
};
