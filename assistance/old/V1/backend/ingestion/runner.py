import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from backend.ingestion.live_ingestion import IngestionLoop
from backend.data_engine.recovery import recover_symbol
from backend.storage.parquet import get_latest_timestamp
from backend.storage.metadata import load_symbol_map


def health_check(symbols: list, timeframe: str = "1m", broker: str = "mt5") -> bool:
    print(f"[HEALTH] Checking latest data for {len(symbols)} symbols...")
    needs_recovery = False
    for symbol in symbols:
        latest = get_latest_timestamp(symbol, timeframe, broker)
        if latest is None:
            print(f"[HEALTH] No data found for {symbol} — recovery needed")
            needs_recovery = True
        else:
            gap = (datetime.utcnow() - latest).total_seconds()
            if gap > 120:
                print(f"[HEALTH] {symbol} gap is {gap:.0f}s — recovery needed")
                needs_recovery = True
            else:
                print(f"[HEALTH] {symbol} OK (latest: {latest})")
    return needs_recovery


def run_recovery(symbols: list, timeframe: str = "1m", broker: str = "mt5"):
    print("[RECOVERY] Starting data recovery...")
    for symbol in symbols:
        try:
            result = recover_symbol(symbol, timeframe, broker)
            print(f"[RECOVERY] {result}")
        except Exception as e:
            print(f"[RECOVERY] ERROR {symbol}: {e}")
    print("[RECOVERY] Complete — exiting recovery mode")


def main():
    print("=" * 60)
    print("  MJ TRADER — DATA INGESTION PIPELINE")
    print("=" * 60)

    config = {
        "symbols": ["BTCUSD", "ETHUSD", "XAUUSD", "EURUSD", "SPX"],
        "timeframe": "1m",
        "broker": "mt5",
        "loop_interval": 60,
    }

    symbols = config["symbols"]
    timeframe = config["timeframe"]
    broker = config["broker"]

    # Phase 1: Health check
    if health_check(symbols, timeframe, broker):
        # Phase 2: Recovery (only on startup, NEVER in loop)
        run_recovery(symbols, timeframe, broker)
    else:
        print("[STARTUP] Data is current — skipping recovery")

    # Phase 3: Live ingestion loop
    print("[INGESTION] Starting live data ingestion...")
    loop = IngestionLoop(symbols=symbols, timeframe=timeframe, broker=broker, interval=config["loop_interval"])
    try:
        loop.run()
    except KeyboardInterrupt:
        print("\n[SHUTDOWN] Received interrupt — stopping ingestion")
        loop.stop()
    except Exception as e:
        print(f"[ERROR] Ingestion failed: {e}")
        loop.stop()


if __name__ == "__main__":
    main()
