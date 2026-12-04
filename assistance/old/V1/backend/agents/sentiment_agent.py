import random
from datetime import datetime
from typing import Optional
from .base import BaseAgent, AgentType, AgentMessage, AgentStatus
import asyncio


class SentimentAgent(BaseAgent):
    def __init__(self):
        super().__init__("sentiment-1", "Sentiment Analyzer", AgentType.SENTIMENT)

    async def process(self, message: AgentMessage) -> Optional[AgentMessage]:
        await asyncio.sleep(0.1)  # simulate processing
        symbol = message.payload.get("symbol", "BTCUSD")
        score = random.uniform(-1, 1)
        self.metrics.total_predictions += 1
        self.metrics.last_active = datetime.utcnow()
        self.metrics.accuracy = 70 + random.random() * 20
        return AgentMessage(
            sender_id=self.id,
            recipient_id=message.sender_id,
            message_type="sentiment_result",
            payload={
                "symbol": symbol,
                "score": score,
                "sentiment": "bullish" if score > 0.3 else "bearish" if score < -0.3 else "neutral",
                "confidence": abs(score),
            },
        )
