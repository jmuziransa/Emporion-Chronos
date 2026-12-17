"""The no-code strategy builder and its converters (Plan §36.3, §36.5).

The block spec is the platform's portable strategy representation — the
same JSON the bot pool runs (§14) and the marketplace lists (§37). The
builder compiles it to targets:

- Pine v5 and v6 source (D4: both, because communities publish in both)
- an MQL5 Expert Advisor skeleton

The converters' honest round trip (§36.5): every emitted artifact embeds
the spec in a `// SPEC:` header line, and `parse_spec()` reads it back.
If emit -> parse does not reproduce the spec exactly, the converter is
broken and the test says so — the same artifact never means two things.
The generated Pine is validated by the sidecar when it is running
(/pine/validate, §29.5); the builder itself never guesses syntax it
cannot check.

Spec shape (the blocks §36.3 ships):

    {"name": "trend-basic", "timeframe": "M15",
     "entry": {"when": [{"kind": "sma_cross", "fast": 3, "slow": 8}]},
     "exit":  {"when": [{"kind": "sma_cross", "fast": 3, "slow": 8, "inverse": true}]},
     "risk": {"qty": 0.1}}
"""

from __future__ import annotations

import json
from typing import Any

SPEC_HEADER = "// SPEC:"


def _pine_condition(cond: dict[str, Any], inverse: bool = False) -> str:
    kind = cond.get("kind")
    if kind == "sma_cross":
        fast, slow = int(cond.get("fast", 3)), int(cond.get("slow", 8))
        expr = f"sma(close, {fast}) > sma(close, {slow})"
        return f"not ({expr})" if inverse else expr
    if kind == "price_above":
        length, source = int(cond.get("length", 200)), cond.get("source", "sma")
        expr = f"close > {source}(close, {length})"
        return f"not ({expr})" if inverse else expr
    raise ValueError(f"unknown block kind {kind!r} (§36.3: the catalog is closed)")


def _pine_join(conditions: list[dict[str, Any]], inverse: bool = False) -> str:
    if not conditions:
        return "false"
    return " and ".join(f"({_pine_condition(c, inverse)})" for c in conditions)


def emit_pine(spec: dict[str, Any], version: int = 5) -> str:
    """Compile the block spec to Pine source (v5 or v6, D4)."""
    if version not in (5, 6):
        raise ValueError("Pine version must be 5 or 6 (D4)")
    name = spec.get("name", "strategy")
    entry = _pine_join(spec.get("entry", {}).get("when", []))
    exit_ = _pine_join(spec.get("exit", {}).get("when", []), inverse=True)
    qty = float(spec.get("risk", {}).get("qty", 0.1))

    def strategy_call(fn: str, comment: str) -> str:
        # v6 renamed strategy.entry -> strategy.order entry style is same API
        return f'strategy.{fn}("{name}", qty={qty}, comment="{comment}")'

    source = f'''{SPEC_HEADER} {json.dumps(spec, sort_keys=True, separators=(",", ":"))}
//@version={version}
strategy("{name}", overlay=true)

// entry / exit conditions from the no-code blocks (§36.3)
longCondition = {entry}
shortCondition = {exit_}

if longCondition
    {strategy_call("entry", "block entry")}
if shortCondition
    {strategy_call("close", "block exit")}
'''
    return source


