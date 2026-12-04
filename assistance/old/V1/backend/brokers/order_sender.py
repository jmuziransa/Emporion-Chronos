from typing import Optional
from .base import Order, OrderResult
from .mt5_broker import MT5Broker

class OrderSender:
    def __init__(self, broker: MT5Broker):
        self.broker = broker

    def send(self, order: Order) -> OrderResult:
        if not self.broker.is_connected():
            self.broker.connect()
        return self.broker.send_order(order)

    def market_buy(self, symbol: str, volume: float, sl: float = 0, tp: float = 0, comment: str = "") -> OrderResult:
        tick = self.broker.get_ticks(symbol, 1)
        price = tick[0].ask if tick else 0
        return self.send(Order(symbol=symbol, type="buy", volume=volume, price=price, stop_loss=sl, take_profit=tp, comment=comment))

    def market_sell(self, symbol: str, volume: float, sl: float = 0, tp: float = 0, comment: str = "") -> OrderResult:
        tick = self.broker.get_ticks(symbol, 1)
        price = tick[0].bid if tick else 0
        return self.send(Order(symbol=symbol, type="sell", volume=volume, price=price, stop_loss=sl, take_profit=tp, comment=comment))
