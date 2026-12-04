from datetime import datetime
from typing import Optional, List
from .engine import TradeRecord

class TradeLifecycle:
    PENDING = "pending"
    OPEN = "open"
    CLOSED = "closed"
    CANCELLED = "cancelled"

    @staticmethod
    def update_pnl(trade: TradeRecord, current_price: float) -> float:
        if trade.side == "buy":
            trade.pnl = (current_price - trade.entry_price) * trade.volume
        else:
            trade.pnl = (trade.entry_price - current_price) * trade.volume
        trade.current_price = current_price
        return trade.pnl

    @staticmethod
    def check_stop_loss(trade: TradeRecord, current_price: float) -> bool:
        if trade.side == "buy" and trade.stop_loss > 0 and current_price <= trade.stop_loss:
            return True
        if trade.side == "sell" and trade.stop_loss > 0 and current_price >= trade.stop_loss:
            return True
        return False

    @staticmethod
    def check_take_profit(trade: TradeRecord, current_price: float) -> bool:
        if trade.side == "buy" and trade.take_profit > 0 and current_price >= trade.take_profit:
            return True
        if trade.side == "sell" and trade.take_profit > 0 and current_price <= trade.take_profit:
            return True
        return False

    @staticmethod
    def close_trade(trade: TradeRecord) -> TradeRecord:
        trade.status = TradeLifecycle.CLOSED
        trade.closed_at = datetime.utcnow()
        return trade
