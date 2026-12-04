"""Broker-account binding service (encrypted credentials, sync, listing)."""
from __future__ import annotations

import sqlite3

from ..brokers import PLATFORMS, context_for
from ..brokers.base import AdapterContext
from ..database import Database, new_id, now
from ..events import EventBus
from ..security import encrypt_credentials


class AccountError(Exception):
    pass


async def bind_account(db: Database, bus: EventBus, brokers: dict, user_id: str,
                        platform: str, label: str, credentials: dict,
                        login_ref: str = "") -> sqlite3.Row:
    if platform not in PLATFORMS:
        raise AccountError(f"unsupported platform '{platform}' (choose from {', '.join(PLATFORMS)})")
    if not label.strip():
        raise AccountError("label is required")

    account_id = new_id()
    creds = dict(credentials or {})

    # paper accounts carry their starting balance; create the sim account up-front
    initial_balance = 10_000.0
    if platform == "paper":
        try:
            initial_balance = float(creds.get("starting_balance", 10_000.0))
        except (TypeError, ValueError):
            raise AccountError("starting_balance must be a number")
        brokers["paper"].create_account(account_id, initial_balance)

    status = "connected"
    snapshot = None
    try:
        ctx_ctx = AdapterContext(account_id=account_id, credentials=creds)
        snapshot = await brokers[platform].test_connection(ctx_ctx)
    except Exception as exc:  # noqa: BLE001 — bind still succeeds, flagged as error
        status = "error"
        if platform == "paper":
            raise AccountError(f"paper account init failed: {exc}")

    balance = snapshot.balance if snapshot else 0.0
    equity = snapshot.equity if snapshot else 0.0
    db.execute(
        "INSERT INTO broker_accounts(id,user_id,platform,label,login_ref,credentials_enc,"
        "status,currency,initial_balance,balance,equity,last_synced_at,created_at) "
        "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (account_id, user_id, platform, label.strip(),
         login_ref or (snapshot.login if snapshot else ""), encrypt_credentials(creds),
         status, snapshot.currency if snapshot else "USD", initial_balance,
         balance, equity, now(), now()),
    )
    row = db.one("SELECT * FROM broker_accounts WHERE id=?", (account_id,))
    bus.emit(user_id, "account.bound", {
        "account_id": account_id, "platform": platform, "label": label.strip(),
        "status": status, "balance": balance, "equity": equity,
    })
    return row


def list_accounts(db: Database, user_id: str) -> list[dict]:
    rows = db.query(
        "SELECT * FROM broker_accounts WHERE user_id=? ORDER BY created_at", (user_id,)
    )
    return [serialize_account(r) for r in rows]


def get_account(db: Database, user_id: str, account_id: str) -> sqlite3.Row | None:
    # ownership-scoped: foreign accounts simply do not exist (404, not 403)
    return db.one(
        "SELECT * FROM broker_accounts WHERE id=? AND user_id=?", (account_id, user_id)
    )


def serialize_account(row: sqlite3.Row, include_positions: bool = False) -> dict:
    return {
        "id": row["id"],
        "platform": row["platform"],
        "label": row["label"],
        "login_ref": _mask(row["login_ref"] or ""),
        "status": row["status"],
        "currency": row["currency"],
        "initial_balance": row["initial_balance"],
        "balance": row["balance"],
        "equity": row["equity"],
        "last_synced_at": row["last_synced_at"],
        "created_at": row["created_at"],
    }


def _mask(ref: str) -> str:
    if not ref:
        return ""
    if len(ref) <= 4:
        return "*" * len(ref)
    return "*" * (len(ref) - 4) + ref[-4:]


def delete_account(db: Database, bus: EventBus, brokers: dict, user_id: str, account_id: str) -> bool:
    row = get_account(db, user_id, account_id)
    if not row:
        return False
    # refuse deletion while referenced by a copier (master or follower)
    used = db.one(
        "SELECT 1 FROM copiers WHERE master_account_id=? AND user_id=? "
        "UNION SELECT 1 FROM copier_followers cf JOIN copiers c ON c.id=cf.copier_id "
        "WHERE cf.account_id=? AND c.user_id=? LIMIT 1",
        (account_id, user_id, account_id, user_id),
    )
    if used:
        raise AccountError("account is referenced by a copier — remove it from the copier first")
    if row["platform"] == "paper":
        brokers["paper"].delete_account(account_id)
    db.execute("DELETE FROM broker_accounts WHERE id=?", (account_id,))
    bus.emit(user_id, "account.deleted", {"account_id": account_id})
    return True


async def sync_account(db: Database, bus: EventBus, brokers: dict, user_id: str,
                      account_id: str) -> dict:
    from .trading import sync_account_row

    row = get_account(db, user_id, account_id)
    if not row:
        raise AccountError("account not found")
    return await sync_account_row(db, bus, brokers, row)
