"""The five analyst agents — deterministic heuristics, pure functions.

Every agent is ``(context: dict) -> opinion`` where an opinion is::

    {"agent": str, "stance": "bullish"|"bearish"|"neutral",
     "confidence": float 0..1, "thesis": str, "key_points": [str, ...]}

The risk agent additionally carries a ``veto`` bool — when the account is in a
deep drawdown it vetoes bullish verdicts (the committee service honors it).

Agents are intentionally deterministic (no LLM, no RNG beyond a stable
per-symbol hash) so committee runs are reproducible in tests; the optional
LLM hook in the service only *enriches* theses, never the stances.

Context keys understood across agents: ``symbol``, ``price``, ``candles``
(list of candle dicts), ``closes`` (list of floats), ``sentiment`` (combined
snapshot or fear&greed dict), ``positions`` (list), ``drawdown_pct``,
``daily_pnl``, ``veto_drawdown_pct``.
"""
from __future__ import annotations

import statistics
import zlib

RISK_VETO_DRAWDOWN_PCT = 8.0


def _clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def _sign(stance: str) -> int:
    return 1 if stance == "bullish" else (-1 if stance == "bearish" else 0)


def _closes(context: dict) -> list[float]:
    """Candle closes from context — accepts `candles` dicts or `closes` floats."""
    candles = context.get("candles")
    if isinstance(candles, list) and candles:
        out = []
        for c in candles:
            try:
                out.append(float(c["close"]))
            except (KeyError, TypeError, ValueError):
                continue
        if out:
            return out
    closes = context.get("closes")
    if isinstance(closes, list):
        return [float(c) for c in closes if isinstance(c, (int, float))]
    return []


def _op(agent: str, stance: str, confidence: float, thesis: str,
        key_points: list[str], **extra) -> dict:
    opinion = {
        "agent": agent,
        "stance": stance,
        "confidence": round(_clamp(float(confidence), 0.05, 0.95), 3),
        "thesis": thesis,
        "key_points": [str(k) for k in key_points],
    }
    opinion.update(extra)
    return opinion


def _rsi(closes: list[float], period: int = 14) -> float | None:
    if len(closes) < period + 1:
        return None
    gains = losses = 0.0
    for i in range(len(closes) - period, len(closes)):
        delta = closes[i] - closes[i - 1]
        gains += max(delta, 0.0)
        losses += max(-delta, 0.0)
    if losses == 0:
        return 100.0
    rs = (gains / period) / (losses / period)
    return 100.0 - 100.0 / (1.0 + rs)


# ---------------------------------------------------------------- technical
def technical_agent(context: dict) -> dict:
    """Trend agent: SMA20 vs SMA50 (level + slope) with an RSI overlay."""
    closes = _closes(context)
    if len(closes) < 25:
        return _op("technical", "neutral", 0.35,
                   "Insufficient price history for a technical read.",
                   ["need >= 25 closes", f"have {len(closes)}"])
    sma20 = statistics.fmean(closes[-20:])
    sma50 = statistics.fmean(closes[-50:]) if len(closes) >= 50 \
        else statistics.fmean(closes)
    slope = statistics.fmean(closes[-5:]) - statistics.fmean(closes[-10:-5])
    rel = (sma20 - sma50) / sma50 if sma50 else 0.0
    rsi = _rsi(closes, 14)

    if rel > 0.001 and slope >= 0:
        stance, confidence = "bullish", 0.60 + min(0.30, abs(rel) * 20.0)
        trend = "uptrend"
    elif rel < -0.001 and slope <= 0:
        stance, confidence = "bearish", 0.60 + min(0.30, abs(rel) * 20.0)
        trend = "downtrend"
    else:
        stance, confidence = "neutral", 0.50
        trend = "range"

    notes = [f"SMA20 {sma20:.4f} vs SMA50 {sma50:.4f} -> {trend}",
             f"short-term slope {slope:+.4f}"]
    if rsi is not None:
        notes.append(f"RSI(14) {rsi:.0f}")
        if rsi >= 75:
            confidence -= 0.15
            notes.append("overbought — momentum extension risk")
        elif rsi <= 25:
            confidence -= 0.15
            notes.append("oversold — bounce risk for shorts")

    thesis = (f"Moving-average structure is {trend} "
              f"(SMA20 {sma20:.4f} vs SMA50 {sma50:.4f}); "
              f"RSI(14) at {rsi:.0f}." if rsi is not None else
              f"Moving-average structure is {trend}.")
    return _op("technical", stance, confidence, thesis, notes)


