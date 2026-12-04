"""Backtest engine — "test before you trade".

`BacktestEngine` owns the `backtests` table: create() queues a run, run()
executes it inline (< 10s on 2k bars) and run_cycle() drains the queue one
run per supervision tick. Two execution engines:

  * event_driven (default) — eventdrive.simulate: next-bar fills, spread /
    slippage / commission, latency, SL/TP/trailing brackets, partial closes
  * vectorized            — vectorized.sweep over a param grid; the best
    combo (by Sharpe) is stored with its equity/trades and the whole grid
    lands in the robustness block

Candles come from the data engine (`hub.data.ensure_candles`) with a fully
deterministic synthetic random-walk fallback (seeded by symbol+timeframe) so
every backtest is runnable offline. Status transitions are
queued -> running -> done | failed, and `backtest.done` is emitted on the
bus for both outcomes.
"""
from __future__ import annotations

import contextlib
import random
import zlib
from datetime import datetime, timedelta, timezone
from typing import Any

import pandas as pd

from ...database import Database, new_id, now
from ...events import EventBus
from . import eventdrive as eventdrive_mod
from . import metrics as metrics_mod
from . import robustness as robustness_mod
from . import vectorized as vectorized_mod

__all__ = ["BacktestEngine", "synthetic_candles", "TIMEFRAME_SECONDS"]

TIMEFRAME_SECONDS = {"1m": 60, "5m": 300, "15m": 900, "1h": 3600, "4h": 14400, "1d": 86400}
_BASE_PRICES = {"BTCUSD": 67000.0, "ETHUSD": 3500.0, "EURUSD": 1.09, "GBPUSD": 1.27,
                "USDJPY": 149.0, "XAUUSD": 2380.0, "US30": 39500.0, "NAS100": 18200.0}
_VOL_BY_TF = {"1m": 0.0012, "5m": 0.0025, "15m": 0.004, "1h": 0.008, "4h": 0.015, "1d": 0.025}
DEFAULT_BARS = 500


