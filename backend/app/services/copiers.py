"""Copier service — CRUD + validation for TradersConnect-parity copiers."""
from __future__ import annotations

import sqlite3

from ..database import Database, new_id, now
from ..engines.copying.sizing import MAX_LOT_DEFAULT, MIN_LOT_DEFAULT
from ..events import EventBus

RISK_TYPES = ("fixed_lot", "lot_multiplier", "balance_multiplier",
              "fixed_balance_multiplier", "risk_percent")


class CopierError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def _validate(db: Database, user_id: str, data: dict) -> None:
    if not str(data.get("name", "")).strip():
        raise CopierError("name is required")
    risk_type = data.get("risk_type")
    if risk_type not in RISK_TYPES:
        raise CopierError(f"risk_type must be one of {', '.join(RISK_TYPES)}")
    params = data.get("risk_params") or {}
    if risk_type == "fixed_lot" and not (0 < float(params.get("lot", 0)) <= MAX_LOT_DEFAULT):
        raise CopierError("fixed_lot requires params.lot > 0")
    if risk_type == "lot_multiplier" and float(params.get("multiplier", 0)) <= 0:
        raise CopierError("lot_multiplier requires params.multiplier > 0")
    if risk_type == "fixed_balance_multiplier" and float(params.get("balance_per_lot", 0)) <= 0:
        raise CopierError("fixed_balance_multiplier requires params.balance_per_lot > 0")
    if risk_type == "risk_percent":
        pct = float(params.get("risk_percent", 0))
        if not (0 < pct <= 100):
            raise CopierError("risk_percent requires 0 < params.risk_percent <= 100")

    master = data.get("master_account_id")
    if not master:
        raise CopierError("master_account_id is required")
    if not db.one("SELECT 1 FROM broker_accounts WHERE id=? AND user_id=?", (master, user_id)):
        raise CopierError("master account not found", 404)

    followers = data.get("followers") or []
    if not followers:
        raise CopierError("at least one follower account is required")
    for f in followers:
        aid = f.get("account_id") if isinstance(f, dict) else f
        if not db.one("SELECT 1 FROM broker_accounts WHERE id=? AND user_id=?", (aid, user_id)):
            raise CopierError(f"follower account {aid} not found", 404)
        if aid == master:
            raise CopierError("master and follower accounts must differ")

    symbol_filter = data.get("symbol_filter") or {}
    if symbol_filter.get("mode", "all") not in ("all", "include", "exclude"):
        raise CopierError("symbol_filter.mode must be all|include|exclude")


def create_copier(db: Database, bus: EventBus, user_id: str, data: dict) -> sqlite3.Row:
    _validate(db, user_id, data)
    cid = new_id()
    status = "active" if data.get("start_active", True) else "paused"
    db.execute(
        "INSERT INTO copiers(id,user_id,name,master_account_id,status,risk_type,risk_params,"
        "copy_sl,copy_tp,copy_pending,reverse_mode,min_lot,max_lot,max_deviation,symbol_map,"
        "symbol_filter,trading_hours,custom_comment,custom_magic,copy_expiry_min,strict_close,"
        "copy_existing_on_create,equity_guard,created_at,updated_at)"
        " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (cid, user_id, str(data["name"]).strip(), data["master_account_id"], status,
         data["risk_type"], Database.j(data.get("risk_params") or {}),
         int(bool(data.get("copy_sl", True))), int(bool(data.get("copy_tp", True))),
         int(bool(data.get("copy_pending", False))), int(bool(data.get("reverse_mode", False))),
         data.get("min_lot", MIN_LOT_DEFAULT), data.get("max_lot", MAX_LOT_DEFAULT),
         data.get("max_deviation", 20), Database.j(data.get("symbol_map") or {}),
         Database.j(data.get("symbol_filter") or {"mode": "all", "list": []}),
         Database.j(data.get("trading_hours") or []), data.get("custom_comment"),
         str(data["custom_magic"]) if data.get("custom_magic") else None,
         int(data.get("copy_expiry_min", 0) or 0), int(bool(data.get("strict_close", True))),
         int(bool(data.get("copy_existing_on_create", False))),
         Database.j(data.get("equity_guard") or {}), now(), now()),
    )
    for f in data.get("followers") or []:
        fid = f.get("account_id") if isinstance(f, dict) else f
        override = f.get("risk_override") if isinstance(f, dict) else None
        db.execute(
            "INSERT INTO copier_followers(id,copier_id,account_id,enabled,risk_override,created_at)"
            " VALUES(?,?,?,?,?,?)",
            (new_id(), cid, fid, 1, Database.j(override) if override else None, now()),
        )
    bus.emit(user_id, "copier.created", {"copier_id": cid, "name": data["name"],
                                         "status": status})
    return db.one("SELECT * FROM copiers WHERE id=?", (cid,))


