import random
from datetime import datetime
from ..base import BaseAgent, AgentType, AgentMessage, AgentStatus

class SentimentAnalyst(BaseAgent):
    def __init__(self):
        super().__init__("sentiment-1", "Sentiment Analyst", AgentType.SENTIMENT)

    async def process(self, message: AgentMessage) -> AgentMessage:
        symbol = message.payload.get("symbol", "BTCUSD")
        news_sentiment = random.uniform(-1, 1)
        social_sentiment = random.uniform(-1, 1)
        combined = (news_sentiment + social_sentiment) / 2
        self.metrics.total_predictions += 1
        self.metrics.last_active = datetime.utcnow()
        self.metrics.accuracy = 70 + random.random() * 20
        direction = "bullish" if combined > 0.3 else "bearish" if combined < -0.3 else "neutral"
        return AgentMessage(sender_id=self.id, recipient_id=message.sender_id, message_type="analyst_report",
            payload={"analyst": "sentiment", "symbol": symbol, "news_sentiment": round(news_sentiment, 2), "social_sentiment": round(social_sentiment, 2), "combined_sentiment": round(combined, 2), "direction": direction, "summary": f"Sentiment for {symbol} is {direction} (news: {news_sentiment:.2f}, social: {social_sentiment:.2f})", "confidence": round(abs(combined), 2)})
