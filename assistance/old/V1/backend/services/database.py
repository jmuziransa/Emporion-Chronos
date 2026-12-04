import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).parent.parent.parent / "database" / "metadata" / "trading.db"

def get_connection() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn

def init_db():
    conn = get_connection()
    cursor = conn.cursor()
    
    cursor.executescript("""
        CREATE TABLE IF NOT EXISTS candles (
            broker      TEXT NOT NULL,
            symbol      TEXT NOT NULL,
            timeframe   TEXT NOT NULL,
            timestamp   TEXT NOT NULL,
            open        REAL NOT NULL,
            high        REAL NOT NULL,
            low         REAL NOT NULL,
            close       REAL NOT NULL,
            volume      INTEGER,
            tick_volume INTEGER,
            spread      INTEGER,
            asset_class TEXT,
            is_complete INTEGER DEFAULT 1,
            received_at TEXT DEFAULT (datetime('now')),
            PRIMARY KEY (broker, symbol, timeframe, timestamp)
        );

        CREATE TABLE IF NOT EXISTS trades (
            id            TEXT PRIMARY KEY,
            bot_id        TEXT,
            strategy_id   TEXT,
            broker        TEXT NOT NULL,
            symbol        TEXT NOT NULL,
            side          TEXT NOT NULL,
            type          TEXT NOT NULL,
            quantity      REAL NOT NULL,
            price         REAL NOT NULL,
            sl_price      REAL,
            tp_price      REAL,
            status        TEXT NOT NULL,
            pnl           REAL,
            commission    REAL,
            opened_at     TEXT,
            closed_at     TEXT,
            created_at    TEXT DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS bots (
            id          TEXT PRIMARY KEY,
            name        TEXT NOT NULL,
            strategy_id TEXT,
            broker      TEXT,
            account_id  TEXT,
            status      TEXT NOT NULL DEFAULT 'STOPPED',
            config      TEXT,
            created_at  TEXT DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS strategies (
            id          TEXT PRIMARY KEY,
            name        TEXT NOT NULL,
            description TEXT,
            type        TEXT,
            version     TEXT,
            code        TEXT,
            config      TEXT,
            is_active   INTEGER DEFAULT 0,
            created_at  TEXT DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS alerts (
            id          TEXT PRIMARY KEY,
            type        TEXT NOT NULL,
            symbol      TEXT,
            condition   TEXT,
            value       REAL,
            message     TEXT,
            is_active   INTEGER DEFAULT 1,
            triggered_at TEXT,
            created_at  TEXT DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS journal_entries (
            id          TEXT PRIMARY KEY,
            symbol      TEXT,
            direction   TEXT,
            entry_price REAL,
            exit_price  REAL,
            quantity    REAL,
            pnl         REAL,
            fees        REAL,
            tags        TEXT,
            notes       TEXT,
            date        TEXT,
            created_at  TEXT DEFAULT (datetime('now'))
        );
    """)
    
    conn.commit()
    conn.close()
    print(f"Database initialized at {DB_PATH}")

# Convenience helpers
def query(sql: str, params: tuple = ()) -> list:
    conn = get_connection()
    rows = conn.execute(sql, params).fetchall()
    conn.close()
    return [dict(r) for r in rows]

def execute(sql: str, params: tuple = ()) -> int:
    conn = get_connection()
    cursor = conn.execute(sql, params)
    conn.commit()
    row_id = cursor.lastrowid
    conn.close()
    return row_id
