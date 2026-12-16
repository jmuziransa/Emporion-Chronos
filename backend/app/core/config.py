"""Settings — pydantic-settings, env-prefixed EMPORION_.

Production (docker compose) points at Postgres and Redis; the test harness
defaults to SQLite and fakeredis (decision B3). The sidecar is localhost-only
by rule (Plan §12): the URL is not configurable away from localhost except in
explicitly-labeled e2e tests.
"""

from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="EMPORION_", env_file=".env", extra="ignore")

    # --- identity
    app_name: str = "Emporion Chronos"
    secret_key: str = "dev-secret-change-me"  # production: env-injected
    access_token_minutes: int = 60 * 24

    # --- the record (Plan §12.2: Postgres is the source of record)
    # default: sqlite for dev/tests; compose sets EMPORION_DATABASE_URL to Postgres
    database_url: str = "sqlite:///./emporion.db"

    # --- the hot store (Redis in prod; fakeredis when url is unset — B3)
    redis_url: str = ""

    # --- the sidecar (localhost-only by rule)
    sidecar_url: str = "http://127.0.0.1:7777"

    # --- the world monitor (monitor compose profile, §16.3)
    monitor_base_url: str = "http://127.0.0.1:3080"
    monitor_cache_seconds: int = 300  # 5 minutes, matching the relay seed cadence

    # --- alerts (§57)
    alert_critical_budget_ms: int = 2_000        # event -> first delivery attempt
    alert_escalation_after_s: int = 300          # 5 min unacknowledged
    alert_escalation_all_after_s: int = 900     # 15 min -> all channels
    alert_repeat_period_s: int = 1_800           # 30 min repeats

    # --- copy engine (§49)
    copy_fanout_budget_ms: int = 300             # leader fill -> last follower intent
    copy_halt_after_heartbeats: int = 3
    deferred_max_attempts: int = 2               # §8.3: retried once, then logged

    # --- reconciliation (§24.2)
    reconcile_interval_s: int = 60
    reconcile_pass_budget_s: int = 30

    # --- venue defaults (§44.2): read-only until attestations say otherwise
    venue_default_readonly: bool = True


@lru_cache
def get_settings() -> Settings:
    return Settings()
