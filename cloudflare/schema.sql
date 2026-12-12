-- Knowledge Studio V2 Zero-Cost Cloudflare Relay Schema (D1 SQLite)

CREATE TABLE IF NOT EXISTS relay_inbox (
  id TEXT PRIMARY KEY,
  kind TEXT NOT NULL CHECK(kind IN ('link','text','image','notice','chat_log')),
  payload_text TEXT,
  image_r2_key TEXT,
  source_app TEXT,
  status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','pulled','acked')),
  created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_relay_inbox_status_created
  ON relay_inbox(status, created_at);

CREATE TABLE IF NOT EXISTS mobile_cards (
  record_id TEXT PRIMARY KEY,
  platform TEXT,
  source_sub TEXT,
  category TEXT,
  title TEXT,
  one_liner TEXT,
  density_score INTEGER,
  thumb_r2_key TEXT,
  source_url TEXT,
  updated_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_mobile_cards_updated
  ON mobile_cards(updated_at DESC);

CREATE TABLE IF NOT EXISTS mobile_schedules (
  id TEXT PRIMARY KEY,
  title TEXT,
  kind TEXT CHECK(kind IN ('event','prep_task')),
  start_at TEXT,
  end_at TEXT,
  location TEXT,
  source_label TEXT,
  evidence_quote TEXT,
  status TEXT,
  updated_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_mobile_schedules_start
  ON mobile_schedules(start_at);

CREATE TABLE IF NOT EXISTS relay_assets (
  key TEXT PRIMARY KEY,
  mime TEXT NOT NULL,
  data_b64 TEXT NOT NULL,
  size_bytes INTEGER NOT NULL,
  created_at TEXT NOT NULL
);
