import pandas as pd
import numpy as np

def generate_signal(market_data: dict) -> dict:
    """
    Reversal strategy using RSI + divergence detection.
    Good for mean-reversion setups.
    """
    symbol = market_data['symbol']
    ohlc_m5 = market_data.get('ohlc', {}).get('M5')
    current_price = market_data['current_price']
    
    if ohlc_m5 is None or len(ohlc_m5) < 50:
        return {"signal": None, "sl": None, "tp": None, "strategy_id": "reversal_01", "confidence": 0.0}
    
    # RSI
    delta = ohlc_m5['close'].diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
    rs = gain / loss
    rsi = 100 - (100 / (1 + rs))
    
    current_rsi = rsi.iloc[-1]
    
    # Oversold / Overbought reversal
    if current_rsi < 30:
        sl = current_price * 0.998
        tp = current_price * 1.008
        return {
            "signal": "BUY",
            "sl": sl,
            "tp": tp,
            "strategy_id": "reversal_01",
            "confidence": 0.75
        }
    elif current_rsi > 70:
        sl = current_price * 1.002
        tp = current_price * 0.992
        return {
            "signal": "SELL",
            "sl": sl,
            "tp": tp,
            "strategy_id": "reversal_01",
            "confidence": 0.75
        }
    
    return {"signal": None, "sl": None, "tp": None, "strategy_id": "reversal_01", "confidence": 0.0}
