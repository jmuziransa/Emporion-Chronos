import MetaTrader5 as mt5

class Monitor:
    def __init__(self, symbol: str):
        self.symbol = symbol
        if not mt5.initialize():
            raise RuntimeError("MetaTrader5 initialization failed")

    def get_tick(self):
        tick = mt5.symbol_info_tick(self.symbol)
        if tick is None:
            raise RuntimeError(f"No tick data for {self.symbol}")
        return {
            "symbol": self.symbol,
            "bid": tick.bid,
            "ask": tick.ask,
            "last": tick.last,
            "time": tick.time
        }

    def shutdown(self):
        mt5.shutdown()
