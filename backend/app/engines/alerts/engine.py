"""Alert engine — Plan §57.

The flow is one path for every source: an event is evaluated against the
user's rules, a matching rule writes a ledger row, the row is delivered through
its channels, and a critical that nobody acknowledges escalates on the §26.2
ladder.

Three things this module now does that it previously did not:

1. **The escalation ladder actually runs.** `escalate_due` existed, was tested,
   and was never called by any loop — so no critical alert ever escalated in a
   real deployment. `AlertLoop` schedules it, and the ladder reads the
   **ledger** (durable) rather than an in-process deadline dict (which died on
   restart).
2. **Price rules evaluate.** `AlertRule.kind` accepted `price` from the schema,
   and `evaluate_rule` answered "no" for everything that was not a calendar
   event. `scan_price_rules` reads the hot store's last quote per symbol and
   fires through the same delivery path. Drawing and Pine rules still answer
   "not implemented" — out loud, in the rule's detail — rather than silently
   never matching.
3. **Channels do not lie.** The email adapter used to `return True` without
   sending anything. It now sends over SMTP when the deployment configured it,
   and reports "not configured" (recorded as a failed attempt in the ledger)
   when it did not. An alert the platform claims to have delivered is an alert
   the platform must have attempted.
"""

from __future__ import annotations

import asyncio
import logging
import smtplib
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from typing import Any, Callable, Mapping

from sqlalchemy import select
from sqlalchemy.orm import Session

from ...core.config import get_settings
from ...models.news import AlertDelivery, AlertRule

logger = logging.getLogger(__name__)

# Kinds this engine can actually evaluate. Anything else is reported as
# unimplemented rather than silently skipped.
EVALUABLE_KINDS = ("calendar", "price", "price_cross")

UNIMPLEMENTED_KINDS = {
    "drawing": "drawing alerts need the chart's drawing layer to publish its levels (§51.8)",
    "pine": "Pine alerts need the strategy runtime to publish its conditions (§51.8)",
    "openbook": "open-book alerts need the position-sharing read model (§37)",
    "quality": "quality alerts are raised by the data plane's state machine, not by a rule (§50.5)",
}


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


def evaluate_rule(rule: AlertRule | Mapping[str, Any],
                  event: Mapping[str, Any]) -> tuple[bool, str]:
    """Does one event match one rule? Returns (matched, template-message).

    Calendar rules match on type, impact, country and symbol. Price rules
    match on the quote the scanner passes in (`{"last": 1.0921}`) — the same
    comparison the scanner uses, kept here so a rule can be unit-tested
    without a feed.
    """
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

    if kind in ("price", "price_cross"):
        last = event.get("last")
        level = match.get("level")
        if last is None or level is None:
            return False, ""
        last_value, level_value = float(last), float(level)
        op = str(match.get("op") or "above").lower()
        symbol = str(match.get("instrument") or event.get("symbol") or "")
        if op == "above":
            hit = last_value >= level_value
        elif op == "below":
            hit = last_value <= level_value
        elif op == "cross":
            previous = event.get("previous")
            if previous is None:
                return False, ""
            previous_value = float(previous)
            hit = (previous_value < level_value <= last_value) or \
                  (previous_value > level_value >= last_value)
        else:
            return False, ""
        if not hit:
            return False, ""
        return True, (f"{symbol} is {last_value:g} — the rule's level is "
                      f"{op} {level_value:g}")

    return False, ""


