-- 002_groups_strategies_smart_orders.sql
-- Adds account groups (follow-the-leader), strategies + signals,
-- smart orders (TWAP / trailing stop / TP ladder) and monitor alerts.
-- Applied automatically by app/database.py:_migrate() on existing DBs;
-- fresh databases get everything from schema.sql directly.

ALTER TABLE copiers ADD COLUMN group_id TEXT;

CREATE TABLE IF NOT EXISTS account_groups (
  id                TEXT PRIMARY KEY,
  user_id           TEXT NOT NULL,
  name              TEXT NOT NULL,
  description       TEXT NOT NULL DEFAULT '',
  leader_account_id TEXT,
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
  account_id     TEXT NOT NULL,
  group_id       TEXT,
  symbols        TEXT NOT NULL DEFAULT '[]',
  rules          TEXT NOT NULL DEFAULT '{}',
  risk           TEXT NOT NULL DEFAULT '{}',
  execution      TEXT NOT NULL DEFAULT '{}',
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
  status       TEXT NOT NULL DEFAULT 'executed',
  detail       TEXT
);

CREATE TABLE IF NOT EXISTS smart_orders (
  id          TEXT PRIMARY KEY,
  user_id     TEXT NOT NULL,
  account_id  TEXT NOT NULL,
  position_id TEXT,
  kind        TEXT NOT NULL,
  config      TEXT NOT NULL DEFAULT '{}',
  state       TEXT NOT NULL DEFAULT '{}',
  status      TEXT NOT NULL DEFAULT 'active',
  created_at  TEXT NOT NULL,
  updated_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS monitor_alerts (
  id         INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id    TEXT,
  severity   TEXT NOT NULL DEFAULT 'info',
  source     TEXT NOT NULL,
  code       TEXT NOT NULL,
  message    TEXT NOT NULL,
  payload    TEXT NOT NULL DEFAULT '{}',
  created_at TEXT NOT NULL,
  resolved_at TEXT
);

CREATE INDEX IF NOT EXISTS ix_groups_user   ON account_groups(user_id);
CREATE INDEX IF NOT EXISTS ix_gm_group      ON account_group_members(group_id);
CREATE INDEX IF NOT EXISTS ix_strats_user   ON strategies(user_id, status);
CREATE INDEX IF NOT EXISTS ix_signals_strat ON strategy_signals(strategy_id, id);
CREATE INDEX IF NOT EXISTS ix_smart_user    ON smart_orders(user_id, status);
CREATE INDEX IF NOT EXISTS ix_alerts_user   ON monitor_alerts(user_id, id);
