"""Settings — pydantic-settings, env-prefixed EMPORION_.

Production (docker compose) points at Postgres and Redis; the test harness
defaults to SQLite and fakeredis (decision B3). The sidecar is localhost-only
by rule (Plan §12): the URL is not configurable away from localhost except
in explicitly-labeled e2e tests.

**Every setting the runtime reads is declared here.** A `getattr(settings,
"some_name", default)` call is how a knob silently stops existing: the
name drifts from the field and the environment variable is accepted,
never applied. `tests/test_config.py::test_every_getattr_setting_exists`
guards that contract — if a module reads a setting, it is a field below.
"""

from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


# The origins a local dev browser uses: the Next dev server on its default
# port, and the compose frontend. Anything else is an explicit decision.
DEV_CORS_ORIGINS = ("http://localhost:3000,http://127.0.0.1:3000,"
                    "http://localhost:3100,http://127.0.0.1:3100")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="EMPORION_", env_file=".env", extra="ignore")

    # --- identity
    app_name: str = "Emporion Chronos"
    secret_key: str = "dev-secret-change-me"  # production: env-injected
    access_token_minutes: int = 60 * 24
    require_strong_secret: bool = False       # production compose sets this True
    allow_first_user_operator: bool = True    # self-hosted bootstrap: first signup owns the box

    # --- the record (Plan §12.2: Postgres is the source of record)
    # default: sqlite for dev/tests; compose sets EMPORION_DATABASE_URL to Postgres
    database_url: str = "sqlite:///./emporion.db"
    sqlite_busy_timeout_ms: int = 5_000

    # --- the bootstrap (a fresh install must be usable, not just running)
    bootstrap_core_records: bool = True       # venues + core instruments at startup
    bootstrap_demo_user: bool = False         # seed demo@emporion.local (dev boxes only)
    bootstrap_demo_user_password: str = "demo-password-1"

    # --- the hot store (Redis in prod; fakeredis when url is unset — B3)
    redis_url: str = ""

    # --- credential-surface throttling (§21, §29): N failed attempts per
    # window per address+client, then rail `rate_limit`. One process's window;
    # a multi-worker deployment moves it to Redis (docs/security.md §9).
    auth_rate_limit_enabled: bool = True
    auth_rate_limit_attempts: int = 10
    auth_rate_limit_window_s: int = 300

    # --- the browser (CORS): origins allowed to call the API directly.
    # Same-origin through the edge (D43) needs none of this; a frontend on a
    # different origin does. Comma-separated; empty means the local dev ports.
    cors_origins: str = ""

    # --- the sidecar (localhost-only by rule)
    sidecar_url: str = "http://127.0.0.1:7777"
    sidecar_timeout_s: float = 30.0

    # --- the world monitor (monitor compose profile, §16.3)
    monitor_base_url: str = "http://127.0.0.1:3080"
    monitor_cache_seconds: int = 300  # 5 minutes, matching the relay seed cadence

    # --- alerts (§57)
    alert_critical_budget_ms: int = 2_000        # event -> first delivery attempt
    alert_escalation_after_s: int = 300          # 5 min unacknowledged
    alert_escalation_all_after_s: int = 900     # 15 min -> all channels
    alert_repeat_period_s: int = 1_800           # 30 min repeats
    alert_escalation_interval_s: float = 30.0    # the escalation scheduler's tick
    alert_evaluator_interval_s: float = 5.0      # the price/drawing rule scanner's tick
    alerts_enabled: bool = True
    # SMTP is the only outbound channel that exists; unconfigured means the
    # ledger records "channel not configured" — never a fake success.
    alert_smtp_host: str = ""
    alert_smtp_port: int = 587
    alert_smtp_user: str = ""
    alert_smtp_password: str = ""
    alert_email_from: str = "alerts@localhost"

    # --- copy engine (§49)
    copy_fanout_budget_ms: int = 300             # leader fill -> last follower intent
    copy_halt_after_heartbeats: int = 3
    deferred_max_attempts: int = 2               # §8.3: retried once, then logged
    copy_interval_s: float = 2.0
    copy_engine_enabled: bool = True

    # --- reconciliation (§24.2)
    reconcile_interval_s: float = 60.0
    reconcile_pass_budget_s: int = 30
    reconciliation_enabled: bool = True

    # --- bots (§14)
    bot_pool_interval_s: float = 5.0
    bot_pool_enabled: bool = True

    # --- the data plane (§50)
    archive_root: str = "data"                   # compose pins /data/parquet (a volume)

    # --- the live-trading ceremony (§23.3)
    # 24 hours in production; tests set 0 so the cooling path is still
    # exercised, just not slept through.
    live_ceremony_cooling_s: int = 24 * 60 * 60
    live_authorization_valid_days: int = 180     # §23.3: authorization decays
    live_ceremony_enabled: bool = True

    # --- venue defaults (§44.2): read-only until attestations say otherwise
    venue_default_readonly: bool = True

    @property
    def cors_origin_list(self) -> list[str]:
        """The parsed `CORS_ORIGINS` list, with the local dev ports as the
        default. Same-origin through the edge (D43) needs none of this; a
        frontend on another origin sets the variable."""
        raw = self.cors_origins or DEV_CORS_ORIGINS
        return [origin.strip() for origin in raw.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


def reset_settings() -> None:
    """Test isolation: the next `get_settings()` reads the environment again."""
    get_settings.cache_clear()
