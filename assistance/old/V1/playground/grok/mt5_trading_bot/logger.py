import json
from datetime import datetime
import os

class BotLogger:
    def __init__(self):
        self.log_dir = 'logs'
        os.makedirs(self.log_dir, exist_ok=True)
        self.trade_log = f"{self.log_dir}/trades_{datetime.now().strftime('%Y%m%d')}.jsonl"
    
    def log_trade(self, symbol, signal, risk_result, decision):
        log_entry = {
            "timestamp": datetime.now().isoformat(),
            "symbol": symbol,
            "signal": signal,
            "risk": risk_result,
            "decision": decision
        }
        with open(self.trade_log, 'a') as f:
            f.write(json.dumps(log_entry) + '\n')
    
    def get_recent_logs(self, limit=50):
        """Get recent log entries for dashboard"""
        logs = []
        try:
            log_files = sorted([f for f in os.listdir(self.log_dir) if f.startswith('trades_')], reverse=True)
            for log_file in log_files[:2]:  # Last 2 days
                with open(f"{self.log_dir}/{log_file}", 'r') as f:
                    for line in list(f)[-limit:]:
                        try:
                            logs.append(json.loads(line))
                        except:
                            pass
        except:
            pass
        return logs[-limit:]

    def get_trade_history(self):
        """Return trade history for UI"""
        trades = []
        try:
            log_files = sorted([f for f in os.listdir(self.log_dir) if f.startswith('trades_')], reverse=True)
            for log_file in log_files:
                with open(f"{self.log_dir}/{log_file}", 'r') as f:
                    for line in f:
                        try:
                            entry = json.loads(line)
                            trades.append({
                                "time": entry.get("timestamp", ""),
                                "symbol": entry.get("symbol", ""),
                                "signal": entry.get("signal", {}).get("signal", ""),
                                "strategy": entry.get("signal", {}).get("strategy_id", ""),
                                "status": "EXECUTED" if entry.get("decision", {}).get("execute") else "REJECTED"
                            })
                        except:
                            pass
        except:
            pass
        return trades[-100:]  # Last 100 trades