# ---------------------------------------------------------------- fundamental
def fundamental_agent(context: dict) -> dict:
    """Pseudo-valuation agent — DEMO HEURISTIC, not a real valuation.

    A per-symbol stable hash derives a deterministic "fair value" within
    +/-20% of the current price; the stance is the discount/premium.  This
    exists so the committee always has a fundamental voice offline — replace
    with a real fundamentals feed before trusting it.
    """
    symbol = str(context.get("symbol") or "ASSET").upper()
    closes = _closes(context)
    price = context.get("price")
    try:
        price = float(price) if price is not None else (closes[-1] if closes else None)
    except (TypeError, ValueError):
        price = None
    if not price or price <= 0:
        return _op("fundamental", "neutral", 0.30,
                   "No price data available for a pseudo-valuation.",
                   ["fundamental view requires price or candles"])

    bias = ((zlib.crc32(symbol.encode("utf-8")) & 0xFFFFFFFF) % 41 - 20) / 100.0
    fair = price * (1.0 + bias)
    edge = (fair - price) / price
    if edge > 0.03:
        stance, confidence = "bullish", 0.50 + min(0.35, edge * 3.0)
    elif edge < -0.03:
        stance, confidence = "bearish", 0.50 + min(0.35, -edge * 3.0)
    else:
        stance, confidence = "neutral", 0.45
    return _op(
        "fundamental", stance, confidence,
        f"{symbol} screens {(abs(edge) * 100):.1f}% "
        f"{'below' if edge > 0 else 'above'} pseudo fair value "
        f"{fair:.2f} vs price {price:.2f}.",
        [f"pseudo fair value {fair:.2f} (demo heuristic — seeded per symbol, "
         "not a real valuation)",
         f"price {price:.2f} -> edge {edge * 100:+.1f}%"])


# ---------------------------------------------------------------- sentiment
def sentiment_agent(context: dict) -> dict:
    """Crowd-sentiment agent: fear & greed score + news tone blend."""
    s = context.get("sentiment")
    if not isinstance(s, dict) or not s:
        return _op("sentiment", "neutral", 0.40,
                   "No sentiment feed available in this context.",
                   ["fear & greed / news sentiment unavailable"])
    fg = s.get("fear_greed")
    fg_score = fg.get("score") if isinstance(fg, dict) else s.get("score", 50)
    try:
        fg_score = float(fg_score)
    except (TypeError, ValueError):
        fg_score = 50.0
    news = s.get("news")
    tilts = [float(r.get("sentiment", 0.0)) for r in news
             if isinstance(r, dict)] if isinstance(news, list) else []
    tilt = statistics.fmean(tilts) if tilts else 0.0

    blend = (fg_score - 50.0) / 50.0 * 0.7 + _clamp(tilt, -1.0, 1.0) * 0.3
    if blend > 0.12:
        stance = "bullish"
    elif blend < -0.12:
        stance = "bearish"
    else:
        stance = "neutral"
    confidence = 0.45 + min(0.40, abs(blend))
    return _op(
        "sentiment", stance, confidence,
        f"Fear & greed at {fg_score:.0f}/100 with news tone {tilt:+.2f} -> "
        f"crowd mood {stance}.",
        [f"fear & greed score {fg_score:.0f}",
         f"news tone average {tilt:+.2f} over {len(tilts)} items"])


