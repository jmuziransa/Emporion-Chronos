"""Demo seed — fresh-database bootstrap so the platform is usable immediately.

Creates (only when the DB has no users):
  * demo user  demo@emporion.local / demo1234  (role admin — full UI access)
  * 4 paper accounts: Group Leader (10k), Prop Follower (5k), Swing Follower
    (20k), Scalper (3k)
  * one active copier (lot_multiplier 100%) with equity protection
  * an account GROUP with a leader — demonstrating follow-the-leader: the
    group auto-maintains its own copier (master = leader)
  * one paused demo strategy hooked to the leader account
  * a couple of historical closed trades on the master for analytics

Set EMPORION_SEED_DEMO=0 to disable.
"""
from __future__ import annotations

from .brokers.paper import paper_price  # noqa: F401 — available for future seeds
from .config import settings
from .database import Database
from .events import EventBus
from .security import hash_password
from .services import accounts as accounts_svc
from .services import copiers as copiers_svc
from .services import groups as groups_svc
from .services import trading

DEMO_EMAIL = "demo@emporion.local"
DEMO_PASSWORD = "demo1234"


async def seed_if_fresh(db: Database, bus: EventBus, brokers: dict) -> bool:
    if not settings.seed_demo:
        return False
    if db.one("SELECT 1 FROM users LIMIT 1"):
        return False

    from .database import new_id, now

    uid = new_id()
    db.execute(
        "INSERT INTO users(id,email,password_hash,role,created_at) VALUES(?,?,?,?,?)",
        (uid, DEMO_EMAIL, hash_password(DEMO_PASSWORD), "admin", now()),
    )
    bus.emit(uid, "user.registered", {"email": DEMO_EMAIL, "role": "admin", "seed": True})

    leader = None
    followers = []
    try:
        leader = await _bind(db, bus, brokers, uid, "paper", "Group Leader (paper)",
                             {"starting_balance": 10_000})
        followers.append(await _bind(db, bus, brokers, uid, "paper", "Prop Follower (paper)",
                                     {"starting_balance": 5_000}))
        followers.append(await _bind(db, bus, brokers, uid, "paper", "Swing Follower (paper)",
                                     {"starting_balance": 20_000}))
        extra = await _bind(db, bus, brokers, uid, "paper", "Scalper (paper)",
                            {"starting_balance": 3_000})
    except Exception:  # noqa: BLE001 — seeding must never crash startup
        return False

    # classic copier (leader -> the two followers)
    copiers_svc.create_copier(db, bus, uid, {
        "name": "Main Copier — 1:1 mirror",
        "master_account_id": leader["id"],
        "risk_type": "lot_multiplier",
        "risk_params": {"multiplier": 1.0},
        "followers": [{"account_id": f["id"]} for f in followers],
        "copy_sl": True, "copy_tp": True,
        "symbol_filter": {"mode": "all", "list": []},
        "trading_hours": [],
        "equity_guard": {"enabled": True, "min_equity": 4000, "max_daily_loss_pct": 10,
                          "action": "close_all_and_pause"},
        "start_active": True,
    })

    # follow-the-leader group: leader + members; auto-syncs its own copier
    try:
        group = groups_svc.create_group(
            db, uid, "Alpha Desk", "Leader trades, everyone follows (auto copier)",
            leader_account_id=leader["id"])
        groups_svc.add_member(db, uid, group["id"], followers[0]["id"])
        groups_svc.add_member(db, uid, group["id"], followers[1]["id"])
        groups_svc.add_member(db, uid, group["id"], extra["id"])
        # activate the group copier with a 50% size policy
        g = db.one("SELECT id FROM copiers WHERE group_id=?", (group["id"],))
        if g:
            db.execute(
                "UPDATE copiers SET status='active', risk_type='lot_multiplier',"
                " risk_params='{\"multiplier\":0.5}', updated_at=? WHERE id=?",
                (now(), g["id"]))
    except Exception:  # noqa: BLE001
        pass

    # demo strategy hooked to the leader (paused — one click to start)
    try:
        sid = new_id()
        db.execute(
            "INSERT INTO strategies(id,user_id,name,description,account_id,group_id,symbols,"
            "rules,risk,execution,status,created_at,updated_at)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (sid, uid, "EURUSD Momentum", "MA(9/21) cross on EURUSD, trades the leader account",
             leader["id"],
             db.one("SELECT id FROM account_groups WHERE user_id=? LIMIT 1", (uid,))["id"],
             db.j(["EURUSD"]),
             db.j({"entry": {"kind": "ma_cross", "fast": 9, "slow": 21},
                   "exit": {"kind": "ma_cross", "fast": 21, "slow": 9},
                   "cooldown_sec": 1800}),
             db.j({"lot": 0.1, "sl_pips": 20}),
             db.j({"mode": "market", "trailing": {"trail_start_pips": 15, "distance_pips": 10,
                                                  "step_pips": 2}}),
             "paused", now(), now()),
        )
    except Exception:  # noqa: BLE001
        pass

    await _seed_history(db, bus, brokers, uid, leader["id"])
    return True


async def _bind(db, bus, brokers, uid, platform, label, creds):
    """await bind_account — returns the inserted row."""
    row = await accounts_svc.bind_account(db, bus, brokers, uid, platform, label, creds)
    return row


async def _seed_history(db, bus, brokers, uid, master_id) -> None:
    """Two closed round-trips on the master so analytics has data."""
    async def _place_and_close(symbol, side, volume, coid):
        res = await trading.place_order(
            db, bus, brokers, uid, master_id, symbol=symbol, side=side,
            volume=volume, order_type="market", client_order_id=coid,
        )
        pos = res.get("position")
        if pos:
            await trading.close_position(db, bus, brokers, uid, pos["id"])

    await _place_and_close("EURUSD", "buy", 0.5, "seed-eurusd-buy")
    await _place_and_close("XAUUSD", "sell", 0.1, "seed-xauusd-sell")
