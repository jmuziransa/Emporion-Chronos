"""Strategy Lab engine — builder + code + webhook + external-runner strategies.

The lab is where strategies are *researched* before they graduate to the
strategies engine. Four kinds live in `lab_strategies`:

  * builder  — no-code rule DSL (builder.py), evaluated each cycle
  * code     — sandboxed Python (sandbox.py), evaluated each cycle
  * webhook  — passive: signals arrive via POST (webhooks.py), secret-authed
  * external — SRP runners (runtime.py): POST candles, receive an action

Every active strategy is linked to a dedicated **paper account** (created on
activation) and its intents are routed through the execution engine exactly
like strategy-engine signals (ExecutionIntent -> self.execution.submit).
All signals land in `lab_signals` with status executed | rejected |
no_execution | runner_error.
"""
from __future__ import annotations

import asyncio
import contextlib
import random
import time
import zlib
from datetime import datetime, timedelta, timezone
from typing import Any

import pandas as pd

from ...brokers.paper import contract_size
from ...database import Database, new_id, now
from ...events import EventBus
from ...services import trading
from ..core.models import ExecutionIntent
from ..core.pausing import engine_paused
from . import builder as builder_mod
from . import runtime as runtime_mod
from . import sandbox as sandbox_mod
from . import webhooks as webhooks_mod

__all__ = ["LabEngine", "KINDS", "TIMEFRAME_SECONDS"]

KINDS = ("builder", "code", "webhook", "external")
TIMEFRAME_SECONDS = {"1m": 60, "5m": 300, "15m": 900, "1h": 3600, "4h": 14400, "1d": 86400}
DEFAULT_LAB_INTERVAL_SEC = 30.0
_BASE_PRICES = {"BTCUSD": 67000.0, "ETHUSD": 3500.0, "EURUSD": 1.09, "GBPUSD": 1.27,
                "USDJPY": 149.0, "XAUUSD": 2380.0, "US30": 39500.0, "NAS100": 18200.0}
_VOL_BY_TF = {"1m": 0.0012, "5m": 0.0025, "15m": 0.004, "1h": 0.008, "4h": 0.015, "1d": 0.025}


