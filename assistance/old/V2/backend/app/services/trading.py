"""Trading service — manual + copied order placement, position management.

Every order goes through the risk pipeline (kill switch + per-copier risk
config when copied), carries a unique client_order_id for idempotency, and is
mirrored into the orders / positions / deals tables with events emitted.
"""
from __future__ import annotations

import contextlib
import sqlite3
from datetime import datetime, timezone

from ..brokers import context_for
from ..brokers.base import BrokerError
from ..database import Database, new_id, now
from ..engines.risk import RiskContext, run_pipeline
from ..events import EventBus


class TradingError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def _get_account(db: Database, user_id: str, account_id: str) -> sqlite3.Row:
    row = db.one("SELECT * FROM broker_accounts WHERE id=? AND user_id=?",
                 (account_id, user_id))
    if not row:
        raise TradingError("account not found", 404)
    return row


def _risk_ctx_for(db: Database, account_row: sqlite3.Row, volume: float,
                  symbol: str, side: str, copier_row=None,
                  follower_cfg: dict | None = None) -> RiskContext:
    guard = {}
    if copier_row is not None:
        guard = Database.pj(copier_row["equity_guard"], {}) or {}
        if follower_cfg and isinstance(follower_cfg.get("equity_guard"), dict):
            guard = {**guard, **follower_cfg["equity_guard"]}
    day_start = _day_start_equity(db, account_row["id"])
    open_row = db.one(
        "SELECT COALESCE(SUM(volume),0) AS v FROM positions "
        "WHERE account_id=? AND status='open'", (account_row["id"],))
    return RiskContext(
        symbol=symbol, side=side, volume=volume,
        account_equity=account_row["equity"] or account_row["balance"] or 0.0,
        account_balance=account_row["balance"] or 0.0,
        day_start_equity=day_start,
        open_volume_lots=float(open_row["v"] or 0.0) if open_row else 0.0,
        max_lot=(copier_row["max_lot"] if copier_row is not None else None),
        max_open_volume=guard.get("max_open_volume"),
        max_daily_loss_pct=guard.get("max_daily_loss_pct"),
        min_equity=guard.get("min_equity"),
        trading_windows=(Database.pj(copier_row["trading_hours"], [])
                         if copier_row is not None else []),
    )


def _day_start_equity(db: Database, account_id: str) -> float:
    """Equity at the start of the UTC day: first snapshot of today, else the
    last snapshot before midnight (yesterday's close), else current equity —
    so the daily-loss check works from the first trade of the day."""
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    row = db.one(
        "SELECT equity FROM equity_snapshots WHERE account_id=? AND ts LIKE ? "
        "ORDER BY ts ASC LIMIT 1",
        (account_id, f"{day}%"),
    )
    if row:
        return row["equity"]
    prev = db.one(
        "SELECT equity FROM equity_snapshots WHERE account_id=? AND ts < ? "
        "ORDER BY ts DESC LIMIT 1",
        (account_id, f"{day}T00:00:00"),
    )
    if prev:
        return prev["equity"]
    cur = db.one("SELECT equity FROM broker_accounts WHERE id=?", (account_id,))
    return cur["equity"] if cur else 0.0


