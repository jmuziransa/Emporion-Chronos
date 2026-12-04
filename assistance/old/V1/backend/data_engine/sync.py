from datetime import datetime, timedelta
from .recovery import recover_symbol

def light_sync(symbols: list, timeframe: str = "1m", broker: str = "mt5"):
    results = []
    for symbol in symbols:
        result = recover_symbol(symbol, timeframe, broker)
        results.append(result)
    return results
