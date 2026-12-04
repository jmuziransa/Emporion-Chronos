"""Notifications engine — channel CRUD, templated sends, outbox.

ZEROED BY DEFAULT (beta): no channel carries credentials.  Every send is
routed to the user's enabled channels; a channel without configuration (or a
platform without any channel — the default) lands in ``notification_outbox``
with status ``not_configured``.  **Sending never raises and never blocks.**

Real senders exist but stay inert until the corresponding settings
placeholders are filled:
  * email    -> aiosmtplib SMTP (optional dependency, lazily imported)
  * telegram -> Bot API sendMessage (httpx, 3s timeout)
  * discord  -> incoming webhook (httpx, 3s timeout)
  * webhook  -> generic POST to the URL in the channel config

Channel config JSON (credentials come from settings, not the channel row):
    email    {"to": "user@example.com"}
    telegram {"chat_id": "123456"}
    discord  {"url": "https://discord.com/api/webhooks/..."}
    webhook  {"url": "https://example.com/hook"}
"""
from __future__ import annotations

import asyncio
import contextlib
import inspect
from typing import Any

from ...database import Database, new_id, now
from ...events import EventBus
from .channels import CHANNEL_KINDS, CHANNEL_SENDERS

# ---------------------------------------------------------------- templates
TEMPLATES: dict[str, tuple[str, str]] = {
    "trade_filled": (
        "Trade filled: {symbol} {side} {volume} @ {price}",
        "Your {side} order on {symbol} was filled.\n"
        "Volume: {volume}\nPrice: {price}\nAccount: {account}\nPnL: {pnl}",
    ),
    "drawdown_alert": (
        "Drawdown alert: {drawdown_pct}% on {account}",
        "Account {account} has breached the drawdown guard.\n"
        "Current drawdown: {drawdown_pct}%\nEquity: {equity}\nBalance: {balance}",
    ),
    "engine_down": (
        "Engine down: {engine}",
        "Engine '{engine}' reported a failure.\nDetail: {detail}\nAt: {at}",
    ),
    "daily_report": (
        "Daily report: {date}",
        "PnL: {pnl}\nTrades: {trades}\nWin rate: {win_rate}\nAccounts: {accounts}",
    ),
}


class _SafeFormatDict(dict):  # type: ignore[type-arg]
    """str.format_map fallback that keeps unknown placeholders literal."""

    def __missing__(self, key: str) -> str:
        return "{" + key + "}"


def render_template(kind: str, ctx: dict[str, Any] | None = None) -> tuple[str, str]:
    """Render (subject, body) for a template kind; unknown keys stay literal
    and unknown kinds fall back to a generic message (never raises)."""
    subject_tpl, body_tpl = TEMPLATES.get(
        kind, ("Notification: {kind}", "No template for kind '{kind}'."))
    safe = _SafeFormatDict({"kind": kind})
    safe.update(ctx or {})
    try:
        return subject_tpl.format_map(safe), body_tpl.format_map(safe)
    except (ValueError, KeyError):  # pragma: no cover — format_map never raises
        return f"Notification: {kind}", str(ctx or {})


async def notify_template(hub: Any, user_id: str | None, kind: str,
                          ctx: dict[str, Any] | None = None) -> bool:
    """Best-effort template send via ``hub.notifications`` — the producer hook
    used by trading fills, the equity guard and monitoring (never raises,
    returns False when the engine is absent so callers can log)."""
    notif = getattr(hub, "notifications", None) if hub is not None else None
    if notif is None:
        return False
    with contextlib.suppress(Exception):
        fn = getattr(notif, "send_template", None)
        if not callable(fn):
            return False
        result = fn(user_id, kind, ctx)
        if inspect.isawaitable(result):
            await result
        return True
    return False


