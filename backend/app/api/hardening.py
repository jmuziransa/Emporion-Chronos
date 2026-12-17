"""The hardening API (Plan §23.3, §56) — the live-trading ceremony, the
credential vault's HTTP face, and terminal token rotation.

Going live is a deliberate act (§23.3): the ceremony checklist must pass
before `live_permitted` flips, and the record of who answered what is on
the audit chain. Rotation is equally deliberate: a terminal token
rotates only from the owner's session, and the old token dies the moment
the new one is issued."""

from __future__ import annotations

import hashlib
import secrets as pysecrets
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..core.db import get_db
from ..core.vault import VaultError, get_vault
from ..models.hardening import CeremonyRecord
from ..models.identity import User
from ..models.trading import Account
from .deps import get_current_user
from .trading import _own_account

router = APIRouter(prefix="/api", tags=["hardening"])


# -- §23.3: the live-trading ceremony ------------------------------------------

class CeremonyRequest(BaseModel):
    """The checklist, as asked and answered. Every field must be true —
    a ceremony is not a click-through; a false answer fails it loudly."""
    attestations_reviewed: bool = False       # API/bots/copy states understood
    rails_reviewed: bool = False               # the seven rails' current settings
    kill_switch_tested: bool = False           # set AND released, on this account
    costs_understood: bool = False             # spreads, commissions, slippage
    live_consequences_acknowledged: bool = False  # real money, real losses


CEREMONY_KEYS = ("attestations_reviewed", "rails_reviewed", "kill_switch_tested",
                 "costs_understood", "live_consequences_acknowledged")


@router.post("/accounts/{account_id}/live-ceremony")
def live_ceremony(account_id: int, body: CeremonyRequest,
                  user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)) -> dict[str, Any]:
    """§23.3: pass the checklist, earn `live_permitted`. The account
    must already be attested (a live API account that was never attested
    is a contradiction), and the kill switch must have been exercised."""
    account = _own_account(db, user, account_id)

    answered = body.model_dump()
    missing = [k for k in CEREMONY_KEYS if not answered.get(k)]
    if missing:
        return {"passed": False, "missing": missing,
                "detail": "the ceremony is not a click-through — every item is answered"}

    if not account.api_enabled:
        return {"passed": False, "missing": ["attestations"],
                "detail": "attest the account's API trading before going live"}

    record = CeremonyRecord(account_id=account.id, user_id=user.id,
                            checklist=answered, passed=True)
    db.add(record)
    account.live_permitted = True
    db.commit()

    from ..engines.relay.audit import AuditChain
    from ..runtime import get_runtime

    get_runtime().relay(db).audit.append("ceremony", {
        "account_id": account.id, "user_id": user.id,
        "checklist": answered, "granted": "live_permitted",
    })
    db.commit()
    return {"passed": True, "account_id": account.id, "live_permitted": True,
            "note": "the environment can now be set to live — the ceremony is on the chain"}


# -- §56: the credential vault's HTTP face -------------------------------------

class CredentialsRequest(BaseModel):
    name: str                      # "matchtrader", "tradelocker", "bridge"...
    payload: dict                  # the credential fields, sealed on arrival


@router.post("/accounts/{account_id}/credentials", status_code=201)
def store_credentials(account_id: int, body: CredentialsRequest,
                      user: User = Depends(get_current_user),
                      db: Session = Depends(get_db)) -> dict[str, Any]:
    """Seal a venue credential for an account. The plaintext never
    touches the database — it arrives in the request and leaves sealed."""
    account = _own_account(db, user, account_id)
    try:
        vault = get_vault()
    except VaultError as exc:
        raise HTTPException(503, str(exc))
    from ..core.vault import CredentialVault

    CredentialVault(vault, db).store("account", account.id, body.name, body.payload)
    return {"account_id": account.id, "name": body.name, "sealed": True}


@router.get("/accounts/{account_id}/credentials")
def list_credentials(account_id: int, user: User = Depends(get_current_user),
                     db: Session = Depends(get_db)) -> dict[str, Any]:
    """Which credentials exist — names only, never payloads."""
    from ..models.hardening import SealedSecret

    account = _own_account(db, user, account_id)
    rows = db.query(SealedSecret).filter_by(scope="account", ref_id=account.id).all()
    return {"account_id": account.id,
            "names": [r.name for r in rows],
            "note": "payloads are sealed; only the venue station opens them"}


# -- §56: terminal token rotation ------------------------------------------------

@router.post("/fleet/terminals/{terminal_id}/rotate-token")
def rotate_terminal_token(terminal_id: int, user: User = Depends(get_current_user),
                          db: Session = Depends(get_db)) -> dict[str, Any]:
    """Rotate a terminal's bridge token: the new one is shown ONCE, the
    old one dies with this call. Rotation is cheap on purpose — the
    ceremony is for live money, not for a token swap."""
    from ..models.fleet import Machine, Terminal
    from .fleet import _hash_token

    terminal = db.get(Terminal, terminal_id)
    machine = db.get(Machine, terminal.machine_id) if terminal else None
    if terminal is None or machine is None or machine.owner_id != user.id:
        raise HTTPException(404, "terminal not found")

    token = pysecrets.token_urlsafe(32)
    terminal.token_hash = _hash_token(token)
    db.commit()
    return {"terminal_id": terminal.id, "token": token,
            "note": "the previous token is dead; paste the new one into the EA"}
