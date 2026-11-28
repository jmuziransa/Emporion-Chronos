"""Alternative data — economic calendar, news, earnings, on-chain placeholders.

Loads the existing bundled datasets (``app/data/calendar.json`` and
``app/data/news.json``) and expands recurring entries into concrete upcoming
datetimes so automation rules and the UI can ask "what's coming up?".
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

_DATA_DIR = Path(__file__).resolve().parent.parent.parent / "data"

_WEEKDAYS = {"mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6}
_HIGH_IMPACT = {"high"}


def _load(name: str) -> list[dict]:
    """Load a bundled JSON dataset; any problem -> empty list (never raises)."""
    try:
        with open(_DATA_DIR / name, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except (OSError, ValueError):
        return []


def calendar() -> list[dict]:
    """Economic calendar entries as shipped in ``app/data/calendar.json``."""
    return _load("calendar.json")


def news() -> list[dict]:
    """News items as shipped in ``app/data/news.json``."""
    return _load("news.json")


def _parse_hhmm(text: str) -> tuple[int, int] | None:
    try:
        hh, mm = str(text).strip().split(":")
        h, m = int(hh), int(mm)
        if 0 <= h <= 23 and 0 <= m <= 59:
            return h, m
    except (ValueError, AttributeError):
        pass
    return None


def _parse_iso(text: str) -> datetime | None:
    try:
        dt = datetime.fromisoformat(str(text).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except (ValueError, TypeError):
        return None


def _expand_weekly(entry: dict, now: datetime, horizon: datetime) -> list[datetime]:
    """Concrete upcoming datetimes for a weekly recurring calendar entry."""
    wd = _WEEKDAYS.get(str(entry.get("day") or "").lower()[:3])
    hhmm = _parse_hhmm(entry.get("time") or "")
    if wd is None or hhmm is None:
        return []
    out: list[datetime] = []
    # scan day by day (capped) — cheap and obviously correct
    for offset in range(min(int((horizon - now).total_seconds() // 86400) + 2, 400)):
        day = now + timedelta(days=offset)
        if day.weekday() != wd:
            continue
        cand = day.replace(hour=hhmm[0], minute=hhmm[1], second=0,
                           microsecond=0)
        # include events that started up to 15 minutes ago (news-window logic)
        if now - timedelta(minutes=15) <= cand <= horizon:
            out.append(cand)
    return out


def next_events(hours: float = 24, now: datetime | None = None) -> list[dict]:
    """Upcoming events within ``hours`` — calendar + dated news, merged.

    Returns a time-sorted list of ``{"at": iso, "event": str, "impact": str,
    "source": "calendar"|"news", "currency": str|None}``.  Recurring weekly
    calendar entries are expanded into concrete UTC datetimes; entries without
    a derivable time (monthly samples, undated news) are skipped.
    """
    now = now or datetime.now(timezone.utc)
    horizon = now + timedelta(hours=max(0.0, float(hours)))
    events: list[dict] = []

    for entry in calendar():
        rec = str(entry.get("recurring") or "").lower()
        if rec == "weekly":
            for at in _expand_weekly(entry, now, horizon):
                events.append({
                    "at": at.isoformat(timespec="seconds"),
                    "event": entry.get("event") or "",
                    "impact": str(entry.get("impact") or "medium").lower(),
                    "source": "calendar",
                    "currency": entry.get("currency"),
                })
        elif entry.get("date"):
            at = _parse_iso(entry["date"])
            if at and now - timedelta(minutes=15) <= at <= horizon:
                events.append({
                    "at": at.isoformat(timespec="seconds"),
                    "event": entry.get("event") or "",
                    "impact": str(entry.get("impact") or "medium").lower(),
                    "source": "calendar",
                    "currency": entry.get("currency"),
                })

    for item in news():
        ts = item.get("ts")
        if not ts:
            continue  # undated sample news — not schedulable
        at = _parse_iso(ts)
        if at and now - timedelta(minutes=15) <= at <= horizon:
            events.append({
                "at": at.isoformat(timespec="seconds"),
                "event": item.get("title") or "",
                "impact": "medium",
                "source": "news",
                "currency": None,
            })

    events.sort(key=lambda e: e["at"])
    return events


def earnings(symbol: str | None = None) -> list[dict]:
    """Upcoming earnings/quarterly reports from the bundled calendar.

    The shipped sample calendar contains no earnings entries, so this returns
    an empty list until a real feed replaces ``calendar.json`` — documented
    placeholder, never raises.
    """
    keywords = ("earnings", "quarterly", "report")
    out = []
    for entry in calendar():
        text = str(entry.get("event") or "").lower()
        if any(k in text for k in keywords):
            if symbol and str(symbol).lower() not in text:
                continue
            out.append(dict(entry))
    return out


def on_chain() -> dict:
    """On-chain data placeholder — no provider wired during beta."""
    return {"available": False, "reason": "on-chain provider not configured"}
