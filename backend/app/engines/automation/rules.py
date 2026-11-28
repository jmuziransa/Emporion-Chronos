"""Trigger DSL + action execution for the automation engine.

Triggers look like ``{"metric": "daily_drawdown_pct", "op": ">", "value": 3}``
with ops ``> < >= <= == !=``.  Available metrics (computed by the service):

``daily_drawdown_pct, daily_pnl, open_positions, equity, engine_down (bool),
time_utc_hhmm ("HH:MM"), news_window (bool)``.

Actions look like ``{"type": "close_all", ...}`` — see :func:`execute_actions`
for the full set (close_all, pause_copier, set_kill_switch, notify,
pause_engine, pause_strategies).  Every action failure is suppressed and
logged; a failing action never blocks the rest of the batch.
"""
from __future__ import annotations

import contextlib
import logging
from datetime import datetime, timezone

log = logging.getLogger("emporion.automation")

OPS = (">", "<", ">=", "<=", "==", "!=")


def _coerce_pair(current, value):
    """Best-effort type alignment for a comparison; None when incomparable."""
    # bool first (bool is an int subclass — must not be treated as numeric)
    if isinstance(current, bool) or isinstance(value, bool):
        def _as_bool(v):
            if isinstance(v, bool):
                return v
            if isinstance(v, (int, float)):
                return bool(v)
            if isinstance(v, str):
                return v.strip().lower() in ("1", "true", "yes", "on")
            return None
        a, b = _as_bool(current), _as_bool(value)
        if a is None or b is None:
            return None
        return a, b
    if isinstance(current, (int, float)) and isinstance(value, (int, float)):
        return float(current), float(value)
    if isinstance(current, str) or isinstance(value, str):
        return str(current), str(value)
    if current is None or value is None:
        return None
    return current, value


def evaluate_trigger(trigger: dict, metrics: dict) -> bool:
    """Evaluate ``{"metric","op","value"}`` against a metrics snapshot."""
    if not isinstance(trigger, dict):
        return False
    metric = trigger.get("metric")
    op = str(trigger.get("op") or "==")
    if op not in OPS:
        return False
    if not isinstance(metrics, dict) or metric not in metrics:
        return False
    pair = _coerce_pair(metrics[metric], trigger.get("value"))
    if pair is None:
        return False
    current, value = pair
    try:
        if op == ">":
            return current > value
        if op == "<":
            return current < value
        if op == ">=":
            return current >= value
        if op == "<=":
            return current <= value
        if op == "==":
            return current == value
        if op == "!=":
            return current != value
    except TypeError:
        return False
    return False


# ---------------------------------------------------------------- actions
async def _act_close_all(ctx: dict, action: dict) -> str:
    """Close every open position of the rule's user (shared trading service)."""
    db = ctx.get("db")
    user_id = ctx.get("user_id")
    closed = attempted = 0
    with contextlib.suppress(Exception):
        from ...services import trading  # shared service layer (like copying)

        positions = db.query(
            "SELECT id FROM positions WHERE user_id=? AND status='open'",
            (user_id,))
        for pos in positions:
            attempted += 1
            try:
                await trading.close_position(
                    db, ctx.get("bus"), ctx.get("brokers") or {}, user_id,
                    pos["id"])
                closed += 1
            except Exception as exc:  # noqa: BLE001 — one leg must not block
                log.warning("close_all: position %s failed: %s", pos["id"], exc)
    return f"close_all:{closed}/{attempted}"


def _act_pause_copier(ctx: dict, action: dict) -> str:
    db = ctx.get("db")
    copier_id = action.get("copier_id")
    if copier_id:
        cur = db.execute(
            "UPDATE copiers SET status='paused', updated_at=? WHERE id=?",
            (_utcnow_iso(), copier_id))
        n = cur.rowcount if cur.rowcount is not None else 1
    else:
        cur = db.execute(
            "UPDATE copiers SET status='paused', updated_at=? WHERE user_id=? "
            "AND status='active'", (_utcnow_iso(), ctx.get("user_id")))
        n = cur.rowcount if cur.rowcount is not None else 0
    return f"pause_copier:{n}"


