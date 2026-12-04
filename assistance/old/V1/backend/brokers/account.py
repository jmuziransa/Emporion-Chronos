from .base import AccountInfo
from .mt5_broker import MT5Broker

class AccountManager:
    def __init__(self, broker: MT5Broker):
        self.broker = broker

    def get_info(self) -> AccountInfo:
        return self.broker.get_account_info()

    def get_balance(self) -> float:
        return self.broker.get_account_info().balance

    def get_equity(self) -> float:
        return self.broker.get_account_info().equity

    def get_margin_level(self) -> float:
        info = self.broker.get_account_info()
        if info.margin == 0:
            return float("inf")
        return (info.equity / info.margin) * 100
