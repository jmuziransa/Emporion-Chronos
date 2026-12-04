import pandas as pd
import numpy as np
import pandas_ta as ta

def generate_signal(market_data: dict) -> dict:
    """
    Trend following strategy using EMA crossover on higher timeframe.
    """
    symbol = market_data['symbol']
    ohlc_h1 = market_data.get('ohlc', {}).get('H1')
    current_price = market_data['current_price']
    
    if ohlc_h1 is None or len(ohlc_h1) < 50:
        return {"signal": None, "sl": None, "tp": None, "strategy_id": "trend_01", "confidence": 0.0}
    
    # EMA crossover
    ohlc_h1['ema_fast'] = ta.ema(ohlc_h1['close'], length=9)
    ohlc_h1['ema_slow'] = ta.ema(ohlc_h1['close'], length=21)
    
    if ohlc_h1['ema_fast'].iloc[-1] > ohlc_h1['ema_slow'].iloc[-1] and \
       ohlc_h1['ema_fast'].iloc[-2] <= ohlc_h1['ema_slow'].iloc[-2]:
        sl = current_price * 0.995
        tp = current_price * 1.015
        return {
            "signal": "BUY",
            "sl": sl,
            "tp": tp,
            "strategy_id": "trend_01",
            "confidence": 0.85
        }
    elif ohlc_h1['ema_fast'].iloc[-1] < ohlc_h1['ema_slow'].iloc[-1] and \
         ohlc_h1['ema_fast'].iloc[-2] >= ohlc_h1['ema_slow'].iloc[-2]:
        sl = current_price * 1.005
        tp = current_price * 0.985
        return {
            "signal": "SELL",
            "sl": sl,
            "tp": tp,
            "strategy_id": "trend_01",
            "confidence": 0.85
        }
    
    return {"signal": None, "sl": None, "tp": None, "strategy_id": "trend_01", "confidence": 0.0}