async def place_order(db: Database, bus: EventBus, brokers: dict, user_id: str,
                      account_id: str, *, symbol: str, side: str, volume: float,
                      order_type: str = "market", price: float | None = None,
                      sl: float | None = None, tp: float | None = None,
                      deviation: float = 20, comment: str = "",
                      client_order_id: str = "", source: str = "manual",
                      copier_row: sqlite3.Row | None = None,
                      copy_link_id: str = "",
                      risk_bypass: bool = False,
                      hub=None) -> dict:
    """Place an order on the account's platform and mirror it locally.

    Idempotent when client_order_id is provided: a repeat call returns the
    original result with duplicate=True and never places a second order.
    ``hub`` (optional) routes a ``trade_filled`` notification — copy fills skip
    it so a leader burst cannot flood the outbox.
    """
    symbol = symbol.upper().strip()
    side = side.lower().strip()
    if side not in ("buy", "sell"):
        raise TradingError("side must be buy or sell")
    if volume <= 0:
        raise TradingError("volume must be positive")
    if order_type not in ("market", "limit", "stop"):
        raise TradingError("order_type must be market|limit|stop")
    if order_type != "market" and price is None:
        raise TradingError("limit/stop orders require a price")

    account = _get_account(db, user_id, account_id)
    adapter = brokers.get(account["platform"])
    if adapter is None:
        raise TradingError(f"no adapter for platform {account['platform']}")

    # ---- idempotency check (per user) ----
    if client_order_id:
        existing = db.one(
            "SELECT * FROM orders WHERE user_id=? AND client_order_id=?",
            (user_id, client_order_id),
        )
        if existing:
            position = None
            if existing["position_id"]:
                position = _position_dict(db.one(
                    "SELECT * FROM positions WHERE id=?", (existing["position_id"],)))
            return {
                "order": _order_dict(existing),
                "position": position,
                "duplicate": True,
            }

    # ---- risk pipeline ----
    kill_on = db.get_state("kill_switch") == "1"
    if not risk_bypass:
        rctx = _risk_ctx_for(db, account, volume, symbol, side, copier_row)
        decision = run_pipeline(kill_on, rctx)
        if not decision.approved:
            order_id = new_id()
            db.execute(
                "INSERT INTO orders(id,user_id,account_id,client_order_id,symbol,side,order_type,"
                "volume,price,sl,tp,status,reason,source,copier_id,copy_link_id,created_at,updated_at)"
                " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (order_id, user_id, account_id, client_order_id or None, symbol, side,
                 order_type, volume, price, sl, tp, "rejected",
                 f"{decision.check}: {decision.detail}", source,
                 copier_row["id"] if copier_row is not None else None, copy_link_id or None,
                 now(), now()),
            )
            bus.emit(user_id, "order.rejected", {
                "order_id": order_id, "symbol": symbol, "side": side, "volume": volume,
                "reason": f"{decision.check}: {decision.detail}", "source": source,
            })
            return {
                "order": _order_dict(db.one("SELECT * FROM orders WHERE id=?", (order_id,))),
                "position": None, "duplicate": False,
                "risk_blocked": True, "risk": {"check": decision.check, "detail": decision.detail},
            }

    # ---- broker call ----
    ctx = context_for(account)
    try:
        result = await adapter.place_order(
            ctx, symbol=symbol, side=side, order_type=order_type, volume=volume,
            price=price, sl=sl, tp=tp, deviation=deviation,
            comment=comment or (copier_row["custom_comment"] if copier_row is not None else ""),
            client_order_id=client_order_id,
        )
    except BrokerError as exc:
        order_id = new_id()
        db.execute(
            "INSERT INTO orders(id,user_id,account_id,client_order_id,symbol,side,order_type,"
            "volume,price,sl,tp,status,reason,source,copier_id,copy_link_id,created_at,updated_at)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (order_id, user_id, account_id, client_order_id or None, symbol, side,
             order_type, volume, price, sl, tp, "rejected", str(exc), source,
             copier_row["id"] if copier_row is not None else None, copy_link_id or None,
             now(), now()),
        )
        bus.emit(user_id, "order.rejected", {
            "order_id": order_id, "symbol": symbol, "side": side, "volume": volume,
            "reason": str(exc), "source": source,
        })
        return {"order": _order_dict(db.one("SELECT * FROM orders WHERE id=?", (order_id,))),
                "position": None, "duplicate": False}

    order_id = new_id()
    status = "filled" if (result.ok and result.filled_volume and order_type == "market") else \
             ("canceled" if not result.ok else "pending")

    db.execute(
        "INSERT INTO orders(id,user_id,account_id,client_order_id,symbol,side,order_type,"
        "volume,price,sl,tp,status,broker_ticket,filled_price,filled_volume,source,copier_id,"
        "copy_link_id,reason,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (order_id, user_id, account_id, client_order_id or None, symbol, side, order_type,
         volume, price, sl, tp, status, result.order_ticket or None,
         result.filled_price or None, result.filled_volume or None, source,
         copier_row["id"] if copier_row is not None else None, copy_link_id or None,
         result.detail or None, now(), now()),
    )

    position = None
    if status == "filled":
        position = _record_position(db, user_id, account_id, symbol, side, volume,
                                    result.filled_price or price or 0.0, sl, tp,
                                    result.position_ticket or result.order_ticket,
                                    source, copier_row, copy_link_id)
        db.execute("UPDATE orders SET position_id=? WHERE id=?",
                   (position["id"], order_id))
        db.execute(
            "INSERT INTO deals(id,account_id,user_id,position_id,symbol,side,volume,price,"
            "profit,commission,swap,kind,ts) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (new_id(), account_id, user_id, position["id"], symbol, side, volume,
             result.filled_price or price or 0.0, 0, 0, 0, "entry", now()),
        )
        if hub is not None and source not in ("copy", "copier"):
            # trade_filled notification (best-effort; skips copy fills so a
            # leader burst cannot flood the outbox)
            with contextlib.suppress(Exception):
                from ..engines.notifications.service import notify_template

                await notify_template(hub, user_id, "trade_filled", {
                    "symbol": symbol, "side": side, "volume": volume,
                    "price": result.filled_price or price or 0.0,
                    "account": account["label"] or account_id,
                    "pnl": 0.0,
                })

    bus.emit(user_id, "order.submitted" if status != "rejected" else "order.rejected", {
        "order_id": order_id, "symbol": symbol, "side": side, "volume": volume,
        "status": status, "source": source, "detail": result.detail,
        "duplicate": result.duplicate,
    })
    if position:
        bus.emit(user_id, "position.opened", {
            "position_id": position["id"], "symbol": symbol, "side": side,
            "volume": volume, "price": position["open_price"], "source": source,
        })

    await _sync_account(db, bus, brokers, account)
    return {
        "order": _order_dict(db.one("SELECT * FROM orders WHERE id=?", (order_id,))),
        "position": position, "duplicate": result.duplicate,
    }


