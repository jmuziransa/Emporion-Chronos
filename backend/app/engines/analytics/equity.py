"""Equity curve math — pure numpy/pandas-free helpers on top of the DAL.

Conventions
-----------
* An equity curve is a list of ``{"ts": <ISO/date str>, "equity": float}``
  in ascending time order.
* Drawdown is reported as a **positive magnitude percentage** (0.0 at a new
  high, growing as equity falls below the running peak).
* ``pearson_matrix`` trims series to a common length and treats degenerate
  (zero-variance) pairs as correlation 0.0.
"""
from __future__ import annotations

import statistics

import numpy as np

from ...database import Database


# ------------------------------------------------------------ queries
def _user_filter(sql: str, user_id: str | None, params: list) -> tuple[str, list]:
    if user_id:
        return sql + " AND user_id=?", params + [user_id]
    return sql, params


def daily_pnl_series(db: Database, user_id: str | None = None) -> list[dict]:
    """Realized pnl per UTC day from exit deals: [{"day", "pnl"}]."""
    sql = ("SELECT substr(ts,1,10) AS day, "
           "SUM(profit - commission - swap) AS pnl FROM deals "
           "WHERE kind='exit'")
    sql, params = _user_filter(sql, user_id, [])
    rows = db.query(sql + " GROUP BY day ORDER BY day ASC", params)
    return [{"day": r["day"], "pnl": round(float(r["pnl"] or 0.0), 2)} for r in rows]


def _snapshot_equity_by_day(db: Database, user_id: str | None) -> dict[str, float]:
    """Last-per-account equity per day, summed across accounts."""
    sql = "SELECT account_id, ts, equity FROM equity_snapshots WHERE 1=1"
    if user_id:
        sql += (" AND account_id IN (SELECT id FROM broker_accounts "
                "WHERE user_id=?)")
        params: list = [user_id]
    else:
        params = []
    rows = db.query(sql + " ORDER BY ts ASC", params)
    per_day: dict[str, dict[str, float]] = {}
    for r in rows:
        day = str(r["ts"])[:10]
        per_day.setdefault(day, {})[r["account_id"]] = float(r["equity"] or 0.0)
    return {day: round(sum(acc.values()), 2) for day, acc in per_day.items()}


def equity_curve(db: Database, user_id: str | None = None) -> list[dict]:
    """Daily equity curve coalescing deals and equity snapshots.

    Start from the sum of the accounts' initial balances, then per day: add
    realized pnl; when snapshots exist for that day they win (the broker's
    authoritative view).  Empty database -> empty curve.
    """
    accounts_sql = "SELECT initial_balance FROM broker_accounts WHERE 1=1"
    if user_id:
        accounts_sql += " AND user_id=?"
        acc_params: list = [user_id]
    else:
        acc_params = []
    base = sum(float(r["initial_balance"] or 0.0)
               for r in db.query(accounts_sql, acc_params))

    pnl_by_day = {row["day"]: row["pnl"] for row in
                  daily_pnl_series(db, user_id)}
    snap_by_day = _snapshot_equity_by_day(db, user_id)
    days = sorted(set(pnl_by_day) | set(snap_by_day))
    if not days:
        return []
    curve: list[dict] = []
    prev = base
    for day in days:
        realized = prev + pnl_by_day.get(day, 0.0)
        equity = snap_by_day.get(day, realized)
        curve.append({"ts": day, "equity": round(float(equity), 2)})
        prev = equity
    return curve


# ------------------------------------------------------------ drawdown
def drawdown_series(curve: list[dict]) -> list[dict]:
    """Running drawdown per point: [{"ts", "equity", "dd_pct"}].

    ``dd_pct`` is the positive-magnitude percentage below the running peak
    (0.0 while at a new high).
    """
    out: list[dict] = []
    peak = float("-inf")
    for point in curve or []:
        try:
            eq = float(point["equity"])
        except (KeyError, TypeError, ValueError):
            continue
        peak = max(peak, eq)
        dd = 0.0 if peak <= 0 else max(0.0, (peak - eq) / peak * 100.0)
        out.append({"ts": point.get("ts"), "equity": eq,
                    "dd_pct": round(dd, 4)})
    return out


def max_drawdown(curve: list[dict]) -> float:
    """Peak-to-trough drawdown as a positive percentage (0.0 when none)."""
    series = drawdown_series(curve)
    return round(max((p["dd_pct"] for p in series), default=0.0), 4)


# ------------------------------------------------------------ stats
def sharpe_ratio(returns: list[float], periods_per_year: int = 252) -> float | None:
    """Annualized Sharpe of a return series; None when undefined."""
    vals = [float(r) for r in (returns or []) if isinstance(r, (int, float))]
    if len(vals) < 3:
        return None
    std = statistics.pstdev(vals)
    if std == 0:
        return None
    return round(statistics.fmean(vals) / std
                 * (periods_per_year ** 0.5), 3)


def pearson_matrix(returns_by_key: dict[str, list[float]]) -> dict:
    """Pairwise Pearson correlation matrix (numpy) -> JSON-safe dict.

    Returns ``{"keys": [...], "matrix": [[...]], "by_pair": {"A|B": r}}``.
    """
    keys = sorted(returns_by_key.keys())
    trimmed: dict[str, list[float]] = {}
    for k in keys:
        vals = [float(v) for v in (returns_by_key.get(k) or [])
                if isinstance(v, (int, float))]
        if vals:
            trimmed[k] = vals
    keys = [k for k in keys if k in trimmed]
    if not keys:
        return {"keys": [], "matrix": [], "by_pair": {}}
    length = min(len(trimmed[k]) for k in keys)
    if length < 2:
        matrix = [[1.0 if i == j else 0.0 for j in range(len(keys))]
                  for i in range(len(keys))]
    else:
        data = np.array([trimmed[k][-length:] for k in keys], dtype=float)
        with np.errstate(divide="ignore", invalid="ignore"):
            corr = np.corrcoef(data)
        corr = np.nan_to_num(np.atleast_2d(corr), nan=0.0)
        corr = np.clip(corr, -1.0, 1.0)
        matrix = [[round(float(corr[i, j]), 4) for j in range(len(keys))]
                  for i in range(len(keys))]
    by_pair: dict[str, float] = {}
    for i, a in enumerate(keys):
        for j, b in enumerate(keys):
            if i < j:
                by_pair[f"{a}|{b}"] = matrix[i][j]
    return {"keys": keys, "matrix": matrix, "by_pair": by_pair}