def update_copier(db: Database, bus: EventBus, user_id: str, copier_id: str,
                  data: dict) -> sqlite3.Row:
    row = get_copier(db, user_id, copier_id)
    if not row:
        raise CopierError("copier not found", 404)

    merged = {
        "name": data.get("name", row["name"]),
        "master_account_id": data.get("master_account_id", row["master_account_id"]),
        "risk_type": data.get("risk_type", row["risk_type"]),
        "risk_params": data.get("risk_params", Database.pj(row["risk_params"], {})),
        "copy_sl": data.get("copy_sl", bool(row["copy_sl"])),
        "copy_tp": data.get("copy_tp", bool(row["copy_tp"])),
        "copy_pending": data.get("copy_pending", bool(row["copy_pending"])),
        "reverse_mode": data.get("reverse_mode", bool(row["reverse_mode"])),
        "min_lot": data.get("min_lot", row["min_lot"]),
        "max_lot": data.get("max_lot", row["max_lot"]),
        "max_deviation": data.get("max_deviation", row["max_deviation"]),
        "symbol_map": data.get("symbol_map", Database.pj(row["symbol_map"], {})),
        "symbol_filter": data.get("symbol_filter", Database.pj(row["symbol_filter"], {})),
        "trading_hours": data.get("trading_hours", Database.pj(row["trading_hours"], [])),
        "custom_comment": data.get("custom_comment", row["custom_comment"]),
        "custom_magic": data.get("custom_magic", row["custom_magic"]),
        "copy_expiry_min": data.get("copy_expiry_min", row["copy_expiry_min"]),
        "strict_close": data.get("strict_close", bool(row["strict_close"])),
        "copy_existing_on_create": data.get("copy_existing_on_create",
                                            bool(row["copy_existing_on_create"])),
        "equity_guard": data.get("equity_guard", Database.pj(row["equity_guard"], {})),
    }
    if "followers" in data:
        merged["followers"] = data["followers"]

    # validate the merged shape (without the followers requirement when unchanged)
    probe = dict(merged)
    probe.setdefault("followers", [{"account_id": _any_follower(db, copier_id)}])
    _validate(db, user_id, probe)

    status = row["status"]
    if "status" in data and data["status"] in ("active", "paused"):
        status = data["status"]

    db.execute(
        "UPDATE copiers SET name=?,master_account_id=?,status=?,risk_type=?,risk_params=?,"
        "copy_sl=?,copy_tp=?,copy_pending=?,reverse_mode=?,min_lot=?,max_lot=?,max_deviation=?,"
        "symbol_map=?,symbol_filter=?,trading_hours=?,custom_comment=?,custom_magic=?,"
        "copy_expiry_min=?,strict_close=?,copy_existing_on_create=?,equity_guard=?,updated_at=?"
        " WHERE id=?",
        (merged["name"], merged["master_account_id"], status, merged["risk_type"],
         Database.j(merged["risk_params"]), int(bool(merged["copy_sl"])),
         int(bool(merged["copy_tp"])), int(bool(merged["copy_pending"])),
         int(bool(merged["reverse_mode"])), merged["min_lot"], merged["max_lot"],
         merged["max_deviation"], Database.j(merged["symbol_map"]),
         Database.j(merged["symbol_filter"]), Database.j(merged["trading_hours"]),
         merged["custom_comment"], merged["custom_magic"], merged["copy_expiry_min"],
         int(bool(merged["strict_close"])), int(bool(merged["copy_existing_on_create"])),
         Database.j(merged["equity_guard"]), now(), copier_id),
    )
    if "followers" in data:
        db.execute("DELETE FROM copier_followers WHERE copier_id=?", (copier_id,))
        for f in data["followers"]:
            fid = f.get("account_id") if isinstance(f, dict) else f
            override = f.get("risk_override") if isinstance(f, dict) else None
            db.execute(
                "INSERT INTO copier_followers(id,copier_id,account_id,enabled,risk_override,created_at)"
                " VALUES(?,?,?,?,?,?)",
                (new_id(), copier_id, fid, 1, Database.j(override) if override else None, now()),
            )
    if "status" in data:
        bus.emit(user_id, f"copier.{status}", {"copier_id": copier_id})
    else:
        bus.emit(user_id, "copier.updated", {"copier_id": copier_id})
    return db.one("SELECT * FROM copiers WHERE id=?", (copier_id,))


