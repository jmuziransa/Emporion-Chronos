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
