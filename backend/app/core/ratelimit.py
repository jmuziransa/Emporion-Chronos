"""Attempt throttling for the credential surfaces (§21, §29).

`POST /api/auth/login` accepted an unlimited number of wrong passwords. Bcrypt
makes each guess expensive, which is a real brake, but a brake is not a lock:
a thousand guesses an hour against one address is a script, and the plan asks
for the surface to be limited rather than merely slow.

The shape is a sliding window per key (an address, an address+IP pair), kept
in this process. That is honest about its scope: the deployment in
`docker-compose.yml` runs one core process, so one window is the whole
deployment. A multi-worker or multi-host deployment needs the window in Redis;
the interface here is the same three calls, so that swap is local to this
module. `docs/security.md` §9 records the limitation rather than pretending it
does not exist.

Two rules this module exists to get right:

* **A failure counts, a success clears.** Locking an account out because
  somebody else is guessing is a denial of service the attacker gets for free.
* **The refusal is a rail, not a bare 429.** The client can show the reason and
  the wait (§48.9's catalog applies to auth too).
"""

from __future__ import annotations

import threading
import time
from collections import deque
from dataclasses import dataclass


@dataclass(frozen=True)
class LimitDecision:
    allowed: bool
    attempts: int
    retry_after_s: float = 0.0

    @property
    def detail(self) -> dict[str, object]:
        return {
            "rail": "rate_limit",
            "reason": (f"too many attempts ({self.attempts} in the window) — "
                       "each attempt is recorded"),
            "remedy": (f"wait {max(1, int(self.retry_after_s + 0.999))} seconds, "
                       "then try again; if the password is gone, an operator resets "
                       "it on the host with `python -m app.core.passwords reset "
                       "<email>`"),
            "retry_after_s": round(self.retry_after_s, 1),
        }


class SlidingWindowLimiter:
    """N attempts per window, per key. Thread-safe; intentionally small."""

    def __init__(self, limit: int, window_s: float, *, clock=time.monotonic) -> None:
        self.limit = max(1, int(limit))
        self.window_s = float(window_s)
        self._clock = clock
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    # -- the three calls -------------------------------------------------------

    def check(self, key: str) -> LimitDecision:
        """Would an attempt on this key be allowed right now?"""
        now = self._clock()
        with self._lock:
            hits = self._prune(key, now)
            if len(hits) < self.limit:
                return LimitDecision(True, len(hits))
            oldest = hits[0]
            return LimitDecision(False, len(hits),
                                 retry_after_s=max(0.0, self.window_s - (now - oldest)))

    def hit(self, key: str) -> LimitDecision:
        """Record a *failed* attempt, then report the state after it."""
        now = self._clock()
        with self._lock:
            hits = self._prune(key, now)
            hits.append(now)
            if len(hits) < self.limit:
                return LimitDecision(True, len(hits))
            return LimitDecision(False, len(hits),
                                 retry_after_s=max(0.0, self.window_s - (now - hits[0])))

    def clear(self, key: str) -> None:
        """A successful authentication empties the key's history."""
        with self._lock:
            self._hits.pop(key, None)

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()

    # -- internals -------------------------------------------------------------

    def _prune(self, key: str, now: float) -> deque[float]:
        hits = self._hits.setdefault(key, deque())
        horizon = now - self.window_s
        while hits and hits[0] <= horizon:
            hits.popleft()
        return hits


# -- the deployment's limiter --------------------------------------------------

_LIMITER: SlidingWindowLimiter | None = None
_LIMITER_LOCK = threading.Lock()


def get_auth_limiter() -> SlidingWindowLimiter:
    """The process-wide limiter, sized from the settings.

    A disabled limiter is a limiter with an effectively infinite limit: the
    call sites keep their shape, and nothing has to branch on a flag.
    """
    global _LIMITER
    with _LIMITER_LOCK:
        if _LIMITER is None:
            from .config import get_settings

            settings = get_settings()
            limit = settings.auth_rate_limit_attempts if settings.auth_rate_limit_enabled else 10**9
            _LIMITER = SlidingWindowLimiter(limit, settings.auth_rate_limit_window_s)
        return _LIMITER


def reset_auth_limiter() -> None:
    """Test isolation (and the honest answer to "unlock me" in a runbook)."""
    global _LIMITER
    with _LIMITER_LOCK:
        _LIMITER = None


def client_key(request, email: str = "") -> str:
    """The bucket for an attempt: the address, and the address+client.

    Keyed on the email *and* the caller's address so that one noisy client
    cannot lock out every user of a shared address (a NAT'd office), and one
    address cannot be brute-forced from a thousand clients.
    """
    host = ""
    try:
        host = request.client.host if request.client else ""
    except Exception:                      # no request (a unit test, a job)
        host = ""
    address = (email or "").strip().lower()
    return f"{address}|{host}" if address else f"|{host}"
