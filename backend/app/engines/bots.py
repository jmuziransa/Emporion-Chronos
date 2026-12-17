"""The bot pool engine (Plan §14) — the cycle that runs every deployment.

One cadence, two lanes: the normal pool on its interval, the HFT lane
(§14.4) for sub-second deployments. Every lane runs the same code and
the same rails — the pool converges target positions through the relay
exactly like the copy engine does, because §14's conclusion is that a
bot is just another member with a strategy.
"""

from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.events import get_bus
from ..core.hotstore import HotStore
from ..engines.relay.relay import build_intent
from ..models.bots import BotDeployment
from ..models.trading import Account, Position
from ..runtime import Runtime
from .backtest import SimBar

logger = logging.getLogger(__name__)

HFT_LANE_S = 1.0          # §14.4: sub-second deployments ride the fast lane


class BotPool:
    def __init__(self, runtime: Runtime, hot: HotStore | None = None) -> None:
        self.runtime = runtime
        self.hot = hot or runtime.hot

    # -- one cycle over every running deployment --------------------------------

    def run_cycle(self, db: Session, lane: str = "normal") -> dict:
        summary = {"ran": 0, "orders": 0, "skipped": 0}
        deployments = db.scalars(select(BotDeployment).where(
            BotDeployment.state == "running")).all()
        for bot in deployments:
            is_hft = bot.interval_s < HFT_LANE_S or bot.hft
            if (lane == "hft") != is_hft:
                continue
            try:
                outcome = self.run_deployment(db, bot)
            except Exception:  # pragma: no cover - one bot never stops the pool
                logger.exception("bot %s failed", bot.id)
                outcome = "error"
            summary["ran" if outcome in ("order", "hold") else "skipped"] += 1
            if outcome == "order":
                summary["orders"] += 1
        db.commit()
        return summary

    def run_deployment(self, db: Session, bot: BotDeployment) -> str:
        """Returns: order | hold | skipped:<reason>"""
        account = db.get(Account, bot.account_id)
        if account is None or not account.api_enabled:
            return "skipped:api-disabled"
        if not account.bots_allowed:                    # §44.2: the pool's ticket
            return "skipped:bots-not-attested"

        bars = self._bars(bot.symbol, bot.timeframe)
        target = _target_for(bot.spec or {}, bars)
        if target is None:
            return "skipped:strategy-unknown"

        bot.last_target = target
        from ..models.identity import utcnow
        bot.last_run_at = utcnow()

        position = db.scalars(select(Position).where(
            Position.account_id == account.id, Position.instrument == bot.symbol,
            Position.status == "open")).one_or_none()
        current = position.qty if position is not None else 0.0
        diff = target - current
        if abs(diff) < 0.01 / 2.0:
            return "hold"

        relay = self.runtime.relay(db)
        result = relay.submit(build_intent(
            account_id=account.id, instrument=bot.symbol,
            side="buy" if diff > 0 else "sell", type="market", quantity=abs(diff),
            surface="bot", source_ref=f"bot:{bot.id}"))
        get_bus().publish_sync(f"bots.{bot.id}", {
            "bot_id": bot.id, "outcome": "order" if result.ok else "rejected",
            "target": target, "diff": round(diff, 4),
            "reason": str(result.rail_rejection) if not result.ok and result.rail_rejection else None,
        })
        if result.ok:
            return "order"
        if result.rail_rejection is not None:
            return f"skipped:rail:{result.rail_rejection.rail}"
        return "skipped:venue"

    def _bars(self, symbol: str, timeframe: str, count: int = 64) -> list[SimBar]:
        raw = self.hot.last_bars(symbol, timeframe, count)
        bars = []
        for r in raw:
            try:
                from datetime import datetime as _dt
                ts = _dt.fromisoformat(r["bar_ts"]).timestamp() * 1000
            except Exception:            # pragma: no cover - defensive
                ts = 0.0
            bars.append(SimBar(time=int(ts), open=float(r["open"]), high=float(r["high"]),
                               low=float(r["low"]), close=float(r["close"]),
                               volume=float(r.get("volume", 0.0))))
        return bars


# -- the strategy registry: spec -> target-position callable ------------------
# §36.3's block spec kinds. Each entry: fn(bars, spec) -> target lots.

def _sma_cross(bars: list[SimBar], spec: dict) -> float:
    fast, slow = int(spec.get("fast", 3)), int(spec.get("slow", 8))
    qty = float(spec.get("qty", 0.1))
    if len(bars) < slow:
        return 0.0
    fast_avg = sum(b.close for b in bars[-fast:]) / fast
    slow_avg = sum(b.close for b in bars[-slow:]) / slow
    return qty if fast_avg > slow_avg else 0.0


STRATEGIES = {
    "sma_cross": _sma_cross,
}


def _target_for(spec: dict, bars: list[SimBar]) -> float | None:
    fn = STRATEGIES.get(str(spec.get("kind", "")))
    if fn is None or not bars:
        return None
    return fn(bars, spec)


# -- the pool loop -------------------------------------------------------------

class BotPoolLoop:
    """Two lanes, one thread each: the normal pool on its cadence, the HFT
    lane (§14.4) at sub-second. Daemon, fail-soft, table-state driven."""

    def __init__(self, pool: BotPool, session_factory, normal_s: float = 5.0,
                 hft_s: float = 0.25) -> None:
        self.pool = pool
        self.session_factory = session_factory
        self.normal_s = normal_s
        self.hft_s = hft_s
        self._stop = False
        self._threads = []

    def start(self) -> None:
        import threading
        import time

        def run(lane: str, interval: float) -> None:
            while not self._stop:
                try:
                    with self.session_factory() as session:
                        self.pool.run_cycle(session, lane=lane)
                except Exception:  # pragma: no cover
                    logger.exception("bot pool %s cycle failed", lane)
                time.sleep(interval)

        for lane, interval in (("normal", self.normal_s), ("hft", self.hft_s)):
            t = threading.Thread(target=run, args=(lane, interval), daemon=True)
            t.start()
            self._threads.append(t)

    def stop(self) -> None:
        self._stop = True
