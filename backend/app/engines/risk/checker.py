"""Risk pipeline — the "5 risk-control layers" (TradersConnect parity).

Order of checks for every order (manual AND copied):
  1. kill_switch     — global engine kill switch blocks ALL new orders
  2. blackout        — trading-hours windows (copier level)
  3. caps            — max lot / exposure caps
  4. daily_loss      — max daily loss % of follower equity (equity-guard layer)
  5. equity_floor    — hard equity floor (close-all + pause trigger)

Each check returns a Decision; the first rejection short-circuits.  Every
decision (block or pass) is recorded by the caller as an audit event.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional


@dataclass
class RiskDecision:
    approved: bool
    check: str = ""
    detail: str = ""
    meta: dict = field(default_factory=dict)


@dataclass
class RiskContext:
    # order
    symbol: str
    side: str
    volume: float
    # account state
    account_equity: float
    account_balance: float
    day_start_equity: float
    open_volume_lots: float = 0.0
    # config
    max_lot: Optional[float] = None
    max_open_volume: Optional[float] = None
    max_daily_loss_pct: Optional[float] = None
    min_equity: Optional[float] = None
    trading_windows: list[dict] = field(default_factory=list)


def _today_key() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def check_kill_switch(kill_on: bool) -> RiskDecision:
    if kill_on:
        return RiskDecision(False, "kill_switch", "global kill switch is active")
    return RiskDecision(True, "kill_switch")


def check_blackout(ctx: RiskContext) -> RiskDecision:
    from ..core.planner import in_trading_hours  # local import avoids cycle at module load

    if ctx.trading_windows and not in_trading_hours(ctx.trading_windows):
        return RiskDecision(False, "blackout", "outside configured trading hours (UTC)")
    return RiskDecision(True, "blackout")


def check_caps(ctx: RiskContext) -> RiskDecision:
    if ctx.max_lot is not None and ctx.volume > ctx.max_lot:
        return RiskDecision(False, "caps", f"volume {ctx.volume} > max_lot {ctx.max_lot}")
    if (ctx.max_open_volume is not None
            and round(ctx.open_volume_lots + ctx.volume, 2) > ctx.max_open_volume):
        return RiskDecision(
            False, "caps",
            f"open exposure {round(ctx.open_volume_lots + ctx.volume, 2)} "
            f"> max_open_volume {ctx.max_open_volume}")
    return RiskDecision(True, "caps")


def check_daily_loss(ctx: RiskContext) -> RiskDecision:
    if ctx.max_daily_loss_pct is None or ctx.day_start_equity <= 0:
        return RiskDecision(True, "daily_loss")
    loss_pct = (ctx.day_start_equity - ctx.account_equity) / ctx.day_start_equity * 100.0
    if loss_pct >= ctx.max_daily_loss_pct:
        return RiskDecision(
            False, "daily_loss",
            f"daily loss {loss_pct:.2f}% >= limit {ctx.max_daily_loss_pct:.2f}%",
            meta={"loss_pct": round(loss_pct, 2), "day": _today_key()},
        )
    return RiskDecision(True, "daily_loss")


def check_equity_floor(ctx: RiskContext) -> RiskDecision:
    if ctx.min_equity is not None and ctx.account_equity <= ctx.min_equity:
        return RiskDecision(
            False, "equity_floor",
            f"equity {ctx.account_equity:.2f} <= floor {ctx.min_equity:.2f}",
            meta={"triggered": True},
        )
    return RiskDecision(True, "equity_floor")


PIPELINE = (check_kill_switch, check_blackout, check_caps, check_daily_loss, check_equity_floor)


def run_pipeline(kill_on: bool, ctx: RiskContext) -> RiskDecision:
    """Run all checks; returns the first rejection or the final approval."""
    decision = check_kill_switch(kill_on)
    if not decision.approved:
        return decision
    for check in PIPELINE[1:]:
        decision = check(ctx)
        if not decision.approved:
            return decision
    return decision
