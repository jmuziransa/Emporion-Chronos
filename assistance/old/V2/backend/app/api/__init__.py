"""API routers (v2 + v3).

Graceful registry: every router module is imported best-effort so the app can
boot during partial deployments / parallel development.  A healthy deployment
registers ALL of them — see ROUTER_MODULES.
"""
from __future__ import annotations

import importlib
import logging

log = logging.getLogger("emporion.api")

ROUTER_MODULES = (
    "app.api.auth",
    "app.api.accounts",
    "app.api.copiers",
    "app.api.groups",
    "app.api.strategies",
    "app.api.smart",
    "app.api.trading",
    "app.api.analytics",
    "app.api.market",
    "app.api.monitoring",
    "app.api.events",
    "app.api.admin",
    # --- v3 ---
    "app.api.overview",
    "app.api.lab",
    "app.api.backtests",
    "app.api.quant",
    "app.api.ai",
    "app.api.marketplace",
    "app.api.notifications",
    "app.api.billing",
    "app.api.automation",
    "app.api.integrations",
    "app.api.bridges_api",
    # --- v3.2 ---
    "app.api.community",
)

ALL_ROUTERS = []
_FAILED_ROUTERS: list[str] = []
for _mod_path in ROUTER_MODULES:
    try:
        _mod = importlib.import_module(_mod_path)
        _router = getattr(_mod, "router", None)
        if _router is not None:
            ALL_ROUTERS.append(_router)
        else:
            _FAILED_ROUTERS.append(_mod_path)
    except Exception:  # noqa: BLE001
        log.exception("router %s failed to load", _mod_path)
        _FAILED_ROUTERS.append(_mod_path)
