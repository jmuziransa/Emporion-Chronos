import json
import time
import os
from datetime import datetime

from monitor import Monitor
from strategy_loader import StrategyLoader
from risk_engine import RiskEngine
from decision_engine import DecisionEngine
from execution_engine import ExecutionEngine
from logger import BotLogger

def load_config():
    with open('config.json', 'r') as f:
        return json.load(f)

def main():
    config = load_config()
    
    # Initialize components
    monitor = Monitor(config)
    if not monitor.connect():
        print("❌ Failed to connect to MT5")
        return
    
    strategy_loader = StrategyLoader(config)
    risk_engine = RiskEngine(config)
    decision_engine = DecisionEngine(config)
    execution_engine = ExecutionEngine(config, monitor)
    trade_logger = BotLogger()
    
    print("🚀 MT5 Trading Bot Started - 24/7 Operation")
    print(f"Active strategies: {strategy_loader.get_active_strategies()}")
    print("📡 Monitoring market data and running strategies...")
    print("🌐 Web Dashboard available at http://localhost:8000")
    
    cycle_count = 0
    
    while True:  # 24/7 main loop
        cycle_start = time.time()
        
        # Check trading hours
        now = datetime.now().strftime("%H:%M")
        trading_hours = config.get('trading_hours', {})
        if not (trading_hours.get('start', '00:00') <= now <= trading_hours.get('end', '23:59')):
            time.sleep(60)
            continue
        
        for symbol in config.get('symbols', []):
            try:
                # 1. MONITOR LAYER
                market_data = monitor.get_market_data(symbol)
                if not market_data or not market_data.get('current_price'):
                    continue
                
                # 2. STRATEGY LAYER
                signals = strategy_loader.run_strategies(market_data)
                
                for signal in signals:
                    # Pass strategy custom config to Risk Engine
                    strat_config = signal.get('strategy_config', {})
                    
                    # 3. RISK ENGINE (Gymson) - Intelligent adjustments
                    risk_result = risk_engine.evaluate(signal, market_data, strat_config)
                    
                    # 4. DECISION ENGINE
                    decision = decision_engine.should_execute(
                        signal, market_data, risk_result, market_data.get('open_positions', [])
                    )
                    
                    # 5. EXECUTION ENGINE
                    if decision.get('execute', False):
                        execution_result = execution_engine.open_trade(symbol, signal, risk_result)
                        if execution_result:
                            trade_logger.log_trade(symbol, signal, risk_result, decision)
                            print(f"✅ EXECUTED {signal['signal']} | {signal['strategy_id']} | {symbol}")
            
            except Exception as e:
                print(f"Error processing {symbol}: {e}")
        
        cycle_time = time.time() - cycle_start
        cycle_count += 1
        
        if cycle_count % 30 == 0:
            print(f"✅ Cycle {cycle_count} | Last cycle: {cycle_time:.3f}s | Time: {datetime.now().strftime('%H:%M:%S')}")
        
        # Target ~1 second cycle
        sleep_time = max(0.05, 1.0 - cycle_time)
        time.sleep(sleep_time)

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n🛑 Bot stopped by user")
    except Exception as e:
        print(f"💥 Critical error: {e}")
