"""Shared engine models — the lingua franca between engines.

Every engine talks in these dataclasses (persisted where useful) so the
copying, execution, strategy and monitoring engines can be chained:

    StrategyEngine  --signal-->  ExecutionEngine  --fill-->  CopyEngine
                                                                    |
    MonitoringEngine  <-- events / smart_orders / links ----------+

`ExecutionIntent` is the single entry point every service uses to trade:
manual UI trades, copier legs and strategy signals all become intents and
are routed through the execution engine (smart order routing: TWAP slicing,
trailing stops, TP ladders, partial closes).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class MasterEvent:
    """A change observed on a master/leader account position."""
    kind: str                      # open | modify | partial_close | close
    ticket: str
    symbol: str
    side: str                      # buy | sell
    volume: float
    price: float
    sl: Optional[float] = None
    tp: Optional[float] = None


@dataclass
class FollowerIntent:
    """A planned follower leg produced by the copying engine planner."""
    account_id: str
    master_ref: str
    symbol: str
    side: str
    volume: float
    sl: Optional[float] = None
    tp: Optional[float] = None
    note: str = ""


@dataclass
class ExecutionIntent:
    """Unified order request routed through the execution engine.

    source: manual | copier | strategy | smart_order | api
    execution.mode: "market" (default) or "twap" (sliced to minimise slippage)
    trailing / tp_ladder: optional smart order attachments applied on fill.
    """
    user_id: str
    account_id: str
    symbol: str
    side: str
    volume: float
    order_type: str = "market"
    price: Optional[float] = None
    sl: Optional[float] = None
    tp: Optional[float] = None
    deviation: float = 20
    comment: str = ""
    client_order_id: str = ""
    source: str = "manual"
    copier_row: object = None
    copy_link_id: str = ""
    risk_bypass: bool = False
    execution: dict = field(default_factory=dict)     # {"mode": "twap", "slices": 5, "window_sec": 60}
    trailing: dict = field(default_factory=dict)      # {"trail_start_pips": 20, "distance_pips": 15, "step_pips": 2}
    tp_ladder: list[dict] = field(default_factory=list)  # [{"tp_pips": 20, "close_pct": 50}, ...]


@dataclass
class Signal:
    """Output of the strategy engine; fed to the execution engine."""
    strategy_id: str
    symbol: str
    side: str
    volume: float
    reason: str = ""
    execution: dict = field(default_factory=dict)
    trailing: dict = field(default_factory=dict)
    tp_ladder: list[dict] = field(default_factory=list)
