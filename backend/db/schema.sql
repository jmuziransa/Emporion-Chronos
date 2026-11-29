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
  status                  TEXT NOT NULL DEFAULT 'paused',   -- active | monitor | paused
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
  paused_until            TEXT,                              -- timed pause auto-resume (ISO ts)
  symbol_overrides        TEXT NOT NULL DEFAULT '{}',        -- per-symbol copier-option overrides
  magic_filter            TEXT NOT NULL DEFAULT '{}',        -- {mode: all|include|exclude|nonzero, list: []}
  comment_filter          TEXT NOT NULL DEFAULT '{}',        -- {mode: all|include|exclude, list: []}
  delay_min_sec           REAL NOT NULL DEFAULT 0,           -- copy only after this delay
  delay_max_sec           REAL NOT NULL DEFAULT 0,           -- 0 = no upper bound
  created_at              TEXT NOT NULL,
  updated_at              TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS copier_templates (
  id          TEXT PRIMARY KEY,
  user_id     TEXT NOT NULL,
  name        TEXT NOT NULL,
  config      TEXT NOT NULL DEFAULT '{}',    -- full copier config snapshot
  created_at  TEXT NOT NULL,
  updated_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS account_shares (
  id              TEXT PRIMARY KEY,
  account_id      TEXT NOT NULL,
  owner_user_id   TEXT NOT NULL,
  grantee_user_id TEXT NOT NULL,
  scope           TEXT NOT NULL DEFAULT 'view',  -- view | manage
  revoked_at      TEXT,
  created_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS performance_certificates (
  id          TEXT PRIMARY KEY,
  account_id  TEXT NOT NULL,
  user_id     TEXT NOT NULL,
  token       TEXT NOT NULL UNIQUE,
  metrics     TEXT NOT NULL DEFAULT '{}',    -- frozen snapshot at issue time
  revoked_at  TEXT,
  created_at  TEXT NOT NULL
);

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
  position_id     TEXT,                       -- position opened by a filled order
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
-- 003_v3_universal_platform.sql — Emporion-Chronos v3 (universal trading platform)
-- Applies to databases created by v2.x. Fresh databases get these tables from
-- db/schema.sql directly. Idempotent (IF NOT EXISTS everywhere).

-- ── Strategy Lab ────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS lab_strategies (
  id           TEXT PRIMARY KEY,
  user_id      TEXT NOT NULL,
  name         TEXT NOT NULL,
  kind         TEXT NOT NULL DEFAULT 'builder',   -- builder | code | webhook | external
  language     TEXT NOT NULL DEFAULT 'python',    -- python | cpp | external
  config       TEXT NOT NULL DEFAULT '{}',        -- builder rules / runner config / webhook secret hash
  code         TEXT,
  status       TEXT NOT NULL DEFAULT 'draft',     -- draft | active | paused
  paper_account_id TEXT,
  symbol       TEXT,
  timeframe    TEXT NOT NULL DEFAULT '1h',
  last_run_at  TEXT,
  created_at   TEXT NOT NULL,
  updated_at   TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS lab_signals (
  id           TEXT PRIMARY KEY,
  strategy_id  TEXT,
  user_id      TEXT,
  source       TEXT NOT NULL DEFAULT 'manual',    -- tv | webhook | manual | runner | builder | code
  symbol       TEXT NOT NULL,
  side         TEXT NOT NULL,                     -- buy | sell
  price        REAL,
  size         REAL,
  type         TEXT NOT NULL DEFAULT 'market',
  meta         TEXT NOT NULL DEFAULT '{}',
  status       TEXT NOT NULL DEFAULT 'received',  -- received | executed | rejected | runner_error
  created_at   TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS srp_runners (
  id           TEXT PRIMARY KEY,
  user_id      TEXT NOT NULL,
  name         TEXT NOT NULL,
  endpoint_url TEXT NOT NULL,
  token        TEXT,
  status       TEXT NOT NULL DEFAULT 'unknown',   -- unknown | ok | error
  last_seen    TEXT,
  created_at   TEXT NOT NULL
);

-- ── Backtests ───────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS backtests (
  id           TEXT PRIMARY KEY,
  user_id      TEXT NOT NULL,
  name         TEXT NOT NULL,
  strategy_ref TEXT NOT NULL DEFAULT '{}',        -- {kind, id, params}
  symbol       TEXT NOT NULL,
  timeframe    TEXT NOT NULL DEFAULT '1h',
  start_ts     TEXT,
  end_ts       TEXT,
  config       TEXT NOT NULL DEFAULT '{}',        -- engine, capital, spread, commission, slippage, latency
  status       TEXT NOT NULL DEFAULT 'queued',    -- queued | running | done | failed
  progress     REAL NOT NULL DEFAULT 0,
  metrics      TEXT NOT NULL DEFAULT '{}',
  equity_curve TEXT NOT NULL DEFAULT '[]',
  trades       TEXT NOT NULL DEFAULT '[]',
  robustness   TEXT NOT NULL DEFAULT '{}',
  log          TEXT,
  created_at   TEXT NOT NULL,
  finished_at  TEXT
);

-- ── Quant research ──────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS quant_jobs (
  id           TEXT PRIMARY KEY,
  user_id      TEXT NOT NULL,
  kind         TEXT NOT NULL,                     -- factors | pairs | ml | optimize
  params       TEXT NOT NULL DEFAULT '{}',
  status       TEXT NOT NULL DEFAULT 'queued',
  result       TEXT NOT NULL DEFAULT '{}',
  created_at   TEXT NOT NULL,
  finished_at  TEXT
);

-- ── Marketplace ─────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS marketplace_listings (
  id            TEXT PRIMARY KEY,
  seller_id     TEXT NOT NULL,
  title         TEXT NOT NULL,
  description   TEXT NOT NULL DEFAULT '',
  kind          TEXT NOT NULL DEFAULT 'strategy', -- strategy | signals | copier | agent
  ref_id        TEXT,
  price_monthly REAL NOT NULL DEFAULT 0,          -- beta: always 0
  verified      INTEGER NOT NULL DEFAULT 0,
  stats         TEXT NOT NULL DEFAULT '{}',
  active        INTEGER NOT NULL DEFAULT 1,
  created_at    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS marketplace_subs (
  id          TEXT PRIMARY KEY,
  listing_id  TEXT NOT NULL,
  user_id     TEXT NOT NULL,
  status      TEXT NOT NULL DEFAULT 'active',     -- active | cancelled
  fee_paid    REAL NOT NULL DEFAULT 0,            -- beta: always 0
  started_at  TEXT NOT NULL,
  created_at  TEXT NOT NULL
);

-- ── Notifications (channels zeroed during beta) ─────────────────────────────
CREATE TABLE IF NOT EXISTS notification_channels (
  id         TEXT PRIMARY KEY,
  user_id    TEXT NOT NULL,
  kind       TEXT NOT NULL,                       -- email | telegram | discord | webhook
  label      TEXT NOT NULL,
  config     TEXT NOT NULL DEFAULT '{}',          -- empty credentials = simulated
  enabled    INTEGER NOT NULL DEFAULT 1,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS notification_outbox (
  id           TEXT PRIMARY KEY,
  user_id      TEXT,
  channel_id   TEXT,
  channel_kind TEXT NOT NULL,
  subject      TEXT NOT NULL,
  body         TEXT NOT NULL,
  status       TEXT NOT NULL,                     -- sent | simulated | not_configured | failed
  meta         TEXT NOT NULL DEFAULT '{}',
  created_at   TEXT NOT NULL
);

-- ── Billing (all zero during beta) ──────────────────────────────────────────
CREATE TABLE IF NOT EXISTS billing_plans (
  id            TEXT PRIMARY KEY,
  code          TEXT UNIQUE NOT NULL,
  name          TEXT NOT NULL,
  price_monthly REAL NOT NULL DEFAULT 0,
  limits        TEXT NOT NULL DEFAULT '{}',
  active        INTEGER NOT NULL DEFAULT 1,
  created_at    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS billing_subscriptions (
  id          TEXT PRIMARY KEY,
  user_id     TEXT NOT NULL,
  plan_id     TEXT NOT NULL,
  status      TEXT NOT NULL DEFAULT 'active',
  started_at  TEXT NOT NULL,
  renewed_at  TEXT
);

CREATE TABLE IF NOT EXISTS billing_invoices (
  id              TEXT PRIMARY KEY,
  user_id         TEXT NOT NULL,
  subscription_id TEXT,
  period_start    TEXT NOT NULL,
  period_end      TEXT NOT NULL,
  amount          REAL NOT NULL DEFAULT 0,        -- beta: always 0
  currency        TEXT NOT NULL DEFAULT 'USD',
  status          TEXT NOT NULL DEFAULT 'paid',
  created_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS billing_usage (
  id         TEXT PRIMARY KEY,
  user_id    TEXT NOT NULL,
  metric     TEXT NOT NULL,                       -- api_calls | backtest_runs | copier_trades
  value      REAL NOT NULL DEFAULT 0,
  period     TEXT NOT NULL,
  created_at TEXT NOT NULL
);

-- ── Automation rules ────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS automation_rules (
  id         TEXT PRIMARY KEY,
  user_id    TEXT NOT NULL,
  name       TEXT NOT NULL,
  trigger    TEXT NOT NULL DEFAULT '{}',          -- {metric, op, value}
  actions    TEXT NOT NULL DEFAULT '[]',          -- [{type, ...}]
  cooldown_sec INTEGER NOT NULL DEFAULT 300,
  enabled    INTEGER NOT NULL DEFAULT 1,
  last_run   TEXT,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS automation_runs (
  id            TEXT PRIMARY KEY,
  rule_id       TEXT NOT NULL,
  user_id       TEXT NOT NULL,
  triggered     INTEGER NOT NULL DEFAULT 0,
  actions_taken TEXT NOT NULL DEFAULT '[]',
  detail        TEXT,
  created_at    TEXT NOT NULL
);

-- ── AI committee ────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS ai_committee_runs (
  id         TEXT PRIMARY KEY,
  user_id    TEXT NOT NULL,
  topic      TEXT NOT NULL,
  context    TEXT NOT NULL DEFAULT '{}',
  verdict    TEXT NOT NULL DEFAULT '{}',
  rounds     TEXT NOT NULL DEFAULT '[]',
  created_at TEXT NOT NULL
);

-- ── Market data cache ───────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS candles (
  symbol     TEXT NOT NULL,
  timeframe  TEXT NOT NULL,
  ts         TEXT NOT NULL,
  open       REAL NOT NULL,
  high       REAL NOT NULL,
  low        REAL NOT NULL,
  close      REAL NOT NULL,
  volume     REAL NOT NULL DEFAULT 0,
  source     TEXT NOT NULL DEFAULT 'synthetic',
  PRIMARY KEY (symbol, timeframe, ts)
);

CREATE TABLE IF NOT EXISTS sentiment_snapshots (
  id         TEXT PRIMARY KEY,
  ts         TEXT NOT NULL,
  asset      TEXT NOT NULL DEFAULT 'GLOBAL',
  score      REAL NOT NULL,
  source     TEXT NOT NULL DEFAULT 'proxy',
  detail     TEXT NOT NULL DEFAULT '{}'
);

-- ── Chronos Bridge (MetaTrader 4 / 5) ───────────────────────────────────────
CREATE TABLE IF NOT EXISTS bridge_terminals (
  id           TEXT PRIMARY KEY,
  platform     TEXT NOT NULL,                     -- mt5 | mt4
  account_ref  TEXT NOT NULL,
  broker       TEXT,
  currency     TEXT NOT NULL DEFAULT 'USD',
  leverage     INTEGER NOT NULL DEFAULT 100,
  symbols      TEXT NOT NULL DEFAULT '[]',
  timezone_offset INTEGER NOT NULL DEFAULT 0,
  meta         TEXT NOT NULL DEFAULT '{}',
  last_seen    TEXT,
  created_at   TEXT NOT NULL,
  UNIQUE (platform, account_ref)
);

CREATE TABLE IF NOT EXISTS bridge_commands (
  id            TEXT PRIMARY KEY,
  request_id    TEXT NOT NULL,
  platform      TEXT NOT NULL,
  account_ref   TEXT NOT NULL,
  command       TEXT NOT NULL,                    -- JSON BridgeCommand
  status        TEXT NOT NULL DEFAULT 'pending',  -- pending | sent | acked | failed | expired
  result        TEXT,
  created_at    TEXT NOT NULL,
  acked_at      TEXT
);

CREATE TABLE IF NOT EXISTS bridge_events (
  id           TEXT PRIMARY KEY,
  platform     TEXT NOT NULL,
  account_ref  TEXT NOT NULL,
  event        TEXT NOT NULL,                     -- JSON BridgeEvent
  created_at   TEXT NOT NULL
);

-- ── Trade journal ───────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS journal_entries (
  id          TEXT PRIMARY KEY,
  user_id     TEXT NOT NULL,
  account_id  TEXT,
  deal_ref    TEXT,
  symbol      TEXT NOT NULL,
  side        TEXT NOT NULL,
  opened_at   TEXT,
  closed_at   TEXT,
  entry_price REAL,
  exit_price  REAL,
  size        REAL,
  pnl         REAL,
  r_multiple  REAL,
  mfe         REAL,
  mae         REAL,
  tags        TEXT NOT NULL DEFAULT '[]',
  notes       TEXT,
  source      TEXT NOT NULL DEFAULT 'deal',       -- deal | manual
  created_at  TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_lab_strats_user   ON lab_strategies(user_id, status);
CREATE INDEX IF NOT EXISTS ix_lab_signals_user  ON lab_signals(user_id, id);
CREATE INDEX IF NOT EXISTS ix_backtests_user    ON backtests(user_id, status);
CREATE INDEX IF NOT EXISTS ix_quant_user        ON quant_jobs(user_id, kind);
CREATE INDEX IF NOT EXISTS ix_mkt_list_active   ON marketplace_listings(active, kind);
CREATE INDEX IF NOT EXISTS ix_mkt_subs_user     ON marketplace_subs(user_id, status);
CREATE INDEX IF NOT EXISTS ix_outbox_user       ON notification_outbox(user_id, id);
CREATE INDEX IF NOT EXISTS ix_bills_inv_user    ON billing_invoices(user_id, created_at);
CREATE INDEX IF NOT EXISTS ix_auto_rules_user   ON automation_rules(user_id, enabled);
CREATE INDEX IF NOT EXISTS ix_auto_runs_rule    ON automation_runs(rule_id, id);
CREATE INDEX IF NOT EXISTS ix_ai_runs_user      ON ai_committee_runs(user_id, id);
CREATE INDEX IF NOT EXISTS ix_candles_sym       ON candles(symbol, timeframe, ts);
CREATE INDEX IF NOT EXISTS ix_sentiment_ts      ON sentiment_snapshots(ts);
CREATE INDEX IF NOT EXISTS ix_bridge_cmds_acc   ON bridge_commands(platform, account_ref, status);
CREATE INDEX IF NOT EXISTS ix_bridge_evt_acc    ON bridge_events(platform, account_ref, id);
CREATE INDEX IF NOT EXISTS ix_journal_user      ON journal_entries(user_id, closed_at);
CREATE INDEX IF NOT EXISTS ix_shares_account    ON account_shares(account_id);
CREATE INDEX IF NOT EXISTS ix_shares_grantee    ON account_shares(grantee_user_id);
CREATE INDEX IF NOT EXISTS ix_certs_token       ON performance_certificates(token);
