import json
from pathlib import Path

BASE_DIR = Path(__file__).parent.parent.parent / "database"
CONFIG_PATH = BASE_DIR / "config" / "system.json"

DEFAULT_CONFIG = {
    "ingestion": {
        "symbols": ["BTCUSD", "ETHUSD", "XAUUSD", "EURUSD", "SPX"],
        "timeframe": "1m",
        "broker": "mt5",
        "interval_seconds": 60,
    },
    "brokers": {
        "mt5": {
            "path": "",
            "login": 0,
            "password": "",
            "server": "",
        },
        "exness_hft": {
            "path": "",
            "login": 0,
            "password": "",
            "server": "Exness-MT5",
        },
        "exness_pe": {
            "path": "",
            "login": 0,
            "password": "",
            "server": "Exness-MT5",
        },
    },
    "execution": {
        "max_drawdown_pct": 10.0,
        "max_position_size": 1.0,
        "daily_loss_limit": 500.0,
        "default_sl_pct": 1.5,
        "default_tp_pct": 3.0,
    },
    "storage": {
        "base_path": "D:/Projects/Trading Bot/database",
        "parquet_compression": "snappy",
    },
}

def load_config() -> dict:
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    if CONFIG_PATH.exists():
        with open(CONFIG_PATH) as f:
            return {**DEFAULT_CONFIG, **json.load(f)}
    save_config(DEFAULT_CONFIG)
    return DEFAULT_CONFIG

def save_config(config: dict):
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(CONFIG_PATH, "w") as f:
        json.dump(config, f, indent=2)
