"""The hardening API (Plan §23.3, §56) — the live-trading ceremony, the
credential vault's HTTP face, and terminal token rotation.

**Going live is a withdrawal, not a checkbox.** §23.3 is explicit about what
"enable live trading" requires: fresh step-up 2FA (not remembered), a typed
confirmation phrase, a signed acknowledgment naming the risks, and a 24-hour
cooling delay before the first live order. The authorization is per user, per
venue, and it *decays* after 180 days of inactivity.

What this module used to do was accept five booleans and set
`live_permitted = True` in the same request. That is a click-through, and it
made the platform's most consequential state change its cheapest. Now:

    POST /accounts/{id}/live-ceremony          request: checklist + phrase + TOTP
    POST /accounts/{id}/live-ceremony/confirm  after the cooling delay + a fresh TOTP
    GET  /accounts/{id}/live-ceremony          where the request stands and why

The record of who answered what, when, and with which factor is on the
tamper-evident audit chain (§23.4) and in `ceremony_records`.

Rotation is equally deliberate: a terminal token rotates only from the owner's
session, and the old token dies the moment the new one is issued.
"""

from __future__ import annotations

import logging
import secrets as pysecrets
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core import totp
from ..core.config import get_settings
from ..core.db import get_db
from ..core.vault import VaultError, get_vault
from ..models.hardening import CeremonyRecord
from ..models.identity import User, utcnow
from .deps import get_current_user
from .trading import _own_account

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["hardening"])


# -- §23.3: the live-trading ceremony ------------------------------------------

class CeremonyRequest(BaseModel):
    """The checklist, as asked and answered. Every field must be true — a
    ceremony is not a click-through; a false answer fails it loudly.

    `phrase` is typed by hand: the expected words are the account's own label,
    which the UI shows and the user must copy deliberately. `totp_code` is the
    step-up factor; it is required whenever the user has enrolled (§23.1).
    """
    attestations_reviewed: bool = False       # API/bots/copy states understood
    rails_reviewed: bool = False               # the seven rails' current settings
    kill_switch_tested: bool = False           # set AND released, on this account
    costs_understood: bool = False             # spreads, commissions, slippage
    live_consequences_acknowledged: bool = False  # real money, real losses
    phrase: str = ""
    totp_code: str | None = None


class CeremonyConfirm(BaseModel):
    totp_code: str | None = None


CEREMONY_KEYS = ("attestations_reviewed", "rails_reviewed", "kill_switch_tested",
                 "costs_understood", "live_consequences_acknowledged")


def expected_phrase(account) -> str:
    """The words the user must type. Derived from the account, so it cannot be
    pasted from a generic dialog without reading it."""
    label = " ".join(str(account.label or "account").split()).upper()
    return f"TRADE LIVE {label}"


def _latest(db: Session, account_id: int, *, passed: bool | None = None) -> CeremonyRecord | None:
    stmt = select(CeremonyRecord).where(CeremonyRecord.account_id == account_id)
    if passed is not None:
        stmt = stmt.where(CeremonyRecord.passed.is_(passed))
    return db.scalars(stmt.order_by(CeremonyRecord.id.desc())).first()


def _aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)


def decay_live_authorization(db: Session, account) -> None:
    """§23.3: a live authorization decays after 180 days and must be renewed.

    Called on every account read, so a `live_permitted=True` that was granted
    long ago cannot quietly outlive its ceremony.
    """
    if not account.live_permitted:
        return
    settings = get_settings()
    record = _latest(db, account.id, passed=True)
    granted = _aware(record.ts) if record is not None else None
    if granted is None:
        return
    if datetime.now(timezone.utc) - granted <= timedelta(days=settings.live_authorization_valid_days):
        return
    account.live_permitted = False
    db.commit()
    from ..engines.relay.audit import AuditChain

    AuditChain(db).append("ceremony", {
        "account_id": account.id, "event": "expired",
        "granted_at": granted.isoformat(),
        "valid_days": settings.live_authorization_valid_days,
    })
    db.commit()
    logger.info("live authorization for account %s expired after %s days",
                account.id, settings.live_authorization_valid_days)


