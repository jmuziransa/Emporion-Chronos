"""Delay controls — Plan §8.3.

Per-copier execution delay (delayType with min/max range) postpones follower
order submission by a configured range, sampled per trade. At intent time the
planner computes ``due_at = now + uniform(min, max)``, stores the intent in a
deferred queue, and the engine cycle picks up due intents. A deferred intent
that fails execution is retried once, then logged.

This is the same defer mechanism the news filter needs (§6.2) — the news
filter computes due_at from the event window instead of a user range — so it
is built once and shared.
"""

from __future__ import annotations

import random
from datetime import datetime, timedelta, timezone
from typing import Any, Mapping

from sqlalchemy import select
from sqlalchemy.orm import Session

from ...models.copying import DeferredIntent


def sample_delay_ms(delay: Mapping[str, Any]) -> int:
    """Sample the delay for one trade: uniform(min, max) in milliseconds.
    ``type: none`` means no delay (the default)."""
    delay = delay or {}
    if delay.get("type") != "range":
        return 0
    lo = int(delay.get("min_ms", 0))
    hi = int(delay.get("max_ms", 0))
    if hi < lo:
        lo, hi = hi, lo
    return random.randint(lo, hi)


def defer_intent(db: Session, leg_id: int, payload: Mapping[str, Any], delay: Mapping[str, Any],
                 *, now: datetime | None = None) -> DeferredIntent:
    """Create the deferred intent with its due time (§8.3's table:
    id, copier_id, payload JSON, due_at)."""
    now = now or datetime.now(timezone.utc)
    due_at = now + timedelta(milliseconds=sample_delay_ms(delay))
    row = DeferredIntent(leg_id=leg_id, payload=dict(payload), due_at=due_at)
    db.add(row)
    db.flush()
    return row


def due_intents(db: Session, *, now: datetime | None = None, limit: int = 500) -> list[DeferredIntent]:
    """The engine cycle's pickup: all waiting intents whose time has come."""
    now = now or datetime.now(timezone.utc)
    stmt = (
        select(DeferredIntent)
        .where(DeferredIntent.state == "waiting", DeferredIntent.due_at <= now)
        .order_by(DeferredIntent.due_at)
        .limit(limit)
    )
    return list(db.scalars(stmt))


def mark_deferred(db: Session, intent: DeferredIntent, *, applied: bool, error: str | None = None,
                  max_attempts: int = 2) -> DeferredIntent:
    """Retry-once semantics (§8.3): a deferred intent that fails execution is
    retried once, then logged as failed."""
    intent.attempts += 1
    if applied:
        intent.state = "applied"
        intent.last_error = None
    elif intent.attempts >= max_attempts:
        intent.state = "failed"
        intent.last_error = error
    else:
        intent.last_error = error  # stays waiting; the next cycle retries once
    db.flush()
    return intent
