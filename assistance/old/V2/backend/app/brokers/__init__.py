"""Broker adapter registry — maps platform names to adapter instances.

Platform ids are stable machine keys; UI display names come from
``DISPLAY_NAMES`` (rule: the UI never shows the strings ``mt5-``/``mt4-`` —
display "MetaTrader 5", "cTrader", "Interactive Brokers", ... instead).
"""
from __future__ import annotations

from .base import AdapterContext, BrokerAdapter
from .alpaca import AlpacaAdapter
from .crypto import CryptoExchangeAdapter
from .ctrader import CTraderAdapter
from .dxtrade import DXTradeAdapter
from .ibkr import IBKRAdapter
from .matchtrader import MatchTraderAdapter
from .mt5 import MT5HTTPAdapter
from .paper import PaperBroker
from .tradier import TradierAdapter
from .tradelocker import TradeLockerAdapter

PLATFORMS = (
    "paper", "mt5", "tradelocker", "matchtrader",
    "ctrader", "dxtrade", "ibkr", "alpaca", "tradier", "crypto",
)

# platform id -> user-facing display name (never "mt5-"/"mt4-" style keys)
DISPLAY_NAMES: dict[str, str] = {
    "paper": "Paper",
    "mt5": "MetaTrader 5",
    "tradelocker": "TradeLocker",
    "matchtrader": "Match-Trader",
    "ctrader": "cTrader",
    "dxtrade": "DXtrade",
    "ibkr": "Interactive Brokers",
    "alpaca": "Alpaca",
    "tradier": "Tradier",
    "crypto": "Crypto (CEX/DEX)",
}


def build_registry() -> dict[str, BrokerAdapter]:
    return {
        "paper": PaperBroker(),
        "mt5": MT5HTTPAdapter(),
        "tradelocker": TradeLockerAdapter(),
        "matchtrader": MatchTraderAdapter(),
        "ctrader": CTraderAdapter(),
        "dxtrade": DXTradeAdapter(),
        "ibkr": IBKRAdapter(),
        "alpaca": AlpacaAdapter(),
        "tradier": TradierAdapter(),
        "crypto": CryptoExchangeAdapter(),
    }


def context_for(account_row) -> AdapterContext:
    """Build an AdapterContext from a broker_accounts row."""
    from ..security import decrypt_credentials

    return AdapterContext(
        account_id=account_row["id"],
        credentials=decrypt_credentials(account_row["credentials_enc"]),
    )
