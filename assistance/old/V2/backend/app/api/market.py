"""Market router — quotes, sentiments, economic calendar, news."""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from ..database import Database
from ..deps import get_current_user, get_db, get_engines
from ..services import market

router = APIRouter(prefix="/market", tags=["market"])


@router.get("/quotes")
async def quotes(user: Annotated[dict, Depends(get_current_user)]):
    """Live indices/commodities/FX/crypto + fear&greed (worldmonitor-backed)."""
    return await market.quotes()


@router.get("/sentiments")
async def sentiments(user: Annotated[dict, Depends(get_current_user)],
                     db: Annotated[Database, Depends(get_db)]):
    return {"sentiments": market.sentiments(db), "source": "platform-open-positions"}


@router.get("/calendar")
async def calendar(user: Annotated[dict, Depends(get_current_user)]):
    return {"events": market.calendar(), "sample": True,
            "note": "seed dataset — replace app/data/calendar.json or wire a provider"}


@router.get("/news")
async def news(user: Annotated[dict, Depends(get_current_user)]):
    return {"items": market.news(), "sample": True,
            "note": "seed dataset — replace app/data/news.json or wire a provider"}


# ── v3 additions (data engine) — appended, existing endpoints untouched ──────
@router.get("/sentiment")
async def sentiment(user: Annotated[dict, Depends(get_current_user)],
                    engines=Depends(get_engines)):
    """Fear&greed + news sentiment + combined score (data engine)."""
    data = engines.data
    if data is None:
        return JSONResponse({"ok": False, "error": "engine not available"},
                            status_code=503)
    import inspect
    for name in ("combined", "combined_sentiment"):
        fn = getattr(data, name, None)
        if callable(fn):
            result = fn()
            if inspect.isawaitable(result):
                result = await result
            return result
    return JSONResponse({"ok": False, "error": "engine not available"},
                        status_code=503)


@router.get("/sentiment/history")
async def sentiment_history(user: Annotated[dict, Depends(get_current_user)],
                            db: Annotated[Database, Depends(get_db)],
                            limit: int = 50):
    """Recent sentiment snapshots (persisted by the data engine)."""
    limit = max(1, min(limit, 500))
    rows = db.query(
        "SELECT * FROM sentiment_snapshots ORDER BY ts DESC LIMIT ?", (limit,))
    out = []
    for r in rows:
        d = dict(r)
        d["detail"] = Database.pj(d.get("detail"), {})
        out.append(d)
    return {"ok": True, "snapshots": out, "total": len(out)}