def _record_position(db: Database, user_id: str, account_id: str, symbol: str, side: str,
                     volume: float, open_price: float, sl, tp, ticket: str,
                     source: str, copier_row, copy_link_id: str) -> dict:
    pid = new_id()
    db.execute(
        "INSERT INTO positions(id,user_id,account_id,broker_ticket,symbol,side,volume,open_price,"
        "sl,tp,current_price,profit,status,source,copier_id,copy_link_id,opened_at)"
        " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (pid, user_id, account_id, ticket, symbol, side, volume, open_price, sl, tp,
         open_price, 0.0, "open", source,
         copier_row["id"] if copier_row is not None else None, copy_link_id or None, now()),
    )
    return _position_dict(db.one("SELECT * FROM positions WHERE id=?", (pid,)))


async def close_position(db: Database, bus: EventBus, brokers: dict, user_id: str,
                         position_id: str, volume: float | None = None) -> dict:
    pos = _own_position(db, user_id, position_id)
    account = db.one("SELECT * FROM broker_accounts WHERE id=?", (pos["account_id"],))
    adapter = brokers[account["platform"]]
    ctx = context_for(account)
    result = await adapter.close_position(ctx, pos["broker_ticket"] or pos_id_fallback(pos),
                                          volume)
    if not result.ok:
        raise TradingError(f"close failed: {result.detail}", 502)
    realized = float(result.detail) if _is_number(result.detail) else 0.0
    vol_closed = result.filled_volume or (pos["volume"] if volume is None else min(volume, pos["volume"]))
    fully_closed = volume is None or volume >= pos["volume"] or not result.filled_volume

    if fully_closed:
        db.execute(
            "UPDATE positions SET status='closed', close_price=?, closed_at=?, realized=?, "
            "volume=?, profit=? WHERE id=?",
            (result.filled_price or pos["current_price"], now(),
             realized or pos["profit"], pos["volume"], realized or pos["profit"], position_id),
        )
    else:
        db.execute(
            "UPDATE positions SET volume=round(volume-?,2), profit=profit+? WHERE id=?",
            (vol_closed, realized, position_id),
        )
    db.execute(
        "INSERT INTO deals(id,account_id,user_id,position_id,symbol,side,volume,price,"
        "profit,commission,swap,kind,ts) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (new_id(), pos["account_id"], user_id, position_id, pos["symbol"],
         "sell" if pos["side"] == "buy" else "buy", vol_closed,
         result.filled_price or 0, realized, 0, 0, "exit", now()),
    )
    bus.emit(user_id, "position.closed", {
        "position_id": position_id, "symbol": pos["symbol"], "volume": vol_closed,
        "realized": realized, "partial": not fully_closed,
    })
    await _sync_account(db, bus, brokers, account)
    return _position_dict(db.one("SELECT * FROM positions WHERE id=?", (position_id,)))


