"""Sizing transforms and the lot refiner — Plan §8.2 + §46.4.

Sizing modes (Table 7, §46.4): fixed lot, multiplier, risk % of equity,
equity-proportional (with contract-size ratios via the mapping profile), and
mini-to-micro mapping. Volume steps floor (never round) so follower risk
never exceeds the budget. The lot refiner clamps the computed follower
volume between a minimum and maximum, applied after compute_volume and
before order submission (§8.2) — "a five-line function plus schema", and the
arithmetic it must get right is the §46.4 worked example.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Mapping


@dataclass(frozen=True)
class SizingInput:
    mode: str = "multiplier"                 # fixed | multiplier | risk_pct | equity_proportional
    leader_volume: float = 0.0                # in instrument units (§45.12: never lots)
    leader_equity: float = 0.0
    follower_equity: float = 0.0
    multiplier: float = 1.0
    fixed_lots: float = 0.10
    risk_pct: float = 1.0
    stop_distance: float | None = None        # price distance; required for risk_pct
    units_per_lot_leader: float = 100_000.0
    units_per_lot_follower: float = 100_000.0
    contract_ratio: float = 1.0               # mapping profile's size translation (§45.3)
    volume_step: float = 0.01
    min_volume: float = 0.0                   # venue minimum
    max_volume: float = 0.0                   # venue maximum (0 = unbounded)


def clamp_volume(volume: float, *, min_lots: float = 0.0, max_lots: float = 0.0) -> float:
    """The lot refiner (§8.2): clamp computed follower volume between bounds.
    Applied after compute_volume, before order submission. 0 = unbounded."""
    if min_lots > 0:
        volume = max(volume, min_lots)
    if max_lots > 0:
        volume = min(volume, max_lots)
    return volume


def _floor_to_step(volume: float, step: float) -> float:
    """Floor to the broker step — never round: a rounded-up lot exceeds the
    risk budget (§35.2's flooring policy, applied to follower sizing)."""
    if step <= 0:
        return volume
    return math.floor(round(volume / step, 9)) * step


def compute_volume(spec: SizingInput) -> dict[str, Any]:
    """Compute the follower volume for one leader trade through the leg's
    profile. Returns the sized volume (units), the venue-lot display value,
    and the arithmetic trail the audit record shows (§46.4: the leg's audit
    record shows inputs, ratio, result)."""
    ratio = (spec.follower_equity / spec.leader_equity) if spec.leader_equity else 0.0

    if spec.mode == "fixed":
        units = spec.fixed_lots * spec.units_per_lot_follower
        basis = {"mode": "fixed", "fixed_lots": spec.fixed_lots}
    elif spec.mode == "multiplier":
        units = spec.leader_volume * spec.multiplier * spec.contract_ratio
        basis = {"mode": "multiplier", "leader_volume": spec.leader_volume,
                 "multiplier": spec.multiplier, "contract_ratio": spec.contract_ratio}
    elif spec.mode == "risk_pct":
        if not spec.stop_distance:
            # §46.4: risk-parity degenerates to the multiplier when the stop
            # is unknown — with the fallback stated in the leg's settings.
            units = spec.leader_volume * spec.multiplier * spec.contract_ratio
            basis = {"mode": "risk_pct->multiplier_fallback", "reason": "stop not known",
                     "multiplier": spec.multiplier}
        else:
            risk_usd = spec.follower_equity * spec.risk_pct / 100.0
            raw_units = risk_usd / spec.stop_distance
            units = _floor_to_step(raw_units / spec.units_per_lot_follower, spec.volume_step) * spec.units_per_lot_follower
            basis = {"mode": "risk_pct", "risk_usd": risk_usd, "stop_distance": spec.stop_distance,
                     "raw_units": raw_units, "floored_to_step": spec.volume_step}
    elif spec.mode == "equity_proportional":
        # §46.4 worked example: ratio x multiplier x leader volume, with the
        # contract-size ratio making cross-venue exposure explicit.
        units = ratio * spec.multiplier * spec.leader_volume * spec.contract_ratio
        basis = {"mode": "equity_proportional", "equity_ratio": ratio,
                 "multiplier": spec.multiplier, "leader_volume": spec.leader_volume,
                 "contract_ratio": spec.contract_ratio}
    else:
        raise ValueError(f"unknown sizing mode: {spec.mode}")

    lots = units / spec.units_per_lot_follower
    lots = _floor_to_step(lots, spec.volume_step)
    if spec.min_volume:
        lots = max(lots, spec.min_volume)
    if spec.max_volume:
        lots = min(lots, spec.max_volume)
    return {"units": lots * spec.units_per_lot_follower, "lots": lots, "basis": basis}


def size_from_profiles(trade: Mapping[str, Any], leg: Mapping[str, Any]) -> dict[str, Any]:
    """Bridge from the persisted leg profile (JSONB on copy_legs) to a sized
    order, applying the lot refiner (§8.2) after compute_volume."""
    profile = leg.get("sizing_profile") or {}
    lot_refiner = profile.get("lot_refiner") or {}
    spec = SizingInput(
        mode=profile.get("mode", "multiplier"),
        leader_volume=float(trade.get("volume", 0.0)),
        leader_equity=float(trade.get("leader_equity", 0.0)),
        follower_equity=float(trade.get("follower_equity", 0.0)),
        multiplier=float(profile.get("multiplier", 1.0)),
        fixed_lots=float(profile.get("fixed_lots", 0.10)),
        risk_pct=float(profile.get("risk_pct", 1.0)),
        stop_distance=trade.get("stop_distance"),
        contract_ratio=float(trade.get("contract_ratio", 1.0)),
        volume_step=float(trade.get("volume_step", 0.01)),
    )
    sized = compute_volume(spec)
    # §8.2: the clamp applies after compute_volume, before submission.
    sized["lots"] = clamp_volume(
        sized["lots"],
        min_lots=float(lot_refiner.get("min_lots", 0.0) or 0.0),
        max_lots=float(lot_refiner.get("max_lots", 0.0) or 0.0),
    )
    sized["units"] = sized["lots"] * spec.units_per_lot_follower
    return sized
