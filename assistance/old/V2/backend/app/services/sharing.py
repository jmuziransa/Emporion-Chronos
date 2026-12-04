"""Account sharing service — grant scoped account access without credentials.

A share lets another platform user act on an account they do not own:
  view   — read-only: account metrics, trades, copier logs
  manage — may also configure copiers using the account (as master or follower)

Credentials never leave the owner's row; grantees only ever reference the
account id.  Shares are revocable at any time (revoked_at is set).
"""
from __future__ import annotations

import secrets
import sqlite3

from ..database import Database, new_id, now
from ..events import EventBus

SCOPES = ("view", "manage")


class ShareError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def _account(db: Database, account_id: str) -> sqlite3.Row | None:
    return db.one("SELECT * FROM broker_accounts WHERE id=?", (account_id,))


def grant(db: Database, bus: EventBus, owner_user_id: str, account_id: str,
          grantee: str, scope: str = "view") -> dict:
    """`grantee` may be a user id or the user's email address."""
    account = _account(db, account_id)
    if not account or account["user_id"] != owner_user_id:
        raise ShareError("account not found", 404)
    grantee_user = db.one(
        "SELECT * FROM users WHERE id=? OR LOWER(email)=LOWER(?)",
        (grantee, str(grantee).strip()))
    if not grantee_user:
        raise ShareError("grantee user not found", 404)
    grantee_user_id = grantee_user["id"]
    if grantee_user_id == owner_user_id:
        raise ShareError("cannot share an account with yourself")
    if scope not in SCOPES:
        raise ShareError(f"scope must be one of {', '.join(SCOPES)}")
    existing = db.one(
        "SELECT * FROM account_shares WHERE account_id=? AND grantee_user_id=? "
        "AND revoked_at IS NULL", (account_id, grantee_user_id))
    if existing:
        if existing["scope"] == scope:
            raise ShareError("share already exists", 409)
        # scope change on an active share
        db.execute("UPDATE account_shares SET scope=?, created_at=? WHERE id=?",
                   (scope, now(), existing["id"]))
        share_id = existing["id"]
    else:
        share_id = new_id()
        db.execute(
            "INSERT INTO account_shares(id,account_id,owner_user_id,grantee_user_id,"
            "scope,created_at) VALUES(?,?,?,?,?,?)",
            (share_id, account_id, owner_user_id, grantee_user_id, scope, now()))
    bus.emit(grantee_user_id, "account.shared", {
        "account_id": account_id, "scope": scope,
        "label": account["label"]})
    out = _out(db.one("SELECT * FROM account_shares WHERE id=?", (share_id,)))
    out["grantee_email"] = grantee_user["email"]
    return out


def revoke(db: Database, bus: EventBus, owner_user_id: str, share_id: str) -> bool:
    row = db.one("SELECT * FROM account_shares WHERE id=?", (share_id,))
    if not row or row["owner_user_id"] != owner_user_id:
        return False
    db.execute("UPDATE account_shares SET revoked_at=? WHERE id=?", (now(), share_id))
    bus.emit(row["grantee_user_id"], "account.share_revoked", {
        "account_id": row["account_id"]})
    return True


def list_for_account(db: Database, owner_user_id: str, account_id: str) -> list[dict]:
    account = _account(db, account_id)
    if not account or account["user_id"] != owner_user_id:
        raise ShareError("account not found", 404)
    rows = db.query(
        "SELECT * FROM account_shares WHERE account_id=? AND revoked_at IS NULL "
        "ORDER BY created_at DESC", (account_id,))
    return [_out(r) for r in rows]