def pos_id_fallback(pos) -> str:
    return pos["broker_ticket"] or pos["id"]


def _is_number(v) -> bool:
    try:
        float(v)
        return True
    except (TypeError, ValueError):
        return False


async def modify_position(db: Database, bus: EventBus, brokers: dict, user_id: str,
                          position_id: str, sl: float | None = None,
                          tp: float | None = None) -> dict:
    pos = _own_position(db, user_id, position_id)
    account = db.one("SELECT * FROM broker_accounts WHERE id=?", (pos["account_id"],))
    adapter = brokers[account["platform"]]
    result = await adapter.modify_position(context_for(account), pos["broker_ticket"], sl, tp)
    if not result.ok:
        raise TradingError(f"modify failed: {result.detail}", 502)
    db.execute("UPDATE positions SET sl=COALESCE(?,sl), tp=COALESCE(?,tp) WHERE id=?",
               (sl, tp, position_id))
    bus.emit(user_id, "position.modified", {
        "position_id": position_id, "sl": sl, "tp": tp,
    })
    return _position_dict(db.one("SELECT * FROM positions WHERE id=?", (position_id,)))


async def reverse_position(db: Database, bus: EventBus, brokers: dict, user_id: str,
                           position_id: str) -> dict:
    """Close the position and open the opposite side with the same volume."""
    pos = _own_position(db, user_id, position_id)
    closed = await close_position(db, bus, brokers, user_id, position_id)
    new_side = "sell" if pos["side"] == "buy" else "buy"
    res = await place_order(
        db, bus, brokers, user_id, pos["account_id"], symbol=pos["symbol"], side=new_side,
        volume=pos["volume"], order_type="market",
        client_order_id=f"rev-{position_id[:12]}-{int(datetime.now(timezone.utc).timestamp())}",
        source="manual",
    )
    bus.emit(user_id, "position.reversed", {
        "closed_position_id": position_id, "new_order_id": res["order"]["id"],
        "side": new_side,
    })
    return {"closed": closed, "new_order": res["order"], "new_position": res.get("position")}


def _own_position(db: Database, user_id: str, position_id: str) -> sqlite3.Row:
    pos = db.one("SELECT * FROM positions WHERE id=? AND user_id=?", (position_id, user_id))
    if not pos:
        raise TradingError("position not found", 404)
    return pos


# ---------------------------------------------------------------- sync
async def _sync_account(db: Database, bus: EventBus, brokers: dict, account_row) -> None:
    try:
        await sync_account_row(db, bus, brokers, account_row)
    except Exception:  # noqa: BLE001 — sync is best-effort on the write path
        pass


