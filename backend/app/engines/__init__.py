"""EngineHub — owns and supervises every engine.

Each engine lives in its own subpackage (copying / execution / risk /
strategies / monitoring) so it can be developed, tested and swapped
independently.  The hub wires them together:

    strategies —signal→ execution —fills→ accounts
    copying watches leader accounts → replicates to followers
    monitoring watches everything → alerts + overview API

Any service (REST routers, websocket, other engines) reaches the engines
through `app.state.engines` (this hub) — one integration surface.
"""
from __future__ import annotations

import asyncio
import contextlib

from ..database import Database
from ..events import EventBus
from .copying.service import CopyEngine
from .execution.service import ExecutionEngine
from .monitoring.service import MonitoringEngine
from .strategies.service import StrategyEngine


class EngineHub:
    def __init__(self, db: Database, bus: EventBus, brokers: dict, settings_obj=None):
        self.db = db
        self.bus = bus
        self.brokers = brokers
        self.settings = settings_obj

        self.copying = CopyEngine(db, bus, brokers, settings_obj)
        self.execution = ExecutionEngine(db, bus, brokers, settings_obj)
        self.strategies = StrategyEngine(db, bus, brokers, settings_obj,
                                         execution=self.execution)
        self.monitoring = MonitoringEngine(db, bus, brokers, settings_obj, hub=self)

        self.engines: dict[str, object] = {
            e.name: e for e in (self.copying, self.execution, self.strategies, self.monitoring)
        }

    @property
    def engine(self):  # backwards-compatible alias (old app.state.engine)
        return self.copying

    async def start(self) -> None:
        for engine in self.engines.values():
            with contextlib.suppress(Exception):
                await engine.start()

    async def stop(self) -> None:
        for engine in self.engines.values():
            with contextlib.suppress(Exception):
                await engine.stop()

    async def run_all_cycles(self) -> dict:
        """Run one supervision cycle of every engine (used by tests + admin API)."""
        out = {}
        for name, engine in self.engines.items():
            with contextlib.suppress(Exception):
                out[name] = await engine.run_cycle()
        return out

    async def run_cycle(self) -> dict:
        """Backwards-compatible alias (old CopyEngine callers)."""
        return await self.copying.run_cycle()

    def status(self) -> dict:
        return {name: e.status() for name, e in self.engines.items()}

    def kill_switch_on(self) -> bool:
        return self.db.get_state("kill_switch") == "1"

    def set_kill_switch(self, on: bool) -> None:
        self.db.set_state("kill_switch", "1" if on else "0")
        self.bus.emit(None, "kill_switch", {"on": on})
