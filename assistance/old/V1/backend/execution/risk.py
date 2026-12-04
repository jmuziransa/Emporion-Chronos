from typing import Optional

class RiskManager:
    def __init__(self, max_drawdown_pct: float = 10.0, max_position_size: float = 1.0, daily_loss_limit: float = 500.0):
        self.max_drawdown_pct = max_drawdown_pct
        self.max_position_size = max_position_size
        self.daily_loss_limit = daily_loss_limit
        self.daily_pnl = 0.0

    def validate(self, symbol: str, volume: float, account_balance: float, open_positions: int) -> tuple[bool, str]:
        if volume > self.max_position_size:
            return False, f"Volume {volume} exceeds max {self.max_position_size}"
        if self.daily_pnl <= -self.daily_loss_limit:
            return False, f"Daily loss limit {self.daily_loss_limit} reached"
        if volume * 100000 > account_balance * 0.1:
            return False, "Position size exceeds 10% of balance"
        return True, "ok"
