"""Engine pause flags — the ``engine_<name>_paused`` state keys.

The automation engine's ``pause_engine`` action (and the admin UI) set
``engine_<name>_paused`` in the key-value state store; every supervisor
loop consults :func:`engine_paused` at the top of each cycle so a paused
engine keeps its schedule (and liveness) but performs no work.
"""
from __future__ import annotations

from typing import Any


def engine_paused(db: Any, engine_name: str) -> bool:
    """True while the ``engine_<name>_paused`` flag is set (never raises)."""
    try:
        return bool(db) and db.get_state(f"engine_{engine_name}_paused") == "1"
    except Exception:  # noqa: BLE001 — a flag check must never kill a loop
        return False
