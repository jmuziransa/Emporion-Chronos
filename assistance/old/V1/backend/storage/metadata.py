import json
from pathlib import Path
from typing import Dict, Optional

METADATA_DIR = Path(__file__).parent.parent.parent / "database" / "metadata"
SYMBOL_MAP_FILE = METADATA_DIR / "symbol_map.json"
ALIAS_FILE = METADATA_DIR / "symbol_alias.json"

DEFAULT_MAP = {
    "mt5": {
        "XAUUSDm": "XAUUSD", "GOLD": "XAUUSD", "XAUUSD.r": "XAUUSD",
        "BTCUSDm": "BTCUSD", "BTCUSDT": "BTCUSD",
        "EURUSDm": "EURUSD", "EURUSD.": "EURUSD",
        "GBPUSDm": "GBPUSD",
        "USDJPYm": "USDJPY",
        "SPXm": "SPX", "US500": "SPX",
    },
    "exness": {
        "XAUUSD": "XAUUSD", "GOLD": "XAUUSD",
        "BTCUSD": "BTCUSD",
        "EURUSD": "EURUSD",
    },
    "binance": {
        "BTCUSDT": "BTCUSD", "ETHUSDT": "ETHUSD", "SOLUSDT": "SOLUSD",
    }
}

DEFAULT_ALIASES = {
    "GOLD": "XAUUSD", "XAU": "XAUUSD", "SPOTGOLD": "XAUUSD",
    "BTC": "BTCUSD", "BITCOIN": "BTCUSD",
    "ETH": "ETHUSD", "ETHER": "ETHUSD",
    "SOL": "SOLUSD",
    "EUR": "EURUSD",
    "GBP": "GBPUSD",
    "JPY": "USDJPY",
    "SPX": "SPX", "S&P": "SPX", "SP500": "SPX",
}

def _ensure_meta():
    METADATA_DIR.mkdir(parents=True, exist_ok=True)
    if not SYMBOL_MAP_FILE.exists():
        with open(SYMBOL_MAP_FILE, "w") as f:
            json.dump(DEFAULT_MAP, f, indent=2)
    if not ALIAS_FILE.exists():
        with open(ALIAS_FILE, "w") as f:
            json.dump(DEFAULT_ALIASES, f, indent=2)

def load_symbol_map() -> Dict[str, Dict[str, str]]:
    _ensure_meta()
    with open(SYMBOL_MAP_FILE) as f:
        return json.load(f)

def load_aliases() -> Dict[str, str]:
    _ensure_meta()
    with open(ALIAS_FILE) as f:
        return json.load(f)

def to_canonical(broker_symbol: str, broker: str = "mt5") -> str:
    mapping = load_symbol_map()
    broker_map = mapping.get(broker, {})
    if broker_symbol in broker_map:
        return broker_map[broker_symbol]
    aliases = load_aliases()
    if broker_symbol in aliases:
        return aliases[broker_symbol]
    return broker_symbol

def save_symbol_map(mapping: Dict[str, Dict[str, str]]):
    _ensure_meta()
    with open(SYMBOL_MAP_FILE, "w") as f:
        json.dump(mapping, f, indent=2)

def save_aliases(aliases: Dict[str, str]):
    _ensure_meta()
    with open(ALIAS_FILE, "w") as f:
        json.dump(aliases, f, indent=2)
