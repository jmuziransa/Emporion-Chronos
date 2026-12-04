"""Copier service — CRUD + validation for copier management."""
from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone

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
    # shared-with-me accounts may act as master/follower too (account sharing)
    def _owns_or_shared(aid: str) -> bool:
        if db.one("SELECT 1 FROM broker_accounts WHERE id=? AND user_id=?", (aid, user_id)):
            return True
        return bool(db.one(
            "SELECT 1 FROM account_shares WHERE account_id=? AND grantee_user_id=? "
            "AND revoked_at IS NULL", (aid, user_id)))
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
    if not _owns_or_shared(master):
        raise CopierError("master account not found", 404)

    followers = data.get("followers") or []
    if not followers:
        raise CopierError("at least one follower account is required")
    for f in followers:
        aid = f.get("account_id") if isinstance(f, dict) else f
        if not _owns_or_shared(aid):
            raise CopierError(f"follower account {aid} not found", 404)
        if aid == master:
            raise CopierError("master and follower accounts must differ")

    symbol_filter = data.get("symbol_filter") or {}
    if symbol_filter.get("mode", "all") not in ("all", "include", "exclude"):
        raise CopierError("symbol_filter.mode must be all|include|exclude")
    magic_filter = data.get("magic_filter") or {}
    if magic_filter.get("mode", "all") not in ("all", "include", "exclude", "nonzero"):
        raise CopierError("magic_filter.mode must be all|include|exclude|nonzero")
    comment_filter = data.get("comment_filter") or {}
    if comment_filter.get("mode", "all") not in ("all", "include", "exclude"):
        raise CopierError("comment_filter.mode must be all|include|exclude")
    overrides = data.get("symbol_overrides") or {}
    if not isinstance(overrides, dict):
        raise CopierError("symbol_overrides must be a symbol->options mapping")
    for sym, ovr in overrides.items():
        if not isinstance(ovr, dict):
            raise CopierError(f"symbol_overrides[{sym}] must be an options object")
        if ovr.get("risk_type") and ovr["risk_type"] not in RISK_TYPES:
            raise CopierError(f"symbol_overrides[{sym}].risk_type is unknown")
    try:
        dmin = float(data.get("delay_min_sec", 0) or 0)
        dmax = float(data.get("delay_max_sec", 0) or 0)
    except (TypeError, ValueError):
        raise CopierError("delay windows must be numbers (seconds)")
    if dmin < 0 or dmax < 0:
        raise CopierError("delay windows cannot be negative")
    if dmax and dmin and dmax < dmin:
        raise CopierError("delay_max_sec must be >= delay_min_sec")


