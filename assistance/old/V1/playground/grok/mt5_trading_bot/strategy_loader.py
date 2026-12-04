import importlib
import os

class StrategyLoader:
    def __init__(self, config):
        self.config = config
        self.strategies = {}
        self.load_strategies()
    
    def load_strategies(self):
        """Dynamically load enabled strategies with their custom configs"""
        strategies_config = self.config.get('strategies', [])
        strategies_dir = os.path.dirname(os.path.abspath(__file__)) + '/strategies'
        
        for strat_config in strategies_config:
            if not strat_config.get('enabled', False):
                continue
            
            name = strat_config['name']
            try:
                module_path = f"strategies.{name}"
                module = importlib.import_module(module_path)
                
                if hasattr(module, 'generate_signal'):
                    self.strategies[name] = {
                        'func': module.generate_signal,
                        'config': strat_config.get('custom_config', {}),
                        'weight': strat_config.get('weight', 1.0),
                        'name': name
                    }
                    print(f"✅ Loaded strategy: {name} | Weight: {strat_config.get('weight')}")
                else:
                    print(f"⚠️ Strategy {name} missing generate_signal function")
            except Exception as e:
                print(f"❌ Failed to load {name}: {e}")
    
    def get_active_strategies(self):
        return list(self.strategies.keys())
    
    def run_strategies(self, market_data):
        """Run all loaded strategies and return signals with metadata"""
        signals = []
        for name, strat in self.strategies.items():
            try:
                signal = strat['func'](market_data)
                if signal and signal.get('signal') in ['BUY', 'SELL']:
                    signal['strategy_id'] = name
                    signal['strategy_config'] = strat['config']  # Pass custom config downstream
                    signal['weight'] = strat['weight']
                    signals.append(signal)
            except Exception as e:
                print(f"Strategy {name} error: {e}")
        return signals
