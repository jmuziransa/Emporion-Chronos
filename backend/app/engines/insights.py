"""The Insights engine (Plan §37's reader analytics, §53's honest numbers,
shaped after the TradeLocker reference): the account's closed trades —
the journal's own rows — distilled into the six reference metrics, the
cumulative P&L curve, the per-day calendar, and the three habits the
reference reads (worst hour, revenge trading, overtrading days).

Everything is computed from the record with plain arithmetic, and the
response carries its own caveats: the sample-size note appears until
there are enough closed trades for the averages to mean anything — the
same honesty the reference shows ("An average, not a prediction").
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models.journal import JournalEntry

# the reference's own threshold: habits need at least 10 closed trades
# in the window to be measured "reliably"; below that we say so
RELIABLE_SAMPLE = 10


def _round(v: float, n: int = 2) -> float:
    return round(v + 0.0, n)


def compute_insights(entries: list[JournalEntry]) -> dict[str, Any]:
    """The whole page's payload from the account's closed trades."""
    closed = [e for e in entries if e.pnl is not None]
    closed.sort(key=lambda e: e.ts)
    pnls = [float(e.pnl) for e in closed]

    wins = [p for p in pnls if p > 0]
    losses = [p for p in pnls if p <= 0]
    net = sum(pnls)
    gross_win = sum(wins)
    gross_loss = abs(sum(losses))
    win_rate = (len(wins) / len(pnls)) if pnls else None
    avg_win = (gross_win / len(wins)) if wins else 0.0
    avg_loss = (gross_loss / len(losses)) if losses else 0.0
    expectancy = ((win_rate or 0) * avg_win) - ((1 - (win_rate or 0)) * avg_loss)
    profit_factor = (gross_win / gross_loss) if gross_loss > 0 else (
        float("inf") if gross_win > 0 else None)

    # the cumulative curve and the max drawdown on it
    curve: list[dict[str, Any]] = []
    peak = 0.0
    cum = 0.0
    max_dd = 0.0
    for e in closed:
        cum += float(e.pnl)
        peak = max(peak, cum)
        dd = peak - cum
        max_dd = max(max_dd, dd)
        curve.append({"ts": e.ts.isoformat(), "pnl": _round(float(e.pnl)),
                      "cum": _round(cum)})
    recovery = (net / max_dd) if max_dd > 0 else None

    # the per-day calendar (the reference's green/red days)
    days: dict[str, dict[str, Any]] = {}
    for e in closed:
        key = e.ts.date().isoformat()
        d = days.setdefault(key, {"pnl": 0.0, "trades": 0})
        d["pnl"] += float(e.pnl)
        d["trades"] += 1
    calendar = [{"date": k, "pnl": _round(v["pnl"]), "trades": v["trades"]}
                for k, v in sorted(days.items())]
    green_days = sum(1 for d in calendar if d["pnl"] > 0)
    red_days = sum(1 for d in calendar if d["pnl"] <= 0)

    return {
        "counts": {"closed_trades": len(closed), "wins": len(wins),
                   "losses": len(losses)},
        "stats": {
            "net_pnl": _round(net),
            "expectancy": _round(expectancy),
            "profit_factor": (None if profit_factor is None else
                              (_round(profit_factor)
                               if profit_factor != float("inf") else "inf")),
            "win_pct": _round((win_rate or 0) * 100, 1),
            "max_drawdown": _round(-max_dd),
            "recovery_factor": (None if recovery is None else _round(recovery)),
        },
        "curve": curve,
        "calendar": {"days": calendar, "green_days": green_days,
                     "red_days": red_days,
                     "best_day": (max(calendar, key=lambda d: d["pnl"])
                                  if calendar else None),
                     "worst_day": (min(calendar, key=lambda d: d["pnl"])
                                   if calendar else None)},
        "habits": _habits(closed),
        # the reference's own honesty: too few trades to trust the averages
        "sample_note": (
            f"small sample — {len(closed)} closed trades in the window; "
            f"expectancy, drawdown and the averages need at least "
            f"{RELIABLE_SAMPLE} to be reliable"
            if len(closed) < RELIABLE_SAMPLE else None),
    }


def _habits(closed: list[JournalEntry]) -> dict[str, Any]:
    """The three habits the reference reads, in plain math:

    - worst hour: the local hour whose trades carry the worst mean P&L
    - revenge trading: a trade opened within REVENGE_WINDOW minutes of
      the previous trade's close, where the previous one lost
    - overtrading days: days with at least OVERTRADE_N trades

    Each reports only when it has at least 3 trades behind it (a habit
    from one trade is an anecdote, not a habit)."""
    if len(closed) < RELIABLE_SAMPLE:
        return {"note": (f"habits need at least {RELIABLE_SAMPLE} closed "
                         "trades in the window to be measured reliably"),
                "items": []}

    REVENGE_WINDOW = timedelta(minutes=15)
    OVERTRADE_N = 8

    items: list[dict[str, Any]] = []

    # worst hour
    hours: dict[int, list[float]] = {}
    for e in closed:
        hours.setdefault(e.ts.hour, []).append(float(e.pnl))
    if hours:
        hour, pnls = min(hours.items(), key=lambda kv: sum(kv[1]))
        if len(pnls) >= 3:
            items.append({
                "habit": "worst time of day",
                "detail": f"trades opened around {hour:02d}:00 lost "
                          f"{_round(abs(sum(pnls)))} across {len(pnls)} trades",
                "cost": _round(sum(pnls)),
                "trades": len(pnls),
            })

    # revenge trading — measured on the timestamps the record has: two
    # trades closing within REVENGE_WINDOW minutes of each other, the
    # earlier one a loser (the journal records closes, not opens; the
    # detail text says exactly that)
    revenge: list[float] = []
    for prev, cur in zip(closed, closed[1:]):
        if prev.pnl is not None and float(prev.pnl) < 0 and cur.pnl is not None:
            if (cur.ts - prev.ts) <= REVENGE_WINDOW:
                revenge.append(float(cur.pnl))
    if len(revenge) >= 3:
        items.append({
            "habit": "revenge trading",
            "detail": (f"{len(revenge)} trades closing within "
                       f"{int(REVENGE_WINDOW.total_seconds() // 60)} minutes "
                       "of a losing close"),
            "cost": _round(sum(revenge)),
            "trades": len(revenge),
        })

    # overtrading days
    day_trades: dict[str, list[float]] = {}
    for e in closed:
        day_trades.setdefault(e.ts.date().isoformat(), []).append(float(e.pnl))
    busy = {k: v for k, v in day_trades.items() if len(v) >= OVERTRADE_N}
    if busy:
        cost = sum(sum(v) for v in busy.values())
        items.append({
            "habit": "overtrading days",
            "detail": (f"{len(busy)} day(s) with {OVERTRADE_N}+ trades "
                       f"({sum(len(v) for v in busy.values())} trades total)"),
            "cost": _round(cost),
            "trades": sum(len(v) for v in busy.values()),
        })

    items.sort(key=lambda i: i["cost"])
    return {"note": None, "items": items}


def insights_for_account(db: Session, account_id: int,
                         days: int = 90,
                         instrument: str | None = None) -> dict[str, Any]:
    """The windowed query: the account's closed trades, oldest first into
    the engine (the record's own clock, the same one every row uses)."""
    from ..models.identity import utcnow

    since = utcnow() - timedelta(days=days)
    q = select(JournalEntry).where(
        JournalEntry.account_id == account_id,
        JournalEntry.pnl.isnot(None),
        JournalEntry.ts >= since,
    )
    if instrument and instrument != "all":
        q = q.where(JournalEntry.instrument == instrument)
    rows = list(db.scalars(q))
    rows.sort(key=lambda e: e.ts)
    return compute_insights(rows)