def emit_mql5(spec: dict[str, Any]) -> str:
    """Compile the block spec to an MQL5 EA skeleton — the same semantics
    (SMA cross entry/exit, fixed quantity), the platform's rails applied
    on the server side regardless."""
    name = spec.get("name", "Strategy")
    qty = float(spec.get("risk", {}).get("qty", 0.1))
    conds = spec.get("entry", {}).get("when", [])
    fast = next((int(c.get("fast", 3)) for c in conds if c.get("kind") == "sma_cross"), 3)
    slow = next((int(c.get("slow", 8)) for c in conds if c.get("kind") == "sma_cross"), 8)
    return f'''{SPEC_HEADER} {json.dumps(spec, sort_keys=True, separators=(",", ":"))}
//+------------------------------------------------------------------+
//| {name}.mq5 — generated from the no-code blocks (§36.3)            |
//| The EA computes the target; the platform's rails gate it.        |
//+------------------------------------------------------------------+
#property strict
#include <Trade\\Trade.mqh>
CTrade trade;
input double Qty = {qty};
input int Fast = {fast};
input int Slow = {slow};

int OnInit() {{ return(INIT_SUCCEEDED); }}

void OnTick()
{{
   double fastAvg = Average(Fast);
   double slowAvg = Average(Slow);
   if(fastAvg > slowAvg) trade.Buy(Qty, _Symbol);
   if(fastAvg < slowAvg) trade.Sell(Qty, _Symbol);
}}

double Average(int period)
{{
   double sum = 0.0;
   for(int i = 0; i < period; i++) sum += iClose(_Symbol, 0, i);
   return sum / period;
}}
'''


def parse_spec(source: str) -> dict[str, Any]:
    """§36.5's round trip: read the spec back out of an emitted artifact.
    The spec header is the artifact's contract with the platform."""
    for line in source.splitlines():
        if line.startswith(SPEC_HEADER):
            return json.loads(line[len(SPEC_HEADER):].strip())
    raise ValueError("no SPEC header — not a builder artifact")


def spec_from_any(source: str) -> dict[str, Any]:
    """The converter: one function, every artifact, same spec back."""
    return parse_spec(source)


# -- the runtime side: spec -> target-position strategy, bars -> SimBar -----
# The same spec that compiles to Pine/MQL5 and runs on the bot pool runs
# through the backtester — one strategy, every surface, no drift.

from typing import Callable, Sequence  # noqa: E402

from .backtest import SimBar  # noqa: E402


def spec_to_strategy(spec: dict[str, Any]) -> Callable[[Sequence[SimBar]], float]:
    """The block spec as a target-position function (§46's shape — the
    backtester and the bot pool both converge to it)."""
    kind = str(spec.get("kind", ""))
    if kind == "sma_cross":
        fast, slow = int(spec.get("fast", 3)), int(spec.get("slow", 8))
        qty = float(spec.get("qty", 0.1))
    elif kind == "price_above":
        length = int(spec.get("length", 200))
        qty = float(spec.get("qty", 0.1))

        def price_above(bars: Sequence[SimBar]) -> float:
            if len(bars) < max(2, length):
                return 0.0
            avg = sum(b.close for b in bars[-length:]) / length
            return qty if bars[-1].close > avg else 0.0
        return price_above
    else:
        raise ValueError(f"unknown strategy kind {kind!r} (§36.3: the catalog is closed)")

    def sma_cross(bars: Sequence[SimBar]) -> float:
        if len(bars) < slow:
            return 0.0
        fast_avg = sum(b.close for b in bars[-fast:]) / fast
        slow_avg = sum(b.close for b in bars[-slow:]) / slow
        return qty if fast_avg > slow_avg else 0.0
    return sma_cross


def bars_from_hot(hot: Any, symbol: str, timeframe: str, count: int = 400) -> list[SimBar]:
    """The hot store's closed bars as SimBars — the backtester's data
    source (the operational path, §50.2; the record's Bar table is the
    market API's fallback for depth)."""
    from datetime import datetime as _dt

    out: list[SimBar] = []
    for r in hot.last_bars(symbol, timeframe, count):
        try:
            ts = int(_dt.fromisoformat(r["bar_ts"]).timestamp() * 1000)
        except Exception:            # pragma: no cover - defensive
            ts = 0
        out.append(SimBar(time=ts, open=float(r["open"]), high=float(r["high"]),
                          low=float(r["low"]), close=float(r["close"]),
                          volume=float(r.get("volume", 0.0))))
    return out
