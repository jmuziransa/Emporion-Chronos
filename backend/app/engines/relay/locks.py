"""The relay's serialization primitive (§45.14 rule one).

"Every intent passes the rails sequentially per account, so the rails' checks
read the account's state as of the check." That sentence is only true if every
path that submits an intent for an account contends for the *same* lock.

It did not: `Relay` kept `self._account_locks`, and the API builds a fresh
`Relay` per request (`api/trading.py:_relay_for`). Two concurrent orders for
the same account therefore each held a lock nobody else could see, and rails
2/3/4/6 (position cap, daily loss, duplicate, orders-per-day) degraded to
check-then-act races. Duplicate protection only survived because the unique
index on `client_order_id` turned the race into a 500.

This module owns the process-wide registry. It is deliberately tiny and
dependency-free so both the relay and the tests can reset it.
"""

from __future__ import annotations

import threading

_LOCKS: dict[int, threading.Lock] = {}
_GUARD = threading.Lock()


def account_lock(account_id: int) -> threading.Lock:
    """The lock every intent for `account_id` must hold while it runs the rails."""
    with _GUARD:
        lock = _LOCKS.get(account_id)
        if lock is None:
            lock = threading.Lock()
            _LOCKS[account_id] = lock
        return lock


def reset_locks() -> None:
    """Test isolation: forget every account's lock."""
    with _GUARD:
        _LOCKS.clear()


def lock_count() -> int:
    with _GUARD:
        return len(_LOCKS)
