"""AI guardrails — hard caps that agents and automations cannot override.

Persisted as JSON under the ``ai_guardrails`` engine-state key so they survive
restarts and are editable from the API.  Defaults:

* ``max_order_size`` 10.0 (lots/units depending on the asset)
* ``max_daily_trades`` 100
* ``symbol_whitelist`` [] (empty = every known symbol allowed)
* ``live_requires_approval`` True (paper-only unless explicitly approved)
"""
from __future__ import annotations

import json

from ...database import Database

STATE_KEY = "ai_guardrails"

DEFAULTS: dict = {
    "max_order_size": 10.0,
    "max_daily_trades": 100,
    "symbol_whitelist": [],
    "live_requires_approval": True,
}


class Guardrails:
    """Load/save/check the AI trading guardrails."""

    def __init__(self, db: Database):
        self.db = db

    # ------------------------------------------------------------ persistence
    def load(self) -> dict:
        """Current guardrails (defaults merged with persisted overrides)."""
        cfg = dict(DEFAULTS)
        raw = self.db.get_state(STATE_KEY)
        if raw:
            try:
                stored = json.loads(raw)
                if isinstance(stored, dict):
                    cfg.update({k: v for k, v in stored.items() if k in DEFAULTS})
            except (ValueError, TypeError):
                pass
        return cfg

    def save(self, updates: dict | None = None) -> dict:
        """Merge ``updates`` into the guardrails and persist."""
        cfg = self.load()
        for key, value in (updates or {}).items():
            if key not in DEFAULTS:
                continue
            if key == "symbol_whitelist":
                if isinstance(value, (list, tuple)):
                    cfg[key] = [str(s).upper() for s in value]
            elif key == "live_requires_approval":
                cfg[key] = bool(value)
            else:
                try:
                    cfg[key] = float(value)
                except (TypeError, ValueError):
                    continue
        self.db.set_state(STATE_KEY, self.db.j(cfg))
        return cfg

    def reset(self) -> dict:
        """Restore factory defaults."""
        self.db.set_state(STATE_KEY, self.db.j(DEFAULTS))
        return dict(DEFAULTS)

    # ------------------------------------------------------------ checks
    def check(self, intent: dict, state: dict | None = None) -> dict:
        """Validate an order intent against the guardrails.

        Parameters
        ----------
        intent: {"symbol", "size", "side", "live": bool, "approved": bool}
        state:  account/state snapshot, e.g. {"daily_trades": 12}

        Returns ``{"ok": bool, "reasons": [str, ...]}`` — ``ok`` is True only
        when ``reasons`` is empty.
        """
        cfg = self.load()
        intent = intent or {}
        state = state or {}
        reasons: list[str] = []

        symbol = str(intent.get("symbol") or "").upper().strip()
        try:
            size = float(intent.get("size") or 0.0)
        except (TypeError, ValueError):
            size = 0.0
        try:
            daily_trades = int(state.get("daily_trades") or 0)
        except (TypeError, ValueError):
            daily_trades = 0

        if size <= 0:
            reasons.append(f"order size must be positive (got {size})")
        elif size > float(cfg["max_order_size"]):
            reasons.append(
                f"order size {size} exceeds max_order_size {cfg['max_order_size']}")

        whitelist = cfg.get("symbol_whitelist") or []
        if whitelist and symbol and symbol not in [str(s).upper() for s in whitelist]:
            reasons.append(
                f"symbol {symbol or '(none)'} not in whitelist "
                f"({', '.join(str(s) for s in whitelist)})")

        if daily_trades >= int(cfg["max_daily_trades"]):
            reasons.append(
                f"daily trade count {daily_trades} reached max_daily_trades "
                f"{cfg['max_daily_trades']}")

        if bool(intent.get("live")) and cfg.get("live_requires_approval") \
                and not bool(intent.get("approved")):
            reasons.append("live trading requires explicit approval")

        return {"ok": not reasons, "reasons": reasons}
