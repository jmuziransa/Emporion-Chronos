"""Period reports — daily/weekly aggregates + per-category activity breakdown.

* :func:`period_report` groups realized pnl from exit deals by UTC day or ISO
  week with trade counts and win rates.
* :func:`category_breakdown` attributes pnl/trades/activity to the platform's
  categories (copier / strategies / lab) by joining deals -> positions.source
  and counting copier_logs / strategy_signals / lab_signals rows.
"""
from __future__ import annotations

from ...database import Database


def _week_key(day: str) -> str:
    """ISO week key "YYYY-Www" for a "YYYY-MM-DD" string."""
    from datetime import datetime, timezone
    try:
        dt = datetime.strptime(str(day)[:10], "%Y-%m-%d").replace(tzinfo=timezone.utc)
        iso = dt.isocalendar()
        return f"{iso[0]}-W{iso[1]:02d}"
    except ValueError:
        return str(day)


def period_report(db: Database, user_id: str | None = None,
                  period: str = "daily") -> dict:
    """Aggregated realized pnl/trades/win_rate grouped by day or ISO week."""
    period = "weekly" if str(period).lower().startswith("w") else "daily"
    sql = ("SELECT substr(ts,1,10) AS day, "
           "SUM(profit - commission - swap) AS pnl, COUNT(*) AS n, "
           "SUM(CASE WHEN (profit - commission - swap) > 0 THEN 1 ELSE 0 END) "
           "AS wins FROM deals WHERE kind='exit'")
    params: list = []
    if user_id:
        sql += " AND user_id=?"
        params.append(user_id)
    rows = db.query(sql + " GROUP BY day ORDER BY day ASC", params)

    groups: dict[str, dict] = {}
    for r in rows:
        key = _week_key(r["day"]) if period == "weekly" else r["day"]
        g = groups.setdefault(key, {"pnl": 0.0, "trades": 0, "wins": 0})
        g["pnl"] += float(r["pnl"] or 0.0)
        g["trades"] += int(r["n"] or 0)
        g["wins"] += int(r["wins"] or 0)
    out_groups = [
        {"period": k, "pnl": round(v["pnl"], 2), "trades": v["trades"],
         "win_rate": round(v["wins"] / v["trades"], 4) if v["trades"] else 0.0}
        for k, v in groups.items()
    ]
    total_trades = sum(g["trades"] for g in out_groups)
    return {
        "period": period,
        "groups": out_groups,
        "total": {
            "pnl": round(sum(g["pnl"] for g in out_groups), 2),
            "trades": total_trades,
            "win_rate": round(
                sum(g["wins"] for g in groups.values()) / total_trades, 4)
            if total_trades else 0.0,
        },
    }


def _count(db: Database, sql: str, params: list = ()) -> int:
    try:
        row = db.one(sql, params)
        return int(row["n"]) if row else 0
    except Exception:  # noqa: BLE001 — missing optional tables -> zero
        return 0


def _attributed_pnl(db: Database, user_id: str | None, source: str) -> tuple[float, int]:
    """(pnl, trade count) of exit deals whose mirrored position has a source."""
    sql = ("SELECT COALESCE(SUM(d.profit - d.commission - d.swap), 0) AS pnl, "
           "COUNT(*) AS n FROM deals d LEFT JOIN positions p ON p.id = "
           "d.position_id WHERE d.kind='exit' AND p.source=?")
    params: list = [source]
    if user_id:
        sql += " AND d.user_id=?"
        params.append(user_id)
    try:
        row = db.one(sql, params)
        return (round(float(row["pnl"] or 0.0), 2), int(row["n"] or 0)) if row \
            else (0.0, 0)
    except Exception:  # noqa: BLE001
        return (0.0, 0)


def _lab_pnl(db: Database, user_id: str | None) -> tuple[float, int]:
    """PnL of exit deals tied to Strategy Lab signals (positions or lab tags)."""
    params: list = []
    where_user = ""
    if user_id:
        where_user = " AND d.user_id=?"
        params.append(user_id)
    try:
        row = db.one(
            "SELECT COALESCE(SUM(d.profit - d.commission - d.swap), 0) AS pnl, "
            "COUNT(*) AS n FROM deals d WHERE d.kind='exit' " + where_user +
            " AND (d.position_id IN (SELECT position_id FROM lab_signals "
            "WHERE position_id IS NOT NULL) OR d.position_id IN ("
            "SELECT id FROM positions WHERE source='lab'))", params)
        return (round(float(row["pnl"] or 0.0), 2), int(row["n"] or 0)) if row \
            else (0.0, 0)
    except Exception:  # noqa: BLE001 — lab tables optional
        return (0.0, 0)


def category_breakdown(db: Database, user_id: str | None = None) -> dict:
    """Per-category pnl/trades/active counts for the analytics dashboard."""
    copier_pnl, copier_trades = _attributed_pnl(db, user_id, "copier")
    strat_pnl, strat_trades = _attributed_pnl(db, user_id, "strategy")
    lab_pnl, lab_trades = _lab_pnl(db, user_id)

    user_where = " AND user_id=?" if user_id else ""
    copier_params = [user_id] if user_id else []
    strat_params = [user_id] if user_id else []
    lab_params = [user_id] if user_id else []

    active_copiers = _count(
        db, "SELECT COUNT(*) AS n FROM copiers WHERE status='active'")
    active_strategies = _count(
        db, "SELECT COUNT(*) AS n FROM strategies WHERE status='active'"
        + user_where.replace("user_id", "user_id"), strat_params)
    active_lab = _count(
        db, "SELECT COUNT(*) AS n FROM lab_strategies WHERE status='active'"
        + user_where, lab_params)
    copier_logs = _count(
        db, "SELECT COUNT(*) AS n FROM copier_logs WHERE 1=1"
        + (" AND copier_id IN (SELECT id FROM copiers WHERE user_id=?)"
           if user_id else ""), copier_params)
    strategy_signals = _count(
        db, "SELECT COUNT(*) AS n FROM strategy_signals WHERE 1=1" + user_where,
        strat_params)
    lab_signals = _count(
        db, "SELECT COUNT(*) AS n FROM lab_signals WHERE 1=1" + user_where,
        lab_params)

    return {
        "copier": {"label": "Copy Trading", "pnl": copier_pnl,
                   "trades": copier_trades, "active": active_copiers,
                   "events": copier_logs},
        "strategies": {"label": "Strategies", "pnl": strat_pnl,
                       "trades": strat_trades, "active": active_strategies,
                       "events": strategy_signals},
        "lab": {"label": "Strategy Lab", "pnl": lab_pnl, "trades": lab_trades,
                "active": active_lab, "events": lab_signals},
    }