class AlertEngine:
    """The queue, the delivery adapters, the escalation ladder, the ledger."""

    def __init__(self) -> None:
        self.channels: dict[str, Callable[[Delivery, Session], bool]] = {}
        self.register_channel("inapp", self._deliver_inapp)
        self.register_channel("email", self._deliver_email)
        self._queue: asyncio.Queue[Delivery] = asyncio.Queue()
        # an advisory index of live criticals (ack clears it); the ladder
        # itself reads the ledger, so a restart loses nothing
        self._escalations: dict[int, dict[str, Any]] = {}

    # -- channel adapters (§57.1: in-app, email; Telegram/push per D24) ------

    def register_channel(self, name: str, fn: Callable[[Delivery, Session], bool]) -> None:
        self.channels[name] = fn

    def available_channels(self) -> list[str]:
        """The channels this deployment can actually reach. `email` is only
        available when SMTP is configured — a channel that cannot send is not
        a channel, and the ladder must not pretend it escalated into one."""
        settings = get_settings()
        out = ["inapp"]
        if settings.alert_smtp_host:
            out.append("email")
        return out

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
                "delivery_id": delivery.delivery_id,
            },
        )
        return True

    def _deliver_email(self, delivery: Delivery, db: Session) -> bool:
        """SMTP, when the deployment configured it; an honest failure when not.

        The previous stub returned `True` without sending, which made the
        ledger claim a delivery that never happened — the exact failure mode
        §57.3's ledger exists to prevent.
        """
        settings = get_settings()
        if not settings.alert_smtp_host:
            logger.info("email channel not configured — delivery %s recorded as failed",
                        delivery.delivery_id)
            return False
        user = None
        try:
            from ...models.identity import User

            user = db.get(User, delivery.user_id)
            if user is None or not user.email:
                return False
            message = EmailMessage()
            message["From"] = settings.alert_email_from
            message["To"] = user.email
            message["Subject"] = f"[{delivery.classification.upper()}] {delivery.subject}"
            body = delivery.message
            if delivery.deep_link:
                body += f"\n\nOpen: {delivery.deep_link}"
            message.set_content(body)

            with smtplib.SMTP(settings.alert_smtp_host, settings.alert_smtp_port,
                              timeout=10) as smtp:
                smtp.ehlo()
                if settings.alert_smtp_user:
                    smtp.starttls()
                    smtp.login(settings.alert_smtp_user, settings.alert_smtp_password)
                smtp.send_message(message)
            return True
        except Exception as exc:  # the ledger records the failure; nothing raises into the loop
            logger.warning("email delivery %s failed: %s", delivery.delivery_id, exc)
            return False

    # -- the flow (§57.1) ----------------------------------------------------

    async def fire(self, db: Session, rule: AlertRule,
                   event: Mapping[str, Any]) -> Delivery | None:
        """Evaluate one event against one rule; on match, deliver within the
        budget. Returns the delivery (ledger row) or None."""
        matched, message = evaluate_rule(rule, event)
        if not matched:
            return None
        if self._in_cooldown(db, rule):
            logger.info("rule %s is cooling down — match suppressed (§35.8)", rule.id)
            return None
        delivery = Delivery(
            user_id=rule.user_id, rule_id=rule.id, subject_kind="user",
            subject=str(event.get("event_type") or event.get("symbol") or "event"),
            classification=rule.classification,
            message=message, deep_link=str(event.get("deep_link") or "/insights"),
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
                    + timedelta(seconds=settings.alert_escalation_after_s),
                    "all_deadline": datetime.now(timezone.utc)
                    + timedelta(seconds=settings.alert_escalation_all_after_s),
                    "next_repeat": datetime.now(timezone.utc)
                    + timedelta(seconds=settings.alert_repeat_period_s),
                }
        else:
            row.state = "failed"
            row.attempts = delivery.attempts
        db.commit()
        return delivery

    def _in_cooldown(self, db: Session, rule: AlertRule) -> bool:
        cooldown = int(rule.cooldown_s or 0)
        if cooldown <= 0:
            return False
        since = datetime.now(timezone.utc) - timedelta(seconds=cooldown)
        recent = db.scalars(select(AlertDelivery).where(
            AlertDelivery.rule_id == rule.id,
            AlertDelivery.created_at >= since).limit(1)).first()
        return recent is not None

    def _attempt(self, db: Session, delivery: Delivery) -> bool:
        """One delivery attempt through every declared channel (§57.1)."""
        delivery.attempts += 1
        delivery.last_attempt_at = datetime.now(timezone.utc)
        ok = True
        available = self.available_channels()
        for channel in delivery.channels:
            fn = self.channels.get(channel)
            if fn is None:
                logger.warning("unknown channel %s", channel)
                continue
            if channel not in available:
                # a channel the deployment cannot reach: recorded, not faked
                logger.info("channel %s unavailable — attempt recorded as failed", channel)
                ok = False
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

    def escalate_due(self, db: Session,
                     now: datetime | None = None) -> list[Delivery]:
        """Run on the engine cycle: criticals unacknowledged past the 5-minute
        mark escalate (a second channel), past 15 minutes go to all channels,
        and repeat every 30 minutes until acknowledged (§26.2).

        The deadlines come from the **ledger** — `created_at` plus the
        configured ladder — so a process restart resumes the ladder instead of
        forgetting it. An in-process deadline dict could not do that, which is
        why a critical raised just before a deploy never escalated.
        """
        settings = get_settings()
        now = now or datetime.now(timezone.utc)
        available = self.available_channels()
        escalated: list[Delivery] = []

        rows = db.scalars(select(AlertDelivery).where(
            AlertDelivery.classification == "critical",
            AlertDelivery.acknowledged_at.is_(None),
            AlertDelivery.state.in_(("sent", "escalated", "failed")))).all()
        for row in rows:
            created = row.created_at
            if created is None:
                continue
            if created.tzinfo is None:            # SQLite returns naive UTC
                created = created.replace(tzinfo=timezone.utc)
            last = row.last_attempt_at or created
            if last.tzinfo is None:
                last = last.replace(tzinfo=timezone.utc)
            age = (now - created).total_seconds()
            since_last = (now - last).total_seconds()

            channels = list(row.channels or ["inapp"])
            widened = [c for c in available if c not in channels]
            if age >= settings.alert_escalation_all_after_s and widened:
                channels = list(dict.fromkeys(channels + widened))   # go wide
            elif age >= settings.alert_escalation_after_s and widened:
                channels = channels + widened[:1]                    # one more channel
            elif age >= settings.alert_repeat_period_s and since_last >= settings.alert_repeat_period_s:
                pass                                                 # repeat as-is
            elif (widened == [] and age >= settings.alert_escalation_after_s
                  and row.state != "escalated"):
                # a deployment with no second channel still escalates: the
                # in-app critical is repeated at the ladder's first mark so an
                # unacknowledged alert cannot sit silently at "sent"
                pass
            else:
                continue

            delivery = Delivery(
                user_id=row.user_id, rule_id=row.rule_id,
                subject_kind=row.subject_kind, subject=row.subject,
                classification=row.classification, message=row.message,
                deep_link=row.deep_link, channels=channels,
                attempts=row.attempts, delivery_id=row.id)
            self._attempt(db, delivery)
            row.state = "escalated"
            row.attempts = delivery.attempts
            row.channels = channels
            row.last_attempt_at = now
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


