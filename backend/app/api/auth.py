"""Auth — sign-up, login, sessions, and the second factor (Plan §23.1).

Things that were missing and are here now:

- **Sessions are rows.** A token carries a `jti`, login writes an
  `AuthSession`, and `deps.get_current_user` refuses a token whose session was
  revoked. Before this, a bearer token could not be revoked at all for its
  full 24-hour life — a stolen laptop stayed logged in.
- **The second factor exists.** `POST /totp/enroll` issues a secret and an
  `otpauth://` URI, `POST /totp/verify` proves the user can compute a code
  before the secret is stored, `POST /totp/disable` removes it (with a code),
  and login demands a code once enrolled. §23.3's ceremony requires the same
  factor, so the two share one implementation (`core/totp.py`).
- **The first user owns the box.** A self-hosted deploy needs an operator to
  flip a platform-wide kill switch or add instruments; `is_operator` was a
  column nothing ever set. The first signup gets it (configurable off).
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core import totp
from ..core.config import get_settings
from ..core.db import get_db
from ..core.ratelimit import client_key, get_auth_limiter
from ..core.security import (create_access_token, hash_password, new_jti,
                             verify_and_update_password)
from ..models.identity import AuthSession, User, utcnow
from .deps import get_current_user

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/auth", tags=["auth"])


class SignUpRequest(BaseModel):
    email: EmailStr
    # no upper bound for bcrypt itself (`bcrypt_sha256` pre-hashes), but a
    # request body is not a place to accept a megabyte of "password"
    password: str = Field(min_length=8, max_length=512)
    display_name: str | None = None


class LoginRequest(BaseModel):
    email: EmailStr
    password: str
    totp_code: str | None = None
    device: str = "web"


def _start_session(db: Session, user: User, device: str) -> dict:
    """Mint a token and its session row — one motion, so every token is
    revocable from the second it exists."""
    jti = new_jti()
    token = create_access_token(user.id, device=device, jti=jti)
    db.add(AuthSession(user_id=user.id, device=device, token_jti=jti))
    db.commit()
    return {"id": user.id, "email": user.email, "display_name": user.display_name,
            "is_operator": user.is_operator, "totp_enrolled": bool(user.totp_secret),
            "token": token}


def _throttled(key: str) -> None:
    """Refuse before the password hash is even computed.

    The limiter is checked *first* so a brute-force run costs the attacker
    bandwidth rather than costing this process bcrypt rounds.
    """
    decision = get_auth_limiter().check(key)
    if not decision.allowed:
        raise HTTPException(429, detail=decision.detail,
                            headers={"Retry-After": str(max(1, int(decision.retry_after_s + 0.999)))})


def _record_failure(key: str) -> None:
    get_auth_limiter().hit(key)


@router.post("/signup", status_code=201)
def signup(body: SignUpRequest, db: Session = Depends(get_db)) -> dict:
    settings = get_settings()
    if db.scalars(select(User).where(User.email == body.email)).first():
        raise HTTPException(409, "email already registered")
    # the self-hosted bootstrap: the first account owns the deployment
    first_user = db.scalars(select(User).limit(1)).first() is None
    user = User(email=body.email, hashed_password=hash_password(body.password),
                display_name=body.display_name,
                is_operator=bool(first_user and settings.allow_first_user_operator))
    db.add(user)
    db.commit()
    db.refresh(user)
    return _start_session(db, user, "web")


@router.post("/login")
def login(body: LoginRequest, request: Request,
          db: Session = Depends(get_db)) -> dict:
    """Password (and a code, when enrolled) → a session-backed token.

    Failures are counted per address+client and refuse with rail
    `rate_limit` once the window is full; a success clears the count, so an
    attacker cannot lock a real user out by guessing at their address (§21).
    """
    key = client_key(request, str(body.email))
    _throttled(key)

    user = db.scalars(select(User).where(User.email == body.email)).first()
    ok, upgraded = (verify_and_update_password(body.password, user.hashed_password)
                    if user else (False, None))
    if not user or not ok:
        _record_failure(key)
        raise HTTPException(401, "invalid credentials")
    if upgraded:                       # a legacy bcrypt row, rewritten
        user.hashed_password = upgraded
        db.commit()
    if user.totp_secret:
        if not body.totp_code:
            raise HTTPException(401, detail={
                "rail": "2fa",
                "reason": "this account has 2FA enrolled",
                "remedy": "send the current code from your authenticator as totp_code",
            })
        if not totp.verify(user.totp_secret, body.totp_code):
            _record_failure(key)
            raise HTTPException(401, detail={
                "rail": "2fa",
                "reason": "that code is not valid (the window is ±30 seconds)",
                "remedy": "wait for the next code and try again",
            })
    get_auth_limiter().clear(key)       # a real sign-in empties the window
    return _start_session(db, user, body.device)


@router.get("/me")
def me(user: User = Depends(get_current_user)) -> dict:
    return {"id": user.id, "email": user.email, "display_name": user.display_name,
            "is_operator": user.is_operator, "totp_enrolled": bool(user.totp_secret)}


@router.get("/sessions")
def list_sessions(user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)) -> list[dict]:
    """Device sessions, so a user can see where they are signed in (§23.1)."""
    rows = db.scalars(select(AuthSession).where(AuthSession.user_id == user.id)
                      .order_by(AuthSession.id.desc()).limit(50)).all()
    return [{"id": s.id, "device": s.device, "created_at": s.created_at.isoformat(),
             "revoked_at": s.revoked_at.isoformat() if s.revoked_at else None}
            for s in rows]


@router.delete("/sessions/{session_id}", status_code=204)
def revoke_session(session_id: int, user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)) -> None:
    """Revoke one device. The token stops working on the next request."""
    row = db.get(AuthSession, session_id)
    if row is None or row.user_id != user.id:
        raise HTTPException(404, "session not found")
    row.revoked_at = utcnow()
    db.commit()


# -- the second factor (§23.1) -------------------------------------------------

class TotpVerify(BaseModel):
    secret: str
    code: str


class TotpDisable(BaseModel):
    code: str


@router.post("/totp/enroll")
def enroll_totp(user: User = Depends(get_current_user)) -> dict:
    """Issue a secret — **not** stored yet.

    The secret is only persisted once `verify` proves the user's authenticator
    can compute a code from it, so a mistyped or half-finished enrollment can
    never lock someone out of their own account.
    """
    if user.totp_secret:
        raise HTTPException(409, detail={
            "rail": "2fa", "reason": "2FA is already enrolled",
            "remedy": "disable it first with a current code",
        })
    secret = totp.generate_secret()
    return {"secret": secret,
            "otpauth_uri": totp.provisioning_uri(secret, user.email),
            "note": "add this to your authenticator, then POST /totp/verify with a code"}


@router.post("/totp/verify")
def verify_totp(body: TotpVerify, user: User = Depends(get_current_user),
                db: Session = Depends(get_db)) -> dict:
    if user.totp_secret:
        raise HTTPException(409, "2FA is already enrolled")
    if not totp.verify(body.secret, body.code):
        raise HTTPException(422, detail={
            "rail": "2fa", "reason": "that code does not match the secret",
            "remedy": "check the device clock and the secret, then try the next code",
        })
    user.totp_secret = body.secret
    db.commit()
    return {"enrolled": True, "note": "the ceremony and login now require a code"}


@router.post("/totp/disable")
def disable_totp(body: TotpDisable, user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)) -> dict:
    if not user.totp_secret:
        return {"enrolled": False}
    if not totp.verify(user.totp_secret, body.code):
        raise HTTPException(403, detail={
            "rail": "2fa", "reason": "a current code is required to remove the factor",
            "remedy": "retry with the code from your authenticator",
        })
    user.totp_secret = None
    db.commit()
    logger.warning("2FA disabled for user %s", user.id)
    return {"enrolled": False}


# -- logout --------------------------------------------------------------------

@router.post("/logout")
def logout(user: User = Depends(get_current_user),
           db: Session = Depends(get_db)) -> dict:
    """Revoke every session for this user (the token in hand included)."""
    rows = db.scalars(select(AuthSession).where(
        AuthSession.user_id == user.id, AuthSession.revoked_at.is_(None))).all()
    for row in rows:
        row.revoked_at = utcnow()
    db.commit()
    return {"revoked": len(rows)}
