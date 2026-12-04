"""SRP — Strategy Runtime Protocol: external strategy runners.

External runners (C++/Rust/any HTTP service) register as `srp_runners` rows.
Evaluation POSTs the candle window + position + account snapshot to
`{endpoint_url}/evaluate` and expects:

    {"action": "buy|sell|close|hold", "size_pct": 2.0, "reason": "..."}

Every failure mode (DNS, refused connection, timeout, non-2xx, bad JSON,
unknown action) degrades gracefully to {"ok": False, "status": "runner_error"}
so a hung runner never takes the engine down. No network is required for the
rest of the lab to work.
"""
from __future__ import annotations

import contextlib
from typing import Any

import httpx

__all__ = ["evaluate_runner", "RUNNER_TIMEOUT", "ACTIONS"]

RUNNER_TIMEOUT = 5.0
ACTIONS = ("buy", "sell", "close", "hold")


async def evaluate_runner(endpoint_url: str, candles: list[dict],
                          position: dict | None = None, account: dict | None = None,
                          token: str | None = None, timeout: float = RUNNER_TIMEOUT) -> dict:
    """POST one evaluation request to an external runner.

    Returns one of
      {"ok": True,  "action": "buy|sell|close|hold", "size_pct": float,
       "reason": str, "raw": <runner json>}
      {"ok": False, "status": "runner_error", "error": "<Type>: <msg>"}
    """
    url = str(endpoint_url or "").rstrip("/") + "/evaluate"
    if not endpoint_url:
        return {"ok": False, "status": "runner_error", "error": "missing endpoint_url"}
    payload: dict[str, Any] = {
        "candles": candles or [],
        "position": position or {},
        "account": account or {},
    }
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.post(url, json=payload, headers=headers)
            resp.raise_for_status()
            data = resp.json()
    except Exception as exc:  # noqa: BLE001 — any runner failure is a soft error
        return {"ok": False, "status": "runner_error",
                "error": f"{type(exc).__name__}: {exc}"}

    if not isinstance(data, dict):
        return {"ok": False, "status": "runner_error", "error": "runner returned non-object JSON"}
    action = str(data.get("action", "hold")).strip().lower()
    if action not in ACTIONS:
        action = "hold"
    with contextlib.suppress(TypeError, ValueError):
        size_pct = float(data.get("size_pct", 0) or 0)
    return {
        "ok": True,
        "action": action,
        "size_pct": max(size_pct, 0.0),
        "reason": str(data.get("reason", ""))[:200],
        "raw": data,
    }
