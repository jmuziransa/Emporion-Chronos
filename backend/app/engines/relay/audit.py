"""The tamper-evident audit chain (Plan §23.4, §55.2) — relay_events is
hash-chained: each entry carries the hash of the previous entry, so any
edit or deletion breaks the chain at a computable point. Editing any entry
breaks every subsequent hash visibly. The chain covers order intents,
rail decisions, fills, reconciliation corrections, permission changes, key
ceremonies, and copy-group transitions. Verification runs at backup time;
a mismatch is a page-the-owner incident, never a silent pass."""

from __future__ import annotations

import hashlib
import json
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ...models.trading import RelayEvent

GENESIS = "0" * 64


def _canonical(payload: dict[str, Any]) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)


def chain_hash(prev_hash: str, kind: str, payload: dict[str, Any]) -> str:
    return hashlib.sha256(f"{prev_hash}|{kind}|{_canonical(payload)}".encode()).hexdigest()


class AuditChain:
    """Append-only by policy: no updates, no deletes. The append is
    transactional with the event it journals."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def _head(self) -> str:
        row = self.db.execute(select(RelayEvent).order_by(RelayEvent.id.desc()).limit(1)).scalar_one_or_none()
        return row.chained_hash if row is not None else GENESIS

    def append(self, kind: str, payload: dict[str, Any]) -> RelayEvent:
        prev = self._head()
        event = RelayEvent(kind=kind, payload=payload, prev_hash=prev,
                           chained_hash=chain_hash(prev, kind, payload))
        self.db.add(event)
        self.db.flush()
        return event


def verify_chain(db: Session) -> dict[str, Any]:
    """Walk the chain and re-hash every link (§55.2's ceremony). Returns the
    walk's result — a tampered fixture must fail loudly (§31)."""
    events = list(db.scalars(select(RelayEvent).order_by(RelayEvent.id)))
    prev = GENESIS
    for event in events:
        expected = chain_hash(prev, event.kind, event.payload or {})
        if event.prev_hash != prev:
            return {"ok": False, "broken_at": event.id,
                    "reason": "prev_hash mismatch", "events": len(events)}
        if event.chained_hash != expected:
            return {"ok": False, "broken_at": event.id,
                    "reason": "chained_hash mismatch", "events": len(events)}
        prev = event.chained_hash
    return {"ok": True, "events": len(events), "head": prev}


def head_anchor(db: Session) -> dict[str, Any]:
    """The chain head for off-host anchoring at backup time (§23.4)."""
    row = db.execute(select(RelayEvent).order_by(RelayEvent.id.desc()).limit(1)).scalar_one_or_none()
    return {"head": row.chained_hash if row else GENESIS,
            "height": db.execute(select(func.count(RelayEvent.id))).scalar_one()}
