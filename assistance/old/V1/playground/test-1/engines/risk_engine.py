# Risk engine: adjust SL/TP, filter trades, add confidence

def evaluate_risk(signal_dict, tick):
    # Example: widen SL if too tight, extend TP, reject if market too volatile
    sl = signal_dict["sl"]
    tp = signal_dict["tp"]
    approved = True
    confidence = 1.0
    # Dummy volatility check
    spread = abs(tick["ask"] - tick["bid"])
    if spread > 0.005:
        approved = False
        confidence = 0.2
    # Adjust SL/TP if needed
    if abs(tp - sl) < 0.002:
        tp = tp + 0.002 if signal_dict["signal"] == "BUY" else tp - 0.002
        sl = sl - 0.002 if signal_dict["signal"] == "BUY" else sl + 0.002
    return {
        "approved": approved,
        "final_sl": round(sl, 5),
        "final_tp": round(tp, 5),
        "confidence": confidence
    }
