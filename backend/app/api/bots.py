"""The bot pool API (Plan §14) — deployments CRUD, start/stop, the cycle
on demand, and the pool's live decisions on the bot's own stream topic."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.db import get_db
from ..engines.bots import BotPool
from ..models.bots import BotDeployment
from ..models.identity import User
from ..models.trading import Account
from ..runtime import get_runtime
from .deps import get_current_user

router = APIRouter(prefix="/api/bots", tags=["bots"])


class BotCreate(BaseModel):
    account_id: int
    name: str
    symbol: str
    timeframe: str = "M1"
    spec: dict = Field(default_factory=lambda: {"kind": "sma_cross", "fast": 3, "slow": 8, "qty": 0.1})
    interval_s: float = 5.0
    hft: bool = False


def _own_bot(db: Session, user: User, bot_id: int) -> BotDeployment:
    bot = db.get(BotDeployment, bot_id)
    if bot is None:
        raise HTTPException(404, "bot not found")
    account = db.get(Account, bot.account_id)
    if account is None or account.user_id != user.id:
        raise HTTPException(404, "bot not found")
    return bot


def _bot_out(db: Session, bot: BotDeployment) -> dict[str, Any]:
    account = db.get(Account, bot.account_id)
    return {
        "id": bot.id, "name": bot.name, "account_id": bot.account_id,
        "symbol": bot.symbol, "timeframe": bot.timeframe, "spec": bot.spec,
        "state": bot.state, "interval_s": bot.interval_s,
        "hft": bot.hft or bot.interval_s < 1.0,      # §14.4: the lane is visible
        "last_run_at": bot.last_run_at.isoformat() if bot.last_run_at else None,
        "last_target": bot.last_target,
        "attested": bool(account and account.bots_allowed and account.api_enabled),
    }


@router.post("", status_code=201)
def create_bot(body: BotCreate, user: User = Depends(get_current_user),
               db: Session = Depends(get_db)) -> dict[str, Any]:
    account = db.get(Account, body.account_id)
    if account is None or account.user_id != user.id:
        raise HTTPException(404, "account not found")
    if not account.bots_allowed or not account.api_enabled:
        raise HTTPException(422, "the account needs the bots and API attestations "
                                 "before a strategy runs on it (§44.2)")
    if body.spec.get("kind") not in ("sma_cross", "price_above"):
        raise HTTPException(422, f"unknown strategy kind {body.spec.get('kind')!r}")
    bot = BotDeployment(account_id=account.id, name=body.name, symbol=body.symbol,
                        timeframe=body.timeframe, spec=body.spec,
                        interval_s=body.interval_s, hft=body.hft)
    db.add(bot)
    db.commit()
    return _bot_out(db, bot)


@router.get("")
def list_bots(user: User = Depends(get_current_user),
              db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    account_ids = [a.id for a in db.scalars(
        select(Account).where(Account.user_id == user.id))]
    if not account_ids:
        return []
    rows = db.scalars(select(BotDeployment).where(
        BotDeployment.account_id.in_(account_ids))).all()
    return [_bot_out(db, b) for b in rows]


@router.post("/{bot_id}/stop")
def stop_bot(bot_id: int, user: User = Depends(get_current_user),
             db: Session = Depends(get_db)) -> dict[str, Any]:
    bot = _own_bot(db, user, bot_id)
    bot.state = "stopped"
    db.commit()
    return _bot_out(db, bot)


@router.post("/{bot_id}/start")
def start_bot(bot_id: int, user: User = Depends(get_current_user),
              db: Session = Depends(get_db)) -> dict[str, Any]:
    bot = _own_bot(db, user, bot_id)
    account = db.get(Account, bot.account_id)
    if not account.bots_allowed or not account.api_enabled:
        raise HTTPException(422, "re-attest bots + API on the account first (§44.2)")
    bot.state = "running"
    db.commit()
    return _bot_out(db, bot)


@router.post("/cycle")
def run_cycle(user: User = Depends(get_current_user),
              db: Session = Depends(get_db)) -> dict[str, Any]:
    """One pool cycle now — the same code the pool loops run (§14)."""
    return BotPool(get_runtime()).run_cycle(db)
