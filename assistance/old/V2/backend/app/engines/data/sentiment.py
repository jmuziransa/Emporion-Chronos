"""Market sentiment — fear & greed proxy + lexicon news scoring.

* :func:`fear_greed` — deterministic 0..100 proxy computed from the data
  engine's own market data (BTCUSD + US500 momentum/volatility blend), with
  components breakdown and source label ``"proxy"``.  Every call persists a
  ``sentiment_snapshots`` row (the run_cycle rate-limits to one per 60 s).
* :func:`news_sentiment` — small-lexicon scorer over bundled news titles,
  producing per-item scores in -1..1.
* :func:`combined` — the aggregate consumed by the AI sentiment agent and the
  Market dashboard tab.

All functions take the owning :class:`~app.engines.data.service.DataEngine`
as their first argument (they read candles through it and persist through its
db handle) and never raise — failures degrade to a neutral snapshot.
"""
from __future__ import annotations

import contextlib
import re
import statistics
from datetime import datetime, timezone

from ...database import new_id, now
from . import altdata

# ---------------------------------------------------------------- lexicon
BULL_WORDS = {
    "surge", "surges", "surging", "rally", "rallies", "rallying", "beat", "beats",
    "upgrade", "upgrades", "upgraded", "gain", "gains", "gaining", "record",
    "boost", "boosts", "boosted", "soar", "soars", "soaring", "jump", "jumps",
    "jumping", "rise", "rises", "rising", "bull", "bullish", "bulls", "profit",
    "profits", "profitable", "strong", "stronger", "outperform", "outperforms",
    "breakout", "high", "highs", "higher", "rebound", "rebounds", "upbeat",
}
BEAR_WORDS = {
    "plunge", "plunges", "plunging", "miss", "misses", "missed", "downgrade",
    "downgrades", "downgraded", "loss", "losses", "losing", "fear", "fears",
    "crash", "crashes", "crashing", "drop", "drops", "dropping", "warning",
    "warnings", "warns", "fall", "falls", "falling", "fell", "sink", "sinks",
    "sinking", "slump", "slumps", "slumping", "bear", "bearish", "bears",
    "weak", "weaker", "weakness", "selloff", "sell-off", "sell", "sells",
    "cut", "cuts", "cutting", "slash", "slashes", "slashed", "tumble",
    "tumbles", "tumbling", "recession", "lower", "lows", "selloffs",
}


def score_text(text: str) -> float:
    """Lexicon sentiment of a headline: (bull - bear) / (bull + bear) in -1..1."""
    tokens = set(re.findall(r"[a-z]+(?:-[a-z]+)?", str(text or "").lower()))
    bull = len(tokens & BULL_WORDS)
    bear = len(tokens & BEAR_WORDS)
    if bull + bear == 0:
        return 0.0
    return round((bull - bear) / (bull + bear), 3)


# ---------------------------------------------------------------- helpers
def _closes(candles: list[dict]) -> list[float]:
    out = []
    for c in candles or []:
        try:
            out.append(float(c["close"]))
        except (KeyError, TypeError, ValueError):
            continue
    return out


def _momentum(closes: list[float], lookback: int) -> float:
    if len(closes) < lookback + 1 or closes[-lookback - 1] == 0:
        return 0.0
    return closes[-1] / closes[-lookback - 1] - 1.0


def _realized_vol(closes: list[float], window: int) -> float:
    if len(closes) < window + 1:
        window = max(2, len(closes) - 1)
    rets = [(closes[i] / closes[i - 1] - 1.0) for i in
            range(len(closes) - window, len(closes)) if closes[i - 1] != 0]
    if len(rets) < 2:
        return 0.0
    return statistics.pstdev(rets)


def _label(score: float) -> str:
    if score >= 75:
        return "Extreme Greed"
    if score >= 55:
        return "Greed"
    if score > 45:
        return "Neutral"
    if score >= 25:
        return "Fear"
    return "Extreme Fear"


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


