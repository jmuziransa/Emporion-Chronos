"""EngineHub — owns and supervises every engine.

Each engine lives in its own subpackage (copying / execution / strategies /
monitoring / lab / backtest / quant / data / ai / marketplace / analytics /
automation / notifications / billing) so it can be developed, tested and
swapped independently.  The hub wires them together and exposes a single
integration surface — any service (REST routers, websocket, other engines)
reaches the engines through `app.state.engines` (this hub).

Cross-engine rule: engines may hold the `hub` reference and call each other
through it (e.g. `self.hub.execution`), but never import each other's
internals.

Imports degrade gracefully: if an optional engine subpackage fails to import
(broken install / partially deployed), the hub still boots with the rest and
reports the failure in `status()`.  `ENGINE_NAMES` below is the authoritative
list — a healthy deployment has all of them present.
"""
from __future__ import annotations

import contextlib
import importlib
import logging

from ..database import Database
from ..events import EventBus

log = logging.getLogger("emporion.engines")

# authoritative engine registry: name -> (module, class, kwargs-builder)
ENGINE_SPECS: dict[str, tuple[str, str]] = {
    "copying":      ("app.engines.copying.service", "CopyEngine"),
    "execution":    ("app.engines.execution.service", "ExecutionEngine"),
    "strategies":   ("app.engines.strategies.service", "StrategyEngine"),
    "monitoring":   ("app.engines.monitoring.service", "MonitoringEngine"),
    "data":         ("app.engines.data.service", "DataEngine"),
    "lab":          ("app.engines.lab.service", "LabEngine"),
    "backtest":     ("app.engines.backtest.service", "BacktestEngine"),
    "quant":        ("app.engines.quant.service", "QuantEngine"),
    "ai":           ("app.engines.ai.service", "AIEngine"),
    "marketplace":  ("app.engines.marketplace.service", "MarketplaceEngine"),
    "analytics":    ("app.engines.analytics.service", "AnalyticsEngine"),
    "automation":   ("app.engines.automation.service", "AutomationEngine"),
    "notifications": ("app.engines.notifications.service", "NotificationEngine"),
    "billing":      ("app.engines.billing.service", "BillingEngine"),
}

# engines whose constructor also takes hub= (v3 engines + monitoring + execution + copying)
_TAKES_HUB = {
    "monitoring", "data", "lab", "backtest", "quant", "ai", "marketplace",
    "analytics", "automation", "notifications", "billing", "execution", "copying",
}
# engines whose constructor also takes execution=
_TAKES_EXECUTION = {"strategies", "lab"}


def _build(name: str, db, bus, brokers, settings_obj, hub, execution=None):
    module_path, cls_name = ENGINE_SPECS[name]
    try:
        mod = importlib.import_module(module_path)
        cls = getattr(mod, cls_name)
        kwargs = {}
        if name in _TAKES_EXECUTION and execution is not None:
            kwargs["execution"] = execution
        if name in _TAKES_HUB:
            kwargs["hub"] = hub
        return cls(db, bus, brokers, settings_obj, **kwargs)
    except Exception:  # noqa: BLE001 — degrade gracefully, report in status
        log.exception("engine %s failed to load", name)
        return None


class EngineHub:
    def __init__(self, db: Database, bus: EventBus, brokers: dict, settings_obj=None):
        self.db = db
        self.bus = bus
        self.brokers = brokers
        self.settings = settings_obj
        self._failed: dict[str, str] = {}

        engines: dict[str, object] = {}
        for name in ENGINE_SPECS:
            eng = _build(name, db, bus, brokers, settings_obj, hub=self,
                         execution=engines.get("execution"))
            if eng is not None:
                engines[name] = eng
            else:
                self._failed[name] = "import/construction failed"
        self.engines = engines

    # --- convenience attributes (None if the engine failed to load) ---
    @property
    def copying(self):
        return self.engines.get("copying")

    @property
    def execution(self):
        return self.engines.get("execution")

    @property
    def strategies(self):
        return self.engines.get("strategies")

    @property
    def monitoring(self):
        return self.engines.get("monitoring")

    @property
    def data(self):
        return self.engines.get("data")

    @property
    def lab(self):
        return self.engines.get("lab")

    @property
    def backtest(self):
        return self.engines.get("backtest")

    @property
    def quant(self):
        return self.engines.get("quant")

    @property
    def ai(self):
        return self.engines.get("ai")

    @property
    def marketplace(self):
        return self.engines.get("marketplace")

    @property
    def analytics(self):
        return self.engines.get("analytics")

    @property
    def automation(self):
        return self.engines.get("automation")

    @property
    def notifications(self):
        return self.engines.get("notifications")

    @property
    def billing(self):
        return self.engines.get("billing")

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
        if self.copying is None:
            return {}
        return await self.copying.run_cycle()

    def status(self) -> dict:
        out = {name: e.status() for name, e in self.engines.items()}
        for name, why in self._failed.items():
            out[name] = {"name": name, "state": "failed", "error": why}
        return out

    def kill_switch_on(self) -> bool:
        return self.db.get_state("kill_switch") == "1"

    def set_kill_switch(self, on: bool) -> None:
        self.db.set_state("kill_switch", "1" if on else "0")
        self.bus.emit(None, "kill_switch", {"on": on})
