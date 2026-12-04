import time
from engines.monitor import Monitor
from engines.strategy import get_signal
from engines.risk_engine import evaluate_risk
from engines.decision_engine import DecisionEngine
from engines.execution_engine import ExecutionEngine

SYMBOL = "XAUUSDz"


class TradingBot:
    def __init__(self, symbol: str):
        self.symbol = symbol
        self.monitor = Monitor(symbol)
        self.decision_engine = DecisionEngine()
        self.execution_engine = ExecutionEngine(symbol)
        self.running = True

    def run(self):
        while self.running:
            try:
                tick = self.monitor.get_tick()

                if tick is None:
                    time.sleep(1)
                    continue

                signal = get_signal(tick)

                if not signal or "signal" not in signal:
                    time.sleep(1)
                    continue

                risk = evaluate_risk(signal, tick)

                now = time.time()

                # ---- RISK CHECK ----
                if not risk.get("approved", False):
                    print(f"[RISK] Rejected | confidence={risk.get('confidence')}")
                    time.sleep(1)
                    continue

                # ---- DECISION CHECK ----
                decision = self.decision_engine.can_execute(self.symbol, now)

                if not decision.get("execute", False):
                    print(f"[DECISION] Blocked | {decision.get('reason', '')}")
                    time.sleep(1)
                    continue

                # ---- EXECUTION ----
                result = self.execution_engine.execute_trade(
                    signal["signal"],
                    risk["final_sl"],
                    risk["final_tp"]
                )

                print(f"[EXECUTION] {result}")

                self.decision_engine.register_trade(self.symbol, now)

            except Exception as e:
                print(f"[ERROR] {str(e)}")

            time.sleep(1)

    def shutdown(self):
        self.running = False
        self.monitor.shutdown()


if __name__ == "__main__":
    bot = TradingBot(SYMBOL)

    try:
        bot.run()
    except KeyboardInterrupt:
        bot.shutdown()
        print("Shutdown complete.")