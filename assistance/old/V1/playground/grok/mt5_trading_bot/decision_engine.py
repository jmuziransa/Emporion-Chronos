from datetime import datetime, timedelta
import time

class DecisionEngine:
    def __init__(self, config):
        self.config = config
        self.last_trade_time = {}
        self.active_trades = {}  # symbol -> count
    
    def should_execute(self, signal, market_data, risk_result, open_positions):
        """Final decision gate"""
        if not risk_result.get('approved', False):
            return {"execute": False, "reason": "risk_rejected"}
        
        symbol = market_data['symbol']
        
        # Max trades per symbol
        max_trades = self.config.get('max_trades_per_symbol', 2)
        current_count = len([p for p in open_positions if p['symbol'] == symbol])
        if current_count >= max_trades:
            return {"execute": False, "reason": "max_trades_reached"}
        
        # Cooldown
        now = time.time()
        last_time = self.last_trade_time.get(symbol, 0)
        if now - last_time < 30:  # 30s cooldown
            return {"execute": False, "reason": "cooldown"}
        
        # Duplicate check
        strategy_id = signal.get('strategy_id')
        for pos in open_positions:
            if pos.get('comment') == strategy_id:
                return {"execute": False, "reason": "duplicate_strategy"}
        
        self.last_trade_time[symbol] = now
        return {"execute": True}
