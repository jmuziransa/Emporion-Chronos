"""Analytics engine tests — journal sync, MFE/MAE, overview shape, drawdown."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.database import Database, new_id, now
from app.events import EventBus
from app.engines.analytics import equity, journal
from app.engines.analytics.service import AnalyticsEngine
from app.engines.data.service import DataEngine


class StubHub:
    """Minimal hub stub: only the data engine is wired."""

    def __init__(self, db, bus):
        self.db = db
        self.bus = bus
        self.brokers = {}
        self.engines = {}

    @property
    def data(self):
        return self.engines.get("data")

    def status(self):
        return {k: e.status() for k, e in self.engines.items()}


@pytest.fixture()
def db(tmp_path):
    database = Database(str(tmp_path / "an.db"))
    yield database
    database.close()


@pytest.fixture()
def bus(db):
    return EventBus(db)


@pytest.fixture()
def hub(db, bus):
    return StubHub(db, bus)


@pytest.fixture()
def engine(db, bus, hub):
    hub.engines["data"] = DataEngine(db, bus, {}, None, hub=hub)
    an = AnalyticsEngine(db, bus, {}, None, hub=hub)
    hub.engines["analytics"] = an
    return an


@pytest.fixture()
def user():
    return new_id()


def _seed_closed_trade(db, user, symbol="BTCUSD", side="buy", pnl=100.0,
                       hours_open=5, sl=None, source="copier", volume=0.1,
                       entry=65000.0, exit_=66000.0):
    """Account + position + entry/exit deals for one closed trade."""
    acc = new_id()
    db.execute(
        "INSERT INTO broker_accounts(id,user_id,platform,label,status,"
        "initial_balance,balance,equity,created_at) VALUES(?,?,?,?,?,?,?,?,?)",
        (acc, user, "paper", "T", "connected", 10_000, 10_000 + pnl,
         10_000 + pnl, now()))
    pid = new_id()
    opened = datetime.now(timezone.utc) - timedelta(hours=hours_open)
    closed = datetime.now(timezone.utc) - timedelta(hours=1)
    db.execute(
        "INSERT INTO positions(id,user_id,account_id,symbol,side,volume,"
        "open_price,status,opened_at,source,sl) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
        (pid, user, acc, symbol, side, volume, entry, "closed",
         opened.isoformat(), source, sl))
    db.execute(
        "INSERT INTO deals(id,account_id,user_id,position_id,symbol,side,"
        "volume,price,profit,commission,swap,kind,ts) "
        "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (new_id(), acc, user, pid, symbol, side, volume, entry, 0, 0, 0,
         "entry", opened.isoformat()))
    db.execute(
        "INSERT INTO deals(id,account_id,user_id,position_id,symbol,side,"
        "volume,price,profit,commission,swap,kind,ts) "
        "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (new_id(), acc, user, pid, symbol, "sell" if side == "buy" else "buy",
         volume, exit_, pnl + 1, 1, 0, "exit", closed.isoformat()))
    return pid


# ---------------------------------------------------------------- journal
def test_sync_journal_from_seeded_deals(engine, db, user):
    _seed_closed_trade(db, user, pnl=100.0, sl=64000.0)
    res = engine.sync_journal(user)
    assert res["created"] == 1 and res["scanned"] == 1
    entry = engine.journal_entries(user)[0]
    assert entry["symbol"] == "BTCUSD" and entry["side"] == "buy"
    assert entry["entry_price"] == 65000.0 and entry["exit_price"] == 66000.0
    assert entry["pnl"] == 100.0            # 101 profit - 1 commission
    assert entry["source"] == "deal" and entry["account_id"]
    # R-multiple: risk = |65000 - 64000| = 1000 -> 100/1000
    assert entry["r_multiple"] == 0.1


def test_sync_journal_r_multiple_fallback_without_sl(engine, db, user):
    _seed_closed_trade(db, user, pnl=-60.0, sl=None)
    assert engine.sync_journal(user)["created"] == 1
    entry = engine.journal_entries(user)[0]
    # fallback risk = |pnl| * 0.5 -> r = -60 / 30 = -2
    assert entry["r_multiple"] == -2.0


def test_sync_journal_idempotent_and_filtered(engine, db, user):
    _seed_closed_trade(db, user)
    other = new_id()
    _seed_closed_trade(db, other, symbol="EURUSD")
    assert engine.sync_journal()["created"] == 2      # both users
    assert engine.sync_journal(user)["created"] == 0  # nothing new
    assert engine.sync_journal(user)["skipped_existing"] == 1
    assert len(engine.journal_entries(user)) == 1
    assert len(engine.journal_entries(symbol="EURUSD")) == 1


def test_journal_entry_crud_notes_tags_filters(engine, db, user):
    entry = engine.add_journal_entry(user, {
        "symbol": "AAPL", "side": "buy", "pnl": 42.0, "opened_at": now(),
        "closed_at": now(), "entry_price": 190.0, "exit_price": 195.0,
        "tags": ["swing"], "notes": "clean breakout"})
    assert entry["source"] == "manual" and entry["tags"] == ["swing"]
    upd = engine.update_journal_entry(entry["id"], notes="textbook",
                                      tags=["swing", "earnings"])
    assert upd["notes"] == "textbook" and upd["tags"] == ["swing", "earnings"]
    assert engine.journal_entries(user, tags=["earnings"])[0]["id"] == entry["id"]
    assert engine.journal_entries(user, tags=["nope"]) == []
    assert engine.journal_entry(entry["id"])["symbol"] == "AAPL"
    assert engine.update_journal_entry("missing") is None


# ---------------------------------------------------------------- MFE/MAE
def test_mfe_mae_with_synthetic_candles(engine, hub):
    candles = hub.data.ensure_candles("BTCUSD", "1h")
    entry_price = candles[-6]["close"]
    opened = candles[-6]["ts"]
    closed = candles[-1]["ts"]
    out = engine.mfe_mae({"symbol": "BTCUSD", "side": "buy",
                          "entry_price": entry_price,
                          "opened_at": opened, "closed_at": closed})
    window = [c for c in candles if opened <= c["ts"] <= closed]
    expected_mfe = max(c["high"] for c in window) - entry_price
    expected_mae = entry_price - min(c["low"] for c in window)
    assert out["mfe"] == round(max(expected_mfe, 0.0), 5)
    assert out["mae"] == round(max(expected_mae, 0.0), 5)
    assert out["mfe"] >= 0 and out["mae"] >= 0


def test_mfe_mae_fallback_from_entry_exit_prices(engine):
    buy = engine.mfe_mae({"symbol": "BTCUSD", "side": "buy",
                          "entry_price": 100.0, "exit_price": 90.0,
                          "opened_at": "2020-01-01T00:00:00+00:00",
                          "closed_at": "2020-01-02T00:00:00+00:00"})
    assert buy == {"mfe": 0.0, "mae": 10.0}
    sell = engine.mfe_mae({"symbol": "BTCUSD", "side": "sell",
                           "entry_price": 100.0, "exit_price": 92.0,
                           "opened_at": "2020-01-01T00:00:00+00:00",
                           "closed_at": "2020-01-02T00:00:00+00:00"})
    assert sell == {"mfe": 8.0, "mae": 0.0}
    nothing = engine.mfe_mae({"symbol": "BTCUSD", "side": "buy"})
    assert nothing == {"mfe": None, "mae": None}


def test_compute_mfe_mae_pure_function():
    candles = [{"high": 110.0, "low": 95.0}, {"high": 105.0, "low": 98.0}]
    assert journal.compute_mfe_mae(candles, "buy", 100.0) == \
        {"mfe": 10.0, "mae": 5.0}
    assert journal.compute_mfe_mae(candles, "sell", 100.0) == \
        {"mfe": 5.0, "mae": 10.0}
    assert journal.compute_mfe_mae([], "buy", 100.0) == {"mfe": None,
                                                         "mae": None}


# ---------------------------------------------------------------- equity math
def test_drawdown_math():
    curve = [{"ts": "1", "equity": 100.0}, {"ts": "2", "equity": 120.0},
             {"ts": "3", "equity": 90.0}, {"ts": "4", "equity": 110.0}]
    ds = equity.drawdown_series(curve)
    assert ds[0]["dd_pct"] == 0.0                     # at the start = peak
    assert ds[1]["dd_pct"] == 0.0                     # new high
    assert ds[2]["dd_pct"] == 25.0                    # (120-90)/120
    assert ds[3]["dd_pct"] == round((120 - 110) / 120 * 100, 4)
    assert equity.max_drawdown(curve) == 25.0
    assert equity.max_drawdown([]) == 0.0


def test_equity_curve_coalesces_deals_and_snapshots(engine, db, user):
    _seed_closed_trade(db, user, pnl=100.0)
    # snapshot from the copy engine world (authoritative for its day)
    acc = db.one("SELECT id FROM broker_accounts WHERE user_id=?", (user,))
    db.execute("INSERT INTO equity_snapshots(account_id,balance,equity,ts) "
               "VALUES(?,?,?,?)",
               (acc["id"], 10_050.0, 10_050.0, now()))
    curve = engine.equity_curve(user)
    assert len(curve) >= 1
    assert curve[-1]["equity"] == 10_050.0             # snapshot wins
    day_pnl = equity.daily_pnl_series(db, user)
    assert day_pnl[0]["pnl"] == 100.0


def test_equity_curve_empty_db(engine):
    assert engine.equity_curve() == []
    assert engine.drawdown_series() == []


def test_pearson_matrix():
    m = equity.pearson_matrix({"a": [1, 2, 3, 4], "b": [1, 2, 3, 4],
                               "c": [4, 3, 2, 1]})
    assert m["keys"] == ["a", "b", "c"]
    assert m["by_pair"]["a|b"] == 1.0
    assert m["by_pair"]["a|c"] == -1.0
    assert len(m["matrix"]) == 3 and m["matrix"][0][0] == 1.0
    # degenerate input
    empty = equity.pearson_matrix({})
    assert empty == {"keys": [], "matrix": [], "by_pair": {}}


# ---------------------------------------------------------------- reports
def test_period_report_daily_and_weekly(engine, db, user):
    _seed_closed_trade(db, user, pnl=100.0)
    _seed_closed_trade(db, user, symbol="EURUSD", pnl=-40.0)
    daily = engine.period_report(user, period="daily")
    assert daily["period"] == "daily"
    assert daily["total"]["trades"] == 2
    assert daily["total"]["pnl"] == 60.0
    assert daily["total"]["win_rate"] == 0.5
    assert len(daily["groups"]) == 1
    weekly = engine.period_report(user, period="weekly")
    assert weekly["period"] == "weekly"
    assert weekly["total"]["pnl"] == 60.0


def test_category_breakdown_attributes_copier_pnl(engine, db, user):
    _seed_closed_trade(db, user, pnl=100.0, source="copier")
    _seed_closed_trade(db, user, symbol="EURUSD", pnl=30.0, source="strategy")
    cat = engine.category_breakdown(user)
    assert cat["copier"]["pnl"] == 100.0 and cat["copier"]["trades"] == 1
    assert cat["strategies"]["pnl"] == 30.0 and cat["strategies"]["trades"] == 1
    assert cat["lab"]["pnl"] == 0.0


# ---------------------------------------------------------------- overview
def test_overview_stats_exact_shape(engine, db, user):
    _seed_closed_trade(db, user, pnl=100.0, source="copier")
    ov = engine.overview_stats()
    assert set(ov) >= {"total_revenue", "total_pnl", "win_rate", "sharpe",
                       "max_dd", "open_positions", "by_category",
                       "equity_curve", "alerts"}
    assert set(ov["by_category"]) == {"copier", "strategies", "lab",
                                      "backtest", "quant", "ai",
                                      "marketplace", "risk", "monitoring"}
    assert ov["total_pnl"] == 100.0 and ov["total_revenue"] == 100.0
    assert ov["win_rate"] == 1.0
    assert ov["by_category"]["copier"] == {"label": "Copy Trading",
                                           "pnl": 100.0, "trades": 1,
                                           "active": 0}
    assert ov["by_category"]["marketplace"]["revenue"] == 0.0
    assert ov["by_category"]["risk"]["kill_switch"] is False
    assert ov["by_category"]["monitoring"]["engines_total"] == 2
    assert isinstance(ov["equity_curve"], list)
    assert isinstance(ov["alerts"], list)


def test_overview_stats_missing_data_is_zeros(engine):
    ov = engine.overview_stats()
    assert ov["total_pnl"] == 0.0 and ov["win_rate"] == 0.0
    assert ov["sharpe"] is None and ov["max_dd"] == 0.0
    assert ov["open_positions"] == 0
    assert ov["by_category"]["backtest"]["best_sharpe"] is None
    assert ov["equity_curve"] == []


def test_overview_stats_reads_risk_and_alerts(engine, db, user):
    db.set_state("kill_switch", "1")
    db.execute(
        "INSERT INTO monitor_alerts(user_id,severity,source,code,message,"
        "payload,created_at) VALUES(?,?,?,?,?,?,?)",
        (user, "critical", "engine", "test.code", "engine down", "{}", now()))
    ov = engine.overview_stats()
    assert ov["by_category"]["risk"]["kill_switch"] is True
    assert ov["alerts"][0]["code"] == "test.code"
    assert ov["alerts"][0]["severity"] == "critical"


async def test_run_cycle_light_and_status(engine):
    out = await engine.run_cycle()
    assert out == {"ok": True}
    st = engine.status()
    assert st["engine"] == "analytics" and st["state"] in ("running", "idle")