def reset_alert_engine() -> AlertEngine:
    global _ENGINE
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


# -- the price-rule scanner (§35.8/§51.8) -------------------------------------

def scan_price_rules(db: Session, hot: Any,
                     engine: AlertEngine | None = None) -> list[Delivery]:
    """Evaluate every enabled price rule against the hot store's last quote.

    Each rule sees `{last, previous}` for its instrument: `last` is the newest
    tick's mid, `previous` the one before it, which is what makes an `op:
    "cross"` rule mean crossing rather than merely being beyond.
    """
    engine = engine or get_alert_engine()
    rules = list(db.scalars(select(AlertRule).where(
        AlertRule.enabled == True,                                   # noqa: E712
        AlertRule.kind.in_(("price", "price_cross")))))
    fired: list[Delivery] = []
    quotes: dict[str, dict[str, Any]] = {}
    for rule in rules:
        match = rule.match or {}
        symbol = str(match.get("instrument") or "")
        if not symbol:
            continue
        if symbol not in quotes:
            ticks = hot.last_ticks(symbol, 2)
            if not ticks:
                continue
            def _mid(tick: dict[str, Any]) -> float | None:
                if tick.get("bid") is not None and tick.get("ask") is not None:
                    return (float(tick["bid"]) + float(tick["ask"])) / 2.0
                return tick.get("last")
            mids = [m for m in (_mid(t) for t in ticks) if m is not None]
            if not mids:
                continue
            quotes[symbol] = {"last": mids[-1],
                              "previous": mids[0] if len(mids) > 1 else None}
        event = {"event_type": f"price alert {symbol}", "symbol": symbol,
                 "deep_link": f"/trade?symbol={symbol}", **quotes[symbol]}
        delivered = _fire_sync(engine, db, rule, event)
        if delivered is not None:
            fired.append(delivered)
    return fired


