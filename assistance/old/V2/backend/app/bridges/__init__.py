"""Chronos Bridge — our own MetaTrader 4/5 connectivity (HTTP+JSON polling).

Exposes:
  * ``create_bridge_server`` — the /bridges/{platform}/v1 FastAPI router
  * ``ChronosBridgeBackend`` — shared backend used by router, clients,
    simulators and tests

See ``app/bridges/README.md`` for the full protocol documentation.
"""
from .server import ChronosBridgeBackend, create_bridge_server  # noqa: F401