async def sync_account_row(db: Database, bus: EventBus, brokers: dict, account_row) -> dict:
    """Pull balance/equity + open positions from the platform into our mirror."""
    adapter = brokers[account_row["platform"]]
    ctx = context_for(account_row)
    snap = await adapter.get_account(ctx)
    positions = await adapter.list_positions(ctx)

    db.execute(
        "UPDATE broker_accounts SET balance=?, equity=?, currency=?, status='connected', "
        "last_synced_at=? WHERE id=?",
        (snap.balance, snap.equity, snap.currency, now(), account_row["id"]),
    )
    db.execute(
        "INSERT INTO equity_snapshots(account_id,balance,equity,ts) VALUES(?,?,?,?)",
        (account_row["id"], snap.balance, snap.equity, now()),
    )
    # refresh open-position mirror rows (profit/current price)
    for p in positions:
        row = db.one("SELECT * FROM positions WHERE account_id=? AND broker_ticket=? AND status='open'",
                     (account_row["id"], p.ticket))
        if row:
            db.execute("UPDATE positions SET current_price=?, profit=?, volume=?, sl=COALESCE(?,sl),"
                       " tp=COALESCE(?,tp) WHERE id=?",
                       (p.current_price, p.profit, p.volume, p.sl, p.tp, row["id"]))
        else:
            db.execute(
                "INSERT INTO positions(id,user_id,account_id,broker_ticket,symbol,side,volume,"
                "open_price,sl,tp,current_price,profit,status,source,opened_at)"
                " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?, 'external', ?)",
                (new_id(), account_row["user_id"], account_row["id"], p.ticket, p.symbol,
                 p.side, p.volume, p.open_price, p.sl, p.tp, p.current_price, p.profit,
                 "open", now()),
            )
    # mark mirror positions closed when the broker no longer lists them
    open_rows = db.query("SELECT * FROM positions WHERE account_id=? AND status='open'",
                         (account_row["id"],))
    live = {p.ticket for p in positions}
    for r in open_rows:
        if r["broker_ticket"] and r["broker_ticket"] not in live:
            db.execute("UPDATE positions SET status='closed', closed_at=? WHERE id=?",
                       (now(), r["id"]))
    bus.emit(account_row["user_id"], "account.synced", {
        "account_id": account_row["id"], "balance": snap.balance, "equity": snap.equity,
    })
    return {"balance": snap.balance, "equity": snap.equity,
            "open_positions": len(positions)}


# ---------------------------------------------------------------- serializers
def _order_dict(r: sqlite3.Row) -> dict:
    return {k: r[k] for k in r.keys()} if r else None


def _position_dict(r: sqlite3.Row) -> dict:
    return {k: r[k] for k in r.keys()} if r else None


def list_orders(db: Database, user_id: str, account_id: str | None = None,
                status: str | None = None, limit: int = 100, offset: int = 0) -> list[dict]:
    sql = "SELECT * FROM orders WHERE user_id=?"
    params: list = [user_id]
    if account_id:
        sql += " AND account_id=?"
        params.append(account_id)
    if status:
        sql += " AND status=?"
        params.append(status)
    sql += " ORDER BY created_at DESC LIMIT ? OFFSET ?"
    params += [limit, offset]
    return [_order_dict(r) for r in db.query(sql, params)]


def list_positions(db: Database, user_id: str, account_id: str | None = None,
                   status: str = "open", limit: int = 200, offset: int = 0) -> list[dict]:
    sql = "SELECT * FROM positions WHERE user_id=? AND status=?" if status != "all" \
        else "SELECT * FROM positions WHERE user_id=?"
    params: list = [user_id] if status == "all" else [user_id, status]
    if account_id:
        sql += " AND account_id=?"
        params.append(account_id)
    sql += " ORDER BY opened_at DESC LIMIT ? OFFSET ?"
    params += [limit, offset]
    return [_position_dict(r) for r in db.query(sql, params)]