@router.post("/accounts/{account_id}/live-ceremony")
def live_ceremony(account_id: int, body: CeremonyRequest,
                  user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)) -> dict[str, Any]:
    """§23.3, step one: request live authorization.

    Nothing is granted here. A complete request writes a *pending* ceremony
    record and tells the user when the cooling delay ends and what confirm will
    require. With the cooling delay configured to zero (tests, a rehearsal
    box), the request grants immediately — the same code path, no shortcut.
    """
    settings = get_settings()
    account = _own_account(db, user, account_id)

    if not settings.live_ceremony_enabled:
        raise HTTPException(403, detail={
            "rail": "ceremony",
            "reason": "the live ceremony is disabled in this deployment",
            "remedy": "set EMPORION_LIVE_CEREMONY_ENABLED=true (the plan's default)",
        })

    answered = body.model_dump(exclude={"phrase", "totp_code"})
    missing = [k for k in CEREMONY_KEYS if not answered.get(k)]
    if missing:
        return {"passed": False, "granted": False, "missing": missing,
                "detail": "the ceremony is not a click-through — every item is answered"}

    if not account.api_enabled:
        return {"passed": False, "granted": False, "missing": ["attestations"],
                "detail": "attest the account's API trading before going live"}

    # the typed phrase (§23.3): deliberately transcribed, not clicked
    if " ".join(body.phrase.split()).upper() != expected_phrase(account):
        return {"passed": False, "granted": False, "missing": ["phrase"],
                "expected_phrase": expected_phrase(account),
                "detail": "type the phrase exactly — the ceremony is a deliberate act"}

    # step-up 2FA (§23.1/§23.3): required whenever the user has enrolled
    totp_verified = False
    if user.totp_secret:
        if not body.totp_code:
            return {"passed": False, "granted": False, "missing": ["totp_code"],
                    "detail": "this account has 2FA enrolled — the ceremony requires a code"}
        if not totp.verify(user.totp_secret, body.totp_code):
            return {"passed": False, "granted": False, "missing": ["totp_code"],
                    "detail": "that code is not valid (the window is ±30 seconds)"}
        totp_verified = True
    elif settings.live_ceremony_enabled and not settings.allow_first_user_operator:
        # a deployment that requires 2FA for live money says so explicitly
        raise HTTPException(403, detail={
            "rail": "ceremony",
            "reason": "this deployment requires 2FA before live trading",
            "remedy": "enroll an authenticator at /api/auth/totp/enroll",
        })

    now = utcnow()
    record = CeremonyRecord(
        account_id=account.id, user_id=user.id,
        checklist={**answered, "phrase_ok": True, "totp_verified": totp_verified,
                   "requested_at": now.isoformat(),
                   "cooling_s": settings.live_ceremony_cooling_s},
        passed=False)
    db.add(record)
    db.commit()

    from ..engines.relay.audit import AuditChain

    AuditChain(db).append("ceremony", {
        "account_id": account.id, "user_id": user.id, "event": "requested",
        "checklist": answered, "totp_verified": totp_verified,
        "cooling_s": settings.live_ceremony_cooling_s,
    })
    db.commit()

    if settings.live_ceremony_cooling_s <= 0:
        return _grant(db, account, user, record, note="cooling delay is zero in this deployment")

    grants_at = now + timedelta(seconds=settings.live_ceremony_cooling_s)
    return {"passed": False, "granted": False, "pending": True,
            "ceremony_id": record.id,
            "grants_at": grants_at.isoformat(),
            "cooling_s": settings.live_ceremony_cooling_s,
            "detail": ("the request is recorded. The cooling delay exists so nobody goes "
                       "live in the minute they decided to — confirm after it elapses.")}


@router.post("/accounts/{account_id}/live-ceremony/confirm")
def confirm_live_ceremony(account_id: int, body: CeremonyConfirm,
                          user: User = Depends(get_current_user),
                          db: Session = Depends(get_db)) -> dict[str, Any]:
    """§23.3, step two: after the cooling delay, with a fresh code."""
    settings = get_settings()
    account = _own_account(db, user, account_id)

    record = _latest(db, account.id, passed=False)
    if record is None:
        raise HTTPException(409, detail={
            "rail": "ceremony",
            "reason": "no ceremony request is pending for this account",
            "remedy": "POST the ceremony checklist first",
        })
    checklist = dict(record.checklist or {})
    if not checklist.get("phrase_ok"):
        raise HTTPException(409, detail={
            "rail": "ceremony",
            "reason": "the pending request never passed the phrase check",
            "remedy": "start the ceremony again",
        })
    requested_at = _aware(datetime.fromisoformat(checklist["requested_at"])) \
        if checklist.get("requested_at") else _aware(record.ts)
    cooling = int(checklist.get("cooling_s") or settings.live_ceremony_cooling_s)
    elapsed = (datetime.now(timezone.utc) - requested_at).total_seconds()
    if elapsed < cooling:
        raise HTTPException(425, detail={
            "rail": "ceremony",
            "reason": f"the cooling delay has {(cooling - elapsed) / 3600:.1f} h left",
            "remedy": "wait it out — the delay is the ceremony's point (§23.3)",
            "grants_at": (requested_at + timedelta(seconds=cooling)).isoformat(),
        })

    if user.totp_secret:
        if not body.totp_code or not totp.verify(user.totp_secret, body.totp_code):
            raise HTTPException(403, detail={
                "rail": "ceremony",
                "reason": "a fresh 2FA code is required to complete the ceremony",
                "remedy": "enter the current code from your authenticator",
            })

    return _grant(db, account, user, record, note="cooling delay elapsed")


