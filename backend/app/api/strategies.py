"""The strategy lab API (Plan §36, §52) — the backtest, the optimizer,
the walk-forward, and the Monte Carlo, over the record's real bars.

Honesty rules carried end to end:

- the bars come from the hot store's cache (the operational path), the
  record's Bar table for depth — what has no data says so, and a
  backtest on 20 bars says it ran on 20 bars;
- every result carries `truth_label: simulated` (§55.6) and a content
  hash — the golden snapshot discipline, over the wire;
- the optimizer reports the fragility radius with the best params, and
  a knife-edge peak is flagged fragile whatever its headline (§36.2);
- walk-forward folds are OOS-only, engine-cut (§52.4)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.db import get_db
from ..core.hotstore import get_hotstore
from ..engines.backtest import Backtester, CostModel, SimBar
from ..engines.optimizer import Optimizer
from ..engines.strategy_builder import bars_from_hot, spec_to_strategy
from ..models.identity import User
from .deps import get_current_user
from .market import TIMEFRAMES

router = APIRouter(prefix="/api/strategies", tags=["strategies"])


class SpecBody(BaseModel):
    kind: str = "sma_cross"
    fast: int = 3
    slow: int = 8
    qty: float = 0.1
    length: int = 200


class BacktestBody(BaseModel):
    symbol: str
    timeframe: str = "M1"
    spec: SpecBody = Field(default_factory=SpecBody)
    limit: int = 400
    starting_equity: float = 10_000.0
    cost_model: dict = Field(default_factory=dict)


def _bars(db: Session, symbol: str, timeframe: str, limit: int) -> tuple[list[SimBar], str]:
    """The data source, honestly sourced: hot cache first, the record's
    Bar table for depth — same shape as the chart's API."""
    if timeframe not in TIMEFRAMES:
        raise HTTPException(422, f"timeframe must be one of {TIMEFRAMES}")
    limit = max(10, min(limit, 2000))
    hot = get_hotstore()
    bars = bars_from_hot(hot, symbol, timeframe, limit)
    if bars:
        return bars, "hot"
    from ..models.market import Bar, Instrument

    instrument = db.scalars(select(Instrument).where(
        Instrument.symbol == symbol, Instrument.delisted.is_(False))).first()
    if instrument is None:
        raise HTTPException(404, f"unknown instrument {symbol!r}")
    rows = db.scalars(select(Bar).where(
        Bar.instrument_id == instrument.id, Bar.timeframe == timeframe)
        .order_by(Bar.bar_ts).limit(limit)).all()
    bars = [SimBar(time=int(r.bar_ts.timestamp() * 1000), open=r.open, high=r.high,
                   low=r.low, close=r.close, volume=r.volume or 0.0) for r in rows]
    return bars, "record"


@router.post("/backtest")
def backtest(body: BacktestBody, user: User = Depends(get_current_user),
             db: Session = Depends(get_db)) -> dict[str, Any]:
    """One honest backtest: no lookahead, every cost paid, MAE/MFE per
    trade, simulated truth labeled, content-hash stamped."""
    bars, source = _bars(db, body.symbol, body.timeframe, body.limit)
    if len(bars) < 10:
        raise HTTPException(422, f"only {len(bars)} {body.timeframe} bars for "
                                 f"{body.symbol} — not enough to backtest")
    try:
        strategy = spec_to_strategy(body.spec.model_dump())
    except ValueError as exc:
        raise HTTPException(422, str(exc))

    cost_kwargs = {k: v for k, v in body.cost_model.items()
                   if k in CostModel.__dataclass_fields__}
    bt = Backtester(starting_equity=body.starting_equity,
                    cost_model=CostModel(**cost_kwargs))
    result = bt.run(bars, strategy)
    return {
        "symbol": body.symbol, "timeframe": body.timeframe,
        "bars": len(bars), "source": source,
        "truth_label": result.truth_label,
        "stats": result.stats,
        "content_hash": result.content_hash(),
        "equity_curve": result.equity_curve,
        "trades": [{
            "side": t.side, "qty": t.qty,
            "entry_time": t.entry_time, "entry_price": t.entry_price,
            "exit_time": t.exit_time, "exit_price": t.exit_price,
            "pnl": t.pnl, "costs": t.costs, "mae": t.mae, "mfe": t.mfe,
        } for t in result.trades[:100]],
    }


