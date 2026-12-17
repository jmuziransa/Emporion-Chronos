"""The seven relay rails (Plan §48.2) — applied in a FIXED order, because
the order is the specification:

    1. allowlist      the venue-instrument must be explicitly allowed;
                      EXITS ARE ALWAYS ALLOWED — an instrument removed from
                      the allowlist can still be closed, never trapped
    2. position cap   the account's maximum open positions
    3. daily loss     the account's equity curve for the trading day against
                      its limit; a breach stops new entries and lets exits
                      through
    4. duplicate      the client order id, checked against recent ids so a
                      double-click or a replayed webhook is a rejected
                      duplicate, not two orders
    5. hours          the venue-instrument's session, from instrument metadata
    6. ceiling        orders per day per account — the runaway-bot backstop;
                      counts the order once even under partial fills (§48.14)
    7. kill switch    account-level, venue-level, or platform-level, checked
                      LAST so that no earlier pass can race it (D8)

A rail rejection is an execution event with the rail named and the reason
stated; the user sees which gate stopped the order, and the audit chain
records the same (§48.2). The rails run inside the relay, not inside
surfaces — which is why every surface inherits them without implementing
them."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Mapping

# §48.9's rejection catalog: every rail rejection, its user-facing message,
# and its remedy.
REJECTION_CATALOG: dict[str, dict[str, str]] = {
    "allowlist": {
        "message": "this instrument is not enabled for this account",
        "remedy": "add it in account settings or pick another instrument; "
                  "exits are always allowed, so a position can always be closed",
    },
    "position_cap": {
        "message": "the account's open-position limit is reached",
        "remedy": "close one or raise the cap in settings",
    },
    "daily_loss": {
        "message": "the account's daily loss cutoff has been reached; new entries "
                   "are stopped until the trading day rolls or the cutoff is reset",
        "remedy": "wait for the day to roll, or reset the cutoff after "
                  "acknowledging the breach (the reset is audited, with a cooldown)",
    },
    "duplicate": {
        "message": "an identical intent (same client order id) was already submitted",
        "remedy": "none needed; the first one is live",
    },
    "hours": {
        "message": "the instrument's venue session is closed",
        "remedy": "queue the order for the session open, or trade an instrument "
                  "whose session is open",
    },
    "ceiling": {
        "message": "the account's orders-per-day ceiling is reached",
        "remedy": "wait for the day to roll or raise the ceiling; the ceiling "
                  "exists to stop runaway bots, and its remedy is deliberate friction",
    },
    "kill_switch": {
        "message": "trading is halted on this account, this venue, or the platform",
        "remedy": "the kill switch's page, where whoever flipped it can say why "
                  "and unflip it",
    },
}

RAIL_ORDER = ("allowlist", "position_cap", "daily_loss",
              "duplicate", "hours", "ceiling", "kill_switch")


@dataclass(frozen=True)
class RailRejection(Exception):
    rail: str
    reason: str
    remedy: str = ""

    def __str__(self) -> str:  # pragma: no cover - repr-ish
        return f"[{self.rail}] {self.reason}"


@dataclass
class RailOutcome:
    rail: str
    passed: bool
    detail: str = ""


@dataclass
class RailsResult:
    passed: bool
    outcomes: list[RailOutcome] = field(default_factory=list)
    rejection: RailRejection | None = None


def is_exit(position_qty: float, side: str, qty: float) -> bool:
    """An exit reduces the instrument's exposure: an order against the
    existing net position (opposite side — a partial close or a flip; the
    flip's residual entry-sized tail is priced by the venue, the rail's
    question is only 'does this reduce?'). Same-side orders are entries
    whatever their size — buying more of a long never reduces it. Exits
    are always allowed below the platform kill's everything-off state
    (§48.2)."""
    if position_qty == 0:
        return False
    direction = 1.0 if side == "buy" else -1.0
    return position_qty * direction < 0


def run_rails(*, account: Mapping[str, Any], instrument: str, side: str, qty: float,
              client_order_id: str, recent_order_ids: set[str],
              open_positions: int, orders_today: int,
              day_realized_pnl: float, now: datetime | None = None,
              session_open: bool = True,
              kills_active: Mapping[str, bool] | None = None,
              surface: str = "ticket") -> RailsResult:
    """Run the seven checks in the fixed order. `account` carries the risk
    settings (rails JSON on the accounts table); `kills_active` carries the
    D8 switch state for the account's scope; `surface` tells rail 7 whether
    the intent is the operator's own flatten (D8's second switch). The
    first failure stops the run and names the rail."""
    now = now or datetime.now(timezone.utc)
    rails = account.get("rails") or {}
    outcomes: list[RailOutcome] = []
    result = RailsResult(passed=True, outcomes=outcomes)

    def reject(rail: str, detail: str) -> RailsResult:
        entry = REJECTION_CATALOG[rail]
        result.passed = False
        result.rejection = RailRejection(rail=rail, reason=detail or entry["message"],
                                         remedy=entry["remedy"])
        return result

    position_qty = float(account.get("position_qty_instrument", 0.0))
    exit_order = is_exit(position_qty, side, qty)

    # 1 — allowlist: explicit allow; exits always allowed
    allowlist = list(rails.get("allowlist") or [])
    allowed = (not allowlist) or any(a in ("*", instrument) for a in allowlist)
    if not allowed and not exit_order:
        outcomes.append(RailOutcome("allowlist", False, f"{instrument} not in allowlist"))
        return reject("allowlist", f"{instrument} is not enabled for this account")
    outcomes.append(RailOutcome("allowlist", True,
                                "exit — always allowed" if exit_order else "allowed"))

    # 2 — position cap (entries only; exits never trapped)
    cap = int(rails.get("max_open_positions", 5))
    if not exit_order and open_positions >= cap:
        outcomes.append(RailOutcome("position_cap", False, f"{open_positions} of {cap}"))
        return reject("position_cap", f"the account's open-position limit ({cap}) is reached")
    outcomes.append(RailOutcome("position_cap", True, f"{open_positions}/{cap}"))

    # 3 — daily loss cutoff (§D18: 5% default); breach stops entries, exits pass
    day_start = float(account.get("day_start_equity", account.get("equity", 0.0)) or 0.0)
    limit_pct = float(rails.get("daily_loss_limit", 0.05))
    if not exit_order and day_start > 0 and limit_pct > 0:
        loss = -day_realized_pnl / day_start
        if loss >= limit_pct:
            outcomes.append(RailOutcome("daily_loss", False, f"{loss:.1%} of {limit_pct:.1%}"))
            return reject("daily_loss",
                          "the account's daily loss cutoff has been reached; "
                          "new entries are stopped until the trading day rolls")
        outcomes.append(RailOutcome("daily_loss", True, f"day loss {loss:.1%} < {limit_pct:.1%}"))
    else:
        outcomes.append(RailOutcome("daily_loss", True, "exit or no limit set"))

    # 4 — duplicate protection (client order id vs recent ids)
    if client_order_id in recent_order_ids:
        outcomes.append(RailOutcome("duplicate", False, client_order_id))
        return reject("duplicate", f"an identical intent ({client_order_id}) was already submitted")
    outcomes.append(RailOutcome("duplicate", True, client_order_id))

    # 5 — trading hours (the instrument's session from metadata)
    if not session_open and not exit_order:
        outcomes.append(RailOutcome("hours", False, "session closed"))
        return reject("hours", "the instrument's venue session is closed")
    outcomes.append(RailOutcome("hours", True, "open" if session_open else "exit allowed"))

    # 6 — orders-per-day ceiling (counts the order once, §48.14)
    ceiling = int(rails.get("max_orders_per_day", 200))
    if orders_today >= ceiling:
        outcomes.append(RailOutcome("ceiling", False, f"{orders_today}/{ceiling}"))
        return reject("ceiling", f"the account's orders-per-day ceiling ({ceiling}) is reached")
    outcomes.append(RailOutcome("ceiling", True, f"{orders_today}/{ceiling}"))

    # 7 — kill switch, checked LAST so nothing races it (§48.2, D8)
    kills = kills_active or {}
    active = [k for k in ("platform", "venue", "account") if kills.get(k)]
    if active:
        scope = active[0]
        if surface == "kill":
            # the operator's flatten action itself — the exit D8's second
            # switch exists to make; it proceeds under any halt
            outcomes.append(RailOutcome("kill_switch", True, f"flatten under {scope} kill"))
        elif exit_order and not kills.get("platform"):
            # stop-intents stops NEW intents: an exit still passes at
            # venue/account scope so exposure can be reduced while halted
            outcomes.append(RailOutcome("kill_switch", True, f"exit under {scope} kill"))
        else:
            outcomes.append(RailOutcome("kill_switch", False, scope))
            return reject("kill_switch",
                          f"trading is halted ({scope} kill switch active)")
    else:
        outcomes.append(RailOutcome("kill_switch", True, "clear"))

    return result
