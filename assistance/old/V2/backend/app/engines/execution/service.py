"""Execution engine — smart order routing for every order in the platform.

Every service trades through this engine (UI manual trades, copier legs,
strategy signals, TWAP schedules):

  * TWAP: large orders are sliced across a time window to minimise slippage
  * trailing stops: SL trails the price once the trade is in profit
  * take-profit ladders: staged partial closes at ascending profit rungs
  * every child order keeps its own idempotent client_order_id

The engine runs its own supervision loop (engine_interval_sec) that advances
TWAP schedules and trailing/ladder state machines.  All state is persisted in
`smart_orders`, so a restart resumes exactly where it left off.
"""
from __future__ import annotations

import asyncio
import contextlib
import time

from ..core.pausing import engine_paused
from ...brokers import context_for
from ...database import Database, new_id, now
from ...events import EventBus
from ...services import trading
from ..core.models import ExecutionIntent
from . import trailing as trail_logic
from . import twap as twap_logic


class ExecutionEngine:
    name = "execution"

    def __init__(self, db: Database, bus: EventBus, brokers: dict, settings_obj=None,
                 hub=None):
        self.db = db
        self.bus = bus
        self.brokers = brokers
        self.settings = settings_obj
        self.hub = hub
        self._task: asyncio.Task | None = None
        self._stop = asyncio.Event()
        self.cycles = 0
        self.started_at: str | None = None
        self.last_cycle_at: str | None = None
        self.last_error: str | None = None

    # ------------------------------------------------------------ lifecycle
    async def start(self) -> None:
        if self._task is not None:
            return
        self._stop.clear()
        self.started_at = now()
        interval = getattr(self.settings, "engine_interval_sec", 2.0) if self.settings else 2.0
        self._task = asyncio.create_task(self._run(interval))
        self.bus.emit(None, "engine.started", {"engine": self.name, "at": self.started_at})

    async def stop(self) -> None:
        self._stop.set()
        if self._task:
            with contextlib.suppress(asyncio.CancelledError):
                self._task.cancel()
                await asyncio.gather(self._task, return_exceptions=True)
        self._task = None

    async def _run(self, interval: float) -> None:
        while not self._stop.is_set():
            try:
                if not engine_paused(self.db, self.name):
                    await self.run_cycle()
            except Exception as exc:  # noqa: BLE001 — keep the loop alive
                self.last_error = f"{type(exc).__name__}: {exc}"
            try:
                await asyncio.wait_for(self._stop.wait(), timeout=interval)
            except asyncio.TimeoutError:
                pass

    async def run_cycle(self) -> dict:
        self.cycles += 1
        self.last_cycle_at = now()
        out = {"twap_slices": 0, "trailing_moves": 0, "ladder_closes": 0}
        rows = self.db.query("SELECT * FROM smart_orders WHERE status='active'")
        for row in rows:
            try:
                if row["kind"] == "twap":
                    out["twap_slices"] += await self._advance_twap(row)
                elif row["kind"] == "trailing_stop":
                    out["trailing_moves"] += await self._advance_trailing(row)
                elif row["kind"] == "tp_ladder":
                    out["ladder_closes"] += await self._advance_ladder(row)
            except trading.TradingError as exc:
                self._fail(row, str(exc))
            except Exception as exc:  # noqa: BLE001 — one bad smart order never kills the loop
                self.last_error = f"{type(exc).__name__}: {exc}"
                self._fail(row, f"{type(exc).__name__}: {exc}")
        return out

    # ------------------------------------------------------------ smart routing
    async def submit(self, intent: ExecutionIntent) -> dict:
        """Unified order entry.  Returns the trading-service result dict plus
        `smart_order_id` when a TWAP schedule or trailing/ladder was created."""
        execution = intent.execution or {}
        mode = str(execution.get("mode", "market")).lower()

        if mode == "twap":
            return await self._submit_twap(intent, execution)

        result = await trading.place_order(
            self.db, self.bus, self.brokers, intent.user_id, intent.account_id,
            symbol=intent.symbol, side=intent.side, volume=intent.volume,
            order_type=intent.order_type, price=intent.price, sl=intent.sl, tp=intent.tp,
            deviation=intent.deviation, comment=intent.comment,
            client_order_id=intent.client_order_id, source=intent.source,
            copier_row=intent.copier_row, copy_link_id=intent.copy_link_id,
            risk_bypass=intent.risk_bypass, hub=self.hub,
        )
        position = result.get("position")
        if position and position.get("status") == "open":
            await self._attach_smart_orders(intent, position)
        return result

    async def _submit_twap(self, intent: ExecutionIntent, execution: dict) -> dict:
        slices = int(execution.get("slices", 4))
        window = float(execution.get("window_sec", 60))
        plan = twap_logic.plan_slices(intent.volume, slices, window, time.time())
        sid = new_id()
        state = {
            "slice_plan": [
                {"index": s.index, "volume": s.volume, "due_at": s.due_at,
                 "status": s.status, "order_id": None, "detail": ""}
                for s in plan
            ],
            "symbol": intent.symbol, "side": intent.side,
            "sl": intent.sl, "tp": intent.tp, "deviation": intent.deviation,
            "comment": intent.comment, "source": intent.source,
            "filled_volume": 0.0, "avg_price": 0.0, "price_sum": 0.0,
        }
        self.db.execute(
            "INSERT INTO smart_orders(id,user_id,account_id,position_id,kind,config,state,"
            "status,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (sid, intent.user_id, intent.account_id, None, "twap",
             self.db.j({"slices": slices, "window_sec": window, "total_volume": intent.volume,
                        "symbol": intent.symbol, "side": intent.side}),
             self.db.j(state), "active", now(), now()),
        )
        self.bus.emit(intent.user_id, "smart_order.created", {
            "smart_order_id": sid, "kind": "twap", "symbol": intent.symbol,
            "side": intent.side, "total_volume": intent.volume, "slices": slices,
            "window_sec": window,
        })
        # fire the first slice immediately
        row = self.db.one("SELECT * FROM smart_orders WHERE id=?", (sid,))
        await self._advance_twap(row)
        return {"smart_order_id": sid, "twap": True, "order": None, "position": None,
                "duplicate": False}

    async def _attach_smart_orders(self, intent: ExecutionIntent, position: dict) -> None:
        """After a direct fill, attach trailing stop / TP ladder if configured."""
        if intent.trailing:
            self.db.execute(
                "INSERT INTO smart_orders(id,user_id,account_id,position_id,kind,config,state,"
                "status,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
                (new_id(), intent.user_id, intent.account_id, position["id"], "trailing_stop",
                 self.db.j(intent.trailing), self.db.j({}), "active", now(), now()),
            )
            self.bus.emit(intent.user_id, "smart_order.created", {
                "kind": "trailing_stop", "position_id": position["id"],
                "config": intent.trailing,
            })
        if intent.tp_ladder:
            self.db.execute(
                "INSERT INTO smart_orders(id,user_id,account_id,position_id,kind,config,state,"
                "status,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
                (new_id(), intent.user_id, intent.account_id, position["id"], "tp_ladder",
                 self.db.j(intent.tp_ladder), self.db.j({"original_volume": position["volume"]}),
                 "active", now(), now()),
            )
            self.bus.emit(intent.user_id, "smart_order.created", {
                "kind": "tp_ladder", "position_id": position["id"],
                "config": intent.tp_ladder,
            })

    # ------------------------------------------------------------ TWAP advance
    async def _advance_twap(self, row) -> int:
        state = self.db.pj(row["state"], {}) or {}
        plan = state.get("slice_plan") or []
        sent = 0
        pending = [twap_logic.TwapSlice(**{**s}) for s in plan]
        while True:
            nxt = twap_logic.next_due(pending, time.time())
            if nxt is None:
                break
            slice_state = plan[nxt.index]
            if slice_state["status"] != "pending":
                break
            coid = f"ec-twap-{row['id'][:8]}-{nxt.index}"
            try:
                result = await trading.place_order(
                    self.db, self.bus, self.brokers, row["user_id"], row["account_id"],
                    symbol=state["symbol"], side=state["side"], volume=nxt.volume,
                    order_type="market", sl=state.get("sl"), tp=state.get("tp"),
                    deviation=state.get("deviation", 20),
                    comment=state.get("comment") or f"EC-TWAP-{row['id'][:8]}",
                    client_order_id=coid, source=state.get("source", "smart_order"),
                )
            except trading.TradingError as exc:
                slice_state["status"] = "failed"
                slice_state["detail"] = str(exc)
                break
            order = result.get("order") or {}
            pos = result.get("position") or {}
            if order.get("status") == "filled":
                slice_state["status"] = "filled"
                slice_state["order_id"] = order.get("id")
                state["filled_volume"] = round(
                    float(state.get("filled_volume", 0.0)) + float(pos.get("volume", nxt.volume)), 2)
                px = float(pos.get("open_price") or order.get("filled_price") or 0.0)
                if px > 0:
                    state["price_sum"] = float(state.get("price_sum", 0.0)) + px * nxt.volume
                    state["avg_price"] = round(
                        state["price_sum"] / max(state["filled_volume"], 0.01), 6)
                self.bus.emit(row["user_id"], "twap.slice_filled", {
                    "smart_order_id": row["id"], "slice": nxt.index,
                    "volume": nxt.volume, "avg_price": state["avg_price"],
                })
            elif result.get("risk_blocked"):
                slice_state["status"] = "skipped"
                slice_state["detail"] = "risk blocked"
            else:
                slice_state["status"] = "failed"
                slice_state["detail"] = order.get("reason") or "not filled"
            sent += 1
            pending[nxt.index].status = slice_state["status"]

        if sent:
            all_done = all(s["status"] in ("filled", "failed", "skipped") for s in plan)
            state["slice_plan"] = plan
            self.db.execute(
                "UPDATE smart_orders SET state=?, status=?, updated_at=? WHERE id=?",
                (self.db.j(state), "done" if all_done else "active", now(), row["id"]),
            )
            if all_done:
                self.bus.emit(row["user_id"], "twap.completed", {
                    "smart_order_id": row["id"], "filled_volume": state["filled_volume"],
                    "avg_price": state["avg_price"],
                })
        return sent

    # ------------------------------------------------------------ trailing advance
    async def _advance_trailing(self, row) -> int:
        pos = self._open_position(row)
        if pos is None:
            self._finish(row, "position closed")
            return 0
        price = await self._position_price(pos)
        if price is None:
            return 0
        config = self.db.pj(row["config"], {}) or {}
        state = self.db.pj(row["state"], {}) or {}
        action, new_state = trail_logic.trailing_action(
            pos["side"], pos["open_price"], price, pos["symbol"], pos["sl"], config, state)
        if not action:
            if new_state != state:
                self.db.execute("UPDATE smart_orders SET state=?, updated_at=? WHERE id=?",
                                (self.db.j(new_state), now(), row["id"]))
            return 0
        try:
            await trading.modify_position(self.db, self.bus, self.brokers, row["user_id"],
                                          pos["id"], sl=action["new_sl"])
        except trading.TradingError as exc:
            self._fail(row, str(exc))
            return 0
        self.db.execute("UPDATE smart_orders SET state=?, updated_at=? WHERE id=?",
                        (self.db.j(new_state), now(), row["id"]))
        self.bus.emit(row["user_id"], "trailing.moved", {
            "smart_order_id": row["id"], "position_id": pos["id"],
            "new_sl": action["new_sl"], "reason": action["reason"], "price": price,
        })
        return 1

    # ------------------------------------------------------------ ladder advance
    async def _advance_ladder(self, row) -> int:
        pos = self._open_position(row)
        if pos is None:
            self._finish(row, "position closed")
            return 0
        price = await self._position_price(pos)
        if price is None:
            return 0
        config = self.db.pj(row["config"], []) or []
        state = self.db.pj(row["state"], {}) or {}
        original_volume = float(state.get("original_volume") or pos["volume"])
        action, new_state = trail_logic.ladder_action(
            pos["side"], pos["open_price"], price, pos["symbol"],
            original_volume, pos["volume"], config, state)
        if new_state != state:
            self.db.execute("UPDATE smart_orders SET state=?, updated_at=? WHERE id=?",
                            (self.db.j(new_state), now(), row["id"]))
        if not action:
            if trail_logic.ladder_done(config, new_state):
                self._finish(row, "all rungs filled")
            return 0
        try:
            await trading.close_position(self.db, self.bus, self.brokers, row["user_id"],
                                         pos["id"], volume=action["close_volume"])
        except trading.TradingError as exc:
            self._fail(row, str(exc))
            return 0
        self.bus.emit(row["user_id"], "ladder.rung_filled", {
            "smart_order_id": row["id"], "position_id": pos["id"],
            "rung_index": action["rung_index"], "tp_pips": action["tp_pips"],
            "closed_volume": action["close_volume"], "price": price,
        })
        if trail_logic.ladder_done(config, new_state):
            self._finish(row, "all rungs filled")
        return 1

    # ------------------------------------------------------------ helpers
    def _open_position(self, row):
        if not row["position_id"]:
            return None
        return self.db.one(
            "SELECT * FROM positions WHERE id=? AND user_id=? AND status='open'",
            (row["position_id"], row["user_id"]))

    async def _position_price(self, pos) -> float | None:
        """Current price for a position: from the platform if possible, else mirror."""
        account = self.db.one("SELECT * FROM broker_accounts WHERE id=?", (pos["account_id"],))
        if not account:
            return pos["current_price"]
        adapter = self.brokers.get(account["platform"])
        if adapter is not None:
            with contextlib.suppress(Exception):
                positions = await adapter.list_positions(context_for(account), symbol=pos["symbol"])
                for p in positions:
                    if p.ticket == pos["broker_ticket"] or p.symbol == pos["symbol"]:
                        self.db.execute(
                            "UPDATE positions SET current_price=?, profit=? WHERE id=?",
                            (p.current_price, p.profit, pos["id"]))
                        return p.current_price
        # paper fallback / mirror value
        if account["platform"] == "paper":
            from ...brokers.paper import paper_price
            with contextlib.suppress(Exception):
                return paper_price(pos["symbol"])
        return pos["current_price"]

    def _finish(self, row, detail: str) -> None:
        state = self.db.pj(row["state"], {}) or {}
        state["final"] = detail
        self.db.execute(
            "UPDATE smart_orders SET status='done', state=?, updated_at=? WHERE id=?",
            (self.db.j(state), now(), row["id"]),
        )

    def _fail(self, row, detail: str) -> None:
        self.db.execute(
            "UPDATE smart_orders SET status='failed', updated_at=? WHERE id=?",
            (now(), row["id"]),
        )
        self.db.execute(
            "INSERT INTO monitor_alerts(user_id,severity,source,code,message,payload,created_at)"
            " VALUES(?,?,?,?,?,?,?)",
            (row["user_id"], "warning", "engine", "smart_order.failed",
             f"smart order {row['kind']} failed: {detail}",
             self.db.j({"smart_order_id": row["id"], "kind": row["kind"]}), now()),
        )
        self.bus.emit(row["user_id"], "smart_order.failed", {
            "smart_order_id": row["id"], "kind": row["kind"], "detail": detail,
        })

    # ------------------------------------------------------------ manual ops (API)
    async def cancel(self, user_id: str, smart_order_id: str) -> dict:
        row = self.db.one("SELECT * FROM smart_orders WHERE id=? AND user_id=?",
                          (smart_order_id, user_id))
        if not row:
            raise trading.TradingError("smart order not found", 404)
        if row["status"] != "active":
            raise trading.TradingError(f"smart order already {row['status']}", 400)
        self.db.execute("UPDATE smart_orders SET status='canceled', updated_at=? WHERE id=?",
                        (now(), row["id"]))
        self.bus.emit(user_id, "smart_order.canceled", {
            "smart_order_id": smart_order_id, "kind": row["kind"],
        })
        return {"id": smart_order_id, "status": "canceled"}

    def attach(self, user_id: str, position_id: str, kind: str, config) -> dict:
        """Attach a trailing stop or TP ladder to an existing open position."""
        pos = self.db.one("SELECT * FROM positions WHERE id=? AND user_id=? AND status='open'",
                          (position_id, user_id))
        if not pos:
            raise trading.TradingError("open position not found", 404)
        if kind not in ("trailing_stop", "tp_ladder"):
            raise trading.TradingError("kind must be trailing_stop or tp_ladder")
        sid = new_id()
        state = {"original_volume": pos["volume"]} if kind == "tp_ladder" else {}
        self.db.execute(
            "INSERT INTO smart_orders(id,user_id,account_id,position_id,kind,config,state,"
            "status,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (sid, user_id, pos["account_id"], position_id, kind,
             self.db.j(config), self.db.j(state), "active", now(), now()),
        )
        return {"id": sid, "kind": kind, "position_id": position_id, "status": "active"}

    # ------------------------------------------------------------ status
    def status(self) -> dict:
        active = self.db.one("SELECT COUNT(*) AS n FROM smart_orders WHERE status='active'")
        return {
            "engine": self.name,
            "running": self._task is not None,
            "cycles": self.cycles,
            "started_at": self.started_at,
            "last_cycle_at": self.last_cycle_at,
            "last_error": self.last_error,
            "active_smart_orders": active["n"] if active else 0,
        }
