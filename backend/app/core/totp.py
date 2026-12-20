"""TOTP (RFC 6238) — the second factor for §23.1/§23.3, implemented here
rather than pulled in as a dependency.

Why not `pyotp`: the platform's dependency inventory (§47.4) is a reviewed
artifact and CI fails on any package the manifest does not name; TOTP is ~40
lines of HMAC arithmetic with a published test vector (§RFC 6238 Appendix B),
which the tests below use to prove the implementation rather than trusting a
library's default parameters.

The secret is base32 (no padding, the shape authenticator apps share), 160
bits, and codes are 6 digits over a 30-second step with a ±1 step window —
the standard tolerance for clock drift.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote

STEP_SECONDS = 30
DIGITS = 6
WINDOW = 1


def generate_secret() -> str:
    """A fresh 160-bit secret, base32 without padding."""
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")


def _normalize(secret: str) -> bytes:
    padded = secret.strip().upper()
    padded += "=" * (-len(padded) % 8)
    return base64.b32decode(padded, casefold=True)


def code_at(secret: str, timestamp: float | None = None, *,
            step: int = STEP_SECONDS, digits: int = DIGITS) -> str:
    """The code for a timestamp (defaults to now)."""
    counter = int((time.time() if timestamp is None else timestamp) // step)
    digest = hmac.new(_normalize(secret), struct.pack(">Q", counter),
                      hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    binary = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF
    return str(binary % (10 ** digits)).zfill(digits)


def verify(secret: str, code: str, *, timestamp: float | None = None,
           window: int = WINDOW) -> bool:
    """Constant-time comparison across a ±`window` step tolerance."""
    if not secret or not code:
        return False
    candidate = str(code).strip().replace(" ", "")
    if not candidate.isdigit():
        return False
    now = time.time() if timestamp is None else timestamp
    for offset in range(-window, window + 1):
        expected = code_at(secret, now + offset * STEP_SECONDS)
        if hmac.compare_digest(expected, candidate.zfill(DIGITS)):
            return True
    return False


def provisioning_uri(secret: str, email: str, issuer: str = "Emporion Chronos") -> str:
    """The `otpauth://` URI an authenticator app scans."""
    label = quote(f"{issuer}:{email}", safe="")
    return (f"otpauth://totp/{label}?secret={secret}"
            f"&issuer={quote(issuer, safe='')}&algorithm=SHA1"
            f"&digits={DIGITS}&period={STEP_SECONDS}")
