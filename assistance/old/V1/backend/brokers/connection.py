from typing import Optional
from .mt5_broker import MT5Broker

class ConnectionManager:
    _instances = {}

    @classmethod
    def get_broker(cls, name: str = "default", path: str = None, login: int = 0, password: str = "", server: str = "") -> MT5Broker:
        if name not in cls._instances:
            broker = MT5Broker(path=path, login=login, password=password, server=server)
            if not broker.connect():
                raise ConnectionError(f"Failed to connect to MT5 terminal: {name}")
            cls._instances[name] = broker
        return cls._instances[name]

    @classmethod
    def disconnect_all(cls):
        for name, broker in cls._instances.items():
            try:
                broker.disconnect()
            except:
                pass
        cls._instances.clear()
