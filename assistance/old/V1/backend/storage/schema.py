from pathlib import Path

BASE_DIR = Path(__file__).parent.parent.parent / "database"

RAW = BASE_DIR / "raw"
PROCESSED = BASE_DIR / "processed"
FEATURES = BASE_DIR / "features"
SIGNALS = BASE_DIR / "signals"
TRADES = BASE_DIR / "trades"
CACHE = BASE_DIR / "cache/live"
ANALYTICS = BASE_DIR / "analytics"
BACKTESTS = BASE_DIR / "backtests"
METADATA = BASE_DIR / "metadata"
LOGS = BASE_DIR / "logs"
NEWS = BASE_DIR / "news"

ASSET_CLASSES = {
    "forex": RAW / "parquet/forex",
    "crypto": RAW / "parquet/crypto",
    "stocks": RAW / "parquet/stocks",
    "indices": RAW / "parquet/indices",
    "energies": RAW / "parquet/energies",
}

def ensure_dirs():
    for p in [RAW, PROCESSED, FEATURES, SIGNALS, TRADES, CACHE, ANALYTICS, BACKTESTS, METADATA, LOGS, NEWS]:
        p.mkdir(parents=True, exist_ok=True)
    for p in ASSET_CLASSES.values():
        p.mkdir(parents=True, exist_ok=True)

def asset_class_for(symbol: str) -> str:
    crypto = {"BTC", "ETH", "SOL", "XRP", "ADA", "DOGE", "DOT", "LINK", "UNI", "MATIC", "BONK", "PEPE", "WIF", "FLOKI"}
    forex = {"EUR", "GBP", "JPY", "AUD", "CAD", "CHF", "NZD"}
    metals = {"XAU", "XAG", "XPT", "XPD"}
    indices = {"SPX", "NSX", "DJI", "FTSE", "DAX", "NKY", "HSI"}
    energies = {"CL", "NG", "HO", "RB"}
    base = symbol[:3].upper()
    if base in crypto: return "crypto"
    if base in metals: return "forex"
    if base in forex: return "forex"
    if base in indices: return "indices"
    if base in energies: return "energies"
    return "stocks"

def parquet_path(symbol: str, timeframe: str) -> Path:
    ac = asset_class_for(symbol)
    return ASSET_CLASSES[ac] / f"{symbol}_{timeframe}.parquet"