# ---------------------------------------------------------------- fear & greed
def fear_greed(engine) -> dict:
    """Proxy fear & greed index in 0..100 from BTCUSD + US500 market data.

    Blend: 1-day momentum of both assets (bullish push) minus an excess-
    volatility penalty (volatility spikes => fear).  Degrades to a neutral 50
    snapshot when no candles are available.  Persists a ``GLOBAL`` row in
    ``sentiment_snapshots`` on every call.
    """
    components = {"btc_momentum": 0.0, "spx_momentum": 0.0, "volatility": 0.0,
                  "weights": {"momentum": 0.6, "volatility": 0.4}}
    score = 50.0
    try:
        btc = _closes(engine.latest("BTCUSD", "1h", 120))
        spx = _closes(engine.latest("US500", "1h", 120))
        mom_btc = _momentum(btc, 24)
        mom_spx = _momentum(spx, 24)
        vol = _realized_vol(btc, 48) if len(btc) > 24 else 0.0
        vol_ref = 0.015  # typical 1h BTC bar volatility (synthetic baseline)
        components["btc_momentum"] = round(mom_btc, 5)
        components["spx_momentum"] = round(mom_spx, 5)
        components["volatility"] = round(vol, 6)

        momentum_part = _clamp(mom_btc * 100.0 * 2.5, -30.0, 30.0) \
            + _clamp(mom_spx * 100.0 * 2.0, -20.0, 20.0)
        volatility_part = -_clamp((vol / vol_ref - 1.0) * 40.0, -15.0, 35.0)
        score = _clamp(50.0 + momentum_part + volatility_part, 0.0, 100.0)
    except Exception:  # noqa: BLE001 — sentiment must never break a cycle
        score = 50.0

    out = {
        "score": int(round(score)),
        "label": _label(score),
        "components": components,
        "source": "proxy",
        "ts": now(),
    }
    with contextlib.suppress(Exception):
        engine.db.execute(
            "INSERT INTO sentiment_snapshots(id,ts,asset,score,source,detail) "
            "VALUES(?,?,?,?,?,?)",
            (new_id(), out["ts"], "GLOBAL", out["score"], "proxy",
             engine.db.j(components)),
        )
    return out


# ---------------------------------------------------------------- news
def _needle(symbol: str | None) -> str | None:
    """Search needle for a canonical symbol: BTCUSD -> BTC, AAPL -> AAPL."""
    if not symbol:
        return None
    s = str(symbol).upper()
    if len(s) > 6 and s.endswith("USD"):
        return s[:-3]
    return s


def news_sentiment(engine=None, symbol: str | None = None) -> list[dict]:
    """Bundled news scored by the lexicon: [{"title","sentiment","source","ts"}].

    When ``symbol`` is given only items whose title/summary mention the symbol
    (base currency / ticker) are returned.
    """
    needle = _needle(symbol)
    out: list[dict] = []
    for item in altdata.news():
        title = str(item.get("title") or "")
        summary = str(item.get("summary") or "")
        if needle and needle not in f"{title} {summary}".upper():
            continue
        out.append({
            "title": title,
            "sentiment": score_text(title),
            "source": item.get("source") or "news",
            "ts": item.get("ts") or "",
        })
    return out


# ---------------------------------------------------------------- combined
def combined(engine) -> dict:
    """Aggregate sentiment snapshot: fear & greed + news + per-asset scores."""
    fg = fear_greed(engine)
    news_rows = news_sentiment(engine)

    assets: dict[str, dict] = {}
    with contextlib.suppress(Exception):
        for info in engine.symbols()[:12]:
            sym = info["symbol"]
            rows = news_sentiment(engine, sym)
            mentions = [r["sentiment"] for r in rows if r["sentiment"] != 0.0]
            assets[sym] = {
                "score": round(sum(mentions) / len(mentions), 3) if mentions else 0.0,
                "mentions": len(rows),
            }

    return {
        "fear_greed": fg,
        "news": news_rows,
        "assets": assets,
        "generated_at": now(),
    }


def recent_snapshots(engine, limit: int = 50) -> list[dict]:
    """Latest persisted GLOBAL sentiment snapshots (for charts)."""
    rows = engine.db.query(
        "SELECT ts,score,source,detail FROM sentiment_snapshots "
        "ORDER BY ts DESC LIMIT ?", (max(1, int(limit)),))
    out = []
    for r in rows:
        out.append({"ts": r["ts"], "score": r["score"], "source": r["source"],
                    "detail": engine.db.pj(r["detail"], {})})
    return out


def news_window(engine, minutes: int = 15) -> bool:
    """True when a high-impact event is within ±minutes of now (automation)."""
    with contextlib.suppress(Exception):
        now_dt = datetime.now(timezone.utc)
        for ev in altdata.next_events(hours=2):
            at = altdata._parse_iso(ev.get("at") or "")
            if at is None or ev.get("impact") not in altdata._HIGH_IMPACT:
                continue
            if abs((at - now_dt).total_seconds()) <= minutes * 60:
                return True
    return False
