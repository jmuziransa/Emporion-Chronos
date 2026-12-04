import random
from datetime import datetime
from ..base import BaseAgent, AgentType, AgentMessage

class NewsAnalyst(BaseAgent):
    def __init__(self):
        super().__init__("news-1", "News Analyst", AgentType.SENTIMENT)

    async def process(self, message: AgentMessage) -> AgentMessage:
        symbol = message.payload.get("symbol", "BTCUSD")
        headlines = [f"{symbol} price surges on positive earnings", f"Regulatory concerns weigh on {symbol}", f"{symbol} sees increased institutional adoption", f"Market maker activity increases for {symbol}", f"Analyst upgrades {symbol} to buy"]
        selected = random.sample(headlines, min(3, len(headlines)))
        self.metrics.total_predictions += 1
        self.metrics.last_active = datetime.utcnow()
        return AgentMessage(sender_id=self.id, recipient_id=message.sender_id, message_type="analyst_report",
            payload={"analyst": "news", "symbol": symbol, "headlines": selected, "summary": f"Latest news for {symbol}: {selected[0] if selected else 'No significant news'}", "confidence": round(random.uniform(0.3, 0.8), 2)})
