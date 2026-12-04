import MetaTrader5 as mt5
import pandas as pd
from datetime import datetime, timedelta
import json

def initialize_mt5():
    """Initialize MT5 with AutoTrading check"""
    print("🔄 Connecting to MetaTrader 5...")

    if not mt5.initialize():
        print("❌ MT5 initialize failed")
        print(mt5.last_error())
        return False

    terminal_info = mt5.terminal_info()
    if terminal_info and not terminal_info.trade_allowed:
        print("⚠️  WARNING: Algo Trading is DISABLED in MT5!")
        print("   → Go to Tools → Options → Expert Advisors → Check 'Allow algorithmic trading'")
        return False

    print("✅ MT5 Connected Successfully | Algo Trading: ENABLED")
    return True

class Backtester:
    def __init__(self, config_path="config.json"):
        self.config = self.load_config(config_path)
    
    def load_config(self, config_path):
        with open(config_path, 'r') as f:
            return json.load(f)
    
    def download_historical_data(self, symbol, timeframe='H1', days=30):
        if not initialize_mt5():
            return None
        
        print(f"📥 Downloading {days} days of {timeframe} data for {symbol}...")
        
        tf_map = {'H1': mt5.TIMEFRAME_H1, 'M5': mt5.TIMEFRAME_M5}
        timeframe_enum = tf_map.get(timeframe, mt5.TIMEFRAME_H1)
        
        end_date = datetime.now()
        start_date = end_date - timedelta(days=days)
        
        rates = mt5.copy_rates_range(symbol, timeframe_enum, start_date, end_date)
        
        if rates is None or len(rates) == 0:
            print(f"⚠️ No data returned for {symbol}")
            return None
        
        df = pd.DataFrame(rates)
        df['time'] = pd.to_datetime(df['time'], unit='s')
        df = df.set_index('time')
        print(f"✅ Downloaded {len(df)} bars for {symbol}")
        return df

    def run(self):
        symbols = self.config.get('symbols', ['XAUUSD', 'EURUSD'])
        print("🚀 Starting Backtester...\n")
        
        for sym in symbols:
            print(f"=== Backtesting {sym} ===")
            data = self.download_historical_data(sym)
            if data is not None:
                print(f"  ✅ Ready for strategy testing ({len(data)} bars)\n")
        
        mt5.shutdown()
        print("🏁 Backtest finished.")

if __name__ == "__main__":
    bt = Backtester()
    bt.run()