def synthetic_candles(symbol: str, timeframe: str, n: int = DEFAULT_BARS,
                      end: datetime | None = None) -> list[dict]:
    """Deterministic offline candles: random walk seeded by symbol+timeframe
    with regime shifts, timestamps aligned to the timeframe grid (two calls
    inside the same grid slot return the identical series)."""
    tf = TIMEFRAME_SECONDS.get(timeframe, 3600)
    n = max(int(n), 20)
    end = end or datetime.now(timezone.utc).replace(second=0, microsecond=0)
    end = datetime.fromtimestamp((int(end.timestamp()) // tf) * tf, tz=timezone.utc)
    rng = random.Random(zlib.crc32(f"{symbol}:{timeframe}".encode()) & 0xFFFFFFFF)
    base = _BASE_PRICES.get(str(symbol).upper(), 100.0)
    vol = _VOL_BY_TF.get(timeframe, 0.008)
    start = end - timedelta(seconds=tf * (n - 1))

    prices: list[float] = []
    p, drift = base, 0.0
    for i in range(n):
        if i % 60 == 0:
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


def _cross_to_builder(spec: dict) -> dict:
    """Translate a cross spec into the equivalent builder DSL config.

    Accepted forms:
      * {"kind":"cross","fast":5,"slow":20}            — numbers = SMA periods
      * {"kind":"cross","fast":"ema","slow":"sma",
         "fast_period":10,"slow_period":50}            — indicator names + periods
    """
    fast_raw = spec.get("fast", 10)
    slow_raw = spec.get("slow", 50)
    fast_is_num = isinstance(fast_raw, (int, float)) or (
        isinstance(fast_raw, str) and fast_raw.replace(".", "", 1).isdigit())
    slow_is_num = isinstance(slow_raw, (int, float)) or (
        isinstance(slow_raw, str) and slow_raw.replace(".", "", 1).isdigit())
    if fast_is_num and slow_is_num:
        fast_ind, slow_ind = "sma", "sma"
        fp, sp = int(float(fast_raw)), int(float(slow_raw))
    else:
        fast_ind = str(fast_raw).lower() if not fast_is_num else "sma"
        slow_ind = str(slow_raw).lower() if not slow_is_num else "sma"
        fp = int(spec.get("fast_period", 10) or 10)
        sp = int(spec.get("slow_period", 50) or 50)
    if fp <= 0 or sp <= 0 or fp >= sp:
        fp, sp = 5, 20  # sane default for degenerate specs
    size_pct = float(spec.get("size_pct", 100.0))
    return {
        "rules": [{"if": {"left": f"{fast_ind}_{fp}", "op": "cross_above", "right": f"{slow_ind}_{sp}"},
                   "then": {"action": "buy", "size_pct": size_pct}}],
        "exit_rules": [{"if": {"left": f"{fast_ind}_{fp}", "op": "cross_below",
                               "right": f"{slow_ind}_{sp}"},
                        "then": {"action": "close"}}],
    }


def _downsample(values: list, cap: int = 2000) -> list:
    """Keep at most `cap` points (evenly spaced) for JSON storage."""
    if len(values) <= cap:
        return values
    step = len(values) / float(cap)
    return [values[int(i * step)] for i in range(cap)]


class BacktestEngine:
    """Backtest supervisor — queue, run, store, notify."""

    name = "backtest"

    def __init__(self, db: Database, bus: EventBus, brokers: dict | None = None,
                 settings_obj: Any = None, hub: Any = None):
        self.db = db
        self.bus = bus
        self.brokers = brokers or {}
        self.settings = settings_obj
        self.hub = hub
        self.cycles = 0
        self.started_at: str | None = None
        self.last_run_at: str | None = None
        self.last_error: str | None = None

    # ------------------------------------------------------------ lifecycle
    async def start(self) -> None:
        if self.started_at is None:
            self.started_at = now()

    async def stop(self) -> None:
        return None

    # ------------------------------------------------------------ CRUD
    def create(self, user_id: str, name: str, symbol: str,
               timeframe: str = "1h", strategy_ref: dict | None = None,
               config: dict | None = None, start_ts: str | None = None,
               end_ts: str | None = None) -> str:
        """Queue a backtest run; returns the new row id."""
        bid = new_id()
        cfg = {
            "engine": "event_driven",
            "capital": 100_000.0,
            "spread_bps": 1.0,
            "commission_bps": 0.0,
            "slippage_bps": 1.0,
            "latency_bars": 0,
            "bars": DEFAULT_BARS,
        }
        cfg.update(config or {})
        self.db.execute(
            "INSERT INTO backtests(id,user_id,name,strategy_ref,symbol,timeframe,start_ts,"
            "end_ts,config,status,progress,metrics,equity_curve,trades,robustness,log,"
            "created_at,finished_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (bid, user_id, str(name)[:120], self.db.j(strategy_ref or {}),
             str(symbol).upper(), timeframe, start_ts, end_ts, self.db.j(cfg),
             "queued", 0.0, "{}", "[]", "[]", "{}", None, now(), None),
        )
        return bid

    def get(self, backtest_id: str) -> dict | None:
        row = self.db.one("SELECT * FROM backtests WHERE id=?", (backtest_id,))
        return self._row_dict(row) if row else None

    def list(self, user_id: str | None = None, limit: int = 50) -> list[dict]:
        if user_id:
            rows = self.db.query(
                "SELECT * FROM backtests WHERE user_id=? ORDER BY created_at DESC LIMIT ?",
                (user_id, limit))
        else:
            rows = self.db.query(
                "SELECT * FROM backtests ORDER BY created_at DESC LIMIT ?", (limit,))
        return [self._row_dict(r) for r in rows]

    def delete(self, backtest_id: str) -> bool:
        return self.db.execute("DELETE FROM backtests WHERE id=?",
                               (backtest_id,)).rowcount > 0

    def result(self, backtest_id: str) -> dict | None:
        row = self.get(backtest_id)
        if not row:
            return None
        return {"id": row["id"], "status": row["status"], "metrics": row["metrics"],
                "equity": row["equity_curve"], "robustness": row["robustness"],
                "log": row["log"], "finished_at": row["finished_at"]}

    def trades(self, backtest_id: str) -> list[dict]:
        row = self.get(backtest_id)
        return row["trades"] if row else []

    # ------------------------------------------------------------ execution
    async def _candles(self, symbol: str, timeframe: str, start_ts: str | None,
                       end_ts: str | None, bars: int) -> list[dict]:
        """Data-engine candles with deterministic synthetic fallback."""
        if self.hub is not None and getattr(self.hub, "data", None) is not None:
            with contextlib.suppress(Exception):
                candles = self.hub.data.ensure_candles(
                    symbol, timeframe, start=start_ts, end=end_ts)
                if isinstance(candles, list) and len(candles) >= 10:
                    return candles
        return synthetic_candles(symbol, timeframe, n=max(bars, 20))

    async def run(self, backtest_id: str) -> dict:
        """Execute one queued backtest end-to-end. Never raises."""
        row = self.db.one("SELECT * FROM backtests WHERE id=?", (backtest_id,))
        if not row:
            return {"error": "backtest not found"}
        if row["status"] == "running":
            return {"error": "already running"}
        log: list[str] = [f"[{now()}] run started"]
        self.db.execute("UPDATE backtests SET status='running', progress=0.1 WHERE id=?",
                        (backtest_id,))
        # usage metering (plan `backtest_runs` counter; never breaks a run)
        if self.hub is not None:
            with contextlib.suppress(Exception):
                billing = getattr(self.hub, "billing", None)
                if billing is not None and row["user_id"]:
                    billing.record_usage(row["user_id"], "backtest_runs", 1)
        try:
            out = await self._execute(backtest_id, row, log)
            return out
        except Exception as exc:  # noqa: BLE001 — a failed run is a result, not a crash
            err = f"{type(exc).__name__}: {exc}"
            log.append(f"[{now()}] FAILED: {err}")
            self.db.execute(
                "UPDATE backtests SET status='failed', log=?, progress=1.0, finished_at=? "
                "WHERE id=?", ("\n".join(log), now(), backtest_id))
            self.last_error = err
            self._emit_done(backtest_id, row["user_id"], "failed", {})
            return {"error": err}

    async def _execute(self, backtest_id: str, row, log: list[str]) -> dict:
        cfg = self.db.pj(row["config"], {}) or {}
        spec = self.db.pj(row["strategy_ref"], {}) or {}
        symbol = str(row["symbol"] or "BTCUSD").upper()
        timeframe = row["timeframe"] or "1h"
        ppy = metrics_mod.periods_per_year(timeframe)
        sim_cfg = {**cfg, "periods_per_year": ppy, "symbol": symbol}

        candles = await self._candles(symbol, timeframe, row["start_ts"], row["end_ts"],
                                      int(cfg.get("bars", DEFAULT_BARS)))
        df = pd.DataFrame(candles)
        log.append(f"[{now()}] loaded {len(df)} {timeframe} candles for {symbol} "
                   f"(source={'data-engine' if self.hub is not None and getattr(self.hub, 'data', None) is not None else 'synthetic'})")
        if df.empty:
            raise ValueError("no candles available for the requested range")
        self.db.execute("UPDATE backtests SET progress=0.3 WHERE id=?", (backtest_id,))

        engine_kind = str(cfg.get("engine", "event_driven")).lower()
        wf_params: dict = {}
        if engine_kind == "vectorized":
            grid = cfg.get("param_grid") or {}
            results = vectorized_mod.sweep(df, spec, grid, sim_cfg)
            if not results:
                raise ValueError("parameter sweep produced no results")
            best_params = results[0]["params"]
            best = vectorized_mod.run_one(df, spec, best_params, sim_cfg)
            metrics, equity, trades = best["metrics"], best["equity"], best["trades"]
            wf_params = best_params
            log.append(f"[{now()}] vectorized sweep: {len(results)} combos, "
                       f"best params {best_params} (sharpe {metrics.get('sharpe')})")
            robustness: dict[str, Any] = {"grid_results": results[:50]}
        else:
            kind = str(spec.get("kind", "builder")).lower()
            if kind == "code":
                from ..lab import sandbox as sandbox_mod
                res = sandbox_mod.run_code_strategy_walkforward(
                    spec.get("code") or "", df, float(cfg.get("capital", 100_000.0)),
                    step=max(len(df) // 500, 1))
                if not res.get("ok"):
                    raise ValueError(f"sandbox error: {res.get('error')}")
                strategy: Any = res.get("intents") or []
            elif kind == "cross":
                strategy = _cross_to_builder(spec)
            else:
                strategy = spec.get("config") or {}
            sim = eventdrive_mod.simulate(df, strategy, sim_cfg)
            metrics, equity, trades = sim["metrics"], sim["equity"], sim["trades"]
            log.append(f"[{now()}] event-driven simulation: {len(trades)} trades, "
                       f"final equity {metrics.get('final_equity')}")
            robustness = {}

        # ---- robustness block (both engines) ----
        with contextlib.suppress(Exception):
            robustness["monte_carlo"] = robustness_mod.monte_carlo(
                trades, n=int(cfg.get("mc_runs", 500)), seed=42)
        with contextlib.suppress(Exception):
            wf_spec = spec if str(spec.get("kind", "builder")).lower() != "cross" \
                else {"kind": "builder", "config": _cross_to_builder(spec)}
            robustness["walk_forward"] = robustness_mod.walk_forward(
                df, wf_spec, segments=int(cfg.get("segments", 4)),
                config=sim_cfg, params=wf_params)

        stored_equity = _downsample([round(float(e), 6) for e in equity])
        stored_trades = trades[-500:]
        self.db.execute(
            "UPDATE backtests SET status='done', progress=1.0, metrics=?, equity_curve=?,"
            " trades=?, robustness=?, log=?, finished_at=? WHERE id=?",
            (self.db.j(metrics), self.db.j(stored_equity), self.db.j(stored_trades),
             self.db.j(robustness), "\n".join(log), now(), backtest_id))
        self.last_run_at = now()
        self._emit_done(backtest_id, row["user_id"], "done", metrics)
        return {"id": backtest_id, "status": "done", "metrics": metrics,
                "trades": len(trades)}

    def _emit_done(self, backtest_id: str, user_id: str, status: str,
                   metrics: dict) -> None:
        with contextlib.suppress(Exception):
            self.bus.emit(user_id, "backtest.done", {
                "backtest_id": backtest_id, "status": status,
                "name_metrics": {k: metrics.get(k) for k in
                                 ("total_return_pct", "sharpe", "max_drawdown_pct",
                                  "trades_count") if k in metrics},
            })

    # ------------------------------------------------------------ cycle
    async def run_cycle(self) -> dict | None:
        """Drain the queue: at most one backtest per supervision tick."""
        self.cycles += 1
        row = self.db.one(
            "SELECT id FROM backtests WHERE status='queued' ORDER BY created_at LIMIT 1")
        if not row:
            return None
        try:
            return await self.run(row["id"])
        except Exception as exc:  # noqa: BLE001 — run() already guards, belt+braces
            self.last_error = f"{type(exc).__name__}: {exc}"
            return {"error": self.last_error}

    # ------------------------------------------------------------ helpers
    def _row_dict(self, row) -> dict:
        d = dict(row)
        d["metrics"] = self.db.pj(row["metrics"], {})
        d["equity_curve"] = self.db.pj(row["equity_curve"], [])
        d["trades"] = self.db.pj(row["trades"], [])
        d["robustness"] = self.db.pj(row["robustness"], {})
        d["strategy_ref"] = self.db.pj(row["strategy_ref"], {})
        d["config"] = self.db.pj(row["config"], {})
        return d

    # ------------------------------------------------------------ status
    def status(self) -> dict:
        counts = {r["status"]: r["n"] for r in self.db.query(
            "SELECT status, COUNT(*) AS n FROM backtests GROUP BY status")}
        return {
            "name": self.name,
            "engine": self.name,
            "state": "running" if self.started_at else "idle",
            "cycles": self.cycles,
            "started_at": self.started_at,
            "last_run_at": self.last_run_at,
            "last_error": self.last_error,
            "queued": counts.get("queued", 0),
            "running": counts.get("running", 0),
            "done": counts.get("done", 0),
            "failed": counts.get("failed", 0),
        }
