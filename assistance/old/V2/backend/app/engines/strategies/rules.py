"""Strategy rule primitives — pluggable signal evaluation.

A strategy is a JSON rule-set evaluated per symbol per engine cycle:

    {"entry": {...}, "exit": {...}, "cooldown_sec": 300}

Entry/exit rules are dicts of named conditions with parameters.  Supported
rule kinds (kept deterministic + dependency-free so they are unit-testable):

  * ma_cross      — fast EMA crosses slow EMA (params: fast, slow, timeframe_bars)
  * rsi_threshold — RSI crosses back below/above a level (params: period, level, direction)
  * breakout      — price breaks the N-bar high/low (params: lookback, direction)
  * price_above / price_below — static level triggers (params: level)
  * scheduled     — fire at fixed UTC times (params: times: ["08:00"], days: [0..4])

Price history comes from the market price service (paper broker walk in the
demo environment, worldmonitor/Yahoo quotes in production).
"""
from __future__ import annotations

from typing import Optional


# ---------------------------------------------------------------- indicators
def ema(values: list[float], period: int) -> list[float]:
    if not values:
        return []
    period = max(1, min(int(period), len(values)))
    k = 2.0 / (period + 1.0)
    out = [values[0]]
    for v in values[1:]:
        out.append(v * k + out[-1] * (1 - k))
    return out


def rsi(values: list[float], period: int = 14) -> float:
    if len(values) < period + 1:
        return 50.0
    gains, losses = 0.0, 0.0
    for i in range(-period, 0):
        diff = values[i] - values[i - 1]
        gains += max(diff, 0.0)
        losses += max(-diff, 0.0)
    if losses == 0:
        return 100.0
    rs = gains / losses
    return 100.0 - 100.0 / (1.0 + rs)


# ---------------------------------------------------------------- rule evals
def _eval_ma_cross(rule: dict, history: list[float], prev_history: list[float]) -> Optional[str]:
    fast, slow = int(rule.get("fast", 9)), int(rule.get("slow", 21))
    if len(history) < slow + 1 or len(prev_history) < slow + 1:
        return None
    f_now = ema(history, fast)[-1]
    s_now = ema(history, slow)[-1]
    f_prev = ema(prev_history, fast)[-1]
    s_prev = ema(prev_history, slow)[-1]
    if f_prev <= s_prev and f_now > s_now:
        return "buy"
    if f_prev >= s_prev and f_now < s_now:
        return "sell"
    return None


def _eval_rsi(rule: dict, history: list[float], prev_history: list[float]) -> Optional[str]:
    period = int(rule.get("period", 14))
    level = float(rule.get("level", 30))
    direction = str(rule.get("direction", "revert"))   # revert | momentum
    if len(history) < period + 1:
        return None
    now_rsi = rsi(history, period)
    prev_rsi = rsi(prev_history, period)
    if direction == "momentum":
        if prev_rsi < level <= now_rsi:
            return "buy"
        if prev_rsi > (100 - level) >= now_rsi:
            return "sell"
    else:  # mean reversion
        if prev_rsi < level <= now_rsi:
            return "buy"
        if prev_rsi > (100 - level) and now_rsi <= (100 - level):
            return "sell"
    return None


def _eval_breakout(rule: dict, history: list[float], prev_history: list[float]) -> Optional[str]:
    lookback = int(rule.get("lookback", 20))
    direction = str(rule.get("direction", "both"))
    if len(history) < lookback + 1:
        return None
    window = history[-lookback - 1:-1]
    price = history[-1]
    hi, lo = max(window), min(window)
    if direction in ("both", "up") and price > hi:
        return "buy"
    if direction in ("both", "down") and price < lo:
        return "sell"
    return None


def _eval_price_level(rule: dict, history: list[float], prev_history: list[float]) -> Optional[str]:
    level = float(rule.get("level", 0))
    if not history or len(prev_history) < 1 or level <= 0:
        return None
    prev, price = prev_history[-1], history[-1]
    if rule.get("kind") == "price_below":
        if prev >= level > price:
            return "sell"
    else:  # price_above
        if prev <= level < price:
            return "buy"
    return None


def _eval_scheduled(rule: dict, now_hm: str, now_day: int) -> Optional[str]:
    times = rule.get("times", [])
    days = rule.get("days", [0, 1, 2, 3, 4])
    if now_hm in [str(t) for t in times] and now_day in days:
        return str(rule.get("side", "buy"))
    return None


_EVALUATORS = {
    "ma_cross": _eval_ma_cross,
    "rsi_threshold": _eval_rsi,
    "breakout": _eval_breakout,
    "price_above": _eval_price_level,
    "price_below": _eval_price_level,
    "scheduled": None,  # handled separately (time-based, not price-based)
}


def evaluate_entry(rule: dict, history: list[float], prev_history: list[float]) -> Optional[str]:
    """Evaluate the entry rule -> "buy" | "sell" | None."""
    if not isinstance(rule, dict) or not rule:
        return None
    kind = str(rule.get("kind", ""))
    fn = _EVALUATORS.get(kind)
    if fn is None:
        return None
    try:
        return fn(rule, history, prev_history)
    except (TypeError, ValueError, KeyError, ZeroDivisionError):
        return None


def evaluate_exit(rule: dict, history: list[float], prev_history: list[float]) -> Optional[str]:
    """Exit rules reuse the same primitives; the engine closes on signal."""
    return evaluate_entry(rule, history, prev_history)


def scheduled_signal(rule: dict, now_hm: str, now_day: int) -> Optional[str]:
    if isinstance(rule, dict) and rule.get("kind") == "scheduled":
        return _eval_scheduled(rule, now_hm, now_day)
    return None