def _grant(db: Session, account, user: User, record: CeremonyRecord,
           *, note: str) -> dict[str, Any]:
    record.passed = True
    record.ts = utcnow()
    account.live_permitted = True
    db.commit()

    from ..engines.relay.audit import AuditChain

    AuditChain(db).append("ceremony", {
        "account_id": account.id, "user_id": user.id,
        "checklist": record.checklist, "granted": "live_permitted",
        "note": note,
    })
    db.commit()
    settings = get_settings()
    expires = utcnow() + timedelta(days=settings.live_authorization_valid_days)
    return {"passed": True, "granted": True, "account_id": account.id,
            "live_permitted": True, "ceremony_id": record.id,
            "expires_at": expires.isoformat(),
            "note": ("the environment can now be set to live — the ceremony is on the "
                     f"chain. It expires {settings.live_authorization_valid_days} days "
                     "from now unless renewed (§23.3).")}


@router.get("/accounts/{account_id}/live-ceremony")
def ceremony_state(account_id: int, user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)) -> dict[str, Any]:
    """Where the ceremony stands, and what the next step needs."""
    account = _own_account(db, user, account_id)
    decay_live_authorization(db, account)
    settings = get_settings()
    pending = _latest(db, account.id, passed=False)
    granted = _latest(db, account.id, passed=True)
    checklist = dict(pending.checklist or {}) if pending is not None else {}
    requested_at = (_aware(datetime.fromisoformat(checklist["requested_at"]))
                    if checklist.get("requested_at") else None)
    grants_at = (requested_at + timedelta(seconds=int(
        checklist.get("cooling_s") or settings.live_ceremony_cooling_s))
        if requested_at else None)
    return {
        "account_id": account.id,
        "live_permitted": account.live_permitted,
        "live_ceremony_enabled": settings.live_ceremony_enabled,
        "cooling_s": settings.live_ceremony_cooling_s,
        "expected_phrase": expected_phrase(account),
        "totp_required": bool(user.totp_secret),
        "pending": None if pending is None else {
            "ceremony_id": pending.id,
            "requested_at": requested_at.isoformat() if requested_at else None,
            "grants_at": grants_at.isoformat() if grants_at else None,
            "ready": bool(grants_at and datetime.now(timezone.utc) >= grants_at),
        },
        "granted_at": granted.ts.isoformat() if granted is not None else None,
        "expires_at": (granted.ts + timedelta(days=settings.live_authorization_valid_days)
                       ).isoformat() if granted is not None else None,
    }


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
        raise HTTPException(503, detail={
            "rail": "vault",
            "reason": str(exc),
            "remedy": "set EMPORION_VAULT_KEY to a Fernet key "
                      "(python -c 'from app.core.vault import Vault; "
                      "print(Vault.generate_key())')",
        })
    from ..core.vault import CredentialVault

    CredentialVault(vault, db).store("account", account.id, body.name, body.payload)
    # a credential change drops the cached adapter (§45.1's two-step)
    from ..runtime import get_runtime

    get_runtime().drop_adapter(account.id)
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
            "note": "payloads are sealed; the runtime opens them at connect time (§45.1)"}


@router.delete("/accounts/{account_id}/credentials/{name}", status_code=204)
def delete_credentials(account_id: int, name: str,
                       user: User = Depends(get_current_user),
                       db: Session = Depends(get_db)) -> None:
    """Revoke a sealed credential: the row goes, the cached adapter drops."""
    from ..models.hardening import SealedSecret

    account = _own_account(db, user, account_id)
    row = db.query(SealedSecret).filter_by(scope="account", ref_id=account.id,
                                           name=name).one_or_none()
    if row is None:
        raise HTTPException(404, "credential not found")
    db.delete(row)
    db.commit()
    from ..runtime import get_runtime

    get_runtime().drop_adapter(account.id)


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
