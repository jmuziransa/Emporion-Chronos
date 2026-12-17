"""The analysis engine (Plan §38) — the views beyond charts.

The discipline carried from the hardening layer: nothing is computed
client-side, every view states its data range (§27.2 coverage honesty),
and no view simulates what a venue does not provide. The screener reads
the record's own bars; the overview is a rhythm view (60-second refresh
stated on the page, not live-ticked); the correlation/seasonality/
volume-profile endpoints wrap the DuckDB federation over the immutable
Parquet archive — no new pipeline, only queries and rendering."""

from __future__ import annotations

import time
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models.market import Bar, Instrument

SCREENER_BUDGET_MS = 500.0   # Table 11: 500 ms on 200 symbols


def _bars_for(db: Session, instrument_id: int, timeframe: str,
              limit: int) -> list[Bar]:
    return list(db.scalars(select(Bar).where(
        Bar.instrument_id == instrument_id, Bar.timeframe == timeframe)
        .order_by(Bar.bar_ts.desc()).limit(limit)))


def _metrics(rows: list[Bar]) -> dict[str, Any] | None:
    """Rows arrive newest-first; the metrics are computed over them in
    chronological order. Nothing is fabricated: too few bars -> None."""
    if len(rows) < 3:
        return None
    closes = [r.close for r in reversed(rows)]      # oldest -> newest
    change_pct = (closes[-1] / closes[0] - 1.0) * 100.0
    rets = [(closes[i] / closes[i - 1] - 1.0) for i in range(1, len(closes))]
    mean = sum(rets) / len(rets)
    var = sum((r - mean) ** 2 for r in rets) / max(1, len(rets) - 1)
    volumes = [r.volume or 0.0 for r in reversed(rows)]
    avg_vol = sum(volumes) / len(volumes)
    return {
        "close": closes[-1],
        "change_pct": round(change_pct, 4),
        "volatility_pct": round(var ** 0.5 * 100, 4),
        "volume": volumes[-1],
        "volume_vs_avg": round(volumes[-1] / avg_vol, 3) if avg_vol > 0 else None,
    }


def screener(db: Session, timeframe: str = "M1", window: int = 50,
             limit_symbols: int = 500) -> dict[str, Any]:
    """§38's screener: change, volatility, volume-vs-average per symbol,
    from the record's own bars. The budget is 500 ms on 200 symbols —
    the engine reports its own elapsed time so the gate is measured, not
    assumed."""
    started = time.perf_counter()
    instruments = db.scalars(select(Instrument).where(
        Instrument.delisted.is_(False)).order_by(Instrument.symbol)
        .limit(limit_symbols)).all()

    rows_out = []
    sample_range = None
    for instrument in instruments:
        rows = _bars_for(db, instrument.id, timeframe, window)
        metrics = _metrics(rows)
        if metrics is None:
            rows_out.append({"symbol": instrument.symbol, "status": "insufficient history",
                             "bars": len(rows)})
            continue
        if sample_range is None and rows:
            sample_range = {
                "first": min(r.bar_ts.isoformat() for r in rows),
                "last": max(r.bar_ts.isoformat() for r in rows)}
        rows_out.append({"symbol": instrument.symbol, "status": "ok",
                         "bars": len(rows), **metrics})

    elapsed_ms = (time.perf_counter() - started) * 1000.0
    rows_out.sort(key=lambda r: (r.get("change_pct") is None,
                                  -(abs(r.get("change_pct", 0.0)) if r.get("change_pct") is not None else 0)))
    return {
        "timeframe": timeframe, "window": window,
        "symbols": len(rows_out),
        "elapsed_ms": round(elapsed_ms, 1),
        "budget_ms": SCREENER_BUDGET_MS,
        "within_budget": elapsed_ms < SCREENER_BUDGET_MS,
        "sample_range": sample_range,      # §27.2: the view states its range
        "rows": rows_out,
    }


def overview(db: Session, timeframe: str = "H1", window: int = 24) -> dict[str, Any]:
    """§38.3's market overview: per-symbol session change with the
    formula stated (last close vs window-open close, equal weight), a
    60-second refresh cadence (stated, not live-ticked), and — where the
    venue feeds pairs — a forex strength meter computed from the basket
    with ITS formula on the page, because a strength meter without its
    formula invites distrust."""
    started = time.perf_counter()
    instruments = db.scalars(select(Instrument).where(
        Instrument.delisted.is_(False)).order_by(Instrument.symbol)).all()

    tiles = []
    for instrument in instruments:
        rows = _bars_for(db, instrument.id, timeframe, window)
        if len(rows) < 2:
            tiles.append({"symbol": instrument.symbol, "status": "insufficient history"})
            continue
        closes = [r.close for r in reversed(rows)]
        tiles.append({"symbol": instrument.symbol, "status": "ok",
                     "change_pct": round((closes[-1] / closes[0] - 1.0) * 100.0, 4),
                     "close": closes[-1], "bars": len(rows)})

    strength = _strength_meter(tiles)
    return {
        "timeframe": timeframe, "window": window,
        "refresh_seconds": 60,           # §38.3: a rhythm view, stated
        "elapsed_ms": round((time.perf_counter() - started), 1) * 1000,
        "formula": "per-tile change = last close / window-open close - 1; "
                   "equal weight across symbols",
        "tiles": tiles,
        "strength_meter": strength,
    }


def _strength_meter(tiles: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Each currency's aggregate change against the basket, computed from
    the venue's own XXX/USD and USD/XXX pairs (§38.3's stated formula:
    equal-weight basket of the venue's liquid pairs)."""
    pairs = {}
    for tile in tiles:
        if tile.get("status") != "ok":
            continue
        symbol = tile["symbol"]
        change = tile["change_pct"]
        if len(symbol) == 6 and symbol[:3].isalpha() and symbol[3:].isalpha():
            pairs[symbol] = change

    currency_changes: dict[str, list[float]] = {}
    for symbol, change in pairs.items():
        base, quote = symbol[:3], symbol[3:]
        if quote == "USD":
            currency_changes.setdefault(base, []).append(change)
        elif base == "USD":
            currency_changes.setdefault(quote, []).append(-change)
    if not currency_changes:
        return None
    return {
        "formula": "equal-weight mean of the venue's USD pairs; USD-quoted "
                   "pairs inverted, so positive = the currency strengthened",
        "currencies": {c: round(sum(v) / len(v), 4)
                      for c, v in sorted(currency_changes.items())},
    }
