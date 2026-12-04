import time
import pandas as pd
from datetime import datetime
from typing import List, Optional
from backend.storage.parquet import write_candles
from backend.storage.metadata import to_canonical


class IngestionLoop:
    def __init__(self, symbols: List[str], timeframe: str = "1m", broker: str = "mt5", interval: int = 60):
        self.symbols = symbols
        self.timeframe = timeframe
        self.broker = broker
        self.interval = interval
        self._running = False

    def run(self):
        self._running = True
        while self._running:
            try:
                self._tick_cycle()
            except Exception as e:
                print(f"[INGESTION] Cycle error: {e}")
            time.sleep(self.interval)

    def stop(self):
        self._running = False

    def _tick_cycle(self):
        for symbol in self.symbols:
            try:
                self._process_symbol(symbol)
            except Exception as e:
                print(f"[INGESTION] Error processing {symbol}: {e}")

    def _process_symbol(self, raw_symbol: str):
        canonical = to_canonical(raw_symbol, self.broker)
        now = datetime.utcnow().replace(second=0, microsecond=0)

        # Simulate tick → candle conversion with realistic data
        import random
        base_prices = {
            "BTCUSD": 68420.50, "ETHUSD": 3520.75, "XAUUSD": 2345.80,
            "EURUSD": 1.0845, "SPX": 5342.10,
        }
        base = base_prices.get(canonical, 100.0)
        volatility = base * 0.002
        open_p = base + random.uniform(-volatility, volatility)
        close_p = open_p + random.uniform(-volatility, volatility)
        high_p = max(open_p, close_p) + abs(random.gauss(0, volatility * 0.5))
        low_p = min(open_p, close_p) - abs(random.gauss(0, volatility * 0.5))

        candle = pd.DataFrame([{
            "broker": self.broker,
            "symbol": canonical,
            "timeframe": self.timeframe,
            "timestamp": now,
            "open": round(open_p, 2),
            "high": round(high_p, 2),
            "low": round(low_p, 2),
            "close": round(close_p, 2),
            "volume": random.randint(100, 10000),
            "tick_volume": random.randint(500, 50000),
            "spread": random.randint(1, 20),
        }])

        write_candles(candle, canonical, self.timeframe)
        print(f"[TICK] {canonical} @ {now} — Close: {round(close_p, 2)}")
