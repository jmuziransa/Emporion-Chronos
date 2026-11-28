"""Broker adapter registry — maps platform names to adapter instances."""
from __future__ import annotations

from .base import AdapterContext, BrokerAdapter
from .matchtrader import MatchTraderAdapter
from .mt5 import MT5HTTPAdapter
from .paper import PaperBroker
from .tradelocker import TradeLockerAdapter

PLATFORMS = ("paper", "mt5", "tradelocker", "matchtrader")


def build_registry() -> dict[str, BrokerAdapter]:
    return {
        "paper": PaperBroker(),
        "mt5": MT5HTTPAdapter(),
        "tradelocker": TradeLockerAdapter(),
        "matchtrader": MatchTraderAdapter(),
    }


def context_for(account_row) -> AdapterContext:
    """Build an AdapterContext from a broker_accounts row."""
    from ..security import decrypt_credentials

    return AdapterContext(
        account_id=account_row["id"],
        credentials=decrypt_credentials(account_row["credentials_enc"]),
    )
