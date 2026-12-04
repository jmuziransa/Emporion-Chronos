import pandas as pd
import numpy as np

def generate_signal(market_data: dict) -> dict:
    """
    Simple scalping strategy based on recent momentum.
    """
    symbol = market_data['symbol']
    ohlc_m5 = market_data.get('ohlc', {}).get('M5')
    current_price = market_data['current_price']
    
    if ohlc_m5 is None or len(ohlc_m5) < 20:
        return {"signal": None, "sl": None, "tp": None, "strategy_id": "scalp_01", "confidence": 0.0}
    
    # Simple momentum
    returns = ohlc_m5['close'].pct_change().dropna()
    momentum = returns.iloc[-5:].mean()
    
    if momentum > 0.0001:
        sl = current_price * 0.999
        tp = current_price * 1.002
        return {
            "signal": "BUY",
            "sl": sl,
            "tp": tp,
            "strategy_id": "scalp_01",
            "confidence": min(0.8, abs(momentum) * 100)
        }
    elif momentum < -0.0001:
        sl = current_price * 1.001
        tp = current_price * 0.998
        return {
            "signal": "SELL",
            "sl": sl,
            "tp": tp,
            "strategy_id": "scalp_01",
            "confidence": min(0.8, abs(momentum) * 100)
        }
    
    return {"signal": None, "sl": None, "tp": None, "strategy_id": "scalp_01", "confidence": 0.0}
