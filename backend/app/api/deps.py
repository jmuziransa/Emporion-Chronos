"""Shared FastAPI dependencies: current user (token or session), db session.

A token is accepted when it decodes, its subject is a real user, and — when it
carries a `jti` — the session it names exists and has not been revoked. That
last check is what makes logout and "revoke this device" mean anything
(§23.1); before it, a bearer token was valid for its full lifetime no matter
what the user did.
"""

from __future__ import annotations

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.db import get_db
from ..core.security import decode_token
from ..models.identity import AuthSession, User

_UNAUTHORIZED = status.HTTP_401_UNAUTHORIZED


def _bearer(authorization: str | None) -> str | None:
    if not authorization or not authorization.lower().startswith("bearer "):
        return None
    return authorization.split(" ", 1)[1].strip() or None


def get_current_user(
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> User:
    token = _bearer(authorization)
    if token is None:
        raise HTTPException(_UNAUTHORIZED, "missing bearer token")
    claims = decode_token(token)
    if not claims:
        raise HTTPException(_UNAUTHORIZED, "invalid or expired token")

    subject = claims.get("sub")
    try:
        user_id = int(subject)
    except (TypeError, ValueError):
        # a token without a usable subject is malformed, not a server error
        raise HTTPException(_UNAUTHORIZED, "malformed token subject")

    jti = claims.get("jti")
    if jti:
        session = db.scalars(select(AuthSession).where(
            AuthSession.token_jti == jti)).first()
        if session is None or session.revoked_at is not None:
            # a rail detail, not a bare string: the client shows the remedy
            raise HTTPException(_UNAUTHORIZED, detail={
                "rail": "session",
                "reason": "this session was signed out or revoked",
                "remedy": "sign in again on this device",
            })

    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(_UNAUTHORIZED, "user not found")
    return user


def require_operator(user: User = Depends(get_current_user)) -> User:
    """Operator-only actions: the platform-wide kill switch, instrument
    registry changes, the audit chain's verification (§23.4)."""
    if not user.is_operator:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail={
            "rail": "authorization",
            "reason": "this action is platform-wide and belongs to the operator",
            "remedy": "the deployment's first account is the operator; use an "
                      "account-scoped action instead",
        })
    return user
