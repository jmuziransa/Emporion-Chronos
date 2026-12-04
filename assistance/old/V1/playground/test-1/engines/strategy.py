import MetaTrader5 as mt5
import datetime

# Real strategy: Simple 1-min EMA crossover for XAUUSDz
SYMBOL = "XAUUSDz"
TIMEFRAME = mt5.TIMEFRAME_M1
EMA_FAST = 5
EMA_SLOW = 20

def get_signal(tick):
    # Fetch 1-min candles
    utc_from = datetime.datetime.now() - datetime.timedelta(minutes=EMA_SLOW + 5)
    rates = mt5.copy_rates_from(SYMBOL, TIMEFRAME, utc_from, EMA_SLOW + 5)
    if rates is None or len(rates) < EMA_SLOW + 1:
        return {"signal": None, "sl": None, "tp": None, "strategy_id": "ema_crossover"}
    closes = [r['close'] for r in rates]
    # Calculate EMAs
    def ema(data, period):
        k = 2 / (period + 1)
        ema_val = data[0]
        for price in data[1:]:
            ema_val = price * k + ema_val * (1 - k)
        return ema_val
    fast = ema(closes[-EMA_FAST:], EMA_FAST)
    slow = ema(closes[-EMA_SLOW:], EMA_SLOW)
    # Generate signal
    if fast > slow:
        signal = "BUY"
        sl = tick["bid"] - 2.0  # $2 stop
        tp = tick["bid"] + 4.0  # $4 target
    elif fast < slow:
        signal = "SELL"
        sl = tick["ask"] + 2.0
        tp = tick["ask"] - 4.0
    else:
        signal = None
        sl = None
        tp = None
    return {
        "signal": signal,
        "sl": round(sl, 2) if sl else None,
        "tp": round(tp, 2) if tp else None,
        "strategy_id": "ema_crossover"
    }
