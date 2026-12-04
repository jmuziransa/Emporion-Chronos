"""Application settings (env-driven, EMPORION_ prefix)."""
from __future__ import annotations

import os
import secrets
from pathlib import Path

from pydantic_settings import BaseSettings

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    # --- core ---
    app_name: str = "Emporion-Chronos API"
    version: str = "1.0.0"
    db_path: str = str(BASE_DIR / "emporion.db")
    seed_demo: bool = True  # seed demo user/accounts/copier on fresh DB (set 0 to disable)

    # --- auth ---
    jwt_secret: str = ""  # generated & persisted for dev when empty
    jwt_ttl_min: int = 15
    refresh_ttl_days: int = 7
    encryption_key: str = ""  # Fernet key; generated & persisted for dev when empty

    # --- engine ---
    engine_interval_sec: float = 2.0
    engine_enabled: bool = True
    strategy_interval_sec: float = 10.0
    monitor_interval_sec: float = 15.0
    data_interval_sec: float = 60.0
    automation_interval_sec: float = 30.0
    lab_interval_sec: float = 30.0

    # --- worldmonitor integration (monitoring section + market data) ---
    monitor_api_url: str = ""          # e.g. http://localhost:3000 (worldmonitor server)
    monitor_embed_url: str = ""        # e.g. http://localhost:3000/embed?panel=map&theme=dark

    # --- market quotes ---
    market_cache_sec: float = 60.0     # server-side quote cache TTL

    # --- brokers ---
    mt5_base_url: str = "http://localhost:8888"  # mt5-httpapi nginx endpoint
    tradelocker_base_url: str = "https://api.tradelocker.com"
    matchtrader_base_url: str = "https://api.match-trader.com"

    # --- CORS (frontend dev servers) ---
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    # --- v3: Chronos Bridge (MetaTrader 4 / 5, own implementation) ---
    bridge_token: str = ""          # shared secret EA <-> backend (empty = dev/localhost)
    bridge_poll_ms: int = 250
    bridge_ack_timeout_sec: float = 10.0

    # --- v3: strategy lab ---
    lab_paper_capital: float = 100000.0
    lab_sandbox_timeout_sec: int = 2

    # --- v3: AI agents ---
    ai_llm_endpoint: str = ""       # optional LLM hook; heuristics used when empty

    # --- v3: notifications (zeroed during beta — placeholders only) ---
    notifications_smtp_host: str = ""
    notifications_smtp_port: int = 587
    notifications_smtp_user: str = ""
    notifications_smtp_pass: str = ""
    notifications_email_from: str = ""
    notifications_telegram_token: str = ""
    notifications_telegram_chat_id: str = ""
    notifications_discord_webhook: str = ""

    # --- v3: optional sidecar services ---
    openbb_url: str = ""            # OpenBB Platform API base URL
    hummingbot_url: str = ""        # hummingbot instance API
    lean_cli_path: str = "lean"     # QuantConnect Lean CLI binary
    freqtrade_bin: str = "freqtrade"
    jesse_bin: str = "jesse"

    class Config:
        env_prefix = "EMPORION_"
        env_file = str(BASE_DIR / ".env")

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


def _ensure_dev_secret(path: Path, label: str) -> str:
    """Dev convenience: persist a generated secret so restarts keep sessions valid.
    Production MUST set the env var instead."""
    if path.exists():
        return path.read_text().strip()
    val = secrets.token_urlsafe(48)
    path.write_text(val)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    return val


settings = Settings()

_secrets_dir = BASE_DIR / ".secrets"
_secrets_dir.mkdir(exist_ok=True)
if not settings.jwt_secret:
    settings.jwt_secret = _ensure_dev_secret(_secrets_dir / "jwt_secret.txt", "jwt")
if not settings.encryption_key:
    settings.encryption_key = _ensure_dev_secret(_secrets_dir / "encryption_key.txt", "fernet")
