-- 005_copier_pro.sql — Emporion-Chronos v3.2 (copier-pro, sharing, community)
-- Applies to databases created by v3.x. Fresh databases get these tables from
-- db/schema.sql directly. Idempotent (IF NOT EXISTS everywhere). New columns
-- on existing tables are added with PRAGMA guards in app/database.py (_migrate).

-- ── Copier templates ────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS copier_templates (
  id          TEXT PRIMARY KEY,
  user_id     TEXT NOT NULL,
  name        TEXT NOT NULL,
  config      TEXT NOT NULL DEFAULT '{}',    -- full copier config snapshot
  created_at  TEXT NOT NULL,
  updated_at  TEXT NOT NULL
);

-- ── Account sharing (grant another user scoped access, no credentials) ─────
CREATE TABLE IF NOT EXISTS account_shares (
  id              TEXT PRIMARY KEY,
  account_id      TEXT NOT NULL,
  owner_user_id   TEXT NOT NULL,
  grantee_user_id TEXT NOT NULL,
  scope           TEXT NOT NULL DEFAULT 'view',  -- view | manage
  revoked_at      TEXT,
  created_at      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_shares_account ON account_shares(account_id);
CREATE INDEX IF NOT EXISTS ix_shares_grantee ON account_shares(grantee_user_id);

-- ── Performance certificates (public read-only analytics token) ────────────
CREATE TABLE IF NOT EXISTS performance_certificates (
  id          TEXT PRIMARY KEY,
  account_id  TEXT NOT NULL,
  user_id     TEXT NOT NULL,
  token       TEXT NOT NULL UNIQUE,
  metrics     TEXT NOT NULL DEFAULT '{}',    -- frozen snapshot at issue time
  revoked_at  TEXT,
  created_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_certs_token ON performance_certificates(token);

-- ── Feature-request board with voting ───────────────────────────────────────
CREATE TABLE IF NOT EXISTS feature_requests (
  id          TEXT PRIMARY KEY,
  user_id     TEXT NOT NULL,
  title       TEXT NOT NULL,
  body        TEXT NOT NULL DEFAULT '',
  status      TEXT NOT NULL DEFAULT 'open',  -- open | planned | shipped | declined
  created_at  TEXT NOT NULL,
  updated_at  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS feature_request_votes (
  request_id  TEXT NOT NULL,
  user_id     TEXT NOT NULL,
  created_at  TEXT NOT NULL,
  PRIMARY KEY (request_id, user_id)
);
