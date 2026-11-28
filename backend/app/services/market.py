"""Market tools — sentiments, economic calendar, news.

* sentiments: computed live from open positions across the platform
  (aggregate, anonymised long/short volume per symbol — no user data exposed)
* calendar + news: seed datasets shipped in app/data/*.json so the demo works
  offline; replace with a real provider feed in production (documented).
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from ..database import Database

_DATA = Path(__file__).resolve().parent.parent / "data"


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
