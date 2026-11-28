"""Account groups — "follow the leader" made explicit.

A group has members and (optionally) a LEADER account.  Whenever a leader is
set, this service auto-syncs a dedicated copier (copiers.group_id = group.id)
whose master is the leader and whose followers are the group members.  From
then on:

  * any position opened on the leader — manually, by a strategy hooked to
    it, or by a TWAP schedule — is executed on every member account, because
    the copying engine replicates the leader's trades;
  * partial closes and SL/TP changes on the leader propagate to the members;
  * the group copier is visible and editable like any other copier
    (risk type, filters, guards) — it is the group's copy policy.

The strategies service hooks strategies to accounts; when a strategy's
account is a group leader, the strategy effectively trades FOR the group.
"""
from __future__ import annotations

import sqlite3

from ..database import Database, new_id, now


class GroupError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def _own_group(db: Database, user_id: str, group_id: str) -> sqlite3.Row:
    row = db.one("SELECT * FROM account_groups WHERE id=? AND user_id=?", (group_id, user_id))
    if not row:
        raise GroupError("group not found", 404)
    return row


def _own_account(db: Database, user_id: str, account_id: str) -> sqlite3.Row:
    row = db.one("SELECT * FROM broker_accounts WHERE id=? AND user_id=?", (account_id, user_id))
    if not row:
        raise GroupError("account not found", 404)
    return row


# ---------------------------------------------------------------- CRUD
def create_group(db: Database, user_id: str, name: str, description: str = "",
                 leader_account_id: str | None = None) -> sqlite3.Row:
    gid = new_id()
    if leader_account_id:
        _own_account(db, user_id, leader_account_id)
    db.execute(
        "INSERT INTO account_groups(id,user_id,name,description,leader_account_id,status,"
        "created_at,updated_at) VALUES(?,?,?,?,?,?,?,?)",
        (gid, user_id, name.strip() or "Group", description or "", leader_account_id,
         "active", now(), now()),
    )
    if leader_account_id:
        add_member(db, user_id, gid, leader_account_id)   # leader is also a member
    _sync_group_copier(db, gid)
    return db.one("SELECT * FROM account_groups WHERE id=?", (gid,))


def update_group(db: Database, user_id: str, group_id: str, **fields) -> sqlite3.Row:
    group = _own_group(db, user_id, group_id)
    name = fields.get("name", group["name"])
    description = fields.get("description", group["description"])
    leader = fields.get("leader_account_id", group["leader_account_id"])
    status = fields.get("status", group["status"])
    if leader:
        _own_account(db, user_id, leader)
    db.execute(
        "UPDATE account_groups SET name=?, description=?, leader_account_id=?, status=?,"
        " updated_at=? WHERE id=?",
        (name, description, leader, status, now(), group_id),
    )
    if leader:
        _ensure_member(db, group_id, leader)
    _sync_group_copier(db, group_id)
    return db.one("SELECT * FROM account_groups WHERE id=?", (group_id,))


def delete_group(db: Database, user_id: str, group_id: str) -> None:
    _own_group(db, user_id, group_id)
    copier = db.one("SELECT id FROM copiers WHERE group_id=?", (group_id,))
    if copier:
        db.execute("DELETE FROM copier_followers WHERE copier_id=?", (copier["id"],))
        db.execute("DELETE FROM copiers WHERE id=?", (copier["id"],))
    db.execute("DELETE FROM account_group_members WHERE group_id=?", (group_id,))
    db.execute("DELETE FROM account_groups WHERE id=?", (group_id,))


def get_group(db: Database, user_id: str, group_id: str) -> dict:
    group = _own_group(db, user_id, group_id)
    members = db.query(
        "SELECT ba.id, ba.label, ba.platform, ba.status, ba.balance, ba.equity,"
        " m.added_at FROM account_group_members m"
        " JOIN broker_accounts ba ON ba.id=m.account_id"
        " WHERE m.group_id=? ORDER BY m.added_at", (group_id,))
    copier = db.one("SELECT * FROM copiers WHERE group_id=?", (group_id,))
    leader = None
    if group["leader_account_id"]:
        leader = db.one(
            "SELECT id, label, platform, status, balance, equity FROM broker_accounts"
            " WHERE id=?", (group["leader_account_id"],))
    return {
        "id": group["id"], "name": group["name"], "description": group["description"],
        "leader_account_id": group["leader_account_id"], "status": group["status"],
        "created_at": group["created_at"], "updated_at": group["updated_at"],
        "leader": dict(leader) if leader else None,
        "members": [dict(m) for m in members],
        "copier_id": copier["id"] if copier else None,
    }


