"""Quant research engine — factors, pairs, ML, optimizer jobs.

`QuantEngine` owns the `quant_jobs` table. Jobs are queued via create_job()
and executed by run()/run_cycle() with a kind dispatch:

  factors  — factor table + information coefficients + quantile returns
             (single symbol: time-series IC; symbol list: cross-sectional IC)
  pairs    — Engle-Granger cointegration, spread half-life, z-band signals
  ml       — walk-forward gradient-boosted direction model (ml.train_predict)
  optimize — grid/random search through the backtest vectorized core

Candles come from the data engine (`hub.data.to_frame`) with a deterministic
synthetic fallback (same generator recipe as the backtest engine — kept
local so engines never import each other's internals). Every job emits
`quant.job_done` on the bus when it lands (done or failed).
"""
from __future__ import annotations

import contextlib
import random
import zlib
from datetime import datetime, timedelta, timezone
from typing import Any

import numpy as np
import pandas as pd

from ...database import Database, new_id, now
from ...events import EventBus
from . import factors as factors_mod
from . import ml as ml_mod
from . import optimizer as optimizer_mod
from . import statslib as statslib_mod

__all__ = ["QuantEngine", "JOB_KINDS", "synthetic_candles"]

JOB_KINDS = ("factors", "pairs", "ml", "optimize")
TIMEFRAME_SECONDS = {"1m": 60, "5m": 300, "15m": 900, "1h": 3600, "4h": 14400, "1d": 86400}
_BASE_PRICES = {"BTCUSD": 67000.0, "ETHUSD": 3500.0, "EURUSD": 1.09, "GBPUSD": 1.27,
                "USDJPY": 149.0, "XAUUSD": 2380.0, "US30": 39500.0, "NAS100": 18200.0}
_VOL_BY_TF = {"1m": 0.0012, "5m": 0.0025, "15m": 0.004, "1h": 0.008, "4h": 0.015, "1d": 0.025}


def synthetic_candles(symbol: str, timeframe: str, n: int = 500,
                      end: datetime | None = None) -> list[dict]:
    """Deterministic random-walk candles (seeded by symbol+timeframe) — the
    offline fallback when the data engine is unavailable. Same recipe as the
    backtest engine's generator (documented duplication across engines)."""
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


def _jsonify(obj: Any) -> Any:
    """Recursive numpy/pandas -> JSON-safe python conversion."""
    if isinstance(obj, dict):
        return {str(k): _jsonify(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_jsonify(v) for v in obj]
    if isinstance(obj, np.ndarray):
        return [_jsonify(v) for v in obj.tolist()]
    if isinstance(obj, (np.floating,)):
        return float(obj)
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.bool_,)):
        return bool(obj)
    if isinstance(obj, float) and (np.isnan(obj) or np.isinf(obj)):
        return None
    if isinstance(obj, (pd.Timestamp, datetime)):
        return obj.isoformat()
    return obj


