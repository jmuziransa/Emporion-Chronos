"""Analytics — ROI, win rate, drawdown, equity curves (TradersConnect Analyzer parity)."""
from __future__ import annotations

from ..database import Database


def _account_stats(db: Database, account_row) -> dict:
    account_id = account_row["id"]
    deals = db.query(
        "SELECT * FROM deals WHERE account_id=? AND kind='exit' ORDER BY ts", (account_id,)
    )
    profits = [d["profit"] for d in deals]
    wins = [p for p in profits if p > 0]
    losses = [p for p in profits if p < 0]
    gross_win = sum(wins)
    gross_loss = abs(sum(losses))
    open_positions = db.query(
        "SELECT * FROM positions WHERE account_id=? AND status='open'", (account_id,)
    )
    unrealized = sum(p["profit"] or 0 for p in open_positions)
    realized = sum(profits)
    initial = float(account_row["initial_balance"] or 0) or float(account_row["balance"] or 0) or 1.0
    equity = float(account_row["equity"] or account_row["balance"] or 0)

    # drawdown from the equity snapshot curve
    snaps = db.query(
        "SELECT equity FROM equity_snapshots WHERE account_id=? ORDER BY id", (account_id,)
    )
    curve = [s["equity"] for s in snaps if s["equity"] is not None] or [equity]
    peak = curve[0]
    max_dd = 0.0
    for v in curve:
        peak = max(peak, v)
        if peak > 0:
            max_dd = max(max_dd, (peak - v) / peak * 100.0)

    return {
        "account_id": account_id,
        "label": account_row["label"],
        "platform": account_row["platform"],
        "currency": account_row["currency"],
        "initial_balance": round(initial, 2),
        "balance": round(float(account_row["balance"] or 0), 2),
        "equity": round(equity, 2),
        "realized_pl": round(realized, 2),
        "unrealized_pl": round(unrealized, 2),
        "total_pl": round(realized + unrealized, 2),
        "roi_pct": round((equity - initial) / initial * 100.0, 2) if initial else 0.0,
        "win_rate_pct": round(len(wins) / len(profits) * 100.0, 1) if profits else 0.0,
        "trades": len(profits),
        "wins": len(wins),
        "losses": len(losses),
        "profit_factor": round(gross_win / gross_loss, 2) if gross_loss > 0 else
                         (float("inf") if gross_win > 0 else 0.0),
        "max_drawdown_pct": round(max_dd, 2),
        "open_positions": len(open_positions),
    }


def portfolio_overview(db: Database, user_id: str) -> dict:
    accounts = db.query(
        "SELECT * FROM broker_accounts WHERE user_id=? ORDER BY created_at", (user_id,)
    )
    per_account = [_account_stats(db, a) for a in accounts]
    total_equity = sum(a["equity"] for a in per_account)
    total_initial = sum(a["initial_balance"] for a in per_account)
    trades = sum(a["trades"] for a in per_account)
    wins = sum(a["wins"] for a in per_account)
    return {
        "accounts": len(per_account),
        "total_equity": round(total_equity, 2),
        "total_initial": round(total_initial, 2),
        "total_pl": round(sum(a["total_pl"] for a in per_account), 2),
        "roi_pct": round((total_equity - total_initial) / total_initial * 100.0, 2)
                   if total_initial else 0.0,
        "win_rate_pct": round(wins / trades * 100.0, 1) if trades else 0.0,
        "trades": trades,
        "max_drawdown_pct": round(max((a["max_drawdown_pct"] for a in per_account), default=0.0), 2),
        "open_positions": sum(a["open_positions"] for a in per_account),
        "per_account": per_account,
    }


def equity_curve(db: Database, user_id: str, account_id: str | None = None,
                 limit: int = 500) -> list[dict]:
    if account_id:
        account = db.one("SELECT id FROM broker_accounts WHERE id=? AND user_id=?",
                         (account_id, user_id))
        if not account:
            return []
        rows = db.query(
            "SELECT * FROM equity_snapshots WHERE account_id=? ORDER BY id DESC LIMIT ?",
            (account_id, limit),
        )
    else:
        account_ids = [r["id"] for r in db.query(
            "SELECT id FROM broker_accounts WHERE user_id=?", (user_id,))]
        if not account_ids:
            return []
        marks = ",".join("?" * len(account_ids))
        rows = db.query(
            f"SELECT * FROM equity_snapshots WHERE account_id IN ({marks}) "
            "ORDER BY id DESC LIMIT ?", (*account_ids, limit),
        )
    out = [{"ts": r["ts"], "account_id": r["account_id"],
            "balance": r["balance"], "equity": r["equity"]} for r in reversed(rows)]
    return out


def history_deals(db: Database, user_id: str, account_id: str | None = None,
                  limit: int = 200, offset: int = 0) -> list[dict]:
    sql = "SELECT d.* FROM deals d WHERE d.user_id=?"
    params: list = [user_id]
    if account_id:
        sql += " AND d.account_id=?"
        params.append(account_id)
    sql += " ORDER BY d.ts DESC LIMIT ? OFFSET ?"
    params += [limit, offset]
    return [{k: r[k] for k in r.keys()} for r in db.query(sql, params)]