def synthetic_candles(symbol: str, timeframe: str, n: int = 300,
                      end: datetime | None = None) -> list[dict]:
    """Deterministic random walk (seeded by symbol+timeframe) with regime
    shifts — the offline fallback when the data engine is unavailable.
    Bar timestamps are aligned to the timeframe grid so consecutive calls
    inside one bar return the identical series."""
    tf = TIMEFRAME_SECONDS.get(timeframe, 3600)
    n = max(int(n), 10)
    end = end or datetime.now(timezone.utc).replace(second=0, microsecond=0)
    end = datetime.fromtimestamp((int(end.timestamp()) // tf) * tf, tz=timezone.utc)
    seed = zlib.crc32(f"{symbol}:{timeframe}".encode()) & 0xFFFFFFFF
    rng = random.Random(seed)
    base = _BASE_PRICES.get(str(symbol).upper(), 100.0)
    vol = _VOL_BY_TF.get(timeframe, 0.008)
    start = end - timedelta(seconds=tf * (n - 1))

    prices: list[float] = []
    p, drift = base, 0.0
    for i in range(n):
        if i % 60 == 0:  # regime shift about once an hour of bars
            drift = rng.choice((-0.0009, -0.0003, 0.0004, 0.0010))
        p = max(p * (1.0 + drift + rng.gauss(0.0, vol)), base * 0.05)
        prices.append(p)

    candles: list[dict] = []
    for i, close in enumerate(prices):
        op = prices[i - 1] if i else base
        hi = max(op, close) * (1.0 + abs(rng.gauss(0.0, vol / 3.0)))
        lo = min(op, close) * (1.0 - abs(rng.gauss(0.0, vol / 3.0)))
        candles.append({
            "ts": (start + timedelta(seconds=tf * i)).isoformat(),
            "open": round(op, 6), "high": round(hi, 6), "low": round(lo, 6),
            "close": round(close, 6), "volume": round(abs(rng.gauss(1000.0, 300.0)), 2),
        })
    return candles


class LabEngine:
    """Strategy Lab supervisor — CRUD, paper wiring, signal routing."""

    name = "lab"

    def __init__(self, db: Database, bus: EventBus, brokers: dict | None = None,
                 settings_obj: Any = None, execution: Any = None, hub: Any = None):
        self.db = db
        self.bus = bus
        self.brokers = brokers or {}
        self.settings = settings_obj
        self.execution = execution          # ExecutionEngine (set by the hub)
        self.hub = hub
        self._task: asyncio.Task | None = None
        self._stop = asyncio.Event()
        self.cycles = 0
        self.started_at: str | None = None
        self.last_cycle_at: str | None = None
        self.last_error: str | None = None

    # ------------------------------------------------------------ lifecycle
    async def start(self) -> None:
        """Spawn the paper-trading supervisor: active strategies are
        evaluated every ``lab_interval_sec`` (settings knob) so signals fire
        without any manual/API trigger."""
        if self._task is not None:
            return
        self._stop.clear()
        self.started_at = now()
        interval = DEFAULT_LAB_INTERVAL_SEC
        if self.settings:
            interval = float(
                getattr(self.settings, "lab_interval_sec", 0)
                or DEFAULT_LAB_INTERVAL_SEC)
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

    # ------------------------------------------------------------ CRUD
    def create_strategy(self, user_id: str, name: str, kind: str = "builder",
                        config: dict | None = None, code: str | None = None,
                        symbol: str | None = None, timeframe: str = "1h",
                        language: str = "python") -> dict:
        if kind not in KINDS:
            raise ValueError(f"kind must be one of {', '.join(KINDS)}")
        config = dict(config or {})
        if kind == "webhook":
            secret = str(config.pop("secret", "") or "")
            config["secret_hash"] = webhooks_mod.hash_secret(secret) if secret else ""
            config.setdefault("symbol_default", symbol or "")
        sid = new_id()
        self.db.execute(
            "INSERT INTO lab_strategies(id,user_id,name,kind,language,config,code,status,"
            "paper_account_id,symbol,timeframe,last_run_at,created_at,updated_at)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (sid, user_id, str(name)[:120], kind, language or "python",
             self.db.j(config), code, "draft", None,
             (symbol or "").upper() or None, timeframe, None, now(), now()),
        )
        row = self.db.one("SELECT * FROM lab_strategies WHERE id=?", (sid,))
        return self._strategy_dict(row)

    def get_strategy(self, strategy_id: str) -> dict | None:
        row = self.db.one("SELECT * FROM lab_strategies WHERE id=?", (strategy_id,))
        return self._strategy_dict(row) if row else None

    def list_strategies(self, user_id: str, status: str | None = None) -> list[dict]:
        if status:
            rows = self.db.query(
                "SELECT * FROM lab_strategies WHERE user_id=? AND status=? ORDER BY created_at",
                (user_id, status))
        else:
            rows = self.db.query(
                "SELECT * FROM lab_strategies WHERE user_id=? ORDER BY created_at", (user_id,))
        return [self._strategy_dict(r) for r in rows]

    def update_strategy(self, strategy_id: str, fields: dict) -> dict | None:
        allowed = {"name", "config", "code", "symbol", "timeframe", "status", "language"}
        sets, params = [], []
        for key, value in fields.items():
            if key not in allowed:
                continue
            if key == "config" and isinstance(value, dict):
                if "secret" in value:  # never store raw secrets
                    value = {**value,
                             "secret_hash": webhooks_mod.hash_secret(value.pop("secret"))}
                value = self.db.j(value)
            sets.append(f"{key}=?")
            params.append(value)
        if sets:
            params += [now(), strategy_id]
            self.db.execute(
                f"UPDATE lab_strategies SET {', '.join(sets)}, updated_at=? WHERE id=?", params)
        return self.get_strategy(strategy_id)

    def delete_strategy(self, strategy_id: str) -> bool:
        cur = self.db.execute("DELETE FROM lab_strategies WHERE id=?", (strategy_id,))
        return cur.rowcount > 0

    # ------------------------------------------------------------ activation
    async def activate(self, strategy_id: str) -> dict | None:
        strat = self.get_strategy(strategy_id)
        if not strat:
            return None
        account_id = strat.get("paper_account_id")
        if account_id and self.db.one(
                "SELECT id FROM broker_accounts WHERE id=?", (account_id,)):
            pass
        else:
            account_id = await self._ensure_paper_account(strat["user_id"])
            self.db.execute("UPDATE lab_strategies SET paper_account_id=? WHERE id=?",
                            (account_id, strategy_id))
        self.db.execute("UPDATE lab_strategies SET status='active', updated_at=? WHERE id=?",
                        (now(), strategy_id))
        self.bus.emit(strat["user_id"], "lab.strategy_activated",
                      {"strategy_id": strategy_id, "paper_account_id": account_id})
        return self.get_strategy(strategy_id)

    def deactivate(self, strategy_id: str) -> dict | None:
        self.db.execute("UPDATE lab_strategies SET status='paused', updated_at=? WHERE id=?",
                        (now(), strategy_id))
        return self.get_strategy(strategy_id)

    async def _ensure_paper_account(self, user_id: str) -> str | None:
        """One shared paper account per user for lab trading (created if missing)."""
        row = self.db.one(
            "SELECT id FROM broker_accounts WHERE user_id=? AND platform='paper' "
            "ORDER BY created_at LIMIT 1", (user_id,))
        if row:
            return row["id"]
        capital = 100000.0
        if self.settings is not None:
            with contextlib.suppress(TypeError, ValueError):
                capital = float(getattr(self.settings, "lab_paper_capital", 100000.0))
        label = "Lab Paper Account"
        try:
            from ...services import accounts as accounts_svc
            created = await accounts_svc.bind_account(
                self.db, self.bus, self.brokers, user_id, "paper", label,
                {"starting_balance": capital})
            return created["id"]
        except Exception:  # noqa: BLE001 — direct fallback when brokers dict lacks paper
            paper = self.brokers.get("paper")
            account_id = new_id()
            if paper is not None:
                with contextlib.suppress(Exception):
                    paper.create_account(account_id, capital)
            self.db.execute(
                "INSERT INTO broker_accounts(id,user_id,platform,label,login_ref,credentials_enc,"
                "status,currency,initial_balance,balance,equity,last_synced_at,created_at)"
                " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (account_id, user_id, "paper", label, "", "{}", "connected", "USD",
                 capital, capital, capital, now(), now()))
            return account_id

    # ------------------------------------------------------------ runners (SRP)
    def register_runner(self, user_id: str, name: str, endpoint_url: str,
                        token: str | None = None) -> dict:
        rid = new_id()
        self.db.execute(
            "INSERT INTO srp_runners(id,user_id,name,endpoint_url,token,status,last_seen,"
            "created_at) VALUES(?,?,?,?,?,?,?,?)",
            (rid, user_id, str(name)[:120], str(endpoint_url), token, "unknown", None, now()))
        row = self.db.one("SELECT * FROM srp_runners WHERE id=?", (rid,))
        return dict(row) if row else {}

    def list_runners(self, user_id: str) -> list[dict]:
        return [dict(r) for r in self.db.query(
            "SELECT * FROM srp_runners WHERE user_id=? ORDER BY created_at", (user_id,))]

    def delete_runner(self, runner_id: str) -> bool:
        return self.db.execute("DELETE FROM srp_runners WHERE id=?", (runner_id,)).rowcount > 0

    def _runner_for(self, strat: dict) -> dict | None:
        cfg = strat.get("config") or {}
        rid = cfg.get("runner_id")
        row = (self.db.one("SELECT * FROM srp_runners WHERE id=?", (rid,)) if rid else None)
        if row is None and cfg.get("endpoint_url"):
            return {"endpoint_url": cfg["endpoint_url"], "token": cfg.get("token")}
        return dict(row) if row else None

    # ------------------------------------------------------------ candles
    async def _candles(self, symbol: str, timeframe: str, limit: int = 300) -> list[dict]:
        """Latest candles from the data engine, synthetic fallback offline."""
        if self.hub is not None and getattr(self.hub, "data", None) is not None:
            with contextlib.suppress(Exception):
                candles = self.hub.data.latest(symbol, timeframe, limit=limit)
                if isinstance(candles, list) and len(candles) >= 5:
                    return candles
        return synthetic_candles(symbol, timeframe, n=limit)

    # ------------------------------------------------------------ evaluation
    async def test_strategy(self, strategy_id: str, limit: int = 300) -> dict:
        """Dry-run a strategy on recent candles; nothing is persisted."""
        strat = self.get_strategy(strategy_id)
        if not strat:
            return {"ok": False, "error": "strategy not found"}
        symbol = (strat.get("symbol") or "BTCUSD").upper()
        candles = await self._candles(symbol, strat.get("timeframe") or "1h", limit)
        df = pd.DataFrame(candles)
        if strat["kind"] == "code":
            return sandbox_mod.run_code_strategy(strat.get("code") or "", df,
                                                 self._paper_capital())
        if strat["kind"] == "external":
            runner = self._runner_for(strat)
            if not runner:
                return {"ok": False, "error": "no SRP runner configured"}
            res = await runtime_mod.evaluate_runner(
                runner["endpoint_url"], candles[-200:],
                position={}, account={"paper": True}, token=runner.get("token"))
            if not res.get("ok"):
                return res
            intent = {"action": res["action"], "size_pct": res.get("size_pct", 0.0),
                      "reason": res.get("reason", "runner")}
            return {"ok": True, "intents": ([] if res["action"] == "hold" else [intent]),
                    "logs": []}
        intents = builder_mod.evaluate_latest(strat.get("config") or {}, df)
        return {"ok": True, "intents": intents, "logs": []}

    def _paper_capital(self) -> float:
        if self.settings is not None:
            with contextlib.suppress(TypeError, ValueError):
                return float(getattr(self.settings, "lab_paper_capital", 100000.0))
        return 100000.0

    async def _evaluate_active(self, strat: dict, candles: list[dict]) -> tuple[list[dict], str]:
        """Evaluate one active strategy -> (intents, source)."""
        df = pd.DataFrame(candles)
        kind = strat["kind"]
        if kind == "builder":
            intents = builder_mod.evaluate_latest(strat.get("config") or {}, df)
            return intents, "builder"
        if kind == "code":
            res = sandbox_mod.run_code_strategy(strat.get("code") or "", df,
                                                self._paper_capital())
            if not res.get("ok"):
                return [], "code_error"
            return res.get("intents") or [], "code"
        if kind == "external":
            runner = self._runner_for(strat)
            if not runner:
                return [], "no_runner"
            res = await runtime_mod.evaluate_runner(
                runner["endpoint_url"], candles[-200:], position=self._paper_position(strat),
                account={"paper": True}, token=runner.get("token"))
            if not res.get("ok"):
                self._mark_runner(runner, ok=False, error=res.get("error"))
                return [], "runner_error"
            self._mark_runner(runner, ok=True)
            if res.get("action") in ("buy", "sell"):
                return [{"action": res["action"], "size_pct": res.get("size_pct", 0.0),
                         "reason": res.get("reason", "runner")}], "runner"
            if res.get("action") == "close":
                return [{"action": "close", "size_pct": 0.0,
                         "reason": res.get("reason", "runner")}], "runner"
        return [], "none"

    def _paper_position(self, strat: dict) -> dict:
        account_id = strat.get("paper_account_id")
        if not account_id:
            return {}
        row = self.db.one(
            "SELECT symbol, side, volume, open_price FROM positions "
            "WHERE account_id=? AND status='open' ORDER BY opened_at DESC LIMIT 1", (account_id,))
        return dict(row) if row else {}

    def _mark_runner(self, runner: dict, ok: bool, error: str | None = None) -> None:
        rid = runner.get("id")
        if not rid:
            return
        status = "ok" if ok else "error"
        self.db.execute("UPDATE srp_runners SET status=?, last_seen=? WHERE id=?",
                        (status, now(), rid))
        if not ok:
            with contextlib.suppress(Exception):
                self.bus.emit(runner.get("user_id"), "lab.runner_error",
                              {"runner_id": rid, "error": error or "runner failure"})

    # ------------------------------------------------------------ signal flow
    def _record_signal(self, strat: dict | None, symbol: str, side: str,
                       price: float | None, size: float | None, source: str,
                       status: str, meta: dict | None = None,
                       order_id: str | None = None, user_id: str | None = None) -> str:
        sid = new_id()
        uid = (strat or {}).get("user_id") or user_id
        self.db.execute(
            "INSERT INTO lab_signals(id,strategy_id,user_id,source,symbol,side,price,size,"
            "type,meta,status,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            (sid, (strat or {}).get("id"), uid, source, symbol, side, price, size,
             "market", self.db.j(meta or {}), status, now()),
        )
        return sid

    def _size_volume(self, account_id: str, size_pct: float, price: float, symbol: str) -> float:
        """size_pct of account equity -> broker volume (lots) via contract size."""
        row = self.db.one("SELECT equity, balance FROM broker_accounts WHERE id=?", (account_id,))
        if not row:
            return 0.0
        equity = float(row["equity"] or row["balance"] or 0.0)
        if equity <= 0 or price <= 0 or size_pct <= 0:
            return 0.0
        notional = equity * min(float(size_pct), 100.0) / 100.0
        per_lot = price * contract_size(symbol)
        return round(notional / per_lot, 2) if per_lot > 0 else 0.0

    async def _route_intent(self, strat: dict, intent: dict, price: float | None) -> str:
        """Route one lab intent through the execution engine (paper account).

        Mirrors StrategyEngine: ExecutionIntent -> self.execution.submit(intent);
        returns the resulting lab_signals status."""
        action = str(intent.get("action", "")).lower()
        symbol = str(intent.get("symbol") or strat.get("symbol") or "").upper()
        account_id = strat.get("paper_account_id")
        if not symbol or not account_id:
            return "skipped"
        if action == "close":
            closed = await self._close_paper_positions(strat, symbol)
            return "executed" if closed else "no_position"
        if action == "close_partial":
            closed = await self._close_paper_positions(strat, symbol,
                                                       fraction=float(intent.get("fraction", 0.5)))
            return "executed" if closed else "no_position"
        if action not in ("buy", "sell"):
            return "skipped"

        ref_price = float(price or 0.0)
        if ref_price <= 0:
            return "skipped"
        volume = self._size_volume(account_id, float(intent.get("size_pct", 0.0) or 0.0),
                                   ref_price, symbol)
        if volume <= 0:
            return "skipped"
        if self.execution is None:
            return "no_execution"

        user_id = strat["user_id"]
        execution_intent = ExecutionIntent(
            user_id=user_id, account_id=account_id, symbol=symbol, side=action,
            volume=volume, order_type="market",
            comment=f"EC-LAB-{strat['id'][:8]}",
            client_order_id=f"ec-l{strat['id'][:8]}-{symbol}-{int(time.time() * 1000)}",
            source="lab",
        )
        try:
            result = await self.execution.submit(execution_intent)
        except trading.TradingError:
            return "rejected"
        except Exception as exc:  # noqa: BLE001 — routing must never kill the cycle
            self.last_error = f"{type(exc).__name__}: {exc}"
            return "rejected"
        order = (result or {}).get("order") or {}
        if result.get("risk_blocked"):
            return "rejected"
        return "executed" if (order.get("status") == "filled" or result.get("twap")) else "rejected"

    async def _close_paper_positions(self, strat: dict, symbol: str,
                                     fraction: float = 1.0) -> int:
        account_id = strat.get("paper_account_id")
        if not account_id:
            return 0
        rows = self.db.query(
            "SELECT * FROM positions WHERE account_id=? AND status='open' AND symbol=?",
            (account_id, symbol))
        closed = 0
        for pos in rows:
            volume = None
            if fraction < 1.0:
                volume = round(float(pos["volume"]) * max(min(fraction, 1.0), 0.0), 2)
                if volume <= 0:
                    continue
            try:
                await trading.close_position(self.db, self.bus, self.brokers,
                                             strat["user_id"], pos["id"], volume=volume)
                closed += 1
            except trading.TradingError:
                continue
            except Exception:  # noqa: BLE001
                continue
        return closed

    # ------------------------------------------------------------ webhooks
    async def ingest_webhook(self, payload: dict) -> dict:
        """Public webhook entry: validate secret -> record signal -> route."""
        try:
            signal = webhooks_mod.ingest(payload)
        except webhooks_mod.WebhookError as exc:
            return {"ok": False, "error": str(exc)}

        strat = self._webhook_strategy_for(signal["secret"])
        if strat is None:
            return {"ok": False, "error": "invalid secret"}

        cfg = strat.get("config") or {}
        symbol = (signal.get("symbol") or cfg.get("symbol_default")
                  or strat.get("symbol") or "").upper()
        if not symbol:
            return {"ok": False, "error": "no symbol in payload or strategy default"}
        action = signal["action"]
        price = signal.get("price")
        size = signal.get("size")

        status = "received"
        if strat.get("status") == "active":
            intent = {"action": action, "size_pct": size or 2.0,
                      "reason": f"webhook:{signal['source']}"}
            if action in ("buy", "sell", "close"):
                status = await self._route_intent(strat, intent, price)
        elif self.execution is None and action in ("buy", "sell"):
            status = "no_execution"

        sid = self._record_signal(strat, symbol, "sell" if action == "close" else action,
                                  price, size, signal["source"], status,
                                  meta={"action": action, "reason": "webhook"})
        self.bus.emit(strat.get("user_id"), "lab.signal", {
            "signal_id": sid, "strategy_id": strat.get("id"), "symbol": symbol,
            "action": action, "price": price, "size": size, "status": status,
            "source": signal["source"],
        })
        return {"ok": True, "signal_id": sid, "symbol": symbol, "action": action,
                "status": status}

    def _webhook_strategy_for(self, secret: str) -> dict | None:
        """Match a raw secret against stored webhook hashes (active first)."""
        if not secret:
            return None
        rows = self.db.query(
            "SELECT * FROM lab_strategies WHERE kind='webhook' "
            "ORDER BY CASE status WHEN 'active' THEN 0 ELSE 1 END, created_at")
        for row in rows:
            cfg = self.db.pj(row["config"], {}) or {}
            if webhooks_mod.verify_secret(secret, str(cfg.get("secret_hash", ""))):
                return self._strategy_dict(row)
        return None

    def list_signals(self, user_id: str, limit: int = 100) -> list[dict]:
        rows = self.db.query(
            "SELECT * FROM lab_signals WHERE user_id=? ORDER BY created_at DESC, id DESC LIMIT ?",
            (user_id, limit))
        out = []
        for r in rows:
            d = dict(r)
            d["meta"] = self.db.pj(r["meta"], {})
            out.append(d)
        return out

    # ------------------------------------------------------------ cycle
    async def run_cycle(self) -> dict:
        self.cycles += 1
        self.last_cycle_at = now()
        out = {"strategies": 0, "signals": 0, "executed": 0, "errors": 0}
        rows = self.db.query(
            "SELECT * FROM lab_strategies WHERE status='active' "
            "AND kind IN ('builder','code','external')")
        for row in rows:
            strat = self._strategy_dict(row)
            try:
                res = await self._process_strategy(strat)
            except Exception as exc:  # noqa: BLE001 — one strategy never kills the loop
                self.last_error = f"{type(exc).__name__}: {exc}"
                out["errors"] += 1
                continue
            out["strategies"] += 1
            out["signals"] += res.get("signals", 0)
            out["executed"] += res.get("executed", 0)
        return out

    async def _process_strategy(self, strat: dict) -> dict:
        out = {"signals": 0, "executed": 0}
        symbol = (strat.get("symbol") or "BTCUSD").upper()
        timeframe = strat.get("timeframe") or "1h"
        candles = await self._candles(symbol, timeframe, limit=300)
        if len(candles) < 5:
            return out
        last_close = float(candles[-1]["close"])
        last_ts = str(candles[-1].get("ts", ""))

        intents, source = await self._evaluate_active(strat, candles)
        if source == "runner_error":
            self._record_signal(strat, symbol, "buy", last_close, None, "runner", "runner_error",
                                meta={"reason": "SRP runner unreachable"})
            out["signals"] += 1
            self.db.execute("UPDATE lab_strategies SET last_run_at=?, updated_at=? WHERE id=?",
                            (now(), now(), strat["id"]))
            return out
        if source in ("code_error", "no_runner", "none"):
            return out

        # de-dup: skip when the last processed bar was already signalled
        cfg = dict(strat.get("config") or {})
        if source in ("builder", "code"):
            if intents and cfg.get("last_bar_ts") == last_ts and source == "builder":
                return out
            cooldown = float(cfg.get("cooldown_sec", 60) if source == "code" else 0)
            last_at = str(cfg.get("last_signal_at") or "")
            if cooldown > 0 and last_at:
                with contextlib.suppress(ValueError, TypeError):
                    age = (datetime.now(timezone.utc) -
                           datetime.fromisoformat(last_at)).total_seconds()
                    if age < cooldown:
                        return out

        for intent in intents[:5]:  # safety cap per cycle
            status = await self._route_intent(strat, intent, last_close)
            side = str(intent.get("action", "buy"))
            self._record_signal(strat, symbol,
                                side if side in ("buy", "sell") else "sell",
                                last_close, float(intent.get("size_pct", 0.0) or 0.0),
                                source, status, meta={"reason": intent.get("reason", "")})
            out["signals"] += 1
            if status == "executed":
                out["executed"] += 1
            self.bus.emit(strat.get("user_id"), "lab.signal", {
                "strategy_id": strat["id"], "symbol": symbol, "action": side,
                "size_pct": intent.get("size_pct"), "status": status, "source": source,
            })

        cfg["last_bar_ts"] = last_ts
        cfg["last_signal_at"] = now()
        self.db.execute("UPDATE lab_strategies SET config=?, last_run_at=?, updated_at=? "
                        "WHERE id=?", (self.db.j(cfg), now(), now(), strat["id"]))
        return out

    # ------------------------------------------------------------ helpers
    @staticmethod
    def _strategy_dict(row) -> dict | None:
        if row is None:
            return None
        d = dict(row)
        try:
            import json
            d["config"] = json.loads(d.get("config") or "{}")
        except (ValueError, TypeError):
            d["config"] = {}
        return d


    # ------------------------------------------------------------ status
    def status(self) -> dict:
        active = self.db.one(
            "SELECT COUNT(*) AS n FROM lab_strategies WHERE status='active'")
        signals = self.db.one("SELECT COUNT(*) AS n FROM lab_signals")
        runners = self.db.one("SELECT COUNT(*) AS n FROM srp_runners")
        by_kind = {r["kind"]: r["n"] for r in self.db.query(
            "SELECT kind, COUNT(*) AS n FROM lab_strategies GROUP BY kind")}
        return {
            "name": self.name,
            "engine": self.name,
            "state": "running" if self.started_at else "idle",
            "cycles": self.cycles,
            "started_at": self.started_at,
            "last_cycle_at": self.last_cycle_at,
            "last_error": self.last_error,
            "active_strategies": active["n"] if active else 0,
            "strategies_by_kind": by_kind,
            "total_signals": signals["n"] if signals else 0,
            "runners": runners["n"] if runners else 0,
        }
