"""Restricted Python sandbox for lab "code" strategies.

`run_code_strategy(code, df, capital)` compiles and executes user code in a
namespace whose builtins are a strict whitelist (no `__import__`, `open`,
`eval`, `exec`, `compile`, ... — those names simply do not exist). The code
may either call the injected `ctx.buy()/sell()/close()` at top level or
define `def strategy(ctx)`; both styles collect intents.

Two independent runaway guards:
  1. `signal.SIGALRM` wall-clock timeout (2s default) — only usable on the
     main thread of a POSIX host; wrapped in try/except so any other context
     degrades to guard 2.
  2. A step budget: `range` is replaced by a guarded iterator that aborts
     after MAX_STEPS iterations (catches `for i in range(10**9)` loops even
     when signals are unavailable).

Result: {"ok": True, "intents": [...], "logs": [...]}
     or {"ok": False, "error": "<Type>: <message>"}.
"""
from __future__ import annotations

import contextlib
import math
from typing import Any, Callable

import pandas as pd

from . import builder as builder_mod

__all__ = ["run_code_strategy", "run_code_strategy_walkforward", "SandboxError",
           "StrategyContext", "SAFE_BUILTINS", "MAX_STEPS", "DEFAULT_TIMEOUT"]

DEFAULT_TIMEOUT = 2.0     # seconds (SIGALRM guard)
MAX_STEPS = 1_000_000     # guarded-range iterations (step-budget guard)


class SandboxError(RuntimeError):
    """Raised when sandboxed code trips a guard (timeout / step budget)."""


class _StepBudget:
    """Counts guarded-iterator steps; raises once over the limit."""

    def __init__(self, limit: int = MAX_STEPS):
        self.limit = limit
        self.used = 0

    def tick(self, n: int = 1) -> None:
        self.used += n
        if self.used > self.limit:
            raise SandboxError(f"step budget exceeded ({self.limit} iterations)")


class _GuardedIter:
    """Iterator over a range that consumes the step budget as it yields."""

    def __init__(self, rng: range, budget: _StepBudget):
        self._rng = rng
        self._budget = budget
        self._iter = iter(rng)

    def __iter__(self) -> "_GuardedIter":
        return self

    def __next__(self):
        self._budget.tick()
        return next(self._iter)

    def __len__(self) -> int:
        return len(self._rng)


class StrategyContext:
    """The API surface user code sees: candles, indicators, position, orders."""

    def __init__(self, candles: list[dict], indicator_fn: Callable[..., list | None],
                 capital: float, budget: _StepBudget):
        self.candles = candles
        self.indicators = indicator_fn
        self.capital = float(capital)
        self.position = {"side": None, "size": 0.0, "entry_price": None}
        self.intents: list[dict] = []
        self.logs: list[str] = []
        self._budget = budget

    # ---- order API ----
    def buy(self, size_pct: float = 2.0, **extra: Any) -> None:
        """Emit a buy (long) intent sized as % of capital."""
        self._intent("buy", size_pct, extra)

    def sell(self, size_pct: float = 2.0, **extra: Any) -> None:
        """Emit a sell (short) intent sized as % of capital."""
        self._intent("sell", size_pct, extra)

    def close(self, **extra: Any) -> None:
        """Emit a full-close intent for the open position."""
        self._intent("close", 0.0, extra)

    def close_partial(self, fraction: float = 0.5, **extra: Any) -> None:
        """Emit a partial-close intent (fraction 0..1 of the position)."""
        self._intent("close_partial", 0.0, {"fraction": fraction, **extra})

    # ---- helpers ----
    def _intent(self, action: str, size_pct: float, extra: dict) -> None:
        self._budget.tick(100)
        intent = {"action": action, "size_pct": float(size_pct or 0.0),
                  "reason": f"code:{action}"}
        for key, value in extra.items():
            if value is not None:
                intent[key] = value
        self.intents.append(intent)

    def log(self, *parts: Any) -> None:
        self.logs.append(" ".join(str(p) for p in parts))


def _safe_builtins(budget: _StepBudget, logs: list[str]) -> dict:
    """Whitelisted builtins; `range` is budget-guarded, `print` is captured."""

    def _print(*args, **kwargs):                    # noqa: ANN001 — sandbox shim
        logs.append(" ".join(str(a) for a in args))

    def _range(*args):                              # noqa: ANN001 — sandbox shim
        return _GuardedIter(range(*args), budget)

    return {
        "abs": abs, "min": min, "max": max, "len": len, "sum": sum, "round": round,
        "enumerate": enumerate, "zip": zip, "sorted": sorted, "reversed": reversed,
        "float": float, "int": int, "str": str, "bool": bool, "list": list,
        "dict": dict, "tuple": tuple, "set": set, "divmod": divmod, "pow": pow,
        "any": any, "all": all, "map": map, "filter": filter, "print": _print,
        "range": _range, "True": True, "False": False, "None": None,
        "ValueError": ValueError, "TypeError": TypeError, "ZeroDivisionError": ZeroDivisionError,
        "Exception": Exception, "StopIteration": StopIteration,
        "math": math,
    }


def _json_safe_records(df: pd.DataFrame) -> list[dict]:
    """DataFrame -> list[dict] with NaN -> None (JSON-safe for user code)."""
    out: list[dict] = []
    for rec in df.to_dict("records"):
        out.append({k: (None if isinstance(v, float) and v != v else v)
                    for k, v in rec.items()})
    return out


