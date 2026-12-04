class OrderValidator:
    @staticmethod
    def validate_price(symbol: str, price: float, bid: float, ask: float, max_slippage_pct: float = 0.5) -> tuple[bool, str]:
        spread_pct = abs(ask - bid) / bid * 100 if bid > 0 else 0
        if spread_pct > max_slippage_pct:
            return False, f"Spread {spread_pct:.2f}% exceeds max {max_slippage_pct}%"
        return True, "ok"

    @staticmethod
    def validate_stop_loss(entry_price: float, stop_loss: float, side: str, min_distance_pct: float = 0.3) -> tuple[bool, str]:
        if side == "buy" and stop_loss >= entry_price:
            return False, "Stop loss must be below entry for buy"
        if side == "sell" and stop_loss <= entry_price:
            return False, "Stop loss must be above entry for sell"
        distance_pct = abs(entry_price - stop_loss) / entry_price * 100
        if distance_pct < min_distance_pct:
            return False, f"Stop loss distance {distance_pct:.2f}% too small"
        return True, "ok"
