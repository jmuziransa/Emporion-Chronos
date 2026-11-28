"""Analytics + history router (Analyzer parity)."""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from ..database import Database
from ..deps import get_current_user, get_db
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
