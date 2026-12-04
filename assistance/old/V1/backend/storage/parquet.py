import pandas as pd
from pathlib import Path
from typing import Optional, List
from datetime import datetime
from .schema import parquet_path, ensure_dirs

CANDLE_COLUMNS = ["broker", "symbol", "timeframe", "timestamp", "open", "high", "low", "close", "volume", "tick_volume", "spread"]

def write_candles(df: pd.DataFrame, symbol: str, timeframe: str):
    ensure_dirs()
    path = parquet_path(symbol, timeframe)
    if path.exists():
        existing = pd.read_parquet(path)
        combined = pd.concat([existing, df], ignore_index=True)
        combined.drop_duplicates(subset=["timestamp", "broker"], keep="last", inplace=True)
        combined.sort_values("timestamp", inplace=True)
        combined.to_parquet(path, index=False)
    else:
        df.to_parquet(path, index=False)

def read_candles(symbol: str, timeframe: str, broker: Optional[str] = None, start: Optional[datetime] = None, end: Optional[datetime] = None) -> pd.DataFrame:
    path = parquet_path(symbol, timeframe)
    if not path.exists():
        return pd.DataFrame(columns=CANDLE_COLUMNS)
    df = pd.read_parquet(path)
    if broker:
        df = df[df["broker"] == broker]
    if start:
        df = df[df["timestamp"] >= start]
    if end:
        df = df[df["timestamp"] <= end]
    return df

def get_latest_timestamp(symbol: str, timeframe: str, broker: str) -> Optional[datetime]:
    df = read_candles(symbol, timeframe, broker)
    if df.empty:
        return None
    return df["timestamp"].max()

def get_date_range(symbol: str, timeframe: str, broker: str):
    df = read_candles(symbol, timeframe, broker)
    if df.empty:
        return None, None
    return df["timestamp"].min(), df["timestamp"].max()
