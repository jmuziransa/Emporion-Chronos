"""Chronos Bridge terminal simulator (MT4) — netting flavour.

Same mechanics as the MT5 simulator (see ``bridges/mt5/simulator.py``) but
the platform is ``mt4`` so position handling is NETTING: one position per
symbol — same-side opens merge into the existing ticket (weighted average
open price), opposite-side opens net out / flip the position.  This mirrors
the documented MT4 client assumption (see ``bridges/mt4/client.py``).
"""
from __future__ import annotations

from ..mt5.simulator import TerminalSimulator as _MT5TerminalSimulator


class TerminalSimulator(_MT5TerminalSimulator):
    """Fake MetaTrader 4 terminal (netting: one position per symbol)."""

    def __init__(self, platform: str = "mt4", db=None, bus=None, account_ref: str = "",
                 token: str = "", settings_obj=None, starting_balance: float = 10_000.0,
                 currency: str = "USD"):
        # platform is always forced to mt4 (accepts the base signature for
        # symmetric construction in tests)
        _platform = "mt4" if platform in ("", "mt4") else platform
        super().__init__(_platform, db, bus, account_ref, token=token,
                         settings_obj=settings_obj,
                         starting_balance=starting_balance, currency=currency)
