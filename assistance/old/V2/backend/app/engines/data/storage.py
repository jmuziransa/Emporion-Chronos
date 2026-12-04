"""Candle cache storage — upsert, range queries, DataFrame, CSV export.

All candle persistence for the data engine funnels through this module so the
cache policy (INSERT OR REPLACE keyed on (symbol, timeframe, ts)) lives in one
place.  Rows are plain dicts with keys ``ts`` (ISO-8601 UTC string), ``open``,
``high``, ``low``, ``close``, ``volume`` — exactly the public candle shape.
"""
from __future__ import annotations

import pandas as pd

from ...database import Database

CANDLE_COLUMNS = ("ts", "open", "high", "low", "close", "volume")


def upsert_candles(db: Database, rows: list[dict]) -> int:
    """Insert-or-replace candle rows into the ``candles`` cache.

    Each row needs ``symbol``, ``timeframe``, ``ts`` and OHLCV (``source`` is
    optional, defaults to ``synthetic``).  Malformed rows are skipped — a bad
    batch entry never breaks the whole upsert.
    """
    payload: list[tuple] = []
    for r in rows or []:
        try:
            payload.append((
                str(r["symbol"]), str(r["timeframe"]), str(r["ts"]),
                float(r["open"]), float(r["high"]), float(r["low"]),
                float(r["close"]), float(r.get("volume") or 0.0),
                str(r.get("source") or "synthetic"),
            ))
        except (KeyError, TypeError, ValueError):
            continue
    if not payload:
        return 0
    with db.tx() as conn:
        conn.executemany(
            "INSERT OR REPLACE INTO candles(symbol,timeframe,ts,open,high,low,close,"
            "volume,source) VALUES(?,?,?,?,?,?,?,?,?)",
            payload,
        )
    return len(payload)


def query_candles(db: Database, symbol: str, timeframe: str, start: str | None = None,
                  end: str | None = None, limit: int = 1000) -> list[dict]:
    """Ascending candle dicts for a symbol/timeframe, optionally range-filtered."""
    sql = ("SELECT ts,open,high,low,close,volume FROM candles "
           "WHERE symbol=? AND timeframe=?")
    params: list = [symbol, timeframe]
    if start:
        sql += " AND ts>=?"
        params.append(str(start))
    if end:
        sql += " AND ts<=?"
        params.append(str(end))
    sql += " ORDER BY ts ASC LIMIT ?"
    params.append(max(1, int(limit)))
    return [dict(r) for r in db.query(sql, params)]


def candle_count(db: Database, symbol: str | None = None, timeframe: str | None = None) -> int:
    """Total cached candle rows (optionally filtered)."""
    sql = "SELECT COUNT(*) AS n FROM candles WHERE 1=1"
    params: list = []
    if symbol:
        sql += " AND symbol=?"
        params.append(symbol)
    if timeframe:
        sql += " AND timeframe=?"
        params.append(timeframe)
    row = db.one(sql, params)
    return int(row["n"]) if row else 0


def to_frame(db: Database, symbol: str, timeframe: str, limit: int = 500) -> pd.DataFrame:
    """Cached candles as a pandas DataFrame (columns ts,open,high,low,close,volume)."""
    rows = query_candles(db, symbol, timeframe, limit=max(1, int(limit)))
    return pd.DataFrame(rows, columns=list(CANDLE_COLUMNS))


def export_csv(db: Database, symbol: str, timeframe: str) -> str:
    """Full cached history for the symbol/timeframe as a CSV string."""
    return to_frame(db, symbol, timeframe, limit=1_000_000).to_csv(index=False)