def _indicator_fn(df: pd.DataFrame):
    """ctx.indicators("rsi_14") or ctx.indicators("rsi", 14) -> list of floats
    (NaNs become None) aligned with ctx.candles."""

    def lookup(name: str, period: float | int | None = None) -> list | None:
        token = str(name).strip().lower()
        if period is not None:
            token = f"{token}_{int(period)}"
        series = builder_mod.indicator_series(df, token)
        if series is None:
            return None
        return [None if v != v else round(float(v), 8) for v in series]

    return lookup


def _alarm(timeout: float):
    """Context manager: SIGALRM wall-clock guard (no-op when unavailable)."""
    import signal

    class _Alarm:
        def __enter__(self):
            try:
                self._old = signal.signal(signal.SIGALRM, self._raise)
                signal.setitimer(signal.ITIMER_REAL, timeout)
                self._armed = True
            except (ValueError, OSError, AttributeError):   # not main thread / no SIGALRM
                self._armed = False
            return self

        def _raise(self, *args):
            raise SandboxError(f"timeout after {timeout}s")

        def __exit__(self, exc_type, exc, tb):
            if self._armed:
                with contextlib.suppress(ValueError, OSError):
                    signal.setitimer(signal.ITIMER_REAL, 0.0)
                    signal.signal(signal.SIGALRM, self._old)
            return False

    return _Alarm()


def run_code_strategy(code: str, df: pd.DataFrame, capital: float = 100_000.0,
                      timeout: float = DEFAULT_TIMEOUT) -> dict:
    """Execute restricted user code against a candle DataFrame.

    The code runs with `ctx` (StrategyContext) injected; intents raised via
    ctx.buy/sell/close (or returned by `def strategy(ctx)`) come back in the
    result. Never raises — failures are returned as {"ok": False, "error"}.
    """
    if not isinstance(code, str) or not code.strip():
        return {"ok": False, "error": "empty strategy code"}
    if not isinstance(df, pd.DataFrame) or df.empty:
        return {"ok": False, "error": "no candles to evaluate"}

    budget = _StepBudget()
    logs: list[str] = []
    ctx = StrategyContext(_json_safe_records(df), _indicator_fn(df), capital, budget)
    namespace: dict[str, Any] = {"__builtins__": _safe_builtins(budget, logs), "ctx": ctx}

    try:
        with _alarm(timeout):
            compiled = compile(code, "<lab-sandbox>", "exec")
            exec(compiled, namespace)  # noqa: S102 — restricted namespace, by design
            strategy_fn = namespace.get("strategy")
            if callable(strategy_fn):
                returned = strategy_fn(ctx)
                if isinstance(returned, (list, tuple)):
                    for item in returned:
                        if isinstance(item, dict) and item.get("action"):
                            ctx.intents.append(dict(item))
    except SandboxError as exc:
        return {"ok": False, "error": f"SandboxError: {exc}"}
    except BaseException as exc:  # noqa: BLE001 — user code may raise anything
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}

    intents = [i for i in ctx.intents
               if str(i.get("action", "")).lower() in
               ("buy", "sell", "close", "close_partial")]
    return {"ok": True, "intents": intents, "logs": logs}


def run_code_strategy_walkforward(code: str, df: pd.DataFrame, capital: float = 100_000.0,
                                  step: int = 1, warmup: int = 5,
                                  timeout: float = DEFAULT_TIMEOUT) -> dict:
    """Backtest-friendly code evaluation: the module is compiled and executed
    ONCE, then `def strategy(ctx)` is re-called at every bar (step-strided)
    with candles sliced to that bar — the walk-forward equivalent of the
    live engine's "evaluate on latest candles". Intents carry bar_index so
    the event-driven simulator can place them on the timeline.

    ctx.position is always flat here (the simulator owns position state);
    strategies that keep their own state in module globals work fine since
    the module executes once.
    """
    if not isinstance(code, str) or not code.strip():
        return {"ok": False, "error": "empty strategy code"}
    if not isinstance(df, pd.DataFrame) or df.empty:
        return {"ok": False, "error": "no candles to evaluate"}

    budget = _StepBudget(limit=MAX_STEPS * 50)
    logs: list[str] = []
    records = _json_safe_records(df)
    indicator_fn = _indicator_fn(df)

    def make_ctx(upto: int) -> StrategyContext:
        return StrategyContext(records[:upto], indicator_fn, capital, budget)

    all_intents: list[dict] = []
    try:
        with _alarm(timeout):
            compiled = compile(code, "<lab-sandbox-wf>", "exec")
            seed_ctx = make_ctx(len(records))
            namespace: dict[str, Any] = {
                "__builtins__": _safe_builtins(budget, logs), "ctx": seed_ctx}
            exec(compiled, namespace)  # noqa: S102 — restricted namespace, by design
            strategy_fn = namespace.get("strategy")
            if not callable(strategy_fn):
                # top-level style: intents already collected on the full window
                all_intents.extend(seed_ctx.intents)
                return {"ok": True, "intents": all_intents, "logs": logs}
        strategy_fn = namespace.get("strategy")
        step = max(int(step or 1), 1)
        for bar in range(max(int(warmup), 1), len(records), step):
            with _alarm(timeout):
                ctx = make_ctx(bar)
                returned = strategy_fn(ctx)
                collected = list(ctx.intents)
                if isinstance(returned, (list, tuple)):
                    collected += [dict(i) for i in returned if isinstance(i, dict)]
            for intent in collected:
                if str(intent.get("action", "")).lower() not in (
                        "buy", "sell", "close", "close_partial"):
                    continue
                intent = dict(intent)
                intent["bar_index"] = bar - 1     # signal at close of bar bar-1
                all_intents.append(intent)
    except SandboxError as exc:
        return {"ok": False, "error": f"SandboxError: {exc}"}
    except BaseException as exc:  # noqa: BLE001 — user code may raise anything
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}

    return {"ok": True, "intents": all_intents, "logs": logs}
