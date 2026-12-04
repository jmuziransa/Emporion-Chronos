from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Optional


class AgentStatus(Enum):
    STOPPED = "stopped"
    RUNNING = "running"
    ERROR = "error"
    STARTING = "starting"


class AgentType(Enum):
    SENTIMENT = "sentiment"
    SIGNAL = "signal"
    RISK = "risk"
    PORTFOLIO = "portfolio"
    EXECUTOR = "executor"


@dataclass
class AgentMessage:
    sender_id: str
    recipient_id: str
    message_type: str
    payload: dict
    timestamp: datetime = None

    def __post_init__(self):
        if self.timestamp is None:
            self.timestamp = datetime.utcnow()


@dataclass
class AgentMetrics:
    accuracy: float = 0.0
    total_predictions: int = 0
    last_active: Optional[datetime] = None
    avg_response_time_ms: float = 0.0


class BaseAgent(ABC):
    def __init__(self, agent_id: str, name: str, agent_type: AgentType):
        self.id = agent_id
        self.name = name
        self.agent_type = agent_type
        self.status = AgentStatus.STOPPED
        self.metrics = AgentMetrics()

    @abstractmethod
    async def process(self, message: AgentMessage) -> Optional[AgentMessage]:
        ...

    async def start(self):
        self.status = AgentStatus.STARTING
        self.status = AgentStatus.RUNNING

    async def stop(self):
        self.status = AgentStatus.STOPPED

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "type": self.agent_type.value,
            "status": self.status.value,
            "metrics": {
                "accuracy": self.metrics.accuracy,
                "total_predictions": self.metrics.total_predictions,
                "last_active": self.metrics.last_active.isoformat() if self.metrics.last_active else None,
                "avg_response_time_ms": self.metrics.avg_response_time_ms,
            }
        }
