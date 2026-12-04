"""Community service — feature-request board with voting."""
from __future__ import annotations

import sqlite3

from ..database import Database, new_id, now

STATUSES = ("open", "planned", "shipped", "declined")


class CommunityError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def _out(db: Database, r: sqlite3.Row, user_id: str | None = None) -> dict:
    author = db.one("SELECT email FROM users WHERE id=?", (r["user_id"],))
    votes = db.one("SELECT COUNT(*) AS n FROM feature_request_votes WHERE request_id=?",
                   (r["id"],))["n"]
    voted = False
    if user_id:
        voted = bool(db.one(
            "SELECT 1 FROM feature_request_votes WHERE request_id=? AND user_id=?",
            (r["id"], user_id)))
    email = (author["email"] if author else "") or ""
    return {
        "id": r["id"], "title": r["title"], "body": r["body"], "status": r["status"],
        "author": email.split("@")[0] if email else "anon",
        "votes": votes, "voted": voted,
        "created_at": r["created_at"], "updated_at": r["updated_at"],
    }


def list_requests(db: Database, user_id: str | None = None,
                  status: str | None = None) -> list[dict]:
    if status and status not in STATUSES:
        raise CommunityError(f"status must be one of {', '.join(STATUSES)}")
    if status:
        rows = db.query("SELECT * FROM feature_requests WHERE status=? "
                        "ORDER BY created_at DESC", (status,))
    else:
        rows = db.query("SELECT * FROM feature_requests ORDER BY created_at DESC")
    out = [_out(db, r, user_id) for r in rows]
    out.sort(key=lambda x: (-x["votes"], x["created_at"]))
    return out


def create_request(db: Database, user_id: str, title: str, body: str) -> dict:
    title = str(title or "").strip()
    body = str(body or "").strip()
    if not (3 <= len(title) <= 120):
        raise CommunityError("title must be 3-120 characters")
    if len(body) > 4000:
        raise CommunityError("body must be at most 4000 characters")
    rid = new_id()
    db.execute(
        "INSERT INTO feature_requests(id,user_id,title,body,status,created_at,updated_at) "
        "VALUES(?,?,?,?,?,?,?)",
        (rid, user_id, title, body, "open", now(), now()))
    # author implicitly backs their own request
    _vote(db, rid, user_id)
    return _out(db, db.one("SELECT * FROM feature_requests WHERE id=?", (rid,)), user_id)


def _vote(db: Database, request_id: str, user_id: str) -> bool:
    """Insert a vote; returns False when already voted (idempotent)."""
    cur = db.execute(
        "INSERT OR IGNORE INTO feature_request_votes(request_id,user_id,created_at) "
        "VALUES(?,?,?)", (request_id, user_id, now()))
    return bool(cur.rowcount)


def vote(db: Database, user_id: str, request_id: str) -> dict:
    r = db.one("SELECT * FROM feature_requests WHERE id=?", (request_id,))
    if not r:
        raise CommunityError("feature request not found", 404)
    _vote(db, request_id, user_id)
    return _out(db, r, user_id)


def unvote(db: Database, user_id: str, request_id: str) -> dict:
    r = db.one("SELECT * FROM feature_requests WHERE id=?", (request_id,))
    if not r:
        raise CommunityError("feature request not found", 404)
    db.execute("DELETE FROM feature_request_votes WHERE request_id=? AND user_id=?",
               (request_id, user_id))
    return _out(db, r, user_id)


def set_status(db: Database, user_id: str, request_id: str, status: str) -> dict:
    """Admin-only moderation of the board."""
    user = db.one("SELECT * FROM users WHERE id=?", (user_id,))
    is_admin = bool(user and str(user["role"]) == "admin")
    if not is_admin:
        raise CommunityError("admin only", 403)
    if status not in STATUSES:
        raise CommunityError(f"status must be one of {', '.join(STATUSES)}")
    r = db.one("SELECT * FROM feature_requests WHERE id=?", (request_id,))
    if not r:
        raise CommunityError("feature request not found", 404)
    db.execute("UPDATE feature_requests SET status=?, updated_at=? WHERE id=?",
               (status, now(), request_id))
    return _out(db, db.one("SELECT * FROM feature_requests WHERE id=?", (request_id,)),
                user_id)
