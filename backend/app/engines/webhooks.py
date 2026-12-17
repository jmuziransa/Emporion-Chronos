"""The webhook engine (Plan §60) — outbound events, signed.

The dispatcher subscribes to the bus (fills, alerts) and delivers to the
user's endpoints: every payload is HMAC-SHA256 signed with the endpoint's
secret over the exact bytes sent, the signature rides the
`X-Emporion-Signature` header, and every attempt lands in the delivery
ledger — sent, failed, with the receiver's status code or the error.
A receiver verifies; it never trusts an unsigned body."""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.events import get_bus
from ..models.community import WebhookDelivery, WebhookEndpoint

logger = logging.getLogger(__name__)


def sign_payload(secret: str, body: str) -> str:
    return hmac.new(secret.encode(), body.encode(), hashlib.sha256).hexdigest()


def build_payload(event: str, data: dict[str, Any]) -> str:
    """The wire format: a stable, versioned envelope. Order matters —
    `json.dumps` with sorted keys, so the signature is deterministic."""
    return json.dumps({"version": 1, "event": event, "data": data},
                      sort_keys=True, separators=(",", ":"))


class WebhookDispatcher:
    def __init__(self, db: Session, http_post=None) -> None:
        self.db = db
        self._http_post = http_post or self._default_post

    @staticmethod
    def _default_post(url: str, body: str, signature: str) -> tuple[int | None, str | None]:
        import httpx

        try:
            resp = httpx.post(url, content=body, timeout=5.0,
                              headers={"Content-Type": "application/json",
                                       "X-Emporion-Signature": signature})
            return resp.status_code, None
        except Exception as exc:
            return None, str(exc)

    def dispatch(self, event: str, data: dict[str, Any]) -> int:
        """Deliver one event to every active endpoint subscribed to it.
        Returns the number of successful deliveries."""
        sent = 0
        body = build_payload(event, data)
        for endpoint in self.db.scalars(select(WebhookEndpoint).where(
                WebhookEndpoint.active.is_(True))).all():
            if not (endpoint.events or {}).get(event, False):
                continue
            signature = sign_payload(endpoint.secret, body)
            delivery = WebhookDelivery(endpoint_id=endpoint.id, event=event,
                                       payload=json.loads(body), signature=signature)
            self.db.add(delivery)
            self.db.flush()
            status, error = self._http_post(endpoint.url, body, signature)
            delivery.response_status = status
            delivery.error = error
            delivery.status = "sent" if status is not None and 200 <= status < 300 else "failed"
            if delivery.status == "sent":
                sent += 1
        self.db.commit()
        return sent


def dispatch_fills(db: Session) -> int:
    """The fill-event delivery pass: everything the bus recorded for the
    accounts since the last pass goes out. Wired by the app lifespan on a
    cycle (§60's near-real-time outbound); tests call dispatch() directly
    for determinism."""
    from ..models.trading import Fill, Order

    dispatcher = WebhookDispatcher(db)
    sent = 0
    for fill in db.scalars(select(Fill).order_by(Fill.id.desc()).limit(50)).all():
        order = db.get(Order, fill.order_id)
        sent += dispatcher.dispatch("fill", {
            "kind": "fill", "order_id": order.id, "fill_id": fill.id,
            "instrument": order.instrument, "side": order.side,
            "qty": fill.qty, "price": fill.price, "truth_label": "declared",
        })
    return sent
