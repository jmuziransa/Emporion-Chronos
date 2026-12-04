"""Security primitives: password hashing (PBKDF2), JWT, API keys, Fernet vault."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time

import jwt
from cryptography.fernet import Fernet, InvalidToken

from .config import settings

# ---------------------------------------------------------------- passwords
_PBKDF2_ITERS = 150_000


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, _PBKDF2_ITERS)
    return f"pbkdf2_sha256${_PBKDF2_ITERS}${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, iters, salt_hex, dk_hex = stored.split("$")
        if algo != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt_hex), int(iters))
        return hmac.compare_digest(dk.hex(), dk_hex)
    except (ValueError, AttributeError):
        return False


# ---------------------------------------------------------------- JWT
def _jwt_secret() -> str:
    return settings.jwt_secret or "dev-insecure-secret"


def create_access_token(user_id: str, role: str, ttl_min: int | None = None) -> str:
    ttl = ttl_min if ttl_min is not None else settings.jwt_ttl_min
    now = int(time.time())
    payload = {
        "sub": user_id,
        "role": role,
        "typ": "access",
        "iat": now,
        "exp": now + ttl * 60,
        "jti": secrets.token_hex(8),
    }
    return jwt.encode(payload, _jwt_secret(), algorithm="HS256")


def decode_access_token(token: str) -> dict | None:
    try:
        payload = jwt.decode(token, _jwt_secret(), algorithms=["HS256"])
        if payload.get("typ") != "access":
            return None
        return payload
    except jwt.PyJWTError:
        return None


# ---------------------------------------------------------------- API keys (ops tier)
def new_api_key() -> tuple[str, str]:
    """Returns (key_id, full_key); store only the sha256 of full_key."""
    kid = f"ec_{secrets.token_hex(6)}"
    secret = secrets.token_hex(24)
    return kid, f"{kid}.{secret}"


def api_key_hash(full_key: str) -> str:
    return hashlib.sha256(full_key.encode()).hexdigest()


# ---------------------------------------------------------------- credential vault
_fernet: Fernet | None = None


def _get_fernet() -> Fernet:
    global _fernet
    if _fernet is None:
        key = settings.encryption_key
        try:
            _fernet = Fernet(key.encode() if isinstance(key, str) else key)
        except (ValueError, TypeError):
            # not a valid Fernet key — derive one (dev fallback)
            digest = hashlib.sha256(key.encode()).digest()
            _fernet = Fernet(base64.urlsafe_b64encode(digest))
    return _fernet


def encrypt_credentials(payload: dict) -> str:
    return _get_fernet().encrypt(json.dumps(payload).encode()).decode()


def decrypt_credentials(enc: str | None) -> dict:
    if not enc:
        return {}
    try:
        return json.loads(_get_fernet().decrypt(enc.encode()).decode())
    except (InvalidToken, ValueError):
        return {}


# ---------------------------------------------------------------- one-time WS tickets
_tickets: dict[str, tuple[str, float]] = {}


def issue_ws_ticket(user_id: str, ttl_sec: int = 60) -> str:
    ticket = secrets.token_urlsafe(24)
    _tickets[ticket] = (user_id, time.time() + ttl_sec)
    # opportunistic cleanup
    for k in [k for k, (_, exp) in _tickets.items() if exp < time.time()]:
        _tickets.pop(k, None)
    return ticket


def redeem_ws_ticket(ticket: str) -> str | None:
    entry = _tickets.pop(ticket, None)
    if not entry:
        return None
    user_id, exp = entry
    return user_id if exp >= time.time() else None
