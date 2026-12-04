from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional
from datetime import datetime

@dataclass
class Signal:
    symbol: str
    action: str  # "buy", "sell", "close", "hold"
    confidence: float
    price: float
    reason: str
    strategy_id: str
    timestamp: datetime

@dataclass
class StrategyConfig:
    name: str
    version: str
    params: dict

class Strategy(ABC):
    def __init__(self, config: StrategyConfig):
        self.config = config
        self.id = f"{config.name.lower().replace(' ', '_')}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"

    @abstractmethod
    def generate_signal(self, data: dict) -> Signal: ...

    @abstractmethod
    def initialize(self): ...

    def get_config(self) -> StrategyConfig:
        return self.config
