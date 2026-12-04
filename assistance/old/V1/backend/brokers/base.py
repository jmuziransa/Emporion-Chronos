from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import List, Optional
from datetime import datetime

@dataclass
class AccountInfo:
    login: int
    balance: float
    equity: float
    margin: float
    margin_free: float
    leverage: int
    currency: str
    server: str
    name: str

@dataclass
class Position:
    ticket: int
    symbol: str
    type: str  # "buy" or "sell"
    volume: float
    open_price: float
    current_price: float
    stop_loss: float
    take_profit: float
    profit: float
    open_time: datetime
    comment: str

@dataclass
class Order:
    symbol: str
    type: str  # "buy", "sell", "buy_limit", "sell_limit", "buy_stop", "sell_stop"
    volume: float
    price: float
    stop_loss: float = 0.0
    take_profit: float = 0.0
    comment: str = ""
    magic: int = 0

@dataclass
class OrderResult:
    ticket: int
    retcode: int
    comment: str
    volume: float
    price: float

@dataclass
class Tick:
    symbol: str
    time: datetime
    bid: float
    ask: float
    last: float
    volume: int

@dataclass
class Rate:
    symbol: str
    timeframe: str
    time: datetime
    open: float
    high: float
    low: float
    close: float
    tick_volume: int
    spread: int
    real_volume: int

class Broker(ABC):
    @abstractmethod
    def connect(self) -> bool: ...

    @abstractmethod
    def disconnect(self): ...

    @abstractmethod
    def is_connected(self) -> bool: ...

    @abstractmethod
    def get_account_info(self) -> AccountInfo: ...

    @abstractmethod
    def get_positions(self) -> List[Position]: ...

    @abstractmethod
    def send_order(self, order: Order) -> OrderResult: ...

    @abstractmethod
    def get_ticks(self, symbol: str, count: int = 1000) -> List[Tick]: ...

    @abstractmethod
    def get_rates(self, symbol: str, timeframe: str, count: int = 100) -> List[Rate]: ...

    @abstractmethod
    def modify_position(self, ticket: int, stop_loss: float = 0, take_profit: float = 0) -> bool: ...

    @abstractmethod
    def close_position(self, ticket: int) -> bool: ...
