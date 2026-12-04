from typing import Dict, Type
from .base import Strategy

class StrategyRegistry:
    _strategies: Dict[str, Type[Strategy]] = {}

    @classmethod
    def register(cls, name: str, strategy_class: Type[Strategy]):
        cls._strategies[name] = strategy_class

    @classmethod
    def get(cls, name: str) -> Type[Strategy]:
        if name not in cls._strategies:
            raise KeyError(f"Strategy '{name}' not found")
        return cls._strategies[name]

    @classmethod
    def list(cls) -> list:
        return list(cls._strategies.keys())
