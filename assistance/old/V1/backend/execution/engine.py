from typing import Optional, List
from dataclasses import dataclass
from datetime import datetime

@dataclass
class ExecutionSignal:
    symbol: str
    action: str  # "buy", "sell", "close"
    confidence: float
    reason: str
    strategy_id: str
    timestamp: datetime

@dataclass
class TradeRecord:
    id: str
    symbol: str
    side: str
    volume: float
    entry_price: float
    current_price: float
    stop_loss: float
    take_profit: float
    pnl: float
    status: str  # "open", "closed", "pending"
    opened_at: datetime
    closed_at: Optional[datetime] = None
    strategy_id: str = ""

class ExecutionEngine:
    def __init__(self, broker):
        self.broker = broker
        self.trades: List[TradeRecord] = []

    def execute(self, signal: ExecutionSignal) -> Optional[TradeRecord]:
        from backend.brokers.base import Order
        order_type = {
            "buy": Order(symbol=signal.symbol, type="buy", volume=0.1, price=0),
            "sell": Order(symbol=signal.symbol, type="sell", volume=0.1, price=0),
        }
        order = order_type.get(signal.action)
        if not order:
            return None
        result = self.broker.send_order(order)
        if result.retcode != 10009:  # TRADE_RETCODE_DONE
            return None
        trade = TradeRecord(
            id=str(result.ticket),
            symbol=signal.symbol,
            side=signal.action,
            volume=result.volume,
            entry_price=result.price,
            current_price=result.price,
            stop_loss=order.stop_loss,
            take_profit=order.take_profit,
            pnl=0.0,
            status="open",
            opened_at=datetime.utcnow(),
            strategy_id=signal.strategy_id,
        )
        self.trades.append(trade)
        return trade

    def get_open_trades(self) -> List[TradeRecord]:
        return [t for t in self.trades if t.status == "open"]