class OptimizeBody(BaseModel):
    symbol: str
    timeframe: str = "M1"
    grid: dict[str, list[float]] = Field(
        default_factory=lambda: {"fast": [2, 3, 4], "slow": [6, 8, 10]})
    qty: float = 0.1
    limit: int = 400
    tolerance: float = 0.10


@router.post("/optimize")
def optimize(body: OptimizeBody, user: User = Depends(get_current_user),
             db: Session = Depends(get_db)) -> dict[str, Any]:
    """§36.2: grid search with the fragility radius — how far each
    parameter can move before the score degrades past tolerance."""
    bars, source = _bars(db, body.symbol, body.timeframe, body.limit)
    if len(bars) < 10:
        raise HTTPException(422, f"only {len(bars)} bars — not enough to optimize")

    def factory(**params: float) -> Any:
        spec = {"kind": "sma_cross", "qty": body.qty, **params}
        return spec_to_strategy(spec)

    opt = Optimizer(tolerance=body.tolerance)
    result = opt.optimize(bars, factory, body.grid)
    return {
        "symbol": body.symbol, "timeframe": body.timeframe,
        "bars": len(bars), "source": source,
        "truth_label": "simulated",
        "best_params": result.best_params, "best_score": result.best_score,
        "fragility": result.fragility, "fragile": result.fragile,
        "scores": result.scores,
    }


class WalkForwardBody(OptimizeBody):
    pass


@router.post("/walk-forward")
def walk_forward(body: WalkForwardBody, user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)) -> dict[str, Any]:
    """§52.4: rolling in-sample windows, OOS-only folds, the optimizer
    never seeing the out-of-sample slice — engine-cut."""
    bars, source = _bars(db, body.symbol, body.timeframe, body.limit)
    if len(bars) < 60:
        raise HTTPException(422, f"only {len(bars)} bars — walk-forward needs at "
                                 f"least 60 to cut honest folds")

    opt = Optimizer()

    def optimize_window(window: list[SimBar]) -> Any:
        result = opt.optimize(window, lambda **p: spec_to_strategy(
            {"kind": "sma_cross", "qty": body.qty, **p}), body.grid)
        return spec_to_strategy({"kind": "sma_cross", "qty": body.qty,
                                 **result.best_params})

    bt = Backtester()
    folds = bt.walk_forward(bars, optimize_window)
    if not folds:
        raise HTTPException(422, "the series is too short for even one fold")
    return {
        "symbol": body.symbol, "timeframe": body.timeframe,
        "folds": len(folds), "truth_label": "simulated",
        "per_fold": [{
            "bars": f.stats["bars"],
            "total_return_pct": f.stats["total_return_pct"],
            "max_drawdown_pct": f.stats["max_drawdown_pct"],
            "trades": f.stats["trades"],
        } for f in folds],
        "aggregate": {
            "mean_return_pct": round(
                sum(f.stats["total_return_pct"] for f in folds) / len(folds), 4),
            "worst_fold_pct": min(f.stats["total_return_pct"] for f in folds),
        },
    }


class MonteCarloBody(BacktestBody):
    runs: int = 1000


@router.post("/monte-carlo")
def monte_carlo(body: MonteCarloBody, user: User = Depends(get_current_user),
                db: Session = Depends(get_db)) -> dict[str, Any]:
    """§52.6: bootstrap the trade series — terminal equity and drawdown
    as distributions, because they are."""
    bars, source = _bars(db, body.symbol, body.timeframe, body.limit)
    if len(bars) < 10:
        raise HTTPException(422, "not enough bars to trade")
    strategy = spec_to_strategy(body.spec.model_dump())
    bt = Backtester(starting_equity=body.starting_equity)
    result = bt.run(bars, strategy)
    if not result.trades:
        return {"runs": 0, "note": "the strategy produced no trades — nothing "
                                   "to resample", "truth_label": "simulated"}
    mc = bt.monte_carlo(result.trades, runs=max(100, min(body.runs, 10_000)))
    return {"symbol": body.symbol, "timeframe": body.timeframe,
            "trades": len(result.trades), "source": source, **mc}
