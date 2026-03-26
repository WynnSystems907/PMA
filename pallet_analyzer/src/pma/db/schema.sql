-- PMA core DB schema (MVP)
-- Note: comps cache uses its own SQLite file (PMA-01). This schema is for resolution memory.
PRAGMA foreign_keys=ON;

CREATE TABLE IF NOT EXISTS resolutions (
  user_id            TEXT NOT NULL,
  canonical_key      TEXT NOT NULL,
  chosen_variant_key TEXT NOT NULL,
  pricing_mode       TEXT NOT NULL,  -- 'median' | 'conservative' | 'custom'
  custom_price       REAL,           -- only for pricing_mode='custom'
  behavior           TEXT NOT NULL DEFAULT 'SUGGEST', -- 'SUGGEST' | 'AUTO_WHEN_SAFE'
  meta_json          TEXT NOT NULL DEFAULT '{}',
  created_at_utc     TEXT NOT NULL,
  updated_at_utc     TEXT NOT NULL,
  PRIMARY KEY (user_id, canonical_key)
);

CREATE INDEX IF NOT EXISTS idx_resolutions_user_updated
  ON resolutions(user_id, updated_at_utc);