class QuantEngine:
    """Quant research supervisor — job queue + kind dispatch."""

    name = "quant"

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
    def create_job(self, user_id: str, kind: str, params: dict | None = None) -> str:
        if kind not in JOB_KINDS:
            raise ValueError(f"kind must be one of {', '.join(JOB_KINDS)}")
        jid = new_id()
        self.db.execute(
            "INSERT INTO quant_jobs(id,user_id,kind,params,status,result,created_at,"
            "finished_at) VALUES(?,?,?,?,?,?,?,?)",
            (jid, user_id, kind, self.db.j(params or {}), "queued", "{}", now(), None),
        )
        return jid

    def get_job(self, job_id: str) -> dict | None:
        row = self.db.one("SELECT * FROM quant_jobs WHERE id=?", (job_id,))
        if not row:
            return None
        d = dict(row)
        d["params"] = self.db.pj(row["params"], {})
        d["result"] = self.db.pj(row["result"], {})
        return d

    def list_jobs(self, user_id: str | None = None, limit: int = 50) -> list[dict]:
        if user_id:
            rows = self.db.query(
                "SELECT * FROM quant_jobs WHERE user_id=? ORDER BY created_at DESC LIMIT ?",
                (user_id, limit))
        else:
            rows = self.db.query(
                "SELECT * FROM quant_jobs ORDER BY created_at DESC LIMIT ?", (limit,))
        out = []
        for r in rows:
            d = dict(r)
            d["params"] = self.db.pj(r["params"], {})
            d["result"] = self.db.pj(r["result"], {})
            out.append(d)
        return out

    def delete_job(self, job_id: str) -> bool:
        return self.db.execute("DELETE FROM quant_jobs WHERE id=?",
                               (job_id,)).rowcount > 0

    # ------------------------------------------------------------ data
    def _frame(self, symbol: str, timeframe: str, limit: int = 500) -> pd.DataFrame:
        """Candle DataFrame from the data engine, synthetic fallback offline."""
        if self.hub is not None and getattr(self.hub, "data", None) is not None:
            with contextlib.suppress(Exception):
                df = self.hub.data.to_frame(symbol, timeframe, limit=limit)
                if isinstance(df, pd.DataFrame) and len(df) >= 20:
                    return df.reset_index(drop=True)
        return pd.DataFrame(synthetic_candles(symbol, timeframe, n=limit))

    # ------------------------------------------------------------ execution
    async def run(self, job_id: str) -> dict:
        """Execute one queued job. Never raises."""
        row = self.db.one("SELECT * FROM quant_jobs WHERE id=?", (job_id,))
        if not row:
            return {"error": "job not found"}
        if row["status"] == "running":
            return {"error": "already running"}
        self.db.execute("UPDATE quant_jobs SET status='running' WHERE id=?", (job_id,))
        try:
            params = self.db.pj(row["params"], {}) or {}
            result = await self._dispatch(row["kind"], params)
            result = _jsonify(result)
            self.db.execute(
                "UPDATE quant_jobs SET status='done', result=?, finished_at=? WHERE id=?",
                (self.db.j(result), now(), job_id))
            self.last_run_at = now()
            self._emit_done(job_id, row["user_id"], "done", result)
            return {"id": job_id, "status": "done", "result": result}
        except Exception as exc:  # noqa: BLE001 — a failed job is a result, not a crash
            err = f"{type(exc).__name__}: {exc}"
            self.last_error = err
            self.db.execute(
                "UPDATE quant_jobs SET status='failed', result=?, finished_at=? WHERE id=?",
                (self.db.j({"error": err}), now(), job_id))
            self._emit_done(job_id, row["user_id"], "failed", {"error": err})
            return {"id": job_id, "status": "failed", "error": err}

    async def _dispatch(self, kind: str, params: dict) -> dict:
        if kind == "factors":
            return self._job_factors(params)
        if kind == "pairs":
            return self._job_pairs(params)
        if kind == "ml":
            return self._job_ml(params)
        if kind == "optimize":
            return self._job_optimize(params)
        raise ValueError(f"unknown job kind: {kind!r}")

    # ------------------------------------------------------------ factors
    def _job_factors(self, params: dict) -> dict:
        timeframe = str(params.get("timeframe", "1d"))
        limit = int(params.get("limit", 500))
        horizon = int(params.get("horizon", 1))
        q = int(params.get("quantiles", 5))
        names = params.get("factors") or list(factors_mod.FACTOR_FUNCS)

        symbols = params.get("symbols") or ([params.get("symbol")] if params.get("symbol")
                                            else ["BTCUSD"])
        symbols = [str(s).upper() for s in symbols if s]
        if not symbols:
            symbols = ["BTCUSD"]

        if len(symbols) > 1:  # cross-sectional IC across assets
            factor_name = str(params.get("cross_factor", "momentum_6"))
            f_rows, r_rows = {}, {}
            for sym in symbols:
                df = self._frame(sym, timeframe, limit)
                if len(df) < 30:
                    continue
                fn = factors_mod.FACTOR_FUNCS.get(factor_name)
                if fn is None:
                    continue
                f_rows[sym] = fn(df)
                r_rows[sym] = factors_mod.forward_returns(df, horizon)
            if len(f_rows) < 3:
                return {"ok": False, "error": "need >= 3 symbols with data for "
                                              "cross-sectional IC"}
            f_df = pd.DataFrame(f_rows)
            r_df = pd.DataFrame(r_rows)
            ic = factors_mod.factor_ic(f_df, r_df)
            return {"ok": True, "mode": "cross_sectional", "factor": factor_name,
                    "symbols": sorted(f_rows), "timeframe": timeframe,
                    "horizon": horizon, "ic": ic}

        # single symbol: factor table + time-series IC + quantile returns
        symbol = symbols[0]
        df = self._frame(symbol, timeframe, limit)
        if len(df) < 30:
            return {"ok": False, "error": f"not enough candles for {symbol}"}
        feats = factors_mod.compute_factors(df, names)
        fwd = factors_mod.forward_returns(df, horizon)
        ics = factors_mod.ts_ic(feats, fwd)
        per_factor = {}
        for name in feats.columns:
            series = feats[name]
            tail = series.dropna().tail(50)
            per_factor[str(name)] = {
                "ic": ics.get(str(name)),
                "quantiles": factors_mod.quantile_returns(series, fwd, q=q),
                "tail": [{"ts": str(df["ts"].iloc[i]), "value": round(float(v), 6)}
                         for i, v in zip(tail.index, tail.values)],
            }
        return {"ok": True, "mode": "time_series", "symbol": symbol,
                "timeframe": timeframe, "horizon": horizon,
                "n_bars": int(len(df)), "factors": per_factor}

    # ------------------------------------------------------------ pairs
    def _job_pairs(self, params: dict) -> dict:
        timeframe = str(params.get("timeframe", "1d"))
        limit = int(params.get("limit", 500))
        window = int(params.get("window", 20))
        entry_z = float(params.get("entry_z", 2.0))
        exit_z = float(params.get("exit_z", 0.5))
        y_sym = str(params.get("y") or params.get("symbol_y") or "EURUSD").upper()
        x_sym = str(params.get("x") or params.get("symbol_x") or "GBPUSD").upper()

        ydf = self._frame(y_sym, timeframe, limit)
        xdf = self._frame(x_sym, timeframe, limit)
        if len(ydf) < 30 or len(xdf) < 30:
            return {"ok": False, "error": "not enough candles for the pair"}
        merged = pd.merge(ydf[["ts", "close"]], xdf[["ts", "close"]], on="ts",
                          suffixes=("_y", "_x")).dropna()
        if len(merged) < 30:
            return {"ok": False, "error": "the two series do not overlap"}

        y = merged["close_y"].astype(float)
        x = merged["close_x"].astype(float)
        coint = statslib_mod.cointegration_test(y, x)
        beta = coint["spread_beta"]
        alpha = coint.get("alpha", 0.0)
        spread = pd.Series(y - (alpha + beta * x), index=merged.index)
        signals = statslib_mod.pairs_signals(spread, window=window,
                                             entry_z=entry_z, exit_z=exit_z)
        tail = spread.tail(200)
        return {
            "ok": True, "y": y_sym, "x": x_sym, "timeframe": timeframe,
            "n_bars": int(len(merged)),
            "spread_beta": beta, "alpha": alpha,
            "adf_stat": coint["adf_stat"], "approx_p": coint["approx_p"],
            "is_cointegrated": coint["is_cointegrated"],
            "half_life": statslib_mod.half_life(spread),
            "window": window, "entry_z": entry_z, "exit_z": exit_z,
            "signals": signals[-100:],
            "spread_tail": [{"ts": str(merged["ts"].iloc[i]), "value": round(float(v), 6)}
                            for i, v in zip(tail.index, tail.values)],
        }

    # ------------------------------------------------------------ ml
    def _job_ml(self, params: dict) -> dict:
        symbol = str(params.get("symbol", "BTCUSD")).upper()
        timeframe = str(params.get("timeframe", "1d"))
        horizon = int(params.get("target_horizon", 5))
        df = self._frame(symbol, timeframe, int(params.get("limit", 600)))
        out = ml_mod.train_predict(df, target_horizon=horizon)
        out.update({"symbol": symbol, "timeframe": timeframe})
        return out

    # ------------------------------------------------------------ optimize
    def _job_optimize(self, params: dict) -> dict:
        symbol = str(params.get("symbol", "BTCUSD")).upper()
        timeframe = str(params.get("timeframe", "1d"))
        spec = params.get("spec") or {"kind": "cross", "fast": "sma", "slow": "sma"}
        grid = params.get("grid") or {}
        if not grid:
            grid = {"fast": [5, 10, 20], "slow": [30, 50]}
        df = self._frame(symbol, timeframe, int(params.get("limit", 500)))
        cfg = {"capital": float(params.get("capital", 100_000.0)),
               "periods_per_year": 365}
        out = optimizer_mod.optimize(df, spec, grid,
                                     n_iter=params.get("n_iter"),
                                     objective=str(params.get("objective", "sharpe")),
                                     config=cfg)
        out["results"] = out["results"][:50]
        out.update({"symbol": symbol, "timeframe": timeframe})
        return out

    # ------------------------------------------------------------ cycle
    async def run_cycle(self) -> dict | None:
        """Drain the queue: at most one quant job per supervision tick."""
        self.cycles += 1
        row = self.db.one(
            "SELECT id FROM quant_jobs WHERE status='queued' ORDER BY created_at LIMIT 1")
        if not row:
            return None
        try:
            return await self.run(row["id"])
        except Exception as exc:  # noqa: BLE001 — run() already guards, belt+braces
            self.last_error = f"{type(exc).__name__}: {exc}"
            return {"error": self.last_error}

    # ------------------------------------------------------------ helpers
    def _emit_done(self, job_id: str, user_id: str, status: str, result: dict) -> None:
        with contextlib.suppress(Exception):
            summary = {k: result.get(k) for k in ("ok", "error", "accuracy",
                                                  "is_cointegrated") if k in result}
            self.bus.emit(user_id, "quant.job_done", {
                "job_id": job_id, "kind_status": status, "summary": summary,
            })

    # ------------------------------------------------------------ status
    def status(self) -> dict:
        counts = {r["kind"]: r["n"] for r in self.db.query(
            "SELECT kind, COUNT(*) AS n FROM quant_jobs GROUP BY kind")}
        by_status = {r["status"]: r["n"] for r in self.db.query(
            "SELECT status, COUNT(*) AS n FROM quant_jobs GROUP BY status")}
        return {
            "name": self.name,
            "engine": self.name,
            "state": "running" if self.started_at else "idle",
            "cycles": self.cycles,
            "started_at": self.started_at,
            "last_run_at": self.last_run_at,
            "last_error": self.last_error,
            "jobs_by_kind": counts,
            "jobs_by_status": by_status,
            "queued": by_status.get("queued", 0),
        }
