from pathlib import Path
import json

TERMINALS_DIR = Path(__file__).parent / "terminals"

DEFAULT_CONFIG = {
    "hft": {
        "path": str(TERMINALS_DIR / "hft" / "terminal64.exe"),
        "login": 0,
        "password": "",
        "server": "Exness-MT5",
        "timeout": 30000,
    },
    "pe": {
        "path": str(TERMINALS_DIR / "pe" / "terminal64.exe"),
        "login": 0,
        "password": "",
        "server": "Exness-MT5",
        "timeout": 30000,
    },
}

CONFIG_PATH = TERMINALS_DIR.parent / "exness_config.json"

def load_config() -> dict:
    if CONFIG_PATH.exists():
        with open(CONFIG_PATH) as f:
            return json.load(f)
    return DEFAULT_CONFIG

def save_config(config: dict):
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(CONFIG_PATH, "w") as f:
        json.dump(config, f, indent=2)
