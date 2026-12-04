"""Accounts router — bind / list / sync / delete broker accounts."""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from ..database import Database
from ..deps import get_bus, get_brokers, get_current_user, get_db
from ..events import EventBus
from ..schemas import BindAccountIn, CertificateIn, ShareIn
from ..services import accounts as accounts_svc
from ..services.accounts import AccountError
from ..services import sharing as sharing_svc
from ..services.sharing import CertificateError, ShareError

router = APIRouter(prefix="/accounts", tags=["accounts"])


def _ensure_plan(user: dict, db: Database, kind: str) -> None:
    """Raise 402 when the user's plan cap for `kind` is reached.

    Reads the active subscription's plan limits directly (no hub needed);
    users without a subscription default to the free-tier caps.
    """
    from fastapi import HTTPException

    from ..engines.billing.service import PLAN_SPECS

    limits = PLAN_SPECS[0]["limits"]
    try:
        row = db.one(
            "SELECT p.limits AS limits FROM billing_subscriptions s "
            "JOIN billing_plans p ON p.id = s.plan_id "
            "WHERE s.user_id=? AND s.status='active' "
            "ORDER BY s.started_at DESC LIMIT 1", (user["id"],))
        if row:
            limits = db.pj(row["limits"], {}) or limits
    except Exception:  # noqa: BLE001 — no billing tables = no limits
        return
    cap = limits.get(f"max_{kind}")
    if cap is None:
        return
    table = {"accounts": "broker_accounts", "copiers": "copiers",
             "strategies": "strategies"}.get(kind)
    if table is None:
        return
    n = db.one(f"SELECT COUNT(*) AS n FROM {table} WHERE user_id=?",
               (user["id"],))["n"]
    if int(n) >= int(cap):
        raise HTTPException(402, f"plan limit reached: {kind} {n}/{cap}")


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
    _ensure_plan(user, db, "accounts")
    try:
        row = await accounts_svc.bind_account(db, bus, brokers, user["id"], body.platform,
                                              body.label, body.credentials, body.login_ref)
    except AccountError as exc:
        raise HTTPException(400, str(exc))
    return {"account": accounts_svc.serialize_account(row)}


@router.get("/shared/with-me")
async def shared_with_me(user: Annotated[dict, Depends(get_current_user)],
                         db: Annotated[Database, Depends(get_db)]):
    """Accounts other users shared with me (view or manage scope)."""
    return {"shared": sharing_svc.shared_with_me(db, user["id"])}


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


# ------------------------------------------------------------- sharing (v3.2)
@router.get("/{account_id}/shares")
async def list_shares(account_id: str,
                      user: Annotated[dict, Depends(get_current_user)],
                      db: Annotated[Database, Depends(get_db)]):
    try:
        return {"shares": sharing_svc.list_for_account(db, user["id"], account_id)}
    except ShareError as exc:
        raise HTTPException(exc.status, str(exc))


@router.post("/{account_id}/shares", status_code=201)
async def grant_share(account_id: str, body: ShareIn,
                      user: Annotated[dict, Depends(get_current_user)],
                      db: Annotated[Database, Depends(get_db)],
                      bus: Annotated[EventBus, Depends(get_bus)]):
    """Grant another user scoped access to this account (no credentials shared)."""
    try:
        return {"share": sharing_svc.grant(db, bus, user["id"], account_id,
                                           body.grantee_user_id, body.scope)}
    except ShareError as exc:
        raise HTTPException(exc.status, str(exc))


@router.delete("/{account_id}/shares/{share_id}")
async def revoke_share(account_id: str, share_id: str,
                       user: Annotated[dict, Depends(get_current_user)],
                       db: Annotated[Database, Depends(get_db)],
                       bus: Annotated[EventBus, Depends(get_bus)]):
    if not sharing_svc.revoke(db, bus, user["id"], share_id):
        raise HTTPException(404, "share not found")
    return {"revoked": True}


# -------------------------------------------------- performance certificates
@router.post("/{account_id}/certificate", status_code=201)
async def issue_certificate(account_id: str, body: CertificateIn,
                            user: Annotated[dict, Depends(get_current_user)],
                            db: Annotated[Database, Depends(get_db)],
                            bus: Annotated[EventBus, Depends(get_bus)]):
    """Freeze an analytics snapshot into a public, revocable certificate token."""
    try:
        return sharing_svc.issue_certificate(db, bus, user["id"], account_id,
                                             body.metrics)
    except CertificateError as exc:
        raise HTTPException(exc.status, str(exc))