# ---------------------------------------------------------------- quant
def quant_agent(context: dict) -> dict:
    """Quant agent: 20-bar momentum normalized by volatility + vol z-score."""
    closes = _closes(context)
    if len(closes) < 30:
        return _op("quant", "neutral", 0.35,
                   "Not enough returns for a quantitative read.",
                   [f"need >= 30 closes, have {len(closes)}"])
    rets = [closes[i] / closes[i - 1] - 1.0
            for i in range(max(1, len(closes) - 60), len(closes))
            if closes[i - 1] != 0]
    if len(rets) < 10:
        return _op("quant", "neutral", 0.35,
                   "Not enough returns for a quantitative read.",
                   ["degenerate return series"])
    base_vol = statistics.pstdev(rets) or 1e-9
    recent_vol = statistics.pstdev(rets[-20:])
    vol_z = (recent_vol - base_vol) / base_vol
    momentum = closes[-1] / closes[-21] - 1.0 if closes[-21] else 0.0
    mom_norm = momentum / (base_vol * (20 ** 0.5)) if base_vol > 0 else 0.0

    if mom_norm > 1.0:
        stance = "bullish"
    elif mom_norm < -1.0:
        stance = "bearish"
    else:
        stance = "neutral"
    confidence = 0.50 + min(0.35, abs(mom_norm) * 0.15) \
        - min(0.20, max(0.0, vol_z) * 0.20)
    return _op(
        "quant", stance, confidence,
        f"20-bar momentum {momentum * 100:+.2f}% ({mom_norm:+.1f} sigma vs "
        f"vol) with volatility z {vol_z:+.2f}.",
        [f"momentum {momentum * 100:+.2f}% normalized {mom_norm:+.2f}",
         f"volatility z-score {vol_z:+.2f}"])


# ---------------------------------------------------------------- risk
def risk_agent(context: dict) -> dict:
    """Risk manager — exposure/drawdown assessment with veto power.

    When ``drawdown_pct`` breaches the hard limit (default 8%, overridable
    via ``veto_drawdown_pct``) the agent flags ``veto: True`` and the
    committee verdict is forced non-bullish.
    """
    try:
        dd = float(context.get("drawdown_pct") or 0.0)
    except (TypeError, ValueError):
        dd = 0.0
    try:
        veto_limit = float(context.get("veto_drawdown_pct")
                           or RISK_VETO_DRAWDOWN_PCT)
    except (TypeError, ValueError):
        veto_limit = RISK_VETO_DRAWDOWN_PCT
    positions = context.get("positions")
    n_pos = len(positions) if isinstance(positions, list) \
        else int(positions or 0)
    daily = context.get("daily_pnl")

    if dd >= veto_limit:
        return _op(
            "risk", "bearish", 0.90,
            f"Account drawdown {dd:.1f}% breaches the {veto_limit:.1f}% hard "
            "limit — vetoing new risk.",
            [f"drawdown {dd:.1f}% >= limit {veto_limit:.1f}%",
             "veto engaged: no new exposure until risk normalizes"],
            veto=True)

    try:
        daily = float(daily) if daily is not None else 0.0
    except (TypeError, ValueError):
        daily = 0.0
    if daily < 0 and n_pos >= 5:
        return _op(
            "risk", "bearish", 0.65,
            f"Daily loss {daily:.2f} with {n_pos} open positions — reduce "
            "exposure.",
            [f"daily pnl {daily:.2f}", f"{n_pos} open positions"],
            veto=False)
    return _op(
        "risk", "neutral", 0.50,
        f"Risk within tolerance: drawdown {dd:.1f}%, {n_pos} open positions.",
        [f"drawdown {dd:.1f}% below veto limit {veto_limit:.1f}%",
         f"{n_pos} open positions", f"daily pnl {daily:+.2f}"],
        veto=False)


# ---------------------------------------------------------------- registry
AGENT_FUNCS = [fundamental_agent, technical_agent, sentiment_agent,
               quant_agent, risk_agent]

REGISTRY: list[dict] = [
    {"name": "fundamental",
     "role": "Fundamental analyst — deterministic pseudo-valuation vs price "
             "(demo heuristic until a real feed is wired)",
     "inputs": ["symbol", "price", "candles"]},
    {"name": "technical",
     "role": "Technical analyst — SMA20/50 trend and slope with RSI(14) overlay",
     "inputs": ["candles"]},
    {"name": "sentiment",
     "role": "Sentiment analyst — fear & greed score blended with news tone",
     "inputs": ["sentiment"]},
    {"name": "quant",
     "role": "Quantitative analyst — volatility-normalized momentum and "
             "volatility z-score",
     "inputs": ["candles"]},
    {"name": "risk",
     "role": "Risk manager — drawdown/exposure assessment with committee "
             "veto power",
     "inputs": ["positions", "drawdown_pct", "daily_pnl"]},
]


def describe() -> list[dict]:
    """Copy of the agent registry for UI/API display."""
    return [dict(a) for a in REGISTRY]


def run_all(context: dict) -> list[dict]:
    """Round of opinions from every agent (deterministic order)."""
    return [fn(dict(context)) for fn in AGENT_FUNCS]