def create_copier(db: Database, bus: EventBus, user_id: str, data: dict) -> sqlite3.Row:
    _validate(db, user_id, data)
    cid = new_id()
    status = "active" if data.get("start_active", True) else "paused"
    db.execute(
        "INSERT INTO copiers(id,user_id,name,master_account_id,status,risk_type,risk_params,"
        "copy_sl,copy_tp,copy_pending,reverse_mode,min_lot,max_lot,max_deviation,symbol_map,"
        "symbol_filter,trading_hours,custom_comment,custom_magic,copy_expiry_min,strict_close,"
        "copy_existing_on_create,equity_guard,symbol_overrides,magic_filter,comment_filter,"
        "delay_min_sec,delay_max_sec,created_at,updated_at)"
        " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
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
         Database.j(data.get("equity_guard") or {}),
         Database.j(data.get("symbol_overrides") or {}),
         Database.j(data.get("magic_filter") or {"mode": "all", "list": []}),
         Database.j(data.get("comment_filter") or {"mode": "all", "list": []}),
         float(data.get("delay_min_sec", 0) or 0), float(data.get("delay_max_sec", 0) or 0),
         now(), now()),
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
        "symbol_overrides": data.get("symbol_overrides",
                                     _jsonable(_col(row, "symbol_overrides", "{}"), {})),
        "magic_filter": data.get("magic_filter", _jsonable(_col(row, "magic_filter", "{}"), {})),
        "comment_filter": data.get("comment_filter",
                                   _jsonable(_col(row, "comment_filter", "{}"), {})),
        "delay_min_sec": data.get("delay_min_sec", _col(row, "delay_min_sec", 0)),
        "delay_max_sec": data.get("delay_max_sec", _col(row, "delay_max_sec", 0)),
    }
    if "followers" in data:
        merged["followers"] = data["followers"]

    # validate the merged shape (without the followers requirement when unchanged)
    probe = dict(merged)
    probe.setdefault("followers", [{"account_id": _any_follower(db, copier_id)}])
    _validate(db, user_id, probe)

    status = row["status"]
    if "status" in data and data["status"] in ("active", "monitor", "paused"):
        status = data["status"]

    db.execute(
        "UPDATE copiers SET name=?,master_account_id=?,status=?,risk_type=?,risk_params=?,"
        "copy_sl=?,copy_tp=?,copy_pending=?,reverse_mode=?,min_lot=?,max_lot=?,max_deviation=?,"
        "symbol_map=?,symbol_filter=?,trading_hours=?,custom_comment=?,custom_magic=?,"
        "copy_expiry_min=?,strict_close=?,copy_existing_on_create=?,equity_guard=?,"
        "symbol_overrides=?,magic_filter=?,comment_filter=?,delay_min_sec=?,delay_max_sec=?,"
        "updated_at=? WHERE id=?",
        (merged["name"], merged["master_account_id"], status, merged["risk_type"],
         Database.j(merged["risk_params"]), int(bool(merged["copy_sl"])),
         int(bool(merged["copy_tp"])), int(bool(merged["copy_pending"])),
         int(bool(merged["reverse_mode"])), merged["min_lot"], merged["max_lot"],
         merged["max_deviation"], Database.j(merged["symbol_map"]),
         Database.j(merged["symbol_filter"]), Database.j(merged["trading_hours"]),
         merged["custom_comment"], merged["custom_magic"], merged["copy_expiry_min"],
         int(bool(merged["strict_close"])), int(bool(merged["copy_existing_on_create"])),
         Database.j(merged["equity_guard"]),
         Database.j(_jsonable(merged["symbol_overrides"], {})),
         Database.j(_jsonable(merged["magic_filter"], {})),
         Database.j(_jsonable(merged["comment_filter"], {})),
         float(merged["delay_min_sec"] or 0), float(merged["delay_max_sec"] or 0),
         now(), copier_id),
    )
    # a manual status change always clears any running timed pause
    if "status" in data:
        db.execute("UPDATE copiers SET paused_until=NULL WHERE id=?", (copier_id,))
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


def _col(row: sqlite3.Row, name: str, default):
    """Column read that tolerates pre-migration rows (missing new columns)."""
    try:
        if name in row.keys():
            return row[name]
    except (IndexError, ValueError):
        pass
    return default


def _jsonable(v, fallback):
    """Coerce either a live dict/list or a stored JSON string to a storable value."""
    if isinstance(v, (dict, list)):
        return v
    if isinstance(v, str) and v:
        parsed = Database.pj(v, None)
        if parsed is not None:
            return parsed
    return fallback


def timed_pause(db: Database, bus: EventBus, user_id: str, copier_id: str,
                minutes: float) -> sqlite3.Row:
    """Quick-pause a copier for `minutes` minutes; auto-resumes in-engine."""
    row = get_copier(db, user_id, copier_id)
    if not row:
        raise CopierError("copier not found", 404)
    if row["status"] != "active":
        raise CopierError("only active copiers can be timed-paused", 409)
    minutes = float(minutes)
    if not (0 < minutes <= 24 * 60 * 7):
        raise CopierError("minutes must be within (0, 10080]")
    until = (datetime.now(timezone.utc) + timedelta(minutes=minutes)).isoformat(
        timespec="seconds")
    db.execute("UPDATE copiers SET paused_until=?, updated_at=? WHERE id=?",
               (until, now(), copier_id))
    log(db, copier_id, None, "pause", f"timed pause until {until}", "ok")
    bus.emit(user_id, "copier.paused", {"copier_id": copier_id, "until": until,
                                        "minutes": minutes})
    return db.one("SELECT * FROM copiers WHERE id=?", (copier_id,))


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
        "paused_until": _col(row, "paused_until", None),
        "symbol_overrides": _jsonable(_col(row, "symbol_overrides", "{}"), {}),
        "magic_filter": _jsonable(_col(row, "magic_filter", "{}"), {}),
        "comment_filter": _jsonable(_col(row, "comment_filter", "{}"), {}),
        "delay_min_sec": _col(row, "delay_min_sec", 0),
        "delay_max_sec": _col(row, "delay_max_sec", 0),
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


