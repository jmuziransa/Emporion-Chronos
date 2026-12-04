import random
from datetime import datetime
from typing import Optional
from .base import BaseAgent, AgentType, AgentMessage, AgentStatus


class RiskAgent(BaseAgent):
    def __init__(self):
        super().__init__("risk-1", "Risk Monitor", AgentType.RISK)

    async def process(self, message: AgentMessage) -> Optional[AgentMessage]:
        portfolio_value = message.payload.get("portfolio_value", 100000)
        open_positions = message.payload.get("open_positions", 0)
        drawdown = random.uniform(0, 15)
        risk_level = "low" if drawdown < 5 else "medium" if drawdown < 10 else "high"
        self.metrics.total_predictions += 1
        self.metrics.last_active = datetime.utcnow()
        self.metrics.accuracy = 90 + random.random() * 9
        return AgentMessage(
            sender_id=self.id,
            recipient_id=message.sender_id,
            message_type="risk_result",
            payload={
                "drawdown": round(drawdown, 2),
                "risk_level": risk_level,
                "max_position_size": round(portfolio_value * 0.02, 2),
                "alerts": [] if risk_level == "low" else [f"Drawdown at {drawdown:.1f}%"],
            },
        )