def shared_with_me(db: Database, user_id: str) -> list[dict]:
    """Accounts other users shared with me (active shares only)."""
    rows = db.query(
        "SELECT ash.*, ba.label, ba.platform, ba.balance, ba.equity, ba.currency "
        "FROM account_shares ash JOIN broker_accounts ba ON ba.id=ash.account_id "
        "WHERE ash.grantee_user_id=? AND ash.revoked_at IS NULL "
        "ORDER BY ash.created_at DESC", (user_id,))
    return [
        {
            "share_id": r["id"], "account_id": r["account_id"], "scope": r["scope"],
            "label": r["label"], "platform": r["platform"], "balance": r["balance"],
            "equity": r["equity"], "currency": r["currency"],
            "owner_user_id": r["owner_user_id"], "shared_at": r["created_at"],
        }
        for r in rows
    ]


def may_access(db: Database, user_id: str, account_id: str,
               need: str = "view") -> bool:
    """Access check: owner always allowed; otherwise an active share of the
    required scope (manage implies view)."""
    account = _account(db, account_id)
    if account and account["user_id"] == user_id:
        return True
    row = db.one(
        "SELECT scope FROM account_shares WHERE account_id=? AND grantee_user_id=? "
        "AND revoked_at IS NULL", (account_id, user_id))
    if not row:
        return False
    if need == "view":
        return row["scope"] in SCOPES
    return row["scope"] == "manage"


def _out(r: sqlite3.Row) -> dict:
    return {
        "id": r["id"], "account_id": r["account_id"],
        "owner_user_id": r["owner_user_id"], "grantee_user_id": r["grantee_user_id"],
        "scope": r["scope"], "revoked_at": r["revoked_at"], "created_at": r["created_at"],
    }


# ------------------------------------------------------- performance certificates
class CertificateError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def issue_certificate(db: Database, bus: EventBus, user_id: str,
                      account_id: str, metrics: dict) -> dict:
    account = _account(db, account_id)
    if not account or account["user_id"] != user_id:
        raise CertificateError("account not found", 404)
    if not isinstance(metrics, dict) or not metrics:
        raise CertificateError("metrics snapshot is required")
    cert_id = new_id()
    token = secrets.token_urlsafe(24)
    db.execute(
        "INSERT INTO performance_certificates(id,account_id,user_id,token,metrics,"
        "created_at) VALUES(?,?,?,?,?,?)",
        (cert_id, account_id, user_id, token, Database.j(metrics), now()))
    bus.emit(user_id, "certificate.issued", {"account_id": account_id})
    return {"id": cert_id, "account_id": account_id, "token": token,
            "url": f"/public/certificates/{token}", "created_at": now()}


def revoke_certificate(db: Database, user_id: str, cert_id: str) -> bool:
    row = db.one("SELECT * FROM performance_certificates WHERE id=?", (cert_id,))
    if not row or row["user_id"] != user_id:
        return False
    db.execute("UPDATE performance_certificates SET revoked_at=? WHERE id=?",
               (now(), cert_id))
    return True


def list_certificates(db: Database, user_id: str) -> list[dict]:
    rows = db.query(
        "SELECT pc.*, ba.label AS account_label FROM performance_certificates pc "
        "JOIN broker_accounts ba ON ba.id=pc.account_id WHERE pc.user_id=? "
        "ORDER BY pc.created_at DESC", (user_id,))
    return [
        {
            "id": r["id"], "account_id": r["account_id"], "account_label": r["account_label"],
            "token": r["token"], "metrics": Database.pj(r["metrics"], {}),
            "revoked_at": r["revoked_at"], "created_at": r["created_at"],
        }
        for r in rows
    ]


def public_certificate(db: Database, token: str) -> dict | None:
    """Public read-only view: metrics snapshot + non-sensitive account facts."""
    r = db.one(
        "SELECT pc.*, ba.label, ba.platform, ba.currency FROM performance_certificates pc "
        "JOIN broker_accounts ba ON ba.id=pc.account_id WHERE pc.token=?", (token,))
    if not r or r["revoked_at"]:
        return None
    return {
        "token": token,
        "account": {"label": r["label"], "platform": r["platform"],
                    "currency": r["currency"]},
        "metrics": Database.pj(r["metrics"], {}),
        "issued_at": r["created_at"],
    }
