"""Alert engine — Plan §57. The Phase 0 surface: calendar events (§16's
ingestion) evaluated against per-user alert rules (§16.3) and delivered
through the channel adapters with the 2-second critical budget (§57.1) and
the escalation ladder (§26.2). Price/drawing/Pine alert sources (§35.8,
§51.8) join this same engine in Phase 1/2 — one path, so delivery
guarantees are testable (§57's opening rule)."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Mapping

from sqlalchemy import select
from sqlalchemy.orm import Session

from ...core.config import get_settings
from ...models.news import AlertDelivery, AlertRule
from ...models.identity import User

logger = logging.getLogger(__name__)


@dataclass
class Delivery:
    """One delivery attempt — the ledger row in flight (§57.3)."""
    user_id: int
    rule_id: int | None
    subject_kind: str
    subject: str
    classification: str
    message: str
    deep_link: str | None
    channels: list[str]
    state: str = "queued"
    attempts: int = 0
    delivery_id: int | None = None
    last_attempt_at: datetime | None = None


@dataclass
class EvaluateResult:
    delivered: list[Delivery] = field(default_factory=list)
    escalated: list[Delivery] = field(default_factory=list)


def evaluate_rule(rule: AlertRule | Mapping[str, Any], event: Mapping[str, Any]) -> tuple[bool, str]:
    """Does one event match one rule? Calendar rules (Phase 0): event type,
    impact class, country, symbol. Returns (matched, template-message)."""
    match = rule.match if isinstance(rule, AlertRule) else (rule or {}).get("match", {})
    kind = (rule.kind if isinstance(rule, AlertRule) else rule.get("kind")) or "calendar"

    if kind == "calendar":
        impacts = match.get("impacts") or []
        if impacts and str(event.get("impact", "medium")) not in impacts:
            return False, ""
        types = match.get("event_types") or []
        if types and not any(t.lower() in str(event.get("event_type", "")).lower() for t in types):
            return False, ""
        countries = match.get("countries") or []
        if countries and str(event.get("country") or "") not in countries:
            return False, ""
        symbols = match.get("symbols") or []
        if symbols:
            event_symbols = {str(s).upper() for s in (event.get("symbols") or [])}
            if not any(str(s).upper() in event_symbols for s in symbols):
                return False, ""
        return True, (
            f"{event.get('event_type')} ({event.get('country', '')}) impact="
            f"{event.get('impact')} at {event.get('event_time')}"
        )
    # price / drawing / pine sources arrive in Phase 1/2 — same engine
    return False, ""


class AlertEngine:
    """The queue, the delivery adapters, the escalation timer, the ledger."""

    def __init__(self) -> None:
        self.channels: dict[str, Callable[[Delivery, Session], bool]] = {}
        self.register_channel("inapp", self._deliver_inapp)
        self.register_channel("email", self._deliver_email_stub)
        self._queue: asyncio.Queue[Delivery] = asyncio.Queue()
        # escalation registry: delivery_id -> (deadline, escalate_at_all, next_repeat)
        self._escalations: dict[int, dict[str, Any]] = {}

    # -- channel adapters (§57.1: in-app, email now; Telegram/push per D24) --

    def register_channel(self, name: str, fn: Callable[[Delivery, Session], bool]) -> None:
        self.channels[name] = fn

    def _deliver_inapp(self, delivery: Delivery, db: Session) -> bool:
        """In-app delivery = the ledger row lands in `sent` state and the
        event bus publishes to the user's alert topic — the logged-in user's
        client (SSE/WebSocket) receives it."""
        from ...core.events import get_bus

        get_bus().publish_sync(
            f"alerts:user:{delivery.user_id}",
            {
                "classification": delivery.classification,
                "subject": delivery.subject,
                "message": delivery.message,
                "deep_link": delivery.deep_link,
                "delivery_id": delivery.delivery_id if hasattr(delivery, "delivery_id") else None,
            },
        )
        return True

    def _deliver_email_stub(self, delivery: Delivery, db: Session) -> bool:  # pragma: no cover
        """Email adapter placeholder — Phase 0 proves the path with in-app
        delivery; the SMTP provider lands with the deployment config."""
        return True

    # -- the flow (§57.1) ---------------------------------------------------

    async def fire(self, db: Session, rule: AlertRule, event: Mapping[str, Any]) -> Delivery | None:
        """Evaluate one event against one rule; on match, deliver within the
        budget. Returns the delivery (ledger row) or None."""
        matched, message = evaluate_rule(rule, event)
        if not matched:
            return None
        delivery = Delivery(
            user_id=rule.user_id, rule_id=rule.id, subject_kind="user",
            subject=str(event.get("event_type", "event")), classification=rule.classification,
            message=message, deep_link=str(event.get("deep_link") or "/dashboard/monitoring"),
            channels=list(rule.channels or ["inapp"]),
        )
        row = self._ledger_write(db, delivery, state="queued")
        delivery.delivery_id = row.id

        t0 = datetime.now(timezone.utc)
        ok = self._attempt(db, delivery)
        settings = get_settings()
        elapsed_ms = (datetime.now(timezone.utc) - t0).total_seconds() * 1000
        if ok and delivery.classification == "critical" and elapsed_ms > settings.alert_critical_budget_ms:
            # delivered, but outside the budget — the ledger records it and
            # the ops review reads it (§22.2's span discipline)
            logger.warning("critical alert over budget: %.0f ms", elapsed_ms)

        if ok:
            row.state = "sent"
            row.attempts = delivery.attempts
            if delivery.classification == "critical":
                self._escalations[row.id] = {
                    "delivery": delivery,
                    "ack_deadline": datetime.now(timezone.utc)
                    + timedelta(seconds=get_settings().alert_escalation_after_s),
                    "all_deadline": datetime.now(timezone.utc)
                    + timedelta(seconds=get_settings().alert_escalation_all_after_s),
                    "next_repeat": datetime.now(timezone.utc)
                    + timedelta(seconds=get_settings().alert_repeat_period_s),
                }
        else:
            row.state = "failed"
            row.attempts = delivery.attempts
        db.commit()
        return delivery

    def _attempt(self, db: Session, delivery: Delivery) -> bool:
        """First delivery attempt through every declared channel (§57.1)."""
        delivery.attempts += 1
        delivery.last_attempt_at = datetime.now(timezone.utc)
        ok = True
        for channel in delivery.channels:
            fn = self.channels.get(channel)
            if fn is None:
                logger.warning("unknown channel %s", channel)
                continue
            ok = fn(delivery, db) and ok
        return ok

    def _ledger_write(self, db: Session, delivery: Delivery, state: str) -> AlertDelivery:
        row = AlertDelivery(
            user_id=delivery.user_id, rule_id=delivery.rule_id,
            subject_kind=delivery.subject_kind, subject=delivery.subject,
            classification=delivery.classification, message=delivery.message,
            deep_link=delivery.deep_link, state=state, attempts=delivery.attempts,
            channels=delivery.channels,
            last_attempt_at=datetime.now(timezone.utc),
        )
        db.add(row)
        db.flush()
        return row

    # -- escalation (§26.2) --------------------------------------------------

    def escalate_due(self, db: Session) -> list[Delivery]:
        """Run on the engine cycle: criticals unacknowledged past the 5-minute
        mark escalate (a second channel), past 15 minutes go to all channels,
        and repeat every 30 minutes until acknowledged (§26.2)."""
        now = datetime.now(timezone.utc)
        escalated: list[Delivery] = []
        ids = [i for i, e in self._escalations.items() if e["ack_deadline"] <= now]
        for delivery_id in ids:
            info = self._escalations[delivery_id]
            row = db.get(AlertDelivery, delivery_id)
            if row is None or row.acknowledged_at is not None:
                self._escalations.pop(delivery_id, None)
                continue
            delivery: Delivery = info["delivery"]
            if info.get("next_repeat") and info["next_repeat"] <= now:
                pass  # falls through to repeat
            elif info["all_deadline"] <= now:
                delivery.channels = list(self.channels.keys())  # go wide
            elif info["ack_deadline"] <= now and not info.get("escalated_once"):
                delivery.channels = delivery.channels + [
                    c for c in ("email",) if c not in delivery.channels
                ]
                info["escalated_once"] = True
            else:
                continue
            info["next_repeat"] = now + timedelta(seconds=get_settings().alert_repeat_period_s)
            self._attempt(db, delivery)
            row.state = "escalated"
            row.attempts = delivery.attempts
            row.channels = delivery.channels
            db.commit()
            escalated.append(delivery)
        return escalated

    def acknowledge(self, db: Session, delivery_id: int) -> bool:
        """The user's in-app open / push tap — recorded on the ledger (§57.3)."""
        row = db.get(AlertDelivery, delivery_id)
        if row is None:
            return False
        row.acknowledged_at = datetime.now(timezone.utc)
        row.state = "acknowledged"
        self._escalations.pop(delivery_id, None)
        db.commit()
        return True


_ENGINE: AlertEngine | None = None


def get_alert_engine() -> AlertEngine:
    global _ENGINE
    if _ENGINE is None:
        _ENGINE = AlertEngine()
    return _ENGINE


async def fire_calendar_event(db: Session, event: Mapping[str, Any]) -> list[Delivery]:
    """The Phase 0 gate path: one calendar event → every matching rule →
    deliveries, inside the 2-second critical budget."""
    engine = get_alert_engine()
    rules = list(db.scalars(select(AlertRule).where(AlertRule.enabled == True)))  # noqa: E712
    deliveries: list[Delivery] = []
    for rule in rules:
        if rule.kind != "calendar":
            continue
        delivered = await engine.fire(db, rule, event)
        if delivered is not None:
            deliveries.append(delivered)
    return deliveries
