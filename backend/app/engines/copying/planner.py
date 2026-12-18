"""The copy planner — where every copier option is a planner-stage decision
(Plan §3.2's conclusion: "almost every option is a planner-stage decision…
a filter function between the leader-diff and the follower-intent planning").

Phase 0 path (§8): leader trade → filters (§8.1) → sizing + lot refiner
(§8.2) → delay/deferral (§8.3) → follower intent (the relay takes over in
Phase 1) → copier_logs (§8.4). Every skip carries its reason to the log.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Mapping

from sqlalchemy.orm import Session

from ...models.copying import CopyEvent, CopyGroup, CopierLog, CopyLeg
from . import apply_filters, defer_intent, size_from_profiles

logger = logging.getLogger(__name__)


def log_decision(db: Session, *, group_id: int, leg_id: int | None, level: str,
                 event: str, reason: str | None = None, payload: Mapping[str, Any] | None = None) -> CopierLog:
    """Write one planner decision to copier_logs (§8.4) and publish it on the
    event bus topic `copier.logs.<group>` for the SSE live tail."""
    row = CopierLog(group_id=group_id, leg_id=leg_id, level=level, event=event,
                    reason=reason, payload=dict(payload or {}))
    db.add(row)
    db.flush()
    from ...core.events import get_bus

    get_bus().publish_sync(
        f"copier.logs.{group_id}",
        {"id": row.id, "ts": row.ts.isoformat(), "level": level, "event": event,
         "reason": reason, "leg_id": leg_id, "payload": dict(payload or {})},
    )
    return row


@dataclass(frozen=True)
class PlanResult:
    state: str                 # applied | skipped | deferred | failed
    reason: str | None
    lots: float | None = None
    mapped_symbol: str | None = None
    deferred_id: int | None = None


def plan_leg(db: Session, *, group: CopyGroup, leg: CopyLeg, trade: Mapping[str, Any],
             apply_now: bool = True) -> PlanResult:
    """Plan one leader trade for one leg. Order of operations is the
    specification: paused? → filters → sizing (+refiner) → delay → intent."""

    # §3.2: pause copier — suspend copying without deleting
    if leg.paused:
        log_decision(db, group_id=group.id, leg_id=leg.id, level="skip",
                     event="skipped", reason="leg paused", payload={"symbol": trade.get("symbol")})
        return PlanResult("skipped", "leg paused")

    # §8.1 — filters resolve before sizing
    outcome = apply_filters(trade, leg.filters or {})
    if not outcome.allowed:
        log_decision(db, group_id=group.id, leg_id=leg.id, level="skip",
                     event="skipped", reason=outcome.reason, payload={"symbol": trade.get("symbol")})
        return PlanResult("skipped", outcome.reason)
    if outcome.mapped_symbol is None:
        return PlanResult("skipped", "no mapped symbol")  # unreachable; apply_filters always maps

    # §8.2 — sizing with the lot refiner clamping computed volume
    sized = size_from_profiles(dict(trade), {
        "sizing_profile": leg.sizing_profile or {},
    })
    lots = float(sized["lots"])

    # §49.6 — the leg's max-lot ceiling caps any single applied order
    if leg.max_lot_ceiling and lots > leg.max_lot_ceiling:
        log_decision(db, group_id=group.id, leg_id=leg.id, level="info",
                     event="ceiling_applied", reason="max lot ceiling",
                     payload={"requested": lots, "capped": leg.max_lot_ceiling})
        lots = leg.max_lot_ceiling

    # degenerate: sub-minimum volume at this venue (§49.11's honest counsel).
    # The refiner rounds up to min_lots (§8.2), but the ceiling above can cap
    # below it again — the final word is the honest skip, never a sub-minimum
    # order sent to a venue that will only reject it.
    min_lot = float((leg.sizing_profile or {}).get("lot_refiner", {}).get("min_lots", 0) or 0)
    if lots <= 0 or (min_lot > 0 and lots < min_lot):
        log_decision(db, group_id=group.id, leg_id=leg.id, level="skip",
                     event="skipped", reason="computed volume below venue minimum",
                     payload={"computed_lots": sized["lots"], "final_lots": lots,
                              "venue_minimum": min_lot})
        return PlanResult("skipped", "computed volume below venue minimum")

    intent_payload = {
        "symbol": outcome.mapped_symbol,
        "side": trade.get("side"),
        "lots": lots,
        "units": sized["units"],
        "direction": outcome.direction,
        "leader_trade": trade.get("trade_id"),
        "basis": sized["basis"],
    }
    if outcome.direction == "inverse":
        opposite = {"buy": "sell", "sell": "buy"}
        intent_payload["side"] = opposite.get(str(trade.get("side")), trade.get("side"))

    # §8.3 — delay controls defer submission; the cycle picks up due intents
    delay = leg.delay or {}
    if delay.get("type") == "range" and int(delay.get("max_ms", 0)) > 0:
        deferred = defer_intent(db, leg.id, intent_payload, delay)
        log_decision(db, group_id=group.id, leg_id=leg.id, level="info",
                     event="deferred", reason=f"delay {delay.get('min_ms')}-{delay.get('max_ms')} ms",
                     payload={"due_at": deferred.due_at.isoformat(), **intent_payload})
        return PlanResult("deferred", None, lots, outcome.mapped_symbol, deferred.id)

    # applied now — the Phase 1 relay takes the intent from here
    if apply_now:
        db.add(CopyEvent(group_id=group.id, leg_id=leg.id, kind="diff_applied", payload=intent_payload))
        log_decision(db, group_id=group.id, leg_id=leg.id, level="info",
                     event="applied", payload=intent_payload)
    return PlanResult("applied", None, lots, outcome.mapped_symbol)


def plan_group(db: Session, *, group: CopyGroup, trade: Mapping[str, Any]) -> list[PlanResult]:
    """Plan one leader trade against every active leg of the group."""
    results: list[PlanResult] = []
    for leg in (leg for leg in group.legs if leg.state == "active"):
        results.append(plan_leg(db, group=group, leg=leg, trade=trade))
    return results