# ---------------------------------------------------------------- templates
_TEMPLATE_FIELDS = (
    "risk_type", "risk_params", "copy_sl", "copy_tp", "copy_pending", "reverse_mode",
    "min_lot", "max_lot", "max_deviation", "symbol_map", "symbol_filter", "trading_hours",
    "custom_comment", "custom_magic", "copy_expiry_min", "strict_close",
    "copy_existing_on_create", "equity_guard", "symbol_overrides", "magic_filter",
    "comment_filter", "delay_min_sec", "delay_max_sec",
)


def list_templates(db: Database, user_id: str) -> list[dict]:
    rows = db.query(
        "SELECT * FROM copier_templates WHERE user_id=? ORDER BY created_at DESC", (user_id,))
    return [_template_out(r) for r in rows]


def _template_out(r: sqlite3.Row) -> dict:
    return {"id": r["id"], "name": r["name"], "config": Database.pj(r["config"], {}),
            "created_at": r["created_at"], "updated_at": r["updated_at"]}


def create_template(db: Database, user_id: str, name: str, config: dict) -> dict:
    name = str(name or "").strip()
    if not name:
        raise CopierError("template name is required")
    if db.one("SELECT 1 FROM copier_templates WHERE user_id=? AND name=?", (user_id, name)):
        raise CopierError("a template with that name already exists", 409)
    clean = {k: v for k, v in (config or {}).items() if k in _TEMPLATE_FIELDS}
    tid = new_id()
    db.execute(
        "INSERT INTO copier_templates(id,user_id,name,config,created_at,updated_at) "
        "VALUES(?,?,?,?,?,?)",
        (tid, user_id, name, Database.j(clean), now(), now()))
    return _template_out(db.one("SELECT * FROM copier_templates WHERE id=?", (tid,)))


def create_template_from_copier(db: Database, user_id: str, copier_id: str,
                                name: str) -> dict:
    row = get_copier(db, user_id, copier_id)
    if not row:
        raise CopierError("copier not found", 404)
    config = {}
    for f in _TEMPLATE_FIELDS:
        val = _col(row, f, None)
        if val is None:
            continue
        config[f] = _jsonable(val, val)
    return create_template(db, user_id, name or f"{row['name']} template", config)


def delete_template(db: Database, user_id: str, template_id: str) -> bool:
    if not db.one("SELECT 1 FROM copier_templates WHERE id=? AND user_id=?",
                  (template_id, user_id)):
        return False
    db.execute("DELETE FROM copier_templates WHERE id=?", (template_id,))
    return True


def copier_from_template(db: Database, bus: EventBus, user_id: str, template_id: str,
                         data: dict) -> sqlite3.Row:
    """Create a copier from a template; data supplies name/master/followers.

    Template values are defaults — anything the caller provides wins.
    """
    t = db.one("SELECT * FROM copier_templates WHERE id=? AND user_id=?",
               (template_id, user_id))
    if not t:
        raise CopierError("template not found", 404)
    config = Database.pj(t["config"], {})
    payload = {**config, **{k: v for k, v in (data or {}).items() if v is not None}}
    payload.setdefault("name", f"{t['name']} copier")
    return create_copier(db, bus, user_id, payload)
