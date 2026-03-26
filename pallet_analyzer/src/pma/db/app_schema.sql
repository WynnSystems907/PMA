PRAGMA foreign_keys=ON;

CREATE TABLE IF NOT EXISTS users (
  id TEXT PRIMARY KEY,
  email TEXT UNIQUE NOT NULL,
  pw_hash TEXT NOT NULL,
  pw_salt TEXT NOT NULL,
  plan TEXT NOT NULL,
  stripe_customer_id TEXT,
  stripe_subscription_id TEXT,
  cancel_at_period_end INTEGER NOT NULL DEFAULT 0,
  current_period_end_utc TEXT,
  created_at_utc TEXT NOT NULL,
  updated_at_utc TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_events (
  id TEXT PRIMARY KEY,
  user_id TEXT,
  event_type TEXT NOT NULL,
  created_at_utc TEXT NOT NULL,
  payload_json TEXT NOT NULL DEFAULT '{}'
);

CREATE INDEX IF NOT EXISTS idx_audit_events_user_time
  ON audit_events(user_id, created_at_utc);

CREATE TABLE IF NOT EXISTS runs (
  id TEXT PRIMARY KEY,
  user_id TEXT,
  name TEXT,
  created_at_utc TEXT NOT NULL,
  updated_at_utc TEXT NOT NULL,
  last_report_at_utc TEXT,
  manifest_filename TEXT,
  current_bid REAL,
  buyers_premium_pct REAL,
  buyers_premium_fixed REAL,
  inbound_freight REAL,
  tax_fees REAL,
  all_in_cost REAL,
  allocation_method TEXT NOT NULL DEFAULT 'resale_weighted',
  line_count INTEGER NOT NULL,
  decision TEXT NOT NULL,
  recommended_max_bid REAL,
  total_expected_profit REAL,
  avg_roi REAL,
  pass_rate REAL,
  payload_json TEXT NOT NULL DEFAULT '{}'
);

CREATE INDEX IF NOT EXISTS idx_runs_user_time
  ON runs(user_id, created_at_utc);

CREATE TABLE IF NOT EXISTS run_lines (
  id TEXT PRIMARY KEY,
  run_id TEXT NOT NULL,
  order_index INTEGER NOT NULL,
  row_index INTEGER NOT NULL,
  raw_title TEXT NOT NULL,
  normalized_title TEXT NOT NULL,
  canonical_key TEXT NOT NULL,
  qty INTEGER NOT NULL,
  unit_cost REAL,
  line_total REAL,
  is_bundle INTEGER NOT NULL,
  is_non_product INTEGER NOT NULL,
  flags_json TEXT NOT NULL DEFAULT '[]',
  created_at_utc TEXT NOT NULL,
  updated_at_utc TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_run_lines_run_order
  ON run_lines(run_id, order_index);

CREATE TABLE IF NOT EXISTS run_selections (
  run_id TEXT NOT NULL,
  line_id TEXT NOT NULL,
  variant_key TEXT,
  pricing_mode TEXT NOT NULL,
  custom_price REAL,
  condition_override TEXT,
  is_auto_picked INTEGER NOT NULL DEFAULT 0,
  source TEXT NOT NULL DEFAULT 'AUTO',
  memory_applied INTEGER NOT NULL DEFAULT 1,
  memory_reason TEXT,
  warnings_json TEXT NOT NULL DEFAULT '[]',
  debug_meta_json TEXT NOT NULL DEFAULT '{}',
  updated_at_utc TEXT NOT NULL,
  PRIMARY KEY (run_id, line_id)
);

CREATE TABLE IF NOT EXISTS resolutions (
  user_id TEXT NOT NULL,
  canonical_key TEXT NOT NULL,
  chosen_variant_key TEXT NOT NULL,
  pricing_mode TEXT NOT NULL,
  custom_price REAL,
  behavior TEXT NOT NULL DEFAULT 'SUGGEST',
  meta_json TEXT NOT NULL DEFAULT '{}',
  created_at_utc TEXT NOT NULL,
  updated_at_utc TEXT NOT NULL,
  PRIMARY KEY (user_id, canonical_key)
);

CREATE INDEX IF NOT EXISTS idx_resolutions_user_updated
  ON resolutions(user_id, updated_at_utc);

CREATE TABLE IF NOT EXISTS user_settings (
  user_id TEXT PRIMARY KEY,
  memory_mode TEXT NOT NULL DEFAULT 'AUTO_WHEN_SAFE',
  memory_confidence_threshold REAL NOT NULL DEFAULT 0.85,
  updated_at_utc TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS run_artifacts (
  run_id TEXT PRIMARY KEY,
  artifact_version TEXT NOT NULL DEFAULT 'pma_report_artifact_v1',
  artifact_json TEXT NOT NULL,
  computed_at_utc TEXT NOT NULL,
  assumptions_json TEXT NOT NULL,
  line_hash TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS share_tokens (
  token TEXT PRIMARY KEY,
  run_id TEXT NOT NULL,
  user_id TEXT NOT NULL,
  created_at_utc TEXT NOT NULL,
  expires_at_utc TEXT NOT NULL,
  access_mode TEXT NOT NULL DEFAULT 'read_only'
);

CREATE INDEX IF NOT EXISTS idx_share_tokens_run
  ON share_tokens(run_id);

CREATE INDEX IF NOT EXISTS idx_share_tokens_user
  ON share_tokens(user_id);
