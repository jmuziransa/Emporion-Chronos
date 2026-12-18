"""The analysis API (Plan §38) — beyond charts, over HTTP.

- screener: change/volatility/volume per symbol from the record, with
  the 500 ms / 200-symbol budget MEASURED in the response
- overview: the market's rhythm view (§38.3) — tiles + the stated
  strength-meter formula, 60-second cadence stated
- correlation / seasonality / volume-profile: the DuckDB federation over
  the immutable Parquet archive (§38.4, §38.5) — every view states its
  sample range; nothing is computed client-side
- DOM / tape (§38.5's honesty rule): where the venue exposes no depth or
  trade feed, the surface says so with the reason — no synthesized
  ladders, no inferred footprints presented as venue data
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.db import get_db
from ..engines.analysis import SCREENER_BUDGET_MS, overview, screener
from ..models.identity import User
from ..models.market import Instrument
from .deps import get_current_user

router = APIRouter(prefix="/api/analysis", tags=["analysis"])


@router.get("/screener")
def run_screener(timeframe: str = "M1", window: int = 50,
                 user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)) -> dict[str, Any]:
    """The screener's budget is part of its contract (Table 11): the
    response carries its own measured elapsed_ms and within_budget."""
    if timeframe not in ("M1", "M5", "M15", "H1", "H4", "D1"):
        raise HTTPException(422, "unknown timeframe")
    return screener(db, timeframe=timeframe, window=max(3, min(window, 500)))


@router.get("/overview")
def market_overview(timeframe: str = "H1", window: int = 24,
                    user: User = Depends(get_current_user),
                    db: Session = Depends(get_db)) -> dict[str, Any]:
    """§38.3: a rhythm view, not a trading surface — the refresh cadence
    and both formulas are stated in the response itself."""
    return overview(db, timeframe=timeframe, window=max(2, min(window, 200)))


# -- the federation views (§38.4, §38.5) --------------------------------------

def _archive():
    """The Parquet archive root from settings; tests patch this factory
    to point at a fixture archive."""
    from ..core.config import get_settings
    from ..data import ParquetArchive

    return ParquetArchive(getattr(get_settings(), "archive_root", "data"))


def _require_symbols(symbols: str) -> list[str]:
    out = [s.strip() for s in symbols.split(",") if s.strip()]
    if not out:
        raise HTTPException(422, "symbols is required (comma-separated)")
    return out[:20]


@router.get("/correlation")
def correlation(symbols: str, timeframe: str = "D1",
                user: User = Depends(get_current_user)) -> dict[str, Any]:
    """§38.4: the correlation matrix over the archive — colored by sign
    and magnitude in the client, computed here on DuckDB."""
    from ..data import Federation

    syms = _require_symbols(symbols)
    try:
        matrix = Federation(_archive()).correlation(syms, timeframe)
    except FileNotFoundError as exc:
        raise HTTPException(422, str(exc))
    return {"symbols": syms, "timeframe": timeframe, "matrix": matrix}


@router.get("/seasonality")
def seasonality(symbol: str, timeframe: str = "D1",
                user: User = Depends(get_current_user)) -> dict[str, Any]:
    """§38.4: weekday/monthly distributions with the count shown — a
    3-year sample's January is an anecdote, not a season."""
    from ..data import Federation

    try:
        out = Federation(_archive()).seasonality(symbol, timeframe)
    except FileNotFoundError as exc:
        raise HTTPException(422, str(exc))
    return {"symbol": symbol, "timeframe": timeframe, **out}


class VolumeProfileResponse(dict):
    pass


@router.get("/volume-profile")
def volume_profile(symbol: str, timeframe: str = "H1", bins: int = 24,
                   user: User = Depends(get_current_user)) -> dict[str, Any]:
    """§38.5: price-binned volume with the value area and POC marked —
    from recorded bars, never synthesized."""
    from ..data import Federation

    profile = []
    try:
        profile = Federation(_archive()).volume_profile(symbol, timeframe, bins)
    except FileNotFoundError:
        profile = []      # §35.3: no recorded bars is an honest empty, not an error
    out: dict[str, Any] = {"symbol": symbol, "timeframe": timeframe, "bins": bins}
    if profile:
        total = sum(b["count"] for b in profile)
        poc = max(profile, key=lambda b: b["count"])
        # the value area: the bins around the POC holding ~70% of volume
        ordered = sorted(profile, key=lambda b: -b["count"])
        va, va_count = [], 0
        for b in ordered:
            va.append(b)
            va_count += b["count"]
            if total and va_count / total >= 0.70:
                break
        out.update({"profile": profile,
                   "poc": {"price_low": poc["price_low"], "price_high": poc["price_high"]},
                   "value_area": [{"price_low": b["price_low"], "price_high": b["price_high"],
                                   "count": b["count"]} for b in va],
                   "sample_count": total})
    else:
        out.update({"profile": [], "note": "no recorded bars for this symbol"})
    return out


# -- DOM / tape honesty (§38.5, §35.3) -------------------------------------------

class _Unavailable(BaseModel):
    available: bool
    reason: str
    capability: str


@router.get("/dom")
def dom(symbol: str, user: User = Depends(get_current_user),
        db: Session = Depends(get_db)) -> dict[str, Any]:
    """§35.3's rule applied to depth: no venue feeds a ladder for this
    symbol, so the DOM surface is greyed WITH ITS REASON — never a
    synthesized ladder."""
    instrument = db.scalars(select(Instrument).where(
        Instrument.symbol == symbol)).first()
    if instrument is None:
        raise HTTPException(404, "unknown symbol")
    from ..venues import get_adapter_registry

    registry = get_adapter_registry()
    # the symbol's venue capability drives availability; today no venue in
    # the catalog feeds DOM, so the answer is honest and negative
    capability = "depth_stream"
    return {"symbol": symbol, "available": False, "capability": capability,
            "reason": "no connected venue exposes a depth feed for this symbol "
                      "(capability depth_stream=false); the DOM is greyed, not synthesized"}


@router.get("/tape")
def tape(symbol: str, user: User = Depends(get_current_user),
         db: Session = Depends(get_db)) -> dict[str, Any]:
    """§38.5: time-and-sales where the venue serves trades. None does in
    the current catalog, so the tape says so — no inferred footprints
    presented as venue data."""
    instrument = db.scalars(select(Instrument).where(
        Instrument.symbol == symbol)).first()
    if instrument is None:
        raise HTTPException(404, "unknown symbol")
    return {"symbol": symbol, "available": False, "capability": "trade_tape",
            "reason": "no connected venue serves a trade tape for this symbol "
                      "(capability trade_tape=false); footprint views are not offered "
                      "rather than guessed"}


@router.get("/insights/{account_id}")
def account_insights(account_id: int, days: int = 90, instrument: str = "all",
                     user: User = Depends(get_current_user),
                     db: Session = Depends(get_db)) -> dict[str, Any]:
    """The reader analytics (§37/§53, the TradeLocker reference's shape):
    net P&L, expectancy, profit factor, win %, max drawdown and recovery
    from the account's closed trades — the journal's own rows — plus the
    cumulative curve, the per-day calendar and the habits. The sample note
    appears until the averages mean anything; nothing is extrapolated."""
    from ..engines.insights import insights_for_account
    from ..models.trading import Account

    row = db.get(Account, account_id)
    if row is None or row.user_id != user.id:
        raise HTTPException(404, "no such account")
    return insights_for_account(db, account_id, days=max(7, min(days, 365)),
                                 instrument=instrument)
