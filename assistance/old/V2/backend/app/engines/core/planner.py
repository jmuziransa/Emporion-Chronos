"""Copy planner primitives — trading hours, symbol filters, symbol mapping.

Shared by the copying engine (per-master-event filtering) and the risk
pipeline (blackout checks).  Kept dependency-free so every engine can use it.
"""
from __future__ import annotations

from datetime import datetime, timezone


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


def map_symbol(master_symbol: str, symbol_map: dict,
               follower_symbols: set[str] | None) -> tuple[str, bool]:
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


def magic_allowed(magic: str, magic_filter: dict) -> bool:
    """Magic-number filter.  modes: all | include | exclude | nonzero.

    `magic` is the master position's magic identifier ("" or "0" = none).
    """
    mode = (magic_filter or {}).get("mode", "all")
    lst = {str(v) for v in (magic_filter or {}).get("list", [])}
    m = str(magic or "")
    if mode == "include":
        return m in lst
    if mode == "exclude":
        return m not in lst
    if mode == "nonzero":
        return m not in ("", "0")
    return True


def comment_allowed(comment: str, comment_filter: dict) -> bool:
    """Order-comment filter.  modes: all | include | exclude.

    `include`/`exclude` match on case-insensitive substring against any of
    the configured terms — partial comments are the norm on live brokers.
    """
    mode = (comment_filter or {}).get("mode", "all")
    terms = [str(t).lower() for t in (comment_filter or {}).get("list", []) if str(t)]
    c = str(comment or "").lower()
    if not terms:
        return True
    if mode == "include":
        return any(t in c for t in terms)
    if mode == "exclude":
        return not any(t in c for t in terms)
    return True


def in_delay_window(opened_at: str | None, delay_min_sec: float,
                    delay_max_sec: float, when: datetime | None = None) -> bool:
    """Copy-delay window.  min = skip copies that are too fresh (deliberate
    delay), max = skip copies that are too old (staleness guard).

    A missing opened_at passes only when no minimum is configured (we cannot
    age-gate what we cannot date).  Both bounds are inclusive; 0 disables.
    """
    if delay_min_sec <= 0 and delay_max_sec <= 0:
        return True
    if not opened_at:
        return delay_min_sec <= 0
    when = when or _now_utc()
    try:
        opened = datetime.fromisoformat(str(opened_at).replace("Z", "+00:00"))
    except ValueError:
        return delay_min_sec <= 0
    if opened.tzinfo is None:
        opened = opened.replace(tzinfo=timezone.utc)
    age = (when - opened).total_seconds()
    if delay_min_sec > 0 and age < delay_min_sec:
        return False
    if delay_max_sec > 0 and age > delay_max_sec:
        return False
    return True
