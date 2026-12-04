from typing import List, Optional
from datetime import datetime
from .base import Signal

class SignalManager:
    def __init__(self):
        self.signals: List[Signal] = []

    def add_signal(self, signal: Signal):
        self.signals.append(signal)

    def get_latest(self, symbol: Optional[str] = None, strategy_id: Optional[str] = None) -> Optional[Signal]:
        filtered = self.signals
        if symbol:
            filtered = [s for s in filtered if s.symbol == symbol]
        if strategy_id:
            filtered = [s for s in filtered if s.strategy_id == strategy_id]
        return filtered[-1] if filtered else None

    def get_signals(self, symbol: Optional[str] = None, limit: int = 50) -> List[Signal]:
        filtered = self.signals
        if symbol:
            filtered = [s for s in filtered if s.symbol == symbol]
        return filtered[-limit:]

    def clear(self):
        self.signals.clear()
