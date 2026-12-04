import random
from datetime import datetime
from ..base import BaseAgent, AgentType, AgentMessage, AgentStatus

class MarketAnalyst(BaseAgent):
    def __init__(self):
        super().__init__("market-1", "Market Analyst", AgentType.SIGNAL)

    async def process(self, message: AgentMessage) -> AgentMessage:
        symbol = message.payload.get("symbol", "BTCUSD")
        price = message.payload.get("price", 50000)
        # Simulate technical analysis
        rsi = random.uniform(20, 80)
        macd = random.choice(["bullish", "bearish", "neutral"])
        trend = "uptrend" if rsi > 50 else "downtrend"
        self.metrics.total_predictions += 1
        self.metrics.last_active = datetime.utcnow()
        return AgentMessage(sender_id=self.id, recipient_id=message.sender_id, message_type="analyst_report",
            payload={"analyst": "market", "symbol": symbol, "price": price, "rsi": round(rsi, 1), "macd": macd, "trend": trend, "support": round(price * 0.95, 2), "resistance": round(price * 1.05, 2), "summary": f"{symbol} is in {trend} with RSI at {rsi:.0f}. MACD is {macd}.", "confidence": round(random.uniform(0.5, 0.9), 2)})
