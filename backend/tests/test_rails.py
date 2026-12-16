"""The order rail's contract tests (Plan §48.2/§48.9): the seven checks in
fixed order, exits always allowed, the rejection catalog's remedies."""

import pytest

from app.engines.relay.rails import (RAIL_ORDER, REJECTION_CATALOG,
                                     RailRejection, is_exit, run_rails)

BASE = {
    "rails": {"allowlist": [], "max_open_positions": 5,
              "daily_loss_limit": 0.05, "max_orders_per_day": 200},
    "equity": 10_000.0, "day_start_equity": 10_000.0,
}


def _run(**over):
    kwargs = dict(
        account=BASE, instrument="EURUSD", side="buy", qty=1.0,
        client_order_id="ec-test", recent_order_ids=set(), open_positions=0,
        orders_today=0, day_realized_pnl=0.0, session_open=True,
    )
    kwargs.update(over)
    return run_rails(**kwargs)


def test_clean_intent_passes_all_seven_in_order():
    result = _run()
    assert result.passed
    assert [o.rail for o in result.outcomes] == list(RAIL_ORDER)
    assert all(o.passed for o in result.outcomes)


def test_allowlist_blocks_entries_but_exits_always_allowed():
    account = {**BASE, "rails": {**BASE["rails"], "allowlist": ["XAUUSD"]}}
    result = _run(account=account)
    assert not result.passed and result.rejection.rail == "allowlist"
    # §48.2: an instrument removed from the allowlist can still be closed
    account_exit = {**account, "position_qty_instrument": -1.0}
    result = _run(account=account_exit, side="buy", qty=1.0)  # buy to close short
    assert result.passed


def test_is_exit_semantics():
    assert is_exit(-1.0, "buy", 1.0)    # closing a short
    assert is_exit(2.0, "sell", 1.0)    # reducing a long
    assert is_exit(2.0, "sell", 3.0)   # flipping beyond flat is an entry-sized order
    assert not is_exit(0.0, "buy", 1.0)


def test_position_cap_blocks_the_sixth_entry():
    result = _run(open_positions=5)
    assert not result.passed and result.rejection.rail == "position_cap"
    # exits never trapped by the cap
    result = _run(open_positions=5, account={**BASE, "position_qty_instrument": 2.0},
                  side="sell", qty=1.0)
    assert result.passed


def test_daily_loss_stops_entries_lets_exits_through():
    result = _run(day_realized_pnl=-600.0)   # 6% loss on 10k > 5% limit
    assert not result.passed and result.rejection.rail == "daily_loss"
    result = _run(day_realized_pnl=-600.0,
                  account={**BASE, "position_qty_instrument": 2.0}, side="sell", qty=1.0)
    assert result.passed


def test_duplicate_protection_on_client_order_id():
    result = _run(recent_order_ids={"ec-test"})
    assert not result.passed and result.rejection.rail == "duplicate"


def test_trading_hours():
    result = _run(session_open=False)
    assert not result.passed and result.rejection.rail == "hours"
    # exits allowed outside the session
    result = _run(session_open=False, account={**BASE, "position_qty_instrument": 2.0},
                  side="sell", qty=1.0)
    assert result.passed


def test_orders_per_day_ceiling():
    result = _run(orders_today=200)
    assert not result.passed and result.rejection.rail == "ceiling"


def test_kill_switch_checked_last_and_blocks_everything():
    """§48.2: the kill switch is checked LAST so that no earlier pass can
    race it — and exits are NOT exempt (the operator chose a total stop;
    §56.6's everything-off state)."""
    result = _run(kills_active={"platform": True})
    assert not result.passed and result.rejection.rail == "kill_switch"
    assert [o.rail for o in result.outcomes][-1] == "kill_switch"
    # a full rail walk happened before the kill (6 outcomes, then the kill)
    assert len(result.outcomes) == 7
    # account-level and venue-level scopes also halt
    assert not _run(kills_active={"account": True}).passed
    assert not _run(kills_active={"venue": True}).passed


def test_rail_order_is_fixed_by_specification():
    assert RAIL_ORDER == ("allowlist", "position_cap", "daily_loss",
                          "duplicate", "hours", "ceiling", "kill_switch")


def test_rejection_catalog_covers_every_rail():
    for rail in RAIL_ORDER:
        assert rail in REJECTION_CATALOG
        assert "message" in REJECTION_CATALOG[rail] and "remedy" in REJECTION_CATALOG[rail]


def test_first_failure_wins():
    """The first failure stops the run and names its rail (§48.2)."""
    result = _run(open_positions=99, orders_today=999)
    assert result.rejection.rail == "position_cap"  # cap runs before ceiling
