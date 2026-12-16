"""§8.2 — the lot refiner, and §46.4's sizing arithmetic, worked."""

from app.engines.copying import SizingInput, clamp_volume, compute_volume, size_from_profiles


def test_lot_refiner_clamps_between_bounds():
    assert clamp_volume(2.5, min_lots=0.5, max_lots=1.0) == 1.0
    assert clamp_volume(0.02, min_lots=0.10, max_lots=1.0) == 0.10
    # zero = unbounded (§8.2's default posture)
    assert clamp_volume(7.0, min_lots=0.0, max_lots=0.0) == 7.0


def test_multiplier_mode():
    out = compute_volume(SizingInput(mode="multiplier", leader_volume=80_000, multiplier=0.5))
    assert out["lots"] == 0.40
    assert out["basis"]["mode"] == "multiplier"


def test_equity_proportional_worked_example():
    """§46.4: leader 0.80 lots on 50k; follower 20k with multiplier 0.5 ->
    0.16 lots (naive volume copying would say 0.40)."""
    out = compute_volume(SizingInput(
        mode="equity_proportional", leader_volume=80_000.0,
        leader_equity=50_000.0, follower_equity=20_000.0, multiplier=0.5,
    ))
    assert abs(out["lots"] - 0.16) < 1e-9
    assert abs(out["basis"]["equity_ratio"] - 0.4) < 1e-9


def test_contract_ratio_makes_cross_venue_exposure_explicit():
    """§46.4: the same exposure on a 10,000-unit CFD listing is 1.6
    contracts — the mapping profile carries the ratio."""
    out = compute_volume(SizingInput(
        mode="equity_proportional", leader_volume=80_000.0,
        leader_equity=50_000.0, follower_equity=20_000.0, multiplier=0.5,
        units_per_lot_follower=10_000.0,
    ))
    assert abs(out["lots"] - 1.6) < 1e-9


def test_fixed_mode():
    out = compute_volume(SizingInput(mode="fixed", fixed_lots=0.25))
    assert abs(out["lots"] - 0.25) < 1e-9


def test_risk_pct_floors_to_step():
    """§35.2's flooring policy applied to follower sizing: 10k equity, 1%
    risk, 15-pip stop -> raw 0.6667 floored to 0.66 (never above budget)."""
    out = compute_volume(SizingInput(
        mode="risk_pct", follower_equity=10_000.0, risk_pct=1.0,
        stop_distance=0.0015, units_per_lot_follower=100_000.0,
        # risk per lot at a 15-pip stop = 15 * $10 = $150 -> raw 0.6667 lots
    ))
    assert out["lots"] == 0.66
    assert out["basis"]["raw_units"] / 100_000.0 > 0.666


def test_risk_pct_degenerates_to_multiplier_without_stop():
    """§46.4: risk-parity requires the stop to be known and degenerates to
    the multiplier method when it is not — fallback stated in the basis."""
    out = compute_volume(SizingInput(
        mode="risk_pct", leader_volume=80_000.0, follower_equity=10_000.0,
        stop_distance=None, multiplier=0.25,
    ))
    assert out["basis"]["mode"] == "risk_pct->multiplier_fallback"
    assert out["lots"] == 0.20


def test_volume_step_floors_never_rounds():
    out = compute_volume(SizingInput(mode="multiplier", leader_volume=73_333.0,
                                     multiplier=1.0, volume_step=0.01))
    assert out["lots"] == 0.73  # floor(0.73333 / 0.01) * 0.01


def test_size_from_profiles_applies_lot_refiner_after_compute():
    """§8.2: the clamp applies after compute_volume, before submission."""
    leg = {"sizing_profile": {"mode": "multiplier", "multiplier": 1.0,
                              "fixed_lots": 0.1, "risk_pct": 1.0,
                              "lot_refiner": {"min_lots": 0.0, "max_lots": 0.10}}}
    trade = {"volume": 80_000.0, "leader_equity": 1.0, "follower_equity": 1.0,
             "volume_step": 0.01}
    out = size_from_profiles(trade, leg)
    assert out["lots"] == 0.10  # computed 0.80, clamped to the max
    assert out["units"] == 10_000.0


def test_venue_min_max_volume_respected():
    out = compute_volume(SizingInput(mode="multiplier", leader_volume=5_000_000.0,
                                     multiplier=1.0, max_volume=5.0, volume_step=0.01))
    assert out["lots"] == 5.0
