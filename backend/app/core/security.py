"""Security core — users, sessions, tokens (Plan §21: the security core wraps
every tier-3 component; nothing reads a live credential or enables live
trading without passing through it).

Passwords are bcrypt (a memory-hard KDF with a per-password salt); session
tokens are PyJWT HS256 with device-bound claims and a `jti` that names a
revocable `AuthSession` row (§23.1). The second factor is `core/totp.py`.

The default `secret_key` is a development placeholder. It is not silently
acceptable in production: `assert_secret_strength()` runs at startup and
refuses to boot a deployment that said `EMPORION_REQUIRE_STRONG_SECRET=true`
with the placeholder or a short key.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import secrets
import time
from typing import Any

import jwt
from passlib.context import CryptContext

from .config import get_settings

logger = logging.getLogger(__name__)

DEV_SECRET = "dev-secret-change-me"
MIN_SECRET_BYTES = 32

# bcrypt silently truncates at 72 bytes and passlib **refuses** longer input
# with a ValueError — which surfaced as `500 Internal Server Error` on signup
# for anyone who typed a long passphrase. `bcrypt_sha256` pre-hashes, so any
# length works; plain `bcrypt` stays as a second scheme so hashes written
# before this change still verify, and `verify_and_update_password` rewrites
# them on the next successful login.
_pwd = CryptContext(schemes=["bcrypt_sha256", "bcrypt"], deprecated=["bcrypt"])

BCRYPT_MAX_BYTES = 72


class WeakSecretError(RuntimeError):
    pass


def hash_password(password: str) -> str:
    return _pwd.hash(password)


def verify_password(password: str, hashed: str) -> bool:
    try:
        return _pwd.verify(password, hashed)
    except Exception:  # a corrupt/foreign hash is a failed login, never a 500
        return False


def verify_and_update_password(password: str, hashed: str) -> tuple[bool, str | None]:
    """Verify, and hand back a fresh hash when the stored one is a legacy
    `bcrypt` row — so the upgrade happens on a real login, not a migration."""
    try:
        return _pwd.verify_and_update(password, hashed)
    except Exception:
        return False, None


def new_jti() -> str:
    """The session id a token carries — the handle revocation works on."""
    return secrets.token_urlsafe(18)


def create_access_token(user_id: int, *, expires_minutes: int | None = None,
                        device: str = "web", scope: str = "user",
                        jti: str | None = None) -> str:
    settings = get_settings()
    now = int(time.time())
    claims: dict[str, Any] = {
        "sub": str(user_id), "iat": now,
        "exp": now + (expires_minutes or settings.access_token_minutes) * 60,
        "device": device, "scope": scope,
    }
    if jti:
        claims["jti"] = jti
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


def assert_secret_strength() -> None:
    """Refuse to boot a strict deployment with a guessable signing key.

    Off by default so a clone-and-run works; compose sets
    `EMPORION_REQUIRE_STRONG_SECRET=true`, where a short key or the dev
    placeholder is a startup failure rather than a 20-byte HMAC that a laptop
    can brute-force.
    """
    settings = get_settings()
    if not settings.require_strong_secret:
        if settings.secret_key == DEV_SECRET:
            logger.warning("EMPORION_SECRET_KEY is the development placeholder — "
                           "set a 32+ byte secret before exposing this deployment")
        return
    if settings.secret_key == DEV_SECRET or len(settings.secret_key.encode()) < MIN_SECRET_BYTES:
        raise WeakSecretError(
            "EMPORION_SECRET_KEY must be at least "
            f"{MIN_SECRET_BYTES} bytes and not the development placeholder "
            "(EMPORION_REQUIRE_STRONG_SECRET is on)")
