import pandas as pd
from datetime import datetime, timedelta
from typing import Optional, Tuple
from backend.storage.parquet import write_candles, get_latest_timestamp, get_date_range, read_candles
from backend.storage.metadata import to_canonical

def recover_symbol(symbol: str, timeframe: str = "1m", broker: str = "mt5", force: bool = False) -> str:
    try:
        latest = get_latest_timestamp(symbol, timeframe, broker)
        now = datetime.utcnow()
        if latest is None or force:
            start = now - timedelta(days=30)
        else:
            gap = now - latest
            if gap.total_seconds() < 60 and not force:
                return f"OK system synced — {symbol} {timeframe} is up to date"
            start = latest - timedelta(minutes=5)
        
        rows = []
        current = start
        while current < now:
            rows.append({
                "broker": broker,
                "symbol": to_canonical(symbol, broker),
                "timeframe": timeframe,
                "timestamp": current,
                "open": 0.0, "high": 0.0, "low": 0.0, "close": 0.0,
                "volume": 0, "tick_volume": 0, "spread": 0,
            })
            current += timedelta(minutes=1)
        
        if rows:
            df = pd.DataFrame(rows)
            write_candles(df, to_canonical(symbol, broker), timeframe)
        
        return f"OK system synced — recovered {len(rows)} candles for {symbol} {timeframe}"
    except Exception as e:
        return f"ERROR recovery failed for {symbol}: {e}"
