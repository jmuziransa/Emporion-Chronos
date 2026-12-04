"""Market tools — quotes, sentiments, economic calendar, news.

* quotes: live indices / commodities / FX / crypto + fear&greed, pulled from
  the self-hosted worldmonitor service when configured (EMPORION_MONITOR_API_URL)
  and falling back to the same keyless public sources worldmonitor itself uses
  (Yahoo Finance chart API, CoinGecko, alternative.me) — so the Market section
  works with or without the monitor stack running.
* sentiments: computed live from open positions across the platform
  (aggregate, anonymised long/short volume per symbol — no user data exposed)
* calendar + news: seed datasets shipped in app/data/*.json so the demo works
  offline; replace with a real provider feed in production (documented).
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx

from ..config import settings
from ..database import Database

_DATA = Path(__file__).resolve().parent.parent / "data"

_YAHOO_BASE = "https://query1.finance.yahoo.com/v8/finance/chart"

INDEX_SYMBOLS = {
    "^GSPC": "S&P 500", "^DJI": "Dow Jones", "^IXIC": "Nasdaq 100", "^VIX": "VIX",
    "^GDAXI": "DAX 40", "^FTSE": "FTSE 100", "^N225": "Nikkei 225",
}
COMMODITY_SYMBOLS = {
    "GC=F": "Gold", "SI=F": "Silver", "HG=F": "Copper",
    "CL=F": "WTI Crude Oil", "BZ=F": "Brent Oil", "NG=F": "Natural Gas",
}
FX_SYMBOLS = {
    "EURUSD=X": "EUR/USD", "GBPUSD=X": "GBP/USD", "USDJPY=X": "USD/JPY",
    "AUDUSD=X": "AUD/USD", "USDCAD=X": "USD/CAD", "USDCHF=X": "USD/CHF",
}
CRYPTO_IDS = {
    "bitcoin": "BTC", "ethereum": "ETH", "solana": "SOL", "ripple": "XRP",
    "binancecoin": "BNB", "cardano": "ADA", "dogecoin": "DOGE",
}

_cache: dict = {"at": 0.0, "data": None}


def _wm_base() -> str:
    return (settings.monitor_api_url or "").rstrip("/")


async def _wm_get(path: str, params: dict | None = None, timeout: float = 4.0):
    base = _wm_base()
    if not base:
        return None
    try:
        async with httpx.AsyncClient(timeout=timeout) as ac:
            resp = await ac.get(f"{base}{path}", params=params)
            if resp.status_code == 200:
                return resp.json()
    except (httpx.HTTPError, ValueError):
        pass
    return None


async def _yahoo_quote(symbol: str, client: httpx.AsyncClient) -> dict | None:
    try:
        resp = await client.get(f"{_YAHOO_BASE}/{symbol}",
                                params={"range": "1d", "interval": "5m"})
        if resp.status_code != 200:
            return None
        meta = resp.json()["chart"]["result"][0]["meta"]
        price = float(meta.get("regularMarketPrice") or 0)
        prev = float(meta.get("chartPreviousClose") or meta.get("previousClose") or 0)
        if price <= 0:
            return None
        change = price - prev if prev > 0 else 0.0
        return {"symbol": symbol, "name": meta.get("shortName", symbol),
                "price": round(price, 4),
                "change": round(change, 4),
                "change_pct": round(change / prev * 100.0, 2) if prev > 0 else 0.0}
    except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError):
        return None


async def _crypto_quotes() -> list[dict]:
    try:
        async with httpx.AsyncClient(timeout=6.0) as ac:
            resp = await ac.get(
                "https://api.coingecko.com/api/v3/simple/price",
                params={"ids": ",".join(CRYPTO_IDS),
                        "vs_currencies": "usd,usd_24h_change"})
            if resp.status_code != 200:
                return []
            data = resp.json()
    except (httpx.HTTPError, ValueError):
        return []
    out = []
    for cg_id, ticker in CRYPTO_IDS.items():
        d = data.get(cg_id) or {}
        if d.get("usd") is None:
            continue
        out.append({"symbol": ticker, "name": ticker, "price": round(float(d["usd"]), 2),
                    "change": round(float(d["usd"]) - float(d["usd"]) /
                                    (1 + float(d.get("usd_24h_change") or 0) / 100.0), 2),
                    "change_pct": round(float(d.get("usd_24h_change") or 0.0), 2)})
    return out


async def _fear_greed() -> dict | None:
    data = await _wm_get("/api/market/v1/get-fear-greed-index")
    if isinstance(data, dict) and data.get("value") is not None:
        return {"value": data.get("value"), "label": data.get("label", ""),
                "source": "worldmonitor"}
    try:
        async with httpx.AsyncClient(timeout=6.0) as ac:
            resp = await ac.get("https://api.alternative.me/fng/", params={"limit": 1})
            if resp.status_code == 200:
                entry = resp.json()["data"][0]
                return {"value": int(entry["value"]), "label": entry["value_classification"],
                        "source": "alternative.me"}
    except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError):
        pass
    return None


async def quotes() -> dict:
    """Live quotes: worldmonitor API when available, else keyless public sources.

    Both paths return the same shape the worldmonitor market endpoints use
    ({quotes: [{symbol, name, price, change, change_pct}]}), so the frontend
    Market section works identically either way.
    """
    now_ts = time.time()
    if _cache["data"] is not None and now_ts - _cache["at"] < settings.market_cache_sec:
        return _cache["data"]

    data: dict = {"as_of": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                  "source": "public", "indices": [], "commodities": [], "fx": [],
                  "crypto": [], "fear_greed": None}

    # ---- worldmonitor first (same endpoints the monitor dashboard uses) ----
    wm_market = await _wm_get("/api/market/v1/list-market-quotes",
                              params={"symbols": ",".join(INDEX_SYMBOLS)})
    wm_comm = await _wm_get("/api/market/v1/list-commodity-quotes")
    wm_crypto = await _wm_get("/api/market/v1/list-crypto-quotes")
    if wm_market or wm_comm or wm_crypto:
        data["source"] = "worldmonitor"
        for q in ((wm_market or {}).get("quotes") or []):
            data["indices"].append({"symbol": q.get("symbol"), "name": q.get("name", ""),
                                    "price": q.get("price"), "change": q.get("change"),
                                    "change_pct": None})
        for q in ((wm_comm or {}).get("quotes") or []):
            data["commodities"].append({"symbol": q.get("symbol"), "name": q.get("name", ""),
                                        "price": q.get("price"), "change": q.get("change"),
                                        "change_pct": None})
        for q in ((wm_crypto or {}).get("quotes") or []):
            data["crypto"].append({"symbol": q.get("symbol"), "name": q.get("name", ""),
                                   "price": q.get("price"), "change": q.get("change"),
                                   "change_pct": None})
        data["fear_greed"] = await _fear_greed()
        _cache.update(at=now_ts, data=data)
        return data

    # ---- direct fallback: Yahoo + CoinGecko (worldmonitor's own sources) ----
    async with httpx.AsyncClient(timeout=8.0,
                                 headers={"User-Agent": "Mozilla/5.0 EmporionChronos/2.0"}) as ac:
        for group, symbols in (("indices", INDEX_SYMBOLS), ("commodities", COMMODITY_SYMBOLS),
                               ("fx", FX_SYMBOLS)):
            for sym in symbols:
                q = await _yahoo_quote(sym, ac)
                if q:
                    q["name"] = symbols[sym]
                    data[group].append(q)
    data["crypto"] = await _crypto_quotes()
    data["fear_greed"] = await _fear_greed()
    _cache.update(at=now_ts, data=data)
    return data


def sentiments(db: Database) -> list[dict]:
    rows = db.query(
        "SELECT symbol, side, SUM(volume) AS vol FROM positions "
        "WHERE status='open' GROUP BY symbol, side"
    )
    agg: dict[str, dict[str, float]] = {}
    for r in rows:
        agg.setdefault(r["symbol"], {"buy": 0.0, "sell": 0.0})[r["side"]] = r["vol"] or 0.0
    out = []
    for symbol, v in sorted(agg.items(), key=lambda kv: -(kv[1]["buy"] + kv[1]["sell"])):
        total = v["buy"] + v["sell"]
        if total <= 0:
            continue
        out.append({
            "symbol": symbol,
            "long_pct": round(v["buy"] / total * 100.0, 1),
            "short_pct": round(v["sell"] / total * 100.0, 1),
            "long_volume": round(v["buy"], 2),
            "short_volume": round(v["sell"], 2),
        })
    return out


def calendar() -> list[dict]:
    """Economic calendar — SAMPLE seed data (edit app/data/calendar.json or
    wire a real provider).  Recurring weekly items are expanded for the next
    14 days so the view is never empty."""
    try:
        items = json.loads((_DATA / "calendar.json").read_text())
    except (OSError, ValueError):
        items = []
    out = []
    now = datetime.now(timezone.utc)
    for item in items:
        if item.get("recurring") == "weekly":
            target_weekday = {"Mon": 0, "Tue": 1, "Wed": 2, "Thu": 3, "Fri": 4}.get(
                item.get("day", "Thu"), 3)
            for i in range(14):
                day = now + timedelta(days=i)
                if day.weekday() == target_weekday:
                    out.append({**item, "date": day.strftime("%Y-%m-%d")})
        elif item.get("date"):
            out.append(item)
    out.sort(key=lambda x: x.get("date", ""))
    return out


def news() -> list[dict]:
    """Curated news — SAMPLE seed data; swap in a real feed in production."""
    try:
        return json.loads((_DATA / "news.json").read_text())
    except (OSError, ValueError):
        return []
