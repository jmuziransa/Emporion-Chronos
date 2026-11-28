"""Trailing stop-loss + take-profit ladder state machines (pure logic).

trailing stop (per position):
    config: trail_start_pips, distance_pips, step_pips, breakeven_pips?
    - inactive until price moves `trail_start_pips` into profit
    - then SL trails `distance_pips` behind price, only ever moving in the
      position's favour, and only when it would move by >= step_pips
    - optional breakeven: jump SL to entry + 2 pips once `breakeven_pips` profit

TP ladder (per position):
    config: rungs = [{"tp_pips": 20, "close_pct": 30}, ...] (tp_pips ascending)
    - when price reaches a rung's tp_pips in profit, partially close
      close_pct% of the ORIGINAL volume and mark the rung filled
    - the final rung usually closes the remainder (close_pct 100)

All functions are pure: (config, state, price) -> (action, new_state).
"""
from __future__ import annotations

from dataclasses import dataclass, field


def pip(symbol: str, price: float) -> float:
    from ..copying.sizing import pip_size
    return pip_size(symbol, price)


# ---------------------------------------------------------------- trailing
def trailing_action(side: str, entry: float, price: float, symbol: str,
                    current_sl: float | None, config: dict, state: dict) -> tuple[dict, dict]:
    """Returns (action, new_state).

    action: {} when nothing to do, else {"new_sl": float, "reason": str}.
    """
    cfg = config or {}
    st = dict(state or {})
    pipv = pip(symbol, price) or 0.0001
    start_pips = float(cfg.get("trail_start_pips", 10))
    dist_pips = float(cfg.get("distance_pips", 8))
    step_pips = float(cfg.get("step_pips", 1))
    be_pips = cfg.get("breakeven_pips")

    direction = 1.0 if side == "buy" else -1.0
    profit_pips = (price - entry) / pipv * direction

    # --- breakeven first (one-time jump) ---
    if be_pips is not None and not st.get("breakeven_done"):
        if profit_pips >= float(be_pips):
            be_price = entry + 2 * pipv * direction
            if current_sl is None or (be_price - (current_sl or 0)) * direction > 0:
                st["breakeven_done"] = True
                return {"new_sl": round(be_price, 6), "reason": "breakeven"}, st

    # --- trailing activation ---
    if profit_pips < start_pips:
        return {}, st

    desired = price - dist_pips * pipv * direction
    if current_sl is None:
        return {"new_sl": round(desired, 6), "reason": "trail_start"}, st

    move = (desired - current_sl) * direction
    if move <= 0:
        return {}, st                       # never move away from profit
    if move < step_pips * pipv:
        return {}, st                       # wait until a full step
    st["trail_moves"] = int(st.get("trail_moves", 0)) + 1
    return {"new_sl": round(desired, 6), "reason": "trail"}, st


# ---------------------------------------------------------------- TP ladder
def ladder_action(side: str, entry: float, price: float, symbol: str,
                  original_volume: float, remaining_volume: float,
                  config: list[dict], state: dict) -> tuple[dict, dict]:
    """Returns (action, new_state).

    action: {} or {"close_volume": float, "rung_index": int, "tp_pips": float}.
    """
    st = dict(state or {})
    filled: set[int] = set(st.get("filled_rungs", []))
    pipv = pip(symbol, price) or 0.0001
    direction = 1.0 if side == "buy" else -1.0
    profit_pips = (price - entry) / pipv * direction

    rungs = sorted(config or [], key=lambda r: float(r.get("tp_pips", 0)))
    for i, rung in enumerate(rungs):
        if i in filled:
            continue
        tp_pips = float(rung.get("tp_pips", 0))
        if profit_pips < tp_pips:
            break                            # rungs are ascending; nothing later is due
        pct = float(rung.get("close_pct", 100)) / 100.0
        vol = round(original_volume * pct, 2)
        remaining_after = round(remaining_volume - vol, 2)
        if remaining_after < 0.01:
            vol = remaining_volume           # last rung closes what's left
        if vol < 0.01:
            filled.add(i)
            continue
        filled.add(i)
        st["filled_rungs"] = sorted(filled)
        st["realized_volume"] = round(float(st.get("realized_volume", 0.0)) + vol, 2)
        return {"close_volume": vol, "rung_index": i, "tp_pips": tp_pips}, st
    st["filled_rungs"] = sorted(filled)
    return {}, st


def ladder_done(config: list[dict], state: dict) -> bool:
    rungs = config or []
    filled = set((state or {}).get("filled_rungs", []))
    return bool(rungs) and all(i in filled for i in range(len(rungs)))
