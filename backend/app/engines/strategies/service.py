"""Strategy engine — rule-driven signals executed on a hooked main account.

The flow the user asked for ("strategies hook to a main account; if that
account leads a group, its trades fan out to the group; if a position opens
on the main account we execute it because we follow the leader"):

    StrategyEngine —signal→ ExecutionEngine —fill on LEADER account
                                                    │
                                    CopyEngine (group copier, master=leader)
                                                    ▼
                                        follower legs on every group member

So a strategy never talks to followers directly — it trades the main account
it is hooked to, and the copying engine replicates to whoever follows.
Signals + fills are recorded in `strategy_signals` for the UI and the
monitoring engine.
"""
from __future__ import annotations

import asyncio
import contextlib
import time
from datetime import datetime, timezone

from ..core.pausing import engine_paused
from ...brokers.paper import paper_price
from ...database import Database, new_id, now
from ...events import EventBus
from ...services import trading
from ..core.models import ExecutionIntent, Signal
from . import rules

HISTORY_BARS = 240          # ~2 bars/min × 2h at engine cadence
SAMPLE_EVERY_SEC = 30.0     # sample a price at most this often per symbol


class StrategyEngine:
    name = "strategies"

    def __init__(self, db: Database, bus: EventBus, brokers: dict, settings_obj=None,
                 execution=None):
        self.db = db
        self.bus = bus
        self.brokers = brokers
        self.settings = settings_obj
        self.execution = execution           # ExecutionEngine (set by the hub)
        self._task: asyncio.Task | None = None
        self._stop = asyncio.Event()
        self._history: dict[str, list[tuple[float, float]]] = {}
        self._last_sample: dict[str, float] = {}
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
        interval = getattr(self.settings, "strategy_interval_sec", 10.0) if self.settings else 10.0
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
            except Exception as exc:  # noqa: BLE001
                self.last_error = f"{type(exc).__name__}: {exc}"
            try:
                await asyncio.wait_for(self._stop.wait(), timeout=interval)
            except asyncio.TimeoutError:
                pass

    # ------------------------------------------------------------ cycle
    async def run_cycle(self) -> dict:
        self.cycles += 1
        self.last_cycle_at = now()
        out = {"strategies": 0, "signals": 0, "executed": 0, "closed": 0}
        rows = self.db.query("SELECT * FROM strategies WHERE status='active'")
        for strat in rows:
            try:
                res = await self._process_strategy(strat)
            except Exception as exc:  # noqa: BLE001 — one strategy never kills the loop
                self.last_error = f"{type(exc).__name__}: {exc}"
                self._alert(strat, f"strategy error: {exc}")
                res = {"signals": 0, "executed": 0, "closed": 0}
            out["strategies"] += 1
            out["signals"] += res["signals"]
            out["executed"] += res["executed"]
            out["closed"] += res["closed"]
        return out

    async def _process_strategy(self, strat) -> dict:
        db = self.db
        out = {"signals": 0, "executed": 0, "closed": 0}
        account = db.one("SELECT * FROM broker_accounts WHERE id=? AND user_id=?",
                         (strat["account_id"], strat["user_id"]))
        if not account:
            self._alert(strat, "hooked account no longer exists — pausing")
            db.execute("UPDATE strategies SET status='paused', updated_at=? WHERE id=?",
                       (now(), strat["id"]))
            return out

        cfg = db.pj(strat["rules"], {}) or {}
        symbols = db.pj(strat["symbols"], []) or []
        risk = db.pj(strat["risk"], {}) or {}
        execution_cfg = db.pj(strat["execution"], {}) or {}
        cooldown = float(cfg.get("cooldown_sec", 300))
        exit_cfg = cfg.get("exit") or {}

        dt = datetime.now(timezone.utc)
        now_hm, now_day = dt.strftime("%H:%M"), dt.weekday()

        for symbol in symbols:
            symbol = str(symbol).upper().strip()
            if not symbol:
                continue
            history = self._sample_history(symbol)
            if len(history) < 25:
                continue
            prev = history[:-1]

            # ---- exit first (frees exposure before re-entering) ----
            if exit_cfg:
                side = rules.evaluate_exit(exit_cfg, history, prev) or \
                    rules.scheduled_signal(exit_cfg, now_hm, now_day)
                if side:
                    closed = await self._close_strategy_positions(strat, account, symbol)
                    out["closed"] += closed

            # ---- entry ----
            entry_cfg = cfg.get("entry") or {}
            side = rules.evaluate_entry(entry_cfg, history, prev) or \
                rules.scheduled_signal(entry_cfg, now_hm, now_day)
            if not side:
                continue
            if self._in_cooldown(strat, cooldown):
                continue
            out["signals"] += 1

            volume = self._position_size(risk, account, symbol, side)
            if volume <= 0:
                self._record_signal(strat, symbol, side, 0.0, "skipped",
                                    detail="position size computed to zero")
                continue

            signal = Signal(
                strategy_id=strat["id"], symbol=symbol, side=side, volume=volume,
                reason=str(entry_cfg.get("kind", "rule")),
                execution=execution_cfg,
                trailing=db.pj(strat["execution"], {}).get("trailing", {}),
                tp_ladder=db.pj(strat["execution"], {}).get("tp_ladder", []),
            )
            intent = ExecutionIntent(
                user_id=strat["user_id"], account_id=strat["account_id"],
                symbol=symbol, side=side, volume=volume,
                sl=self._sl_price(risk, symbol, side, history[-1]),
                comment=f"EC-STRAT-{strat['id'][:8]}",
                client_order_id=f"ec-s{strat['id'][:8]}-{symbol}-{int(time.time())}",
                source="strategy",
                execution=execution_cfg.get("mode") and execution_cfg or {},
                trailing=signal.trailing or {},
                tp_ladder=signal.tp_ladder or [],
            )
            try:
                result = await self.execution.submit(intent)
            except trading.TradingError as exc:
                self._record_signal(strat, symbol, side, volume, "rejected", detail=str(exc),
                                    order_id=None)
                self._alert(strat, f"signal rejected: {exc}")
                continue
            order = (result or {}).get("order") or {}
            position = (result or {}).get("position") or {}
            status = "executed" if (order.get("status") == "filled" or result.get("twap")) \
                else "rejected"
            self._record_signal(
                strat, symbol, side, volume, status,
                detail=order.get("reason") or ("twap scheduled" if result.get("twap") else ""),
                order_id=order.get("id"), position_id=position.get("id"))
            if status == "executed":
                out["executed"] += 1
                db.execute("UPDATE strategies SET last_signal_at=?, updated_at=? WHERE id=?",
                           (now(), now(), strat["id"]))
                self.bus.emit(strat["user_id"], "strategy.signal", {
                    "strategy_id": strat["id"], "strategy": strat["name"],
                    "symbol": symbol, "side": side, "volume": volume,
                    "status": status, "position_id": position.get("id"),
                })
        return out

    # ------------------------------------------------------------ helpers
    async def _close_strategy_positions(self, strat, account, symbol) -> int:
        rows = self.db.query(
            "SELECT * FROM positions WHERE user_id=? AND account_id=? AND symbol=? "
            "AND status='open' AND (copier_id IS NULL OR source IN ('manual','strategy'))",
            (strat["user_id"], strat["account_id"], symbol),
        )
        closed = 0
        for p in rows:
            with contextlib.suppress(trading.TradingError):
                await trading.close_position(self.db, self.bus, self.brokers,
                                             strat["user_id"], p["id"])
                closed += 1
        if closed:
            self.bus.emit(strat["user_id"], "strategy.exit", {
                "strategy_id": strat["id"], "symbol": symbol, "closed": closed,
            })
        return closed

    def _in_cooldown(self, strat, cooldown: float) -> bool:
        if not strat["last_signal_at"]:
            return False
        try:
            last = datetime.fromisoformat(strat["last_signal_at"])
        except (ValueError, TypeError):
            return False
        return (datetime.now(timezone.utc) - last).total_seconds() < cooldown

    def _position_size(self, risk: dict, account, symbol: str, side: str) -> float:
        if risk.get("lot"):
            return round(float(risk["lot"]), 2)
        pct = float(risk.get("risk_percent", 0) or 0)
        sl_pips = float(risk.get("sl_pips", 0) or 0)
        equity = account["equity"] or account["balance"] or 0.0
        if pct <= 0 or sl_pips <= 0 or equity <= 0:
            return 0.0
        try:
            price = self._last_price(symbol) or paper_price(symbol)
        except Exception:  # noqa: BLE001
            return 0.0
        from ..copying.sizing import pip_size
        risk_amount = equity * (pct / 100.0)
        per_lot_loss = sl_pips * pip_size(symbol, price) * 100_000.0
        if per_lot_loss <= 0:
            return 0.0
        return max(round(risk_amount / per_lot_loss, 2), 0.0)

    def _sl_price(self, risk: dict, symbol: str, side: str, price: float) -> float | None:
        sl_pips = float(risk.get("sl_pips", 0) or 0)
        if sl_pips <= 0 or not price:
            return None
        from ..copying.sizing import pip_size
        pipv = pip_size(symbol, price)
        return round(price - sl_pips * pipv if side == "buy" else price + sl_pips * pipv, 6)

    # ---- price history ----
    def _last_price(self, symbol: str) -> float | None:
        hist = self._history.get(symbol)
        return hist[-1][1] if hist else None

    def _sample_history(self, symbol: str) -> list[float]:
        """One price sample per symbol per SAMPLE_EVERY_SEC; seeded synthetically
        so strategies can fire immediately after boot (deterministic walk)."""
        t = time.time()
        hist = self._history.setdefault(symbol, [])
        if not hist:
            # synthetic seed: walk paper_price backwards in 30s steps
            seed = []
            for i in range(HISTORY_BARS, -1, -1):
                ts = t - i * SAMPLE_EVERY_SEC
                try:
                    seed.append((ts, paper_price(symbol, ts)))
                except Exception:  # noqa: BLE001 — non-paper symbols: build live
                    break
            if seed:
                hist.extend(seed)
            self._last_sample[symbol] = t
        elif t - self._last_sample.get(symbol, 0) >= SAMPLE_EVERY_SEC:
            try:
                hist.append((t, paper_price(symbol, t)))
                self._last_sample[symbol] = t
            except Exception:  # noqa: BLE001
                pass
        if len(hist) > HISTORY_BARS + 5:
            del hist[: len(hist) - HISTORY_BARS]
        return [p for _, p in hist]

    def _record_signal(self, strat, symbol, side, volume, status, detail="",
                       order_id=None, position_id=None) -> None:
        self.db.execute(
            "INSERT INTO strategy_signals(strategy_id,user_id,ts,symbol,side,volume,reason,"
            "order_id,position_id,status,detail) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            (strat["id"], strat["user_id"], now(), symbol, side, volume,
             detail[:200] if detail else "", order_id, position_id, status, detail[:400]),
        )

    def _alert(self, strat, message: str) -> None:
        self.db.execute(
            "INSERT INTO monitor_alerts(user_id,severity,source,code,message,payload,created_at)"
            " VALUES(?,?,?,?,?,?,?)",
            (strat["user_id"], "warning", "strategy", "strategy.error", message,
             self.db.j({"strategy_id": strat["id"], "strategy": strat["name"]}), now()),
        )

    # ------------------------------------------------------------ status
    def status(self) -> dict:
        active = self.db.one("SELECT COUNT(*) AS n FROM strategies WHERE status='active'")
        signals = self.db.one("SELECT COUNT(*) AS n FROM strategy_signals")
        return {
            "engine": self.name,
            "running": self._task is not None,
            "cycles": self.cycles,
            "started_at": self.started_at,
            "last_cycle_at": self.last_cycle_at,
            "last_error": self.last_error,
            "active_strategies": active["n"] if active else 0,
            "total_signals": signals["n"] if signals else 0,
        }
