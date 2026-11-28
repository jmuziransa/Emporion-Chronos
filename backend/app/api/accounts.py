"""Accounts router — bind / list / sync / delete broker accounts."""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from ..database import Database
from ..deps import get_bus, get_brokers, get_current_user, get_db
from ..events import EventBus
from ..schemas import BindAccountIn
from ..services import accounts as accounts_svc
from ..services.accounts import AccountError

router = APIRouter(prefix="/accounts", tags=["accounts"])


@router.get("")
async def list_accounts(user: Annotated[dict, Depends(get_current_user)],
                        db: Annotated[Database, Depends(get_db)]):
    return {"accounts": accounts_svc.list_accounts(db, user["id"])}


@router.post("", status_code=201)
async def bind_account(body: BindAccountIn,
                       user: Annotated[dict, Depends(get_current_user)],
                       db: Annotated[Database, Depends(get_db)],
                       bus: Annotated[EventBus, Depends(get_bus)],
                       brokers: Annotated[dict, Depends(get_brokers)]):
    try:
        row = await accounts_svc.bind_account(db, bus, brokers, user["id"], body.platform,
                                              body.label, body.credentials, body.login_ref)
    except AccountError as exc:
        raise HTTPException(400, str(exc))
    return {"account": accounts_svc.serialize_account(row)}


@router.get("/{account_id}")
async def get_account(account_id: str,
                      user: Annotated[dict, Depends(get_current_user)],
                      db: Annotated[Database, Depends(get_db)]):
    row = accounts_svc.get_account(db, user["id"], account_id)
    if not row:
        raise HTTPException(404, "account not found")
    return {"account": accounts_svc.serialize_account(row)}


@router.post("/{account_id}/sync")
async def sync_account(account_id: str,
                       user: Annotated[dict, Depends(get_current_user)],
                       db: Annotated[Database, Depends(get_db)],
                       bus: Annotated[EventBus, Depends(get_bus)],
                       brokers: Annotated[dict, Depends(get_brokers)]):
    try:
        result = await accounts_svc.sync_account(db, bus, brokers, user["id"], account_id)
    except AccountError as exc:
        raise HTTPException(404 if "not found" in str(exc) else 400, str(exc))
    return result


@router.delete("/{account_id}")
async def delete_account(account_id: str,
                         user: Annotated[dict, Depends(get_current_user)],
                         db: Annotated[Database, Depends(get_db)],
                         bus: Annotated[EventBus, Depends(get_bus)],
                         brokers: Annotated[dict, Depends(get_brokers)]):
    try:
        ok = accounts_svc.delete_account(db, bus, brokers, user["id"], account_id)
    except AccountError as exc:
        raise HTTPException(400, str(exc))
    if not ok:
        raise HTTPException(404, "account not found")
    return {"deleted": True}
