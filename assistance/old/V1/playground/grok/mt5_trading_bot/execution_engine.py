import MetaTrader5 as mt5
from datetime import datetime

class ExecutionEngine:
    def __init__(self, config, monitor=None):
        self.config = config
        self.monitor = monitor
    
    def open_trade(self, symbol, signal, risk_result):
        """Execute trade"""
        action = mt5.ORDER_TYPE_BUY if signal['signal'] == 'BUY' else mt5.ORDER_TYPE_SELL
        price = mt5.symbol_info_tick(symbol).ask if signal['signal'] == 'BUY' else mt5.symbol_info_tick(symbol).bid
        
        lot_size = self.config.get('lot_size', 0.01)
        
        request = {
            "action": mt5.TRADE_ACTION_DEAL,
            "symbol": symbol,
            "volume": lot_size,
            "type": action,
            "price": price,
            "sl": risk_result['final_sl'],
            "tp": risk_result['final_tp'],
            "deviation": 20,
            "magic": 123456,
            "comment": signal['strategy_id'],
            "type_time": mt5.ORDER_TIME_GTC,
            "type_filling": mt5.ORDER_FILLING_IOC,
        }
        
        result = mt5.order_send(request)
        if result and result.retcode == mt5.TRADE_RETCODE_DONE:
            print(f"Opened {signal['signal']} on {symbol} | Strategy: {signal['strategy_id']}")
            return result
        else:
            print(f"Order failed: {result.comment if result else 'Unknown'}")
            return None
    
    def close_trade(self, position):
        """Close specific position"""
        # Implementation for closing
        pass
    
    def modify_sl_tp(self, position, new_sl, new_tp):
        """Modify existing trade"""
        # Implementation
        pass
