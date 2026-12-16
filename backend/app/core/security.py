"""Security core — users, sessions, tokens (Plan §21: the security core wraps
every tier-3 component; nothing reads a live credential or enables live
trading without passing through it).

Phase 0 scope: argon2-class password hashing (bcrypt), session tokens (PyJWT,
HS256, device-bound claims), 2FA-ready fields (the live-trading ceremony of
§23.3 lands in Phase 2's hardening pass)."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import time
from typing import Any

import jwt
from passlib.context import CryptContext

from .config import get_settings

_pwd = CryptContext(schemes=["bcrypt"], deprecated="auto")


def hash_password(password: str) -> str:
    return _pwd.hash(password)


def verify_password(password: str, hashed: str) -> bool:
    return _pwd.verify(password, hashed)


def create_access_token(user_id: int, *, expires_minutes: int | None = None,
                        device: str = "web", scope: str = "user") -> str:
    settings = get_settings()
    now = int(time.time())
    claims: dict[str, Any] = {
        "sub": str(user_id), "iat": now, "exp": now + (expires_minutes or settings.access_token_minutes) * 60,
        "device": device, "scope": scope,
    }
    return jwt.encode(claims, settings.secret_key, algorithm="HS256")


def decode_token(token: str) -> dict[str, Any] | None:
    settings = get_settings()
    try:
        return jwt.decode(token, settings.secret_key, algorithms=["HS256"])
    except jwt.PyJWTError:
        return None


def sign_payload(payload: bytes, secret: str) -> str:
    """HMAC-SHA256 signing for certificates (§5.2) and webhooks (§60.1)."""
    return hmac.new(secret.encode(), payload, hashlib.sha256).hexdigest()


def new_client_order_id() -> str:
    """The globally unique client order id generated at intent formation —
    the idempotency key and the order's name from birth to journal (§48.1)."""
    return "ec-" + secrets.token_urlsafe(18)
