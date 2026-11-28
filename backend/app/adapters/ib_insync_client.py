"""ib_insync client — optional IBKR connectivity helper.

Thin wrapper mirroring ``app/brokers/ibkr.py``: lazy ``ib_insync`` import
(with ``ib_async`` fallback — the community successor), blocking calls pushed
to a worker thread.  Paper endpoint default port 7497 (live 7496); TWS or IB
Gateway must be running with API connections enabled.
"""
from __future__ import annotations

import asyncio
from typing import Any


def available() -> bool:
    try:
        import ib_insync  # noqa: F401, PLC0415
        return True
    except ImportError:
        pass
    try:
        import ib_async  # noqa: F401, PLC0415 — community fork
        return True
    except ImportError:
        return False


def _import():
    try:
        import ib_insync as ib  # noqa: PLC0415
        return ib
    except ImportError:
        import ib_async as ib  # type: ignore[no-redef]  # noqa: PLC0415
        return ib


async def connect_and_snapshot(host: str = "127.0.0.1", port: int = 7497,
                               client_id: int = 1) -> dict[str, Any]:
    """Connect, read the account summary, disconnect — one round trip.

    Returns ``{"ok": True, "summary": {...}, "server": ...}`` or a structured
    error (not installed / connect failed).
    """
    if not available():
        return {"ok": False, "installed": False,
                "error": "ib_insync not installed — pip install ib_insync "
                         "(or the ib_async fork); needs a running TWS/IB "
                         "Gateway (paper port 7497)"}
    ib = _import()

    def _run() -> dict[str, Any]:
        conn = ib.IB()
        conn.connect(host, port, clientId=client_id, timeout=10)
        try:
            summary = {row.tag: row.value for row in conn.accountSummary()}
            return {"ok": True, "installed": True,
                    "server": f"{host}:{port}",
                    "summary": summary}
        finally:
            conn.disconnect()

    try:
        return await asyncio.to_thread(_run)
    except Exception as exc:  # noqa: BLE001 — TWS-side failures
        return {"ok": False, "installed": True,
                "error": f"IBKR connect failed ({host}:{port}): {exc}"}