def _any_follower(db: Database, copier_id: str) -> str | None:
    r = db.one("SELECT account_id FROM copier_followers WHERE copier_id=? LIMIT 1", (copier_id,))
    return r["account_id"] if r else None


def get_copier(db: Database, user_id: str, copier_id: str) -> sqlite3.Row | None:
    return db.one("SELECT * FROM copiers WHERE id=? AND user_id=?", (copier_id, user_id))


def list_copiers(db: Database, user_id: str) -> list[dict]:
    rows = db.query("SELECT * FROM copiers WHERE user_id=? ORDER BY created_at DESC", (user_id,))
    return [serialize_copier(db, r) for r in rows]


def serialize_copier(db: Database, row: sqlite3.Row) -> dict:
    followers = db.query(
        "SELECT cf.*, ba.label AS follower_label, ba.platform AS follower_platform "
        "FROM copier_followers cf JOIN broker_accounts ba ON ba.id=cf.account_id "
        "WHERE cf.copier_id=?",
        (row["id"],),
    )
    master = db.one("SELECT label, platform FROM broker_accounts WHERE id=?",
                    (row["master_account_id"],))
    links = db.query(
        "SELECT status, COUNT(*) AS n FROM copy_links WHERE copier_id=? GROUP BY status",
        (row["id"],),
    )
    stats = {r["status"]: r["n"] for r in links}
    return {
        "id": row["id"],
        "name": row["name"],
        "master_account_id": row["master_account_id"],
        "master_label": master["label"] if master else "?",
        "master_platform": master["platform"] if master else "?",
        "group_id": row["group_id"],
        "status": row["status"],
        "risk_type": row["risk_type"],
        "risk_params": Database.pj(row["risk_params"], {}),
        "copy_sl": bool(row["copy_sl"]),
        "copy_tp": bool(row["copy_tp"]),
        "copy_pending": bool(row["copy_pending"]),
        "reverse_mode": bool(row["reverse_mode"]),
        "min_lot": row["min_lot"],
        "max_lot": row["max_lot"],
        "max_deviation": row["max_deviation"],
        "symbol_map": Database.pj(row["symbol_map"], {}),
        "symbol_filter": Database.pj(row["symbol_filter"], {}),
        "trading_hours": Database.pj(row["trading_hours"], []),
        "custom_comment": row["custom_comment"],
        "custom_magic": row["custom_magic"],
        "copy_expiry_min": row["copy_expiry_min"],
        "strict_close": bool(row["strict_close"]),
        "copy_existing_on_create": bool(row["copy_existing_on_create"]),
        "equity_guard": Database.pj(row["equity_guard"], {}),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "followers": [
            {
                "account_id": f["account_id"],
                "label": f["follower_label"],
                "platform": f["follower_platform"],
                "enabled": bool(f["enabled"]),
                "risk_override": Database.pj(f["risk_override"], None),
            }
            for f in followers
        ],
        "stats": stats,
    }


def delete_copier(db: Database, bus: EventBus, user_id: str, copier_id: str) -> bool:
    row = get_copier(db, user_id, copier_id)
    if not row:
        return False
    db.execute("DELETE FROM copier_followers WHERE copier_id=?", (copier_id,))
    db.execute("DELETE FROM copiers WHERE id=?", (copier_id,))
    bus.emit(user_id, "copier.deleted", {"copier_id": copier_id})
    return True


def log(db: Database, copier_id: str, follower_account_id: str | None, action: str,
        detail: str, status: str) -> None:
    db.execute(
        "INSERT INTO copier_logs(copier_id,follower_account_id,action,detail,status,created_at)"
        " VALUES(?,?,?,?,?,?)",
        (copier_id, follower_account_id, action, detail, status, now()),
    )


def copier_logs(db: Database, user_id: str, copier_id: str, limit: int = 200) -> list[dict]:
    row = get_copier(db, user_id, copier_id)
    if not row:
        raise CopierError("copier not found", 404)
    rows = db.query(
        "SELECT * FROM copier_logs WHERE copier_id=? ORDER BY id DESC LIMIT ?", (copier_id, limit)
    )
    return [
        {
            "id": r["id"], "copier_id": r["copier_id"],
            "follower_account_id": r["follower_account_id"], "action": r["action"],
            "detail": r["detail"], "status": r["status"], "created_at": r["created_at"],
        }
        for r in rows
    ]


def links_for_copier(db: Database, user_id: str, copier_id: str) -> list[dict]:
    row = get_copier(db, user_id, copier_id)
    if not row:
        raise CopierError("copier not found", 404)
    rows = db.query("SELECT * FROM copy_links WHERE copier_id=? ORDER BY created_at DESC",
                    (copier_id,))
    return [{k: r[k] for k in r.keys()} for r in rows]
