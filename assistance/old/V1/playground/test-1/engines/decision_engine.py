# Decision engine: enforce rules, deduplication, cooldowns

class DecisionEngine:
    def __init__(self):
        self.active_trades = {}
        self.max_trades_per_symbol = 3
        self.cooldown = 10  # seconds
        self.last_trade_time = {}

    def can_execute(self, symbol, now):
        from time import time
        # Max trades per symbol
        if self.active_trades.get(symbol, 0) >= self.max_trades_per_symbol:
            return {"execute": False, "reason": "max trades"}
        # Cooldown
        last_time = self.last_trade_time.get(symbol, 0)
        if now - last_time < self.cooldown:
            return {"execute": False, "reason": "cooldown"}
        return {"execute": True}

    def register_trade(self, symbol, now):
        self.active_trades[symbol] = self.active_trades.get(symbol, 0) + 1
        self.last_trade_time[symbol] = now

    def close_trade(self, symbol):
        if self.active_trades.get(symbol, 0) > 0:
            self.active_trades[symbol] -= 1
