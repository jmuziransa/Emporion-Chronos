"""Notifications engine tests — zeroed-by-default behavior is the contract.

Everything must work with NO channels and NO settings: sends land in the
outbox as `not_configured` and never raise.  The telegram sender is proven
with a monkeypatched httpx that captures the API call.
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.database import Database
from app.engines.notifications import NotificationEngine, render_template
from app.engines.notifications.channels.telegram import send_telegram, telegram_url
from app.events import EventBus

# ------------------------------------------------------------------ fixtures
@pytest.fixture()
def db(tmp_path):
    database = Database(str(tmp_path / "notif.db"))
    yield database
    database.close()


@pytest.fixture()
def bus(db):
    return EventBus(db)


@pytest.fixture()
def engine(db, bus):
    return NotificationEngine(db, bus, settings_obj=SimpleNamespace())


# ------------------------------------------------------------------ channels
def test_channel_crud(engine, db):
    ch = engine.create_channel("u1", "telegram", "My TG", {"chat_id": "42"})
    assert ch["kind"] == "telegram" and ch["label"] == "My TG"
    assert ch["config"] == {"chat_id": "42"} and ch["enabled"] is True

    listed = engine.list_channels("u1")
    assert len(listed) == 1 and listed[0]["id"] == ch["id"]

    updated = engine.update_channel("u1", ch["id"], label="Renamed", enabled=False)
    assert updated["label"] == "Renamed" and updated["enabled"] is False

    assert engine.get_channel("u1", ch["id"])["label"] == "Renamed"
    assert engine.delete_channel("u1", ch["id"]) is True
    assert engine.list_channels("u1") == []
    assert engine.delete_channel("u1", "missing") is False


def test_create_channel_invalid_kind(engine):
    with pytest.raises(ValueError):
        engine.create_channel("u1", "fax")


# ------------------------------------------------------------------ sending
async def test_send_with_zero_channels_not_configured(engine, db):
    """No channels at all -> single outbox row, channel_kind 'none'."""
    results = await engine.send("u1", "Hello", "World")
    assert len(results) == 1
    row = results[0]
    assert row["status"] == "not_configured"
    assert row["channel_kind"] == "none"
    stored = db.query("SELECT * FROM notification_outbox")
    assert len(stored) == 1
    assert stored[0]["status"] == "not_configured"
    assert stored[0]["channel_kind"] == "none"


async def test_send_with_empty_config_channels_not_configured(engine, db):
    """Seeded channels exist but carry empty config -> not_configured."""
    engine.create_channel("u1", "email", "Email", {})          # empty config
    engine.create_channel("u1", "telegram", "TG", {"chat_id": ""})
    results = await engine.send("u1", "Subj", "Body")
    assert len(results) == 2
    assert all(r["status"] == "not_configured" for r in results)
    kinds = {r["channel_kind"] for r in results}
    assert kinds == {"email", "telegram"}
    assert db.query("SELECT COUNT(*) n FROM notification_outbox")[0]["n"] == 2


async def test_send_disabled_channels_fall_through(engine):
    engine.create_channel("u1", "telegram", "Off", {"chat_id": "1"}, enabled=False)
    results = await engine.send("u1", "S", "B")
    # disabled user channel -> no user channels -> no settings channels -> none
    assert len(results) == 1 and results[0]["channel_kind"] == "none"


async def test_send_kind_filter(engine, db):
    engine.create_channel("u1", "email", "E", {"to": "a@b.c"})
    engine.create_channel("u1", "webhook", "W", {"url": ""})
    results = await engine.send("u1", "S", "B", kinds=["webhook"])
    assert len(results) == 1 and results[0]["channel_kind"] == "webhook"
    assert results[0]["status"] == "not_configured"  # empty URL


async def test_send_never_raises(engine):
    """Broken/garbage configs still produce outbox rows, never exceptions."""
    engine.create_channel("u1", "webhook", "Bad", {"url": "not a url at all"})
    results = await engine.send("u1", "S", "B")
    assert len(results) == 1
    assert results[0]["status"] in ("failed", "not_configured")
    # literal garbage config object
    engine.create_channel("u1", "discord", "Odd", {"url": None})
    results2 = await engine.send("u1", "S", "B")
    assert len(results2) == 2  # both channels produced rows


# ------------------------------------------------------------------ telegram
class _FakeResponse:
    status_code = 200
    text = '{"ok":true}'


class _FakeAsyncClient:
    """Captures httpx POST calls without touching the network."""
    calls: list[tuple[str, dict | None]] = []

    def __init__(self, timeout=None):
        self.timeout = timeout

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def post(self, url, json=None):
        _FakeAsyncClient.calls.append((url, json))
        return _FakeResponse()


async def test_telegram_send_captured(monkeypatch, db, bus):
    """Token + chat_id set in settings -> real POST captured via fake httpx."""
    settings = SimpleNamespace(notifications_telegram_token="TOK123",
                               notifications_telegram_chat_id="777")
    engine = NotificationEngine(db, bus, settings_obj=settings)
    monkeypatch.setattr("httpx.AsyncClient", _FakeAsyncClient)
    _FakeAsyncClient.calls.clear()

    results = await engine.send("u-no-channels", "Subj", "Body")
    assert len(results) == 1
    row = results[0]
    assert row["status"] == "sent" and row["channel_kind"] == "telegram"
    url, payload = _FakeAsyncClient.calls[0]
    assert url == telegram_url("TOK123")  # api.telegram.org/botTOK123/sendMessage
    assert payload["chat_id"] == "777"
    assert "Subj" in payload["text"] and "Body" in payload["text"]
    stored = db.query("SELECT * FROM notification_outbox")
    assert stored[0]["status"] == "sent"


async def test_telegram_not_configured_variants(db, bus):
    settings = SimpleNamespace(notifications_telegram_token="",
                               notifications_telegram_chat_id="")
    out = await send_telegram({}, settings, "S", "B")
    assert out["status"] == "not_configured" and "token" in out["reason"]
    settings2 = SimpleNamespace(notifications_telegram_token="T",
                                notifications_telegram_chat_id="")
    out2 = await send_telegram({}, settings2, "S", "B")  # token but no chat
    assert out2["status"] == "not_configured" and "chat_id" in out2["reason"]


async def test_email_not_configured_without_smtp(db, bus):
    from app.engines.notifications.channels.email import send_email
    out = await send_email({"to": "x@y.z"}, SimpleNamespace(), "S", "B")
    # aiosmtplib not installed AND host empty -> not configured either way
    assert out["status"] == "not_configured"
    assert "SMTP" in out["reason"] or "aiosmtplib" in out["reason"]


# ------------------------------------------------------------------ templates
def test_render_template_known():
    subject, body = render_template("trade_filled", {
        "symbol": "EURUSD", "side": "buy", "volume": 0.5, "price": 1.1,
        "account": "demo", "pnl": 12.5})
    assert subject == "Trade filled: EURUSD buy 0.5 @ 1.1"
    assert "EURUSD" in body and "0.5" in body


def test_render_template_missing_keys_stay_literal():
    subject, body = render_template("drawdown_alert", {"account": "a1"})
    assert "{drawdown_pct}%" in subject  # unknown placeholders kept literal


def test_render_template_unknown_kind():
    subject, body = render_template("nope_kind", {})
    assert "nope_kind" in subject


async def test_test_send(engine, db):
    results = await engine.test_send("u1", "trade_filled")
    assert len(results) == 1
    assert results[0]["status"] == "not_configured"
    assert "Trade filled" in results[0]["subject"]
    # generic literal kind
    results2 = await engine.test_send("u2", "custom-kind")
    assert results2[0]["channel_kind"] == "none"


# ------------------------------------------------------------------ engine
async def test_engine_lifecycle_and_status(engine, db):
    await engine.start()
    await engine.start()  # idempotent
    st = engine.status()
    assert st["name"] == "notifications" and st["state"] == "running"
    assert st["channels"] == 0 and st["outbox"] == 0
    await engine.send("u1", "s", "b")
    assert engine.status()["outbox"] == 1
    cycle = await engine.run_cycle()
    assert cycle == {"noop": True}
    await engine.stop()
    assert engine.status()["state"] == "idle"
