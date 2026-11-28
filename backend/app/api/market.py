"""Market router — quotes, sentiments, economic calendar, news."""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from ..database import Database
from ..deps import get_current_user, get_db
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
