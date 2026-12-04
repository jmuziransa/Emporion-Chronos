import random
from datetime import datetime
from typing import Optional
from .base import BaseAgent, AgentType, AgentMessage, AgentStatus


class SignalAgent(BaseAgent):
    def __init__(self):
        super().__init__("signal-1", "Signal Generator", AgentType.SIGNAL)

    async def process(self, message: AgentMessage) -> Optional[AgentMessage]:
        symbol = message.payload.get("symbol", "BTCUSD")
        sentiment = message.payload.get("sentiment", 0)
        price = message.payload.get("price", 50000)
        confidence = 50 + (abs(sentiment) * 30) + random.uniform(-10, 10)
        action = "buy" if sentiment > 0.2 else "sell" if sentiment < -0.2 else "hold"
        self.metrics.total_predictions += 1
        self.metrics.last_active = datetime.utcnow()
        return AgentMessage(
            sender_id=self.id,
            recipient_id=message.sender_id,
            message_type="signal_result",
            payload={
                "symbol": symbol,
                "action": action,
                "confidence": min(confidence, 99),
                "price": price,
                "reason": f"{'Bullish' if action == 'buy' else 'Bearish' if action == 'sell' else 'Neutral'} sentiment detected",
            },
        )
