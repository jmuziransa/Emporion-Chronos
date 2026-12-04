"""Sizing tests — all 5 TradersConnect risk types + caps."""
import pytest

from app.engines.copying.sizing import SizingInput, compute_volume


def _inp(**kw):
    base = dict(risk_type="lot_multiplier", params={}, master_volume=1.0,
                master_balance=10_000, follower_balance=10_000, follower_equity=10_000,
                entry_price=1.10, master_sl=None)
    base.update(kw)
    return SizingInput(**base)


def test_fixed_lot():
    r = compute_volume(_inp(risk_type="fixed_lot", params={"lot": 0.25}))
    assert r.ok and r.volume == 0.25


def test_lot_multiplier_100pct_same_size():
    r = compute_volume(_inp(risk_type="lot_multiplier", params={"multiplier": 1.0}))
    assert r.ok and r.volume == 1.0


def test_lot_multiplier_half():
    r = compute_volume(_inp(risk_type="lot_multiplier", params={"multiplier": 0.5}))
    assert r.ok and r.volume == 0.5


def test_balance_multiplier_proportional():
    # master 10k, follower 5k, master 2 lots -> follower 1 lot
    r = compute_volume(_inp(risk_type="balance_multiplier",
                            follower_balance=5_000, master_volume=2.0))
    assert r.ok and r.volume == 1.0


def test_balance_multiplier_needs_master_balance():
    r = compute_volume(_inp(risk_type="balance_multiplier", master_balance=0))
    assert not r.ok


def test_fixed_balance_multiplier_compounds():
    # 1 lot per 10k balance: 25k follower -> 2.5 lots (overrides master size)
    r = compute_volume(_inp(risk_type="fixed_balance_multiplier",
                            params={"balance_per_lot": 10_000},
                            follower_balance=25_000, master_volume=10.0))
    assert r.ok and r.volume == 2.5


def test_risk_percent_with_sl():
    # equity 10k, risk 1% = $100; SL distance 0.01 (50 pips); FX contract 100k
    # lots = 100 / (0.01 * 100000) = 0.1
    r = compute_volume(_inp(risk_type="risk_percent", params={"risk_percent": 1.0},
                            entry_price=1.1000, master_sl=1.0900))
    assert r.ok and abs(r.volume - 0.1) < 0.001


def test_risk_percent_missing_sl_skips():
    r = compute_volume(_inp(risk_type="risk_percent", params={"risk_percent": 1.0},
                            master_sl=None))
    assert not r.ok and "stop-loss" in r.detail


def test_risk_percent_missing_sl_fallback_multiplier():
    r = compute_volume(_inp(risk_type="risk_percent",
                            params={"risk_percent": 1.0, "on_missing_sl": "multiplier",
                                    "fallback_multiplier": 0.5},
                            master_sl=None))
    assert r.ok and r.volume == 0.5


def test_min_lot_rejects_tiny_sizes():
    # 10k follower at 1 lot/10k = 1.0 * 0.001 multiplier -> 0.001 lots -> rejected
    r = compute_volume(_inp(risk_type="lot_multiplier", params={"multiplier": 0.001}))
    assert not r.ok and "minimum lot" in r.detail


def test_max_lot_clamps():
    r = compute_volume(_inp(risk_type="lot_multiplier", params={"multiplier": 500.0},
                            master_volume=1.0), max_lot=50)
    assert r.ok and r.volume == 50


def test_volume_rounds_to_step():
    r = compute_volume(_inp(risk_type="fixed_lot", params={"lot": 0.333333}))
    assert r.ok and r.volume == 0.33


def test_unknown_risk_type():
    r = compute_volume(_inp(risk_type="magic"))
    assert not r.ok
