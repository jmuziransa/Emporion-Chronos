import random
from datetime import datetime
from typing import Optional
from .base import BaseAgent, AgentType, AgentMessage, AgentStatus


class PortfolioAgent(BaseAgent):
    def __init__(self):
        super().__init__("portfolio-1", "Portfolio Optimizer", AgentType.PORTFOLIO)

    async def process(self, message: AgentMessage) -> Optional[AgentMessage]:
        portfolio_value = message.payload.get("portfolio_value", 100000)
        allocations = {"BTCUSD": 0.4, "ETHUSD": 0.25, "SOLUSD": 0.15, "XAUUSD": 0.1, "CASH": 0.1}
        self.metrics.total_predictions += 1
        self.metrics.last_active = datetime.utcnow()
        return AgentMessage(
            sender_id=self.id,
            recipient_id=message.sender_id,
            message_type="portfolio_result",
            payload={
                "allocations": allocations,
                "suggested_rebalance": random.choice([True, False]),
                "reason": "Market conditions favor crypto overweight",
            },
        )
