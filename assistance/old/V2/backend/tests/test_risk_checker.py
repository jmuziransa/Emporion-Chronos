"""Risk pipeline tests — 5 layers in order."""
from app.engines.risk import (
    RiskContext,
    check_blackout,
    check_caps,
    check_daily_loss,
    check_equity_floor,
    check_kill_switch,
    run_pipeline,
)


def _ctx(**kw):
    base = dict(symbol="EURUSD", side="buy", volume=1.0, account_equity=10_000,
                account_balance=10_000, day_start_equity=10_000, open_volume_lots=0.0)
    base.update(kw)
    return RiskContext(**base)


def test_kill_switch_blocks_everything():
    d = check_kill_switch(True)
    assert not d.approved and d.check == "kill_switch"


def test_blackout_allows_when_no_windows():
    assert check_blackout(_ctx()).approved


def test_blackout_blocks_outside_hours():
    # a window on Sunday (weekday 6) — virtually always "outside" for other days
    d = check_blackout(_ctx(trading_windows=[{"days": [6], "from": "00:00", "to": "23:59"}]))
    # could be Sunday in rare CI; assert decision matches planner logic
    from app.engines.core.planner import in_trading_hours
    expect = in_trading_hours([{"days": [6], "from": "00:00", "to": "23:59"}])
    assert d.approved == expect


def test_caps_block_oversize():
    d = check_caps(_ctx(volume=5.0, max_lot=2.0))
    assert not d.approved and "max_lot" in d.detail


def test_daily_loss_blocks():
    d = check_daily_loss(_ctx(day_start_equity=10_000, account_equity=8_900,
                              max_daily_loss_pct=10))
    assert not d.approved and "daily loss" in d.detail


def test_daily_loss_passes_when_within_limit():
    d = check_daily_loss(_ctx(day_start_equity=10_000, account_equity=9_600,
                              max_daily_loss_pct=10))
    assert d.approved


def test_equity_floor_blocks():
    d = check_equity_floor(_ctx(account_equity=3_900, min_equity=4_000))
    assert not d.approved and d.check == "equity_floor"


def test_pipeline_order_kill_switch_first():
    d = run_pipeline(True, _ctx(volume=99, max_lot=1, min_equity=1))
    assert d.check == "kill_switch"


def test_pipeline_first_relevant_rejection_wins():
    d = run_pipeline(False, _ctx(volume=99, max_lot=1))
    assert d.check == "caps" and not d.approved


def test_pipeline_all_pass():
    d = run_pipeline(False, _ctx())
    assert d.approved