def list_groups(db: Database, user_id: str) -> list[dict]:
    out = []
    for g in db.query("SELECT * FROM account_groups WHERE user_id=? ORDER BY name", (user_id,)):
        n = db.one("SELECT COUNT(*) AS n FROM account_group_members WHERE group_id=?",
                   (g["id"],))
        copier = db.one("SELECT id, status FROM copiers WHERE group_id=?", (g["id"],))
        leader_label = None
        if g["leader_account_id"]:
            row = db.one("SELECT label FROM broker_accounts WHERE id=?", (g["leader_account_id"],))
            leader_label = row["label"] if row else None
        out.append({
            "id": g["id"], "name": g["name"], "description": g["description"],
            "leader_account_id": g["leader_account_id"], "leader_label": leader_label,
            "status": g["status"], "member_count": n["n"] if n else 0,
            "copier_id": copier["id"] if copier else None,
            "copier_status": copier["status"] if copier else None,
        })
    return out


# ---------------------------------------------------------------- members
def add_member(db: Database, user_id: str, group_id: str, account_id: str) -> None:
    _own_group(db, user_id, group_id)
    _own_account(db, user_id, account_id)
    _ensure_member(db, group_id, account_id)
    _sync_group_copier(db, group_id)


def _ensure_member(db: Database, group_id: str, account_id: str) -> None:
    db.execute(
        "INSERT OR IGNORE INTO account_group_members(id,group_id,account_id,added_at)"
        " VALUES(?,?,?,?)",
        (new_id(), group_id, account_id, now()),
    )


def remove_member(db: Database, user_id: str, group_id: str, account_id: str) -> None:
    group = _own_group(db, user_id, group_id)
    if account_id == group["leader_account_id"]:
        raise GroupError("cannot remove the leader account; change the leader first", 400)
    db.execute("DELETE FROM account_group_members WHERE group_id=? AND account_id=?",
               (group_id, account_id))
    _sync_group_copier(db, group_id)


def set_leader(db: Database, user_id: str, group_id: str, account_id: str) -> sqlite3.Row:
    _own_group(db, user_id, group_id)
    _own_account(db, user_id, account_id)
    _ensure_member(db, group_id, account_id)
    db.execute("UPDATE account_groups SET leader_account_id=?, updated_at=? WHERE id=?",
               (account_id, now(), group_id))
    _sync_group_copier(db, group_id)
    return db.one("SELECT * FROM account_groups WHERE id=?", (group_id,))


# ---------------------------------------------------------------- copier sync
def _sync_group_copier(db: Database, group_id: str) -> None:
    """Create/update the group's auto copier: master=leader, followers=members.

    This is what makes 'if a position is open on the leader we execute it'
    work: the copying engine treats the group copier exactly like a manual
    one, so every leader fill (manual, strategy, TWAP) fans out to members.
    """
    group = db.one("SELECT * FROM account_groups WHERE id=?", (group_id,))
    if not group:
        return
    copier = db.one("SELECT * FROM copiers WHERE group_id=?", (group_id,))
    leader_id = group["leader_account_id"]

    if not leader_id:
        # no leader -> pause + clear the auto copier (keep it for history)
        if copier:
            db.execute("UPDATE copiers SET status='paused', master_account_id='',"
                       " updated_at=? WHERE id=?", (now(), copier["id"]))
        return

    if copier is None:
        cid = new_id()
        db.execute(
            "INSERT INTO copiers(id,user_id,name,master_account_id,status,risk_type,"
            "group_id,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?)",
            (cid, group["user_id"], f"Group · {group['name']}", leader_id, "paused",
             "lot_multiplier", group_id, now(), now()),
        )
        copier = db.one("SELECT * FROM copiers WHERE id=?", (cid,))
    else:
        db.execute(
            "UPDATE copiers SET master_account_id=?, name=?, updated_at=? WHERE id=?",
            (leader_id, f"Group · {group['name']}", now(), copier["id"]),
        )

    # follower set = members minus the leader
    members = db.query(
        "SELECT account_id FROM account_group_members WHERE group_id=?", (group_id,))
    follower_ids = {m["account_id"] for m in members} - {leader_id}
    existing = {f["account_id"]: f for f in db.query(
        "SELECT * FROM copier_followers WHERE copier_id=?", (copier["id"],))}
    for fid in follower_ids - set(existing):
        db.execute(
            "INSERT INTO copier_followers(id,copier_id,account_id,enabled,created_at)"
            " VALUES(?,?,?,1,?)",
            (new_id(), copier["id"], fid, now()),
        )
    for fid in set(existing) - follower_ids:
        db.execute("DELETE FROM copier_followers WHERE copier_id=? AND account_id=?",
                   (copier["id"], fid))
