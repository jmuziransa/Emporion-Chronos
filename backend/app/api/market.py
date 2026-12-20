"""The market API (Plan §29.3, §35) — the terminal's read path:

- instruments: the registry's active list (§50.7 — one registry, every
  consumer; the watchlist reads exactly this)
- bars: the chart's OHLCV — from the hot store's bar cache first (the
  operational path), the record's Bar table for depth
- quotes: the last tick per symbol from the rings (§50.6 shapes, labeled)

No synthesized anything: what has no data says so (§35.3's honesty — a
chart without bars shows empty, it does not draw a guess)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.db import get_db
from ..core.hotstore import get_hotstore
from ..models.identity import User
from ..models.market import Bar, Instrument
from .deps import get_current_user, require_operator

router = APIRouter(prefix="/api/market", tags=["market"])

TIMEFRAMES = ("M1", "M5", "M15", "H1", "H4", "D1")


def _instrument(db: Session, symbol: str) -> Instrument:
    row = db.scalars(select(Instrument).where(
        Instrument.symbol == symbol, Instrument.delisted.is_(False))).first()
    if row is None:
        raise HTTPException(404, f"unknown instrument {symbol!r}")
    return row


def _bar_out(ts: str | datetime, open_: float, high: float, low: float,
             close: float, volume: float) -> dict[str, Any]:
    if isinstance(ts, str):
        try:
            dt = datetime.fromisoformat(ts)
        except ValueError:  # pragma: no cover - defensive
            dt = datetime.now(timezone.utc)
    else:
        dt = ts
    return {"time": int(dt.timestamp() * 1000), "open": open_, "high": high,
            "low": low, "close": close, "volume": volume}


@router.get("/instruments")
def list_instruments(user: User = Depends(get_current_user),
                     db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    rows = db.scalars(select(Instrument).where(
        Instrument.delisted.is_(False)).order_by(Instrument.symbol)).all()
    return [{"symbol": r.symbol, "kind": r.kind, "units_per_lot": r.units_per_lot,
             "lot_step": r.lot_step, "price_precision": r.price_precision,
             "quality_state": r.quality_state} for r in rows]


@router.get("/bars")
def get_bars(symbol: str, timeframe: str = "M1", limit: int = 300,
             user: User = Depends(get_current_user),
             db: Session = Depends(get_db)) -> dict[str, Any]:
    """The chart's bars: hot-store cache first (§50.2's operational path),
    the record's Bar rows for depth, both normalized to the chart's shape.
    An unknown timeframe is an error; a known one with no data returns an
    empty series with the symbol marked — never a fabricated candle."""
    if timeframe not in TIMEFRAMES:
        raise HTTPException(422, f"timeframe must be one of {TIMEFRAMES}")
    limit = max(1, min(limit, 2000))

    hot = get_hotstore().last_bars(symbol, timeframe, limit)
    source = "hot"
    if not hot:
        instrument = _instrument(db, symbol)
        rows = db.scalars(select(Bar).where(
            Bar.instrument_id == instrument.id, Bar.timeframe == timeframe)
            .order_by(Bar.bar_ts).limit(limit)).all()
        hot = [{"bar_ts": r.bar_ts, "open": r.open, "high": r.high, "low": r.low,
                "close": r.close, "volume": r.volume} for r in rows]
        source = "record"

    bars = [_bar_out(b.get("bar_ts"), float(b["open"]), float(b["high"]),
                     float(b["low"]), float(b["close"]), float(b.get("volume", 0.0)))
            for b in hot]
    return {"symbol": symbol, "timeframe": timeframe, "source": source,
            "count": len(bars), "bars": bars}


@router.get("/quotes")
def get_quotes(symbols: str, user: User = Depends(get_current_user)) -> list[dict[str, Any]]:
    """The last tick per symbol from the rings — the watchlist's prices and
    the ticket's reference. A symbol with no tick says none, it does not
    repeat a stale one (§50.5: staleness is a state, not a default)."""
    hot = get_hotstore()
    out = []
    for symbol in [s.strip() for s in symbols.split(",") if s.strip()][:50]:
        ticks = hot.last_ticks(symbol, 1)
        if not ticks:
            out.append({"symbol": symbol, "bid": None, "ask": None,
                        "mid": None, "stale": True})
            continue
        t = ticks[0]
        bid, ask, last = t.get("bid"), t.get("ask"), t.get("last")
        mid = (bid + ask) / 2.0 if bid is not None and ask is not None else last
        out.append({"symbol": symbol, "bid": bid, "ask": ask, "last": last,
                    "mid": mid, "ts_ms": t.get("ts_ms"), "stale": False})
    return out


@router.get("/feeds")
def list_feeds(user: User = Depends(get_current_user)) -> list[dict[str, Any]]:
    """The streaming sources' own account of themselves (§50): which feeds
    run, their state (live / degraded / stopped / error), tick counts, and
    the note the terminal renders verbatim — no feed ever pretends."""
    from ..feeds.registry import feed_status

    return feed_status()


class InstrumentProposal(BaseModel):
    """§50.7: a venue proposes an instrument with its metadata; the registry
    validates the shape before anything is ingested."""
    symbol: str = Field(min_length=2, max_length=32)
    venue: str = "paper"
    native_symbol: str | None = None
    kind: str = "forex"
    units_per_lot: float = Field(default=100_000.0, gt=0)
    lot_step: float = Field(default=0.01, gt=0)
    min_volume: float = Field(default=0.01, gt=0)
    max_volume: float = Field(default=100.0, gt=0)
    price_precision: int = Field(default=5, ge=0, le=8)
    session: dict | None = None


@router.post("/instruments", status_code=201)
def propose_instrument(body: InstrumentProposal,
                       user: User = Depends(require_operator),
                       db: Session = Depends(get_db)) -> dict[str, Any]:
    """Add an instrument to the registry (operator-only).

    A fresh install ships a small core set from the bootstrap; this is the
    door for everything else, and the door the registry's validation was
    written for. A proposal the registry rejects comes back with the reason
    (a symbol without a lot step is refused, never guessed at).
    """
    from ..data.registry import InstrumentRegistry
    from ..models.trading import Venue

    venue = db.scalars(select(Venue).where(Venue.slug == body.venue)).first()
    if venue is None:
        raise HTTPException(422, f"unknown venue {body.venue!r} — connect it first")
    registry = InstrumentRegistry(db)
    meta = body.model_dump(exclude={"symbol", "venue", "native_symbol"})
    row, problem = registry.propose(
        venue_id=venue.id, native_symbol=body.native_symbol or body.symbol,
        symbol=body.symbol, **meta)
    if row is None:
        raise HTTPException(422, detail={
            "rail": "registry", "reason": problem,
            "remedy": "the registry rejects a shape it cannot verify (§50.7)",
        })
    db.commit()
    return {"id": row.id, "symbol": row.symbol, "venue": body.venue,
            "native_symbol": row.native_symbol, "kind": row.kind,
            "lot_step": row.lot_step, "units_per_lot": row.units_per_lot}
