"""Copy planner: master trade -> follower intents.

Applies, in order (TradersConnect "Advanced Settings / Trade Filters"):
  1. trading-hours windows (UTC)          — outside windows -> skip
  2. symbol filter (all | include | exclude)
  3. symbol mapping (auto exact match, then explicit map)
  4. reverse mode (flip buy/sell)
  5. sizing (risk type) with min/max lot caps
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional


@dataclass
class MasterEvent:
    kind: str                      # open | modify | close
    ticket: str
    symbol: str
    side: str                      # buy | sell
    volume: float
    price: float
    sl: Optional[float] = None
    tp: Optional[float] = None


@dataclass
class FollowerIntent:
    account_id: str
    master_ref: str
    symbol: str
    side: str
    volume: float
    sl: Optional[float] = None
    tp: Optional[float] = None
    note: str = ""


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def in_trading_hours(windows: list[dict], when: datetime | None = None) -> bool:
    """windows: [{"days":[0..6], "from":"HH:MM", "to":"HH:MM"}] (UTC). Empty -> 24/7."""
    if not windows:
        return True
    when = when or _now_utc()
    day = when.weekday()          # Monday=0
    minutes = when.hour * 60 + when.minute
    for w in windows:
        days = w.get("days", [])
        if days and day not in days:
            continue
        try:
            f_h, f_m = str(w.get("from", "00:00")).split(":")
            t_h, t_m = str(w.get("to", "23:59")).split(":")
            f_min, t_min = int(f_h) * 60 + int(f_m), int(t_h) * 60 + int(t_m)
        except (ValueError, AttributeError):
            continue
        if f_min <= t_min:
            if f_min <= minutes <= t_min:
                return True
        else:                     # overnight window (e.g. 22:00 -> 04:00)
            if minutes >= f_min or minutes <= t_min:
                return True
    return False


def symbol_allowed(symbol: str, symbol_filter: dict) -> bool:
    mode = (symbol_filter or {}).get("mode", "all")
    lst = set((symbol_filter or {}).get("list", []))
    if mode == "include":
        return symbol in lst
    if mode == "exclude":
        return symbol not in lst
    return True


def map_symbol(master_symbol: str, symbol_map: dict, follower_symbols: set[str] | None) -> tuple[str, bool]:
    """Returns (mapped_symbol, ok).  Exact match first, then explicit map,
    then suffix-normalised auto-mapping (e.g. EURUSD.a -> EURUSD)."""
    if follower_symbols is None or master_symbol in follower_symbols:
        return master_symbol, True
    if master_symbol in symbol_map:
        mapped = symbol_map[master_symbol]
        if not follower_symbols or mapped in follower_symbols:
            return mapped, True
    # auto: strip common broker suffixes (.a, #, !, .pro, .r)
    normalized = master_symbol.split(".")[0].rstrip("#!")
    for fs in follower_symbols:
        if fs.split(".")[0].rstrip("#!") == normalized:
            return fs, True
    return master_symbol, False
