"""Demo seed — fresh-database bootstrap so the platform is usable immediately.

Creates (only when the DB has no users):
  * demo user  demo@emporion.local / demo1234  (role admin — full UI access)
  * 3 paper accounts: Master (10k), Follower A (5k), Follower B (20k)
  * one active copier (lot_multiplier 100%) with equity protection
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

    master = None
    followers = []
    try:
        master = await _bind(db, bus, brokers, uid, "paper", "Demo Master (paper)",
                             {"starting_balance": 10_000})
        followers.append(await _bind(db, bus, brokers, uid, "paper", "Follower A (paper)",
                                     {"starting_balance": 5_000}))
        followers.append(await _bind(db, bus, brokers, uid, "paper", "Follower B (paper)",
                                     {"starting_balance": 20_000}))
    except Exception:  # noqa: BLE001 — seeding must never crash startup
        return False

    copiers_svc.create_copier(db, bus, uid, {
        "name": "Main Copier — 1:1 mirror",
        "master_account_id": master["id"],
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

    await _seed_history(db, bus, brokers, uid, master["id"])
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