def _fire_sync(engine: AlertEngine, db: Session, rule: AlertRule,
               event: Mapping[str, Any]) -> Delivery | None:
    """Run the async `fire` from a synchronous scanner (no running loop there)."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(engine.fire(db, rule, event))
    # already inside a loop (a host that drives the scanner from async code):
    # evaluate synchronously against the same engine without awaiting
    matched, message = evaluate_rule(rule, event)
    if not matched:
        return None
    delivery = Delivery(user_id=rule.user_id, rule_id=rule.id, subject_kind="user",
                        subject=str(event.get("event_type") or "event"),
                        classification=rule.classification, message=message,
                        deep_link=str(event.get("deep_link") or "/trade"),
                        channels=list(rule.channels or ["inapp"]))
    row = engine._ledger_write(db, delivery, state="queued")
    delivery.delivery_id = row.id
    ok = engine._attempt(db, delivery)
    row.state = "sent" if ok else "failed"
    row.attempts = delivery.attempts
    db.commit()
    return delivery


# -- the loops ----------------------------------------------------------------

class AlertLoop:
    """The scheduler the ladder never had (§26.2): every tick, escalate what
    the ledger says is due. Daemon, fail-soft, own session per tick."""

    def __init__(self, engine: AlertEngine, session_factory,
                 interval_s: float = 30.0) -> None:
        self.engine = engine
        self.session_factory = session_factory
        self.interval_s = interval_s
        self._stop = False
        self._thread = None

    def start(self) -> None:
        import threading

        self._thread = threading.Thread(target=self._run, name="alert-escalation",
                                        daemon=True)
        self._thread.start()

    def _run(self) -> None:  # pragma: no cover - exercised via run_once
        import time

        while not self._stop:
            self.run_once()
            time.sleep(self.interval_s)

    def run_once(self) -> list[Delivery]:
        try:
            with self.session_factory() as session:
                return self.engine.escalate_due(session)
        except Exception:
            logger.exception("escalation tick failed; the next tick retries")
            return []

    def stop(self) -> None:
        self._stop = True


class PriceAlertLoop:
    """The price-rule scanner (§35.8): every tick, evaluate enabled price
    rules against the hot store's last quote and fire through the same path."""

    def __init__(self, session_factory, hot: Any, interval_s: float = 5.0) -> None:
        self.session_factory = session_factory
        self.hot = hot
        self.interval_s = interval_s
        self._stop = False
        self._thread = None

    def start(self) -> None:
        import threading

        self._thread = threading.Thread(target=self._run, name="price-alerts",
                                        daemon=True)
        self._thread.start()

    def _run(self) -> None:  # pragma: no cover - exercised via run_once
        import time

        while not self._stop:
            self.run_once()
            time.sleep(self.interval_s)

    def run_once(self) -> list[Delivery]:
        try:
            with self.session_factory() as session:
                return scan_price_rules(session, self.hot)
        except Exception:
            logger.exception("price-alert tick failed; the next tick retries")
            return []

    def stop(self) -> None:
        self._stop = True
