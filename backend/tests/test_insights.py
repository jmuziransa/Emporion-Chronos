"""The insights engine's tests (§37/§53): the six metrics are plain
arithmetic over the journal's closed trades — verified here against
independently computed expectations — and the honesty rules hold: the
sample note below the threshold, habits only with enough trades."""

from __future__ import annotations

from datetime import datetime, timedelta

from app.engines.insights import RELIABLE_SAMPLE, compute_insights


def _entry(ts: datetime, pnl: float, instrument: str = "EURUSD"):
    from app.models.journal import JournalEntry

    e = JournalEntry(account_id=1, instrument=instrument, side="buy",
                     qty=0.1, entry_price=1.0, exit_price=1.0, ts=ts)
    e.pnl = pnl
    return e


def test_insights_stats_are_the_reference_arithmetic():
    """Net, win %, expectancy, profit factor — computed from first
    principles and asserted against the engine."""
    base = datetime(2026, 12, 1, 10)
    pnls = [100.0, -40.0, 80.0, -60.0, 120.0, -30.0, 70.0, -10.0, 90.0, -50.0]
    out = compute_insights([_entry(base + timedelta(hours=i), p) for i, p in enumerate(pnls)])

    net = sum(pnls)
    wins = [p for p in pnls if p > 0]
    losses = [p for p in pnls if p <= 0]
    assert out["stats"]["net_pnl"] == round(net, 2)
    assert out["stats"]["win_pct"] == round(100 * len(wins) / len(pnls), 1)
    avg_w = sum(wins) / len(wins)
    avg_l = abs(sum(losses) / len(losses))
    wr = len(wins) / len(pnls)
    exp = wr * avg_w - (1 - wr) * avg_l
    assert out["stats"]["expectancy"] == round(exp, 2)
    pf = sum(wins) / abs(sum(losses))
    assert out["stats"]["profit_factor"] == round(pf, 2)
    assert out["counts"] == {"closed_trades": 10, "wins": 5, "losses": 5}
    # enough trades: no small-sample note
    assert out["sample_note"] is None


def test_insights_drawdown_and_curve():
    """Cumulative curve and the max peak-to-trough on it."""
    base = datetime(2026, 12, 1, 10)
    pnls = [100.0, -60.0, -60.0, 40.0, 20.0]
    out = compute_insights([_entry(base + timedelta(hours=i), p) for i, p in enumerate(pnls)])
    cums = [100.0, 40.0, -20.0, 20.0, 40.0]
    assert [c["cum"] for c in out["curve"]] == cums
    assert out["stats"]["max_drawdown"] == -120.0   # 100 peak -> -20 trough
    assert out["stats"]["recovery_factor"] == round(sum(pnls) / 120.0, 2)


def test_insights_small_sample_is_said():
    base = datetime(2026, 12, 1, 10)
    out = compute_insights([_entry(base, 10.0)])
    assert out["counts"]["closed_trades"] == 1
    assert out["sample_note"] is not None
    assert str(RELIABLE_SAMPLE) in out["sample_note"]
    assert out["habits"]["items"] == []
    assert out["habits"]["note"].startswith("habits need")


def test_insights_habits_read_the_record():
    """Worst hour, revenge, overtrading — each with the reference's
    thresholds, each only with trades behind it."""
    base = datetime(2026, 12, 1, 9)
    rows = []
    # 6 losers at hour 9 (worst hour, mean -50), 4 mixed winners at 15
    for i in range(6):
        rows.append(_entry(base + timedelta(days=i), -50.0))
    for i in range(4):
        rows.append(_entry(base.replace(hour=15) + timedelta(days=i),
                           60.0 if i % 2 == 0 else -5.0))
    # revenge: four losers clustered minutes apart -> three within-window
    # pairs, each preceded by a loser
    day10 = base.replace(hour=9) + timedelta(days=10)
    for mins in (0, 5, 8, 12):
        rows.append(_entry(day10 + timedelta(minutes=mins), -70.0))
    out = compute_insights(rows)

    habits = {h["habit"]: h for h in out["habits"]["items"]}
    assert "worst time of day" in habits
    # hour 9: the six series losers plus the four revenge losers
    assert habits["worst time of day"]["trades"] == 10
    assert habits["worst time of day"]["cost"] == round(6 * -50.0 + 4 * -70.0, 2)
    assert "revenge trading" in habits
    assert habits["revenge trading"]["trades"] == 3
    # no overtrading day: max 2/day < 8
    assert "overtrading days" not in habits


def test_insights_calendar_days():
    base = datetime(2026, 12, 1, 10)
    rows = [_entry(base, 50.0), _entry(base + timedelta(hours=2), -20.0),
            _entry(base + timedelta(days=1), 30.0)]
    out = compute_insights(rows)
    assert out["calendar"]["days"] == [
        {"date": "2026-12-01", "pnl": 30.0, "trades": 2},
        {"date": "2026-12-02", "pnl": 30.0, "trades": 1},
    ]
    assert out["calendar"]["green_days"] == 2
    assert out["calendar"]["red_days"] == 0
