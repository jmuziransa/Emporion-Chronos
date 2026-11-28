"""Position sizing — TradersConnect Copier risk-type parity.

Risk types (https://tradersconnect.com → Copier → Risk Types):
  * fixed_lot               — copy every trade with a fixed lot size
  * lot_multiplier          — follower_lot = master_lot * multiplier (100% = same size)
  * balance_multiplier      — proportional: follower_lot = master_lot * follower_balance / master_balance
  * fixed_balance_multiplier— compounds the follower balance: follower_lot = follower_balance / balance_per_lot
                              (overrides master size — e.g. 1 lot per $10k of balance)
  * risk_percent            — risk a fixed % of follower equity per trade based on the
                              master stop-loss distance (on_missing_sl: skip | multiplier)

Every result is rounded to `volume_step` and clamped by min_lot / max_lot;
lots below min_lot are rejected (TradersConnect: "Minimum Lot Size Not Met").
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass
class SizingInput:
    risk_type: str
    params: dict
    master_volume: float
    master_balance: float
    follower_balance: float
    follower_equity: float
    entry_price: float
    master_sl: Optional[float] = None
    contract_size: float = 100_000.0    # value of 1.0 lot in quote terms


@dataclass
class SizingResult:
    ok: bool
    volume: float = 0.0
    detail: str = ""

VOLUME_STEP = 0.01
MIN_LOT_DEFAULT = 0.01
MAX_LOT_DEFAULT = 100.0


def _round_step(v: float, step: float = VOLUME_STEP) -> float:
    return round(round(v / step) * step, 2)


def compute_volume(inp: SizingInput, min_lot: float | None = None,
                   max_lot: float | None = None) -> SizingResult:
    min_l = max(min_lot or MIN_LOT_DEFAULT, MIN_LOT_DEFAULT)
    max_l = min(max_lot or MAX_LOT_DEFAULT, MAX_LOT_DEFAULT)
    p = inp.params or {}
    rt = inp.risk_type

    if rt == "fixed_lot":
        lot = float(p.get("lot", 0.1))
    elif rt == "lot_multiplier":
        lot = inp.master_volume * float(p.get("multiplier", 1.0))
    elif rt == "balance_multiplier":
        if inp.master_balance <= 0:
            return SizingResult(False, detail="master balance unknown (sync master account first)")
        lot = inp.master_volume * (inp.follower_balance / inp.master_balance)
    elif rt == "fixed_balance_multiplier":
        per_lot = float(p.get("balance_per_lot", 10_000.0))
        if per_lot <= 0:
            return SizingResult(False, detail="balance_per_lot must be > 0")
        lot = inp.follower_balance / per_lot
    elif rt == "risk_percent":
        pct = float(p.get("risk_percent", 1.0))
        if inp.master_sl is None or inp.entry_price <= 0:
            policy = str(p.get("on_missing_sl", "skip"))
            if policy == "multiplier":
                lot = inp.master_volume * float(p.get("fallback_multiplier", 1.0))
            else:
                return SizingResult(False, detail="risk_percent requires a master stop-loss")
        else:
            sl_distance = abs(inp.entry_price - inp.master_sl)
            if sl_distance <= 0:
                return SizingResult(False, detail="master SL equals entry price")
            risk_amount = inp.follower_equity * (pct / 100.0)
            lot = risk_amount / (sl_distance * inp.contract_size)
    else:
        return SizingResult(False, detail=f"unknown risk_type {rt}")

    lot = _round_step(lot)
    if lot < min_l:
        return SizingResult(False, detail=f"minimum lot size not met ({lot:.2f} < {min_l:.2f})")
    if lot > max_l:
        lot = max_l
    if lot <= 0:
        return SizingResult(False, detail="computed volume is zero")
    return SizingResult(True, volume=lot)


def pip_size(symbol: str, price: float) -> float:
    """Approximate pip size for a symbol (used by trailing/ladder maths)."""
    s = symbol.upper()
    if s.endswith("JPY"):
        return 0.01
    if any(s.startswith(p) for p in ("XAU", "GOLD")):
        return 0.1
    if any(s.startswith(p) for p in ("BTC", "ETH")):
        return 1.0
    if s.startswith("US") and s[2:].isdigit() or s.startswith("NAS") or s.startswith("GER"):
        return 1.0                      # index CFDs: 1 point
    if price and price > 500:           # heuristic fallback
        return 0.1
    return 0.0001