def _act_set_kill_switch(ctx: dict, action: dict) -> str:
    db = ctx.get("db")
    bus = ctx.get("bus")
    on = bool(action.get("value", True))
    db.set_state("kill_switch", "1" if on else "0")
    with contextlib.suppress(Exception):
        bus.emit(None, "kill_switch", {"on": on, "by": "automation"})
    return f"set_kill_switch:{str(on).lower()}"


async def _act_notify(ctx: dict, action: dict) -> str:
    """Send a notification via the notifications engine (outbox fallback)."""
    db = ctx.get("db")
    hub = ctx.get("hub")
    user_id = ctx.get("user_id")
    subject = str(action.get("subject") or "Automation alert")
    body = str(action.get("body") or "")
    sent = False
    notif = getattr(hub, "notifications", None) if hub is not None else None
    if notif is not None and hasattr(notif, "send"):
        with contextlib.suppress(Exception):
            result = notif.send(user_id, subject, body)
            if hasattr(result, "__await__"):  # async sender — fire politely
                with contextlib.suppress(Exception):
                    result.close()
            sent = True
    if not sent:
        # beta fallback: the notifications outbox (status not_configured)
        with contextlib.suppress(Exception):
            from ...database import new_id

            db.execute(
                "INSERT INTO notification_outbox(id,user_id,channel_id,"
                "channel_kind,subject,body,status,meta,created_at) "
                "VALUES(?,?,NULL,'automation',?,?, 'not_configured', '{}', ?)",
                (new_id(), user_id, subject, body, _utcnow_iso()))
    return "notify"


def _act_pause_engine(ctx: dict, action: dict) -> str:
    """Set the ``engine_<name>_paused`` state flag supervisors honor."""
    db = ctx.get("db")
    bus = ctx.get("bus")
    engine_name = str(action.get("engine") or "").strip()
    if not engine_name:
        return "pause_engine:skipped(no engine name)"
    db.set_state(f"engine_{engine_name}_paused", "1")
    with contextlib.suppress(Exception):
        bus.emit(None, "engine.paused", {"engine": engine_name, "by": "automation"})
    return f"pause_engine:{engine_name}"


def _act_pause_strategies(ctx: dict, action: dict) -> str:
    db = ctx.get("db")
    user_id = ctx.get("user_id")
    cur = db.execute(
        "UPDATE strategies SET status='paused', updated_at=? WHERE user_id=? "
        "AND status='active'", (_utcnow_iso(), user_id))
    n = cur.rowcount if cur.rowcount is not None else 0
    with contextlib.suppress(Exception):  # lab strategies too (v3 table)
        cur2 = db.execute(
            "UPDATE lab_strategies SET status='paused', updated_at=? "
            "WHERE user_id=? AND status='active'", (_utcnow_iso(), user_id))
        n += cur2.rowcount if cur2.rowcount is not None else 0
    return f"pause_strategies:{n}"


async def execute_actions(actions: list, ctx: dict) -> list[str]:
    """Run an action batch; returns the list of taken actions (strings).

    ``ctx`` carries ``db``, ``bus``, ``hub``, ``brokers`` and ``user_id``.
    Failures are suppressed per action (logged) so the batch always completes.
    """
    taken: list[str] = []
    for action in actions or []:
        if not isinstance(action, dict):
            continue
        atype = str(action.get("type") or "")
        try:
            if atype == "close_all":
                taken.append(await _act_close_all(ctx, action))
            elif atype == "pause_copier":
                taken.append(_act_pause_copier(ctx, action))
            elif atype == "set_kill_switch":
                taken.append(_act_set_kill_switch(ctx, action))
            elif atype == "notify":
                taken.append(await _act_notify(ctx, action))
            elif atype == "pause_engine":
                taken.append(_act_pause_engine(ctx, action))
            elif atype == "pause_strategies":
                taken.append(_act_pause_strategies(ctx, action))
            else:
                log.warning("unknown automation action type: %r", atype)
        except Exception as exc:  # noqa: BLE001 — actions never propagate
            log.warning("action %s failed: %s", atype, exc)
    return taken


def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
