-- Emporion-Chronos — canonical SQLite schema
-- ============================================================
-- This file is the SOURCE OF TRUTH for the database schema.
-- app/database.py loads it at startup (CREATE TABLE IF NOT EXISTS —
-- idempotent) and applies the lightweight migrations in ./migrations/.
-- The runtime database file (backend/emporion.db) is NOT committed;
-- this folder (schema + migrations + docs) is.
--
-- Tables:
--   users, refresh_tokens, api_keys           — auth
--   broker_accounts                           — connected trading accounts
--   copiers, copier_followers                 — copier configs (incl. group copiers)
--   account_groups, account_group_members     — follow-the-leader groups
--   strategies, strategy_signals              — strategy engine
--   smart_orders                              — TWAP / trailing / TP ladder state
--   orders, positions, deals                  — trade mirrors
--   copy_links                                — master->follower leg tracking
--   copier_logs, events, equity_snapshots     — audit + analytics
--   monitor_alerts, engine_state, schema_migrations — monitoring + infra

CREATE TABLE IF NOT EXISTS users (
  id            TEXT PRIMARY KEY,
  email         TEXT UNIQUE NOT NULL,
  password_hash TEXT NOT NULL,
  role          TEXT NOT NULL DEFAULT 'user',
  is_active     INTEGER NOT NULL DEFAULT 1,
  created_at    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS refresh_tokens (
  id         TEXT PRIMARY KEY,
  user_id    TEXT NOT NULL,
  token_hash TEXT UNIQUE NOT NULL,
  expires_at TEXT NOT NULL,
  revoked    INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS api_keys (
  id         TEXT PRIMARY KEY,
  user_id    TEXT NOT NULL,
  key_hash   TEXT UNIQUE NOT NULL,
  label      TEXT,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS broker_accounts (
  id                TEXT PRIMARY KEY,
  user_id           TEXT NOT NULL,
  platform          TEXT NOT NULL,           -- paper | mt5 | tradelocker | matchtrader
  label             TEXT NOT NULL,
  login_ref         TEXT,                    -- account login / external ref (safe to display)
  credentials_enc   TEXT,                    -- Fernet-encrypted JSON
  status            TEXT NOT NULL DEFAULT 'connected',
  currency          TEXT NOT NULL DEFAULT 'USD',
  initial_balance   REAL NOT NULL DEFAULT 0,
  balance           REAL NOT NULL DEFAULT 0,
  equity            REAL NOT NULL DEFAULT 0,
  last_synced_at    TEXT,
  created_at        TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS copiers (
  id                      TEXT PRIMARY KEY,
  user_id                 TEXT NOT NULL,
  name                    TEXT NOT NULL,
  master_account_id       TEXT NOT NULL,
  status                  TEXT NOT NULL DEFAULT 'paused',   -- active | paused
  risk_type               TEXT NOT NULL,                    -- fixed_lot | lot_multiplier | balance_multiplier | fixed_balance_multiplier | risk_percent
  risk_params             TEXT NOT NULL DEFAULT '{}',
  copy_sl                 INTEGER NOT NULL DEFAULT 1,
  copy_tp                 INTEGER NOT NULL DEFAULT 1,
  copy_pending            INTEGER NOT NULL DEFAULT 0,
  reverse_mode            INTEGER NOT NULL DEFAULT 0,
  min_lot                 REAL,
  max_lot                 REAL,
  max_deviation           REAL NOT NULL DEFAULT 20,
  symbol_map              TEXT NOT NULL DEFAULT '{}',
  symbol_filter           TEXT NOT NULL DEFAULT '{}',
  trading_hours           TEXT NOT NULL DEFAULT '[]',
  custom_comment          TEXT,
  custom_magic            TEXT,
  copy_expiry_min         INTEGER NOT NULL DEFAULT 0,
  strict_close            INTEGER NOT NULL DEFAULT 1,
  copy_existing_on_create INTEGER NOT NULL DEFAULT 0,
  equity_guard            TEXT NOT NULL DEFAULT '{}',
  group_id                TEXT,                              -- set for auto-synced group copiers
  created_at              TEXT NOT NULL,
  updated_at              TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS copier_followers (
  id              TEXT PRIMARY KEY,
  copier_id       TEXT NOT NULL,
  account_id      TEXT NOT NULL,
  enabled         INTEGER NOT NULL DEFAULT 1,
  risk_override   TEXT,
  created_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS orders (
  id              TEXT PRIMARY KEY,
  user_id         TEXT NOT NULL,
  account_id      TEXT NOT NULL,
  client_order_id TEXT,
  symbol          TEXT NOT NULL,
  side            TEXT NOT NULL,             -- buy | sell
  order_type      TEXT NOT NULL DEFAULT 'market',  -- market | limit | stop
  volume          REAL NOT NULL,
  price           REAL,
  sl              REAL,
  tp              REAL,
  status          TEXT NOT NULL,             -- filled | rejected | canceled | expired
  broker_ticket   TEXT,
  filled_price    REAL,
  filled_volume   REAL,
  source          TEXT NOT NULL DEFAULT 'manual',  -- manual | copier | strategy | smart_order
  copier_id       TEXT,
  copy_link_id    TEXT,
  reason          TEXT,
  created_at      TEXT NOT NULL,
  updated_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS positions (
  id             TEXT PRIMARY KEY,
  user_id        TEXT NOT NULL,
  account_id     TEXT NOT NULL,
  broker_ticket  TEXT,
  symbol         TEXT NOT NULL,
  side           TEXT NOT NULL,
  volume         REAL NOT NULL,
  open_price     REAL NOT NULL,
  sl             REAL,
  tp             REAL,
  current_price  REAL,
  profit         REAL NOT NULL DEFAULT 0,
  status         TEXT NOT NULL DEFAULT 'open',   -- open | closed
  close_price    REAL,
  closed_at      TEXT,
  realized       REAL,
  source         TEXT NOT NULL DEFAULT 'manual',
  copier_id      TEXT,
  copy_link_id   TEXT,
  opened_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS copy_links (
  id                   TEXT PRIMARY KEY,
  copier_id            TEXT NOT NULL,
  follower_account_id  TEXT NOT NULL,
  master_ref           TEXT NOT NULL,        -- master position ticket / id
  master_symbol        TEXT,
  master_side          TEXT,
  master_volume        REAL,
  order_id             TEXT,
  position_id          TEXT,
  symbol               TEXT,
  side                 TEXT,
  volume               REAL,
  sl_sent              REAL,
  tp_sent              REAL,
  status               TEXT NOT NULL,        -- planned | sent | confirmed | failed | skipped | closed
  detail               TEXT,
  created_at           TEXT NOT NULL,
  updated_at           TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS deals (
  id          TEXT PRIMARY KEY,
  account_id  TEXT NOT NULL,
  user_id     TEXT NOT NULL,
  position_id TEXT,
  symbol      TEXT NOT NULL,
  side        TEXT NOT NULL,
  volume      REAL NOT NULL,
  price       REAL NOT NULL,
  profit      REAL NOT NULL DEFAULT 0,
  commission  REAL NOT NULL DEFAULT 0,
  swap        REAL NOT NULL DEFAULT 0,
  kind        TEXT NOT NULL DEFAULT 'exit',  -- entry | exit
  ts          TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS events (
  id         INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id    TEXT,
  type       TEXT NOT NULL,
  payload    TEXT NOT NULL,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS equity_snapshots (
  id         INTEGER PRIMARY KEY AUTOINCREMENT,
  account_id TEXT NOT NULL,
  balance    REAL,
  equity     REAL,
  ts         TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS copier_logs (
  id                   INTEGER PRIMARY KEY AUTOINCREMENT,
  copier_id            TEXT NOT NULL,
  follower_account_id  TEXT,
  action               TEXT NOT NULL,
  detail               TEXT,
  status               TEXT NOT NULL,        -- ok | failed | skipped
  created_at           TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS engine_state (
  key   TEXT PRIMARY KEY,
  value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS account_groups (
  id                TEXT PRIMARY KEY,
  user_id           TEXT NOT NULL,
  name              TEXT NOT NULL,
  description       TEXT NOT NULL DEFAULT '',
  leader_account_id TEXT,                    -- the lead account: its trades are copied to members
  status            TEXT NOT NULL DEFAULT 'active',
  created_at        TEXT NOT NULL,
  updated_at        TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS account_group_members (
  id          TEXT PRIMARY KEY,
  group_id    TEXT NOT NULL,
  account_id  TEXT NOT NULL,
  added_at    TEXT NOT NULL,
  UNIQUE(group_id, account_id)
);

CREATE TABLE IF NOT EXISTS strategies (
  id             TEXT PRIMARY KEY,
  user_id        TEXT NOT NULL,
  name           TEXT NOT NULL,
  description    TEXT NOT NULL DEFAULT '',
  account_id     TEXT NOT NULL,              -- hooked main (leader) account
  group_id       TEXT,                       -- optional group context (fan-out via leader)
  symbols        TEXT NOT NULL DEFAULT '[]',
  rules          TEXT NOT NULL DEFAULT '{}', -- {"entry": {...}, "exit": {...}, "cooldown_sec": 300}
  risk           TEXT NOT NULL DEFAULT '{}', -- {"lot": 0.1} or {"risk_percent": 1, "sl_pips": 20}
  execution      TEXT NOT NULL DEFAULT '{}', -- {"mode": "market"|"twap", "trailing": {...}, "tp_ladder": [...]}
  status         TEXT NOT NULL DEFAULT 'paused',
  last_signal_at TEXT,
  created_at     TEXT NOT NULL,
  updated_at     TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS strategy_signals (
  id           INTEGER PRIMARY KEY AUTOINCREMENT,
  strategy_id  TEXT NOT NULL,
  user_id      TEXT NOT NULL,
  ts           TEXT NOT NULL,
  symbol       TEXT NOT NULL,
  side         TEXT NOT NULL,
  volume       REAL NOT NULL,
  reason       TEXT,
  order_id     TEXT,
  position_id  TEXT,
  status       TEXT NOT NULL DEFAULT 'executed',  -- executed | rejected | skipped
  detail       TEXT
);

CREATE TABLE IF NOT EXISTS smart_orders (
  id          TEXT PRIMARY KEY,
  user_id     TEXT NOT NULL,
  account_id  TEXT NOT NULL,
  position_id TEXT,
  kind        TEXT NOT NULL,                 -- trailing_stop | tp_ladder | twap
  config      TEXT NOT NULL DEFAULT '{}',
  state       TEXT NOT NULL DEFAULT '{}',
  status      TEXT NOT NULL DEFAULT 'active',    -- active | done | canceled | failed
  created_at  TEXT NOT NULL,
  updated_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS monitor_alerts (
  id         INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id    TEXT,
  severity   TEXT NOT NULL DEFAULT 'info',   -- info | warning | critical
  source     TEXT NOT NULL,                  -- account | copier | strategy | engine
  code       TEXT NOT NULL,
  message    TEXT NOT NULL,
  payload    TEXT NOT NULL DEFAULT '{}',
  created_at TEXT NOT NULL,
  resolved_at TEXT
);

CREATE INDEX IF NOT EXISTS ix_orders_coid     ON orders(user_id, client_order_id);
CREATE INDEX IF NOT EXISTS ix_positions_acc   ON positions(account_id, status);
CREATE INDEX IF NOT EXISTS ix_links_copier    ON copy_links(copier_id, master_ref);
CREATE INDEX IF NOT EXISTS ix_links_follow    ON copy_links(follower_account_id);
CREATE INDEX IF NOT EXISTS ix_events_user     ON events(user_id, id);
CREATE INDEX IF NOT EXISTS ix_deals_acc       ON deals(account_id, ts);
CREATE INDEX IF NOT EXISTS ix_eq_acc          ON equity_snapshots(account_id, ts);
CREATE INDEX IF NOT EXISTS ix_clogs_copier    ON copier_logs(copier_id, id);
CREATE INDEX IF NOT EXISTS ix_groups_user     ON account_groups(user_id);
CREATE INDEX IF NOT EXISTS ix_gm_group        ON account_group_members(group_id);
CREATE INDEX IF NOT EXISTS ix_strats_user     ON strategies(user_id, status);
CREATE INDEX IF NOT EXISTS ix_signals_strat   ON strategy_signals(strategy_id, id);
CREATE INDEX IF NOT EXISTS ix_smart_user      ON smart_orders(user_id, status);
CREATE INDEX IF NOT EXISTS ix_alerts_user     ON monitor_alerts(user_id, id);
