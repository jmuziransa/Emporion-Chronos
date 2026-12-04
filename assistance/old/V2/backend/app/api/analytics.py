"""Analytics + history router (Analyzer parity + v3 journal/correlation)."""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from ..database import Database
from ..deps import get_current_user, get_db, get_engines
from ..services import analytics

router = APIRouter(tags=["analytics"])


@router.get("/analytics/overview")
async def overview(user: Annotated[dict, Depends(get_current_user)],
                   db: Annotated[Database, Depends(get_db)]):
    return analytics.portfolio_overview(db, user["id"])


@router.get("/analytics/equity-curve")
async def equity_curve(user: Annotated[dict, Depends(get_current_user)],
                       db: Annotated[Database, Depends(get_db)],
                       account_id: str | None = None, limit: int = 500):
    return {"points": analytics.equity_curve(db, user["id"], account_id, limit)}


@router.get("/history/deals")
async def history_deals(user: Annotated[dict, Depends(get_current_user)],
                        db: Annotated[Database, Depends(get_db)],
                        account_id: str | None = None,
                        limit: int = 200, offset: int = 0):
    return {"deals": analytics.history_deals(db, user["id"], account_id, limit, offset)}


# ── v3: trade journal, correlation, period reports (analytics engine) ────────

def _engine(request_engines):
    return getattr(request_engines, "analytics", None)


@router.get("/analytics/journal")
async def journal(user: Annotated[dict, Depends(get_current_user)],
                  engines=Depends(get_engines),
                  symbol: str | None = None, limit: int = 200):
    eng = _engine(engines)
    if eng is None:
        return {"ok": False, "error": "analytics engine not available", "items": []}
    items = eng.journal_entries(user_id=user["id"], symbol=symbol, limit=limit)
    return {"ok": True, "items": items, "total": len(items)}


class JournalPatch(BaseModel):
    notes: str | None = None
    tags: list[str] | None = None


@router.patch("/analytics/journal/{entry_id}")
async def journal_update(entry_id: str, body: JournalPatch,
                         user: Annotated[dict, Depends(get_current_user)],
                         engines=Depends(get_engines)):
    eng = _engine(engines)
    if eng is None:
        return {"ok": False, "error": "analytics engine not available"}
    out = eng.update_journal_entry(entry_id, notes=body.notes, tags=body.tags)
    return {"ok": bool(out), "entry": out}


@router.post("/analytics/journal/sync")
async def journal_sync(user: Annotated[dict, Depends(get_current_user)],
                       engines=Depends(get_engines)):
    """Rebuild the journal from closed deals (deals mirror -> journal_entries)."""
    eng = _engine(engines)
    if eng is None:
        return {"ok": False, "error": "analytics engine not available"}
    out = eng.sync_journal(user_id=user["id"])
    return {"ok": True, "sync": out}


@router.get("/analytics/correlation")
async def correlation(user: Annotated[dict, Depends(get_current_user)],
                      engines=Depends(get_engines)):
    eng = _engine(engines)
    if eng is None:
        return {"ok": False, "error": "analytics engine not available"}
    return {"ok": True, **eng.strategy_correlation(user_id=user["id"])}


@router.get("/analytics/reports")
async def reports(user: Annotated[dict, Depends(get_current_user)],
                  engines=Depends(get_engines), period: str = "daily"):
    if period not in ("daily", "weekly", "monthly"):
        period = "daily"
    eng = _engine(engines)
    if eng is None:
        return {"ok": False, "error": "analytics engine not available"}
    return {"ok": True, "period": period, **eng.period_report(user_id=user["id"], period=period)}


@router.get("/analytics/drawdown")
async def drawdown(user: Annotated[dict, Depends(get_current_user)],
                   engines=Depends(get_engines)):
    eng = _engine(engines)
    if eng is None:
        return {"ok": False, "error": "analytics engine not available", "points": []}
    return {"ok": True, "points": eng.drawdown_series(user_id=user["id"])}
