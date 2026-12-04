import MetaTrader5 as mt5
import pandas as pd
from datetime import datetime
import json
import time

class Monitor:
    def __init__(self, config):
        self.config = config
        self.connected = False
        self.last_data = {}
    
    def connect(self):
        """Connect to MT5"""
        if not mt5.initialize():
            print("MT5 initialize failed")
            return False
        # Login if credentials provided
        account = self.config.get('mt5', {}).get('account')
        if account:
            mt5.login(account, 
                     password=self.config['mt5'].get('password'),
                     server=self.config['mt5'].get('server'))
        self.connected = True
        print("MT5 Connected")
        return True
    
    def get_market_data(self, symbol):
        """Fetch all required market data"""
        if not self.connected:
            return None
        
        data = {
            'symbol': symbol,
            'current_price': None,
            'ohlc': {},
            'open_positions': [],
            'tick': None
        }
        
        # Get current tick
        tick = mt5.symbol_info_tick(symbol)
        if tick:
            data['current_price'] = tick.ask if tick.ask > 0 else tick.bid
            data['tick'] = tick._asdict()
        
        # Get OHLC data
        timeframes = self.config.get('data', {}).get('timeframes', {})
        for tf_name, tf_str in timeframes.items():
            timeframe = getattr(mt5, f'TIMEFRAME_{tf_str}', mt5.TIMEFRAME_M5)
            rates = mt5.copy_rates_from_pos(symbol, timeframe, 0, 200)
            if rates is not None and len(rates) > 0:
                df = pd.DataFrame(rates)
                df['time'] = pd.to_datetime(df['time'], unit='s')
                data['ohlc'][tf_name] = df
        
        # Get open positions
        positions = mt5.positions_get(symbol=symbol)
        if positions:
            data['open_positions'] = [pos._asdict() for pos in positions]
        
        self.last_data[symbol] = data
        return data
