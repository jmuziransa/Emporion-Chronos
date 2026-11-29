"""SQLite (WAL) data layer — thin DAL, Postgres-swappable later.

Single source of truth for users, broker-account bindings, copiers, account
groups, strategies, smart orders, orders/positions/deals mirrors, copy links,
copier logs, events, equity snapshots and monitor alerts.  The engines and
the REST API both go through this module.

The canonical schema lives in `backend/db/schema.sql`; `backend/db/` also
ships the SQL migrations and seed notes and is committed to git (the runtime
*.db binary stays ignored — see backend/db/README.md).
"""
from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from .config import settings

# backend/db/schema.sql is the source of truth when present; the embedded
# copy below is the fallback so frozen builds keep working.
_DB_DIR = Path(__file__).resolve().parent.parent / "db"

_SCHEMA = """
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
"""


def _load_schema() -> str:
    """Prefer backend/db/schema.sql (committed to git) over the embedded copy."""
    try:
        f = _DB_DIR / "schema.sql"
        if f.is_file():
            return f.read_text()
    except OSError:
        pass
    return _SCHEMA


def _copier_pro_columns(conn: sqlite3.Connection, cols: set[str]) -> None:
    """005: add the copier-pro columns to an existing copiers table.

    Guarded by PRAGMA so fresh databases (whose schema.sql already contains
    the columns) are untouched. Re-checks PRAGMA when the passed set is stale.
    """
    if not cols:
        return
    live = {r[1] for r in conn.execute("PRAGMA table_info(copiers)")}
    additions = [
        ("paused_until", "TEXT"),
        ("symbol_overrides", "TEXT NOT NULL DEFAULT '{}'"),
        ("magic_filter", "TEXT NOT NULL DEFAULT '{}'"),
        ("comment_filter", "TEXT NOT NULL DEFAULT '{}'"),
        ("delay_min_sec", "REAL NOT NULL DEFAULT 0"),
        ("delay_max_sec", "REAL NOT NULL DEFAULT 0"),
    ]
    for name, decl in additions:
        if name not in live:
            conn.execute(f"ALTER TABLE copiers ADD COLUMN {name} {decl}")


def _migrate(conn: sqlite3.Connection) -> None:
    """Lightweight forward migrations for databases created by older builds."""
    cols = {r[1] for r in conn.execute("PRAGMA table_info(copiers)")}
    if cols and "group_id" not in cols:
        conn.execute("ALTER TABLE copiers ADD COLUMN group_id TEXT")
    # 005: copier-pro columns (PRAGMA-guarded so fresh schema.sql DBs skip)
    _copier_pro_columns(conn, cols)
    # 004: link filled orders to their position (idempotent replay lookup)
    ocols = {r[1] for r in conn.execute("PRAGMA table_info(orders)")}
    add_004 = bool(ocols and "position_id" not in ocols)
    if add_004:
        conn.execute("ALTER TABLE orders ADD COLUMN position_id TEXT")
    conn.execute(
        "CREATE TABLE IF NOT EXISTS schema_migrations ("
        "  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE NOT NULL,"
        "  applied_at TEXT NOT NULL)")
    conn.executemany(
        "INSERT OR IGNORE INTO schema_migrations(name, applied_at) VALUES(?,?)",
        [("001_initial_schema", now()), ("002_groups_strategies_smart_orders", now())],
    )
    if add_004:
        conn.execute(
            "INSERT OR IGNORE INTO schema_migrations(name, applied_at) "
            "VALUES('004_orders_position_link', ?)", (now(),))
    # v3: apply every numbered migration file under backend/db/migrations once
    mig_dir = _DB_DIR / "migrations"
    if mig_dir.is_dir():
        for f in sorted(mig_dir.glob("*.sql")):
            name = f.stem
            if conn.execute(
                "SELECT 1 FROM schema_migrations WHERE name=?", (name,)
            ).fetchone():
                continue
            conn.executescript(f.read_text())
            conn.execute(
                "INSERT INTO schema_migrations(name, applied_at) VALUES(?,?)",
                (name, now()),
            )


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def new_id() -> str:
    return uuid.uuid4().hex


class Database:
    """Tiny thread-safe SQLite DAL."""

    def __init__(self, path: str | None = None):
        self.path = path or settings.db_path
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(self.path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA foreign_keys=ON")
        self._conn.executescript(_load_schema())
        _migrate(self._conn)
        self._conn.commit()

    # --- low level ---
    def execute(self, sql: str, params: tuple | list = ()) -> sqlite3.Cursor:
        with self._lock:
            cur = self._conn.execute(sql, params)
            self._conn.commit()
            return cur

    def query(self, sql: str, params: tuple | list = ()) -> list[sqlite3.Row]:
        with self._lock:
            return self._conn.execute(sql, params).fetchall()

    def one(self, sql: str, params: tuple | list = ()) -> sqlite3.Row | None:
        with self._lock:
            return self._conn.execute(sql, params).fetchone()

    @contextmanager
    def tx(self):
        with self._lock:
            try:
                yield self._conn
                self._conn.commit()
            except Exception:
                self._conn.rollback()
                raise

    # --- helpers ---
    @staticmethod
    def j(obj) -> str:
        return json.dumps(obj, separators=(",", ":"))

    @staticmethod
    def pj(text: str | None, default):
        if not text:
            return default
        try:
            return json.loads(text)
        except (ValueError, TypeError):
            return default

    # --- engine state kv ---
    def get_state(self, key: str, default=None):
        row = self.one("SELECT value FROM engine_state WHERE key=?", (key,))
        return row["value"] if row else default

    def set_state(self, key: str, value: str):
        self.execute(
            "INSERT INTO engine_state(key,value) VALUES(?,?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, value),
        )

    def close(self):
        with self._lock:
            self._conn.close()


# ---------------------------------------------------------------- users
def create_user(db: Database, email: str, password_hash: str, role: str = "user") -> sqlite3.Row:
    uid = new_id()
    db.execute(
        "INSERT INTO users(id,email,password_hash,role,created_at) VALUES(?,?,?,?,?)",
        (uid, email.lower().strip(), password_hash, role, now()),
    )
    return db.one("SELECT * FROM users WHERE id=?", (uid,))


def get_user_by_email(db: Database, email: str) -> sqlite3.Row | None:
    return db.one("SELECT * FROM users WHERE email=?", (email.lower().strip(),))


def get_user(db: Database, user_id: str) -> sqlite3.Row | None:
    return db.one("SELECT * FROM users WHERE id=?", (user_id,))