class NotificationEngine:
    """Alert routing with per-user channels + global settings fallback."""

    name = "notifications"

    def __init__(self, db: Database, bus: EventBus, brokers: dict | None = None,
                 settings_obj: Any = None, hub: Any = None):
        self.db = db
        self.bus = bus
        self.brokers = brokers or {}
        self.settings = settings_obj
        self.hub = hub
        self._started = False
        self.started_at: str | None = None
        self.sent_count = 0
        self.last_error: str | None = None

    # ------------------------------------------------------------ lifecycle
    async def start(self) -> None:
        if self._started:
            return
        self._started = True
        self.started_at = now()

    async def stop(self) -> None:
        self._started = False

    async def run_cycle(self) -> dict | None:
        """Notifications are event-driven — the supervision tick is a no-op."""
        return {"noop": True}

    def status(self) -> dict:
        try:
            channels = self.db.one("SELECT COUNT(*) AS n FROM notification_channels")["n"]
            outbox = self.db.one("SELECT COUNT(*) AS n FROM notification_outbox")["n"]
        except Exception:  # noqa: BLE001 — status never raises
            channels = outbox = 0
        return {
            "name": self.name,
            "state": "running" if self._started else "idle",
            "channels": channels,
            "outbox": outbox,
            "sent": self.sent_count,
            "last_error": self.last_error,
        }

    # ------------------------------------------------------------ channels
    def list_channels(self, user_id: str, kind: str | None = None) -> list[dict[str, Any]]:
        """All channels of a user (optionally filtered by kind)."""
        if kind:
            rows = self.db.query(
                "SELECT * FROM notification_channels WHERE user_id=? AND kind=? "
                "ORDER BY created_at", (user_id, kind))
        else:
            rows = self.db.query(
                "SELECT * FROM notification_channels WHERE user_id=? ORDER BY created_at",
                (user_id,))
        return [self._channel_row(r) for r in rows]

    def get_channel(self, user_id: str, channel_id: str) -> dict[str, Any] | None:
        row = self.db.one(
            "SELECT * FROM notification_channels WHERE user_id=? AND id=?",
            (user_id, channel_id))
        return self._channel_row(row) if row else None

    def create_channel(self, user_id: str, kind: str, label: str = "",
                       config: dict[str, Any] | None = None,
                       enabled: bool = True) -> dict[str, Any]:
        """Create a channel.  Empty config = simulated (not configured)."""
        if kind not in CHANNEL_KINDS:
            raise ValueError(f"kind must be one of {CHANNEL_KINDS}")
        cid = new_id()
        self.db.execute(
            "INSERT INTO notification_channels(id, user_id, kind, label, config, enabled, "
            "created_at) VALUES(?,?,?,?,?,?,?)",
            (cid, user_id, kind, label or kind.title(),
             Database.j(config or {}), 1 if enabled else 0, now()),
        )
        out = self.get_channel(user_id, cid)
        assert out is not None
        return out

    def update_channel(self, user_id: str, channel_id: str, *,
                       label: str | None = None,
                       config: dict[str, Any] | None = None,
                       enabled: bool | None = None) -> dict[str, Any] | None:
        """Patch label/config/enabled; returns the updated row or None."""
        row = self.db.one(
            "SELECT * FROM notification_channels WHERE user_id=? AND id=?",
            (user_id, channel_id))
        if row is None:
            return None
        if label is not None:
            self.db.execute("UPDATE notification_channels SET label=? WHERE id=?",
                            (label, channel_id))
        if config is not None:
            self.db.execute("UPDATE notification_channels SET config=? WHERE id=?",
                            (Database.j(config), channel_id))
        if enabled is not None:
            self.db.execute("UPDATE notification_channels SET enabled=? WHERE id=?",
                            (1 if enabled else 0, channel_id))
        return self.get_channel(user_id, channel_id)

    def delete_channel(self, user_id: str, channel_id: str) -> bool:
        cur = self.db.execute(
            "DELETE FROM notification_channels WHERE user_id=? AND id=?",
            (user_id, channel_id))
        return cur.rowcount > 0

    @staticmethod
    def _channel_row(row: Any) -> dict[str, Any]:
        return {
            "id": row["id"], "user_id": row["user_id"], "kind": row["kind"],
            "label": row["label"], "config": Database.pj(row["config"], {}) or {},
            "enabled": bool(row["enabled"]), "created_at": row["created_at"],
        }

    # ------------------------------------------------------------ sending
    def _virtual_channels(self) -> list[dict[str, Any]]:
        """Global settings fallback used when the user has NO channels."""
        out: list[dict[str, Any]] = []
        if getattr(self.settings, "notifications_smtp_host", ""):
            out.append({"id": None, "kind": "email", "config": {}})
        if getattr(self.settings, "notifications_telegram_token", ""):
            out.append({"id": None, "kind": "telegram",
                        "config": {"chat_id":
                                   getattr(self.settings, "notifications_telegram_chat_id", "")}})
        if getattr(self.settings, "notifications_discord_webhook", ""):
            out.append({"id": None, "kind": "discord",
                        "config": {"url":
                                   getattr(self.settings, "notifications_discord_webhook", "")}})
        return out

    async def send(self, user_id: str, subject: str, body: str,
                   kinds: list[str] | None = None) -> list[dict[str, Any]]:
        """Route a message to the user's enabled channels and ALWAYS write an
        outbox row per channel (status sent|not_configured|failed).

        Resolution order: user's enabled channels (filtered by ``kinds``),
        then the global settings channels, then a single ``not_configured``
        row with channel_kind "none" when nothing exists at all.
        """
        try:
            channels = [c for c in self.list_channels(user_id) if c["enabled"]]
            if kinds:
                channels = [c for c in channels if c["kind"] in set(kinds)]
            if not channels:
                channels = self._virtual_channels()
            if not channels:
                return [self._outbox_row(user_id, None, "none", subject, body,
                                         "not_configured",
                                         {"reason": "no notification channels configured"})]

            results: list[dict[str, Any]] = []
            for ch in channels:
                sender = CHANNEL_SENDERS.get(ch["kind"])
                if sender is None:
                    outcome = {"status": "failed",
                               "reason": f"unknown channel kind '{ch['kind']}'"}
                else:
                    try:
                        outcome = await sender(ch.get("config") or {}, self.settings,
                                               subject, body)
                    except Exception as exc:  # noqa: BLE001 — sending never raises
                        outcome = {"status": "failed",
                                   "reason": f"{type(exc).__name__}: {exc}"}
                status = outcome.get("status", "failed")
                if status not in ("sent", "not_configured", "failed"):
                    status = "failed"
                row = self._outbox_row(user_id, ch.get("id"), ch["kind"], subject, body,
                                       status, outcome)
                results.append(row)
                if status == "sent":
                    self.sent_count += 1
            return results
        except Exception as exc:  # noqa: BLE001 — absolute fallback, never raise
            self.last_error = f"{type(exc).__name__}: {exc}"
            return [self._outbox_row(user_id, None, "none", subject, body, "failed",
                                     {"reason": self.last_error})]

    async def send_template(self, user_id: str, kind: str,
                            ctx: dict[str, Any] | None = None,
                            kinds: list[str] | None = None) -> list[dict[str, Any]]:
        """Render a template and send it (convenience wrapper)."""
        subject, body = render_template(kind, ctx)
        return await self.send(user_id, subject, body, kinds=kinds)

    async def test_send(self, user_id: str, kind: str = "test") -> list[dict[str, Any]]:
        """Send a test notification (template kind or literal subject)."""
        if kind in TEMPLATES:
            ctx = {
                "symbol": "EURUSD", "side": "buy", "volume": 0.1, "price": 1.10,
                "account": "demo", "pnl": 0.0, "drawdown_pct": 0.0, "equity": 0.0,
                "balance": 0.0, "engine": "test", "detail": "test notification",
                "at": now(), "date": now()[:10], "trades": 0, "win_rate": "0%",
                "accounts": 0,
            }
            return await self.send_template(user_id, kind, ctx)
        return await self.send(user_id, f"[test] {kind}", "Chronos test notification.")

    # ------------------------------------------------------------ outbox
    def _outbox_row(self, user_id: str | None, channel_id: str | None, channel_kind: str,
                    subject: str, body: str, status: str,
                    meta: dict[str, Any]) -> dict[str, Any]:
        oid = new_id()
        ts = now()
        payload = {k: v for k, v in (meta or {}).items()
                   if k not in ("status",)} if isinstance(meta, dict) else {}
        payload["status"] = status
        with contextlib.suppress(Exception):
            self.db.execute(
                "INSERT INTO notification_outbox(id, user_id, channel_id, channel_kind, "
                "subject, body, status, meta, created_at) VALUES(?,?,?,?,?,?,?,?,?)",
                (oid, user_id, channel_id, channel_kind, subject, body, status,
                 Database.j(payload), ts),
            )
        return {"id": oid, "user_id": user_id, "channel_id": channel_id,
                "channel_kind": channel_kind, "subject": subject, "body": body,
                "status": status, "meta": payload, "created_at": ts}

    def outbox(self, user_id: str, limit: int = 100) -> list[dict[str, Any]]:
        """Recent outbox entries of a user."""
        rows = self.db.query(
            "SELECT * FROM notification_outbox WHERE user_id=? ORDER BY created_at DESC "
            "LIMIT ?", (user_id, limit))
        return [{
            "id": r["id"], "user_id": r["user_id"], "channel_id": r["channel_id"],
            "channel_kind": r["channel_kind"], "subject": r["subject"], "body": r["body"],
            "status": r["status"], "meta": Database.pj(r["meta"], {}) or {},
            "created_at": r["created_at"],
        } for r in rows]

    # ------------------------------------------------------------ compat
    async def notify_all(self, subject: str, body: str,
                         user_ids: list[str] | None = None) -> None:
        """Fire-and-forget broadcast used by other engines (never raises)."""
        for uid in user_ids or []:
            with contextlib.suppress(Exception):
                await self.send(uid, subject, body)

    async def _noop_sleep(self) -> None:  # pragma: no cover — utility
        await asyncio.sleep(0)
