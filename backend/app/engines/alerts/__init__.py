"""The alert engine — Plan §57 (notification and escalation flows) with the
Phase 0 gate: a calendar event alert delivered to a logged-in user within
2 seconds (§42.5).

Every alert source emits an alert event with a classification (info,
warning, critical) and a subject (user, account, group, symbol, platform).
The event lands in the alert queue; the delivery engine matches the event to
the user's channels and preferences; delivery happens within the 2-second
budget for critical events. A critical event unacknowledged for 5 minutes
escalates: a second channel, then repeats (§26.2: 15 min goes wide, 30-min
repeats). The delivery ledger records every attempt (§57.3).

The escalation ladder and the price-rule scanner are scheduled by
`AlertLoop` and `PriceAlertLoop` from the app's lifespan — before this, both
were code that only tests called.
"""

from .engine import (AlertEngine, AlertLoop, Delivery, EvaluateResult,
                     PriceAlertLoop, evaluate_rule, fire_calendar_event,
                     get_alert_engine, reset_alert_engine, scan_price_rules)

__all__ = ["AlertEngine", "AlertLoop", "Delivery", "EvaluateResult",
           "PriceAlertLoop", "evaluate_rule", "fire_calendar_event",
           "get_alert_engine", "reset_alert_engine", "scan_price_rules"]
