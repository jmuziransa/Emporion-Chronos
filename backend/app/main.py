"""The FastAPI application factory — tier 3's front door (Plan §12).

Routers register per domain; the lifespan:

1. checks the signing key (`assert_secret_strength`) — before anything else
   can accept a token;
2. creates/updates tables (dev; production runs the migration runner);
3. **bootstraps the core records** — venues and instruments — so a fresh
   database is a working platform, not a login page over an empty terminal
   (`core/bootstrap.py`; this was the difference between "it runs" and "it
   works" and nothing did it);
4. starts the loops: reconciliation (§24.2), the copy heartbeat (§49.3), the
   bot pool (§14), the alert escalation ladder (§26.2), the price-rule scanner
   (§35.8), and the streaming feeds (§50).

Every loop opens its own session per tick (`core.db.session_scope`), so one
slow cycle cannot poison another's transaction — the failure mode behind the
`database is locked` / `PendingRollbackError` reports. Every interval and
enable flag is a declared setting; nothing is read with a `getattr` default
that silently ignores the environment (`tests/test_config.py` guards this).
"""

from __future__ import annotations

import asyncio
import logging
import os
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session

from .api import (alerts_router, analysis_router, auth_router, bots_router,
                  community_router, copier_logs_router, copiers_router, fleet_router,
                  hardening_router, library_router, market_router, monitor_router,
                  practice_router, replay_router, social_router, strategies_router,
                  trading_router)
from .api.deps import require_operator
from .core.config import get_settings
from .core.db import get_db, init_db
from .core.events import get_bus

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()

    from .core.security import assert_secret_strength

    assert_secret_strength()   # refuse a guessable key when the deployment says so

    get_bus().bind_loop(asyncio.get_running_loop())
    init_db()

    # D16's bridge: the hub needs the loop to send commands from the relay's
    # sync threads onto the terminal sockets
    from .bridge.hub import get_bridge_hub

    get_bridge_hub().bind_loop(asyncio.get_running_loop())

    from .core.db import SessionLocal

    # §50.7/§44.2: the venues and the core instruments exist before anything
    # asks for them. Idempotent, additive, safe on every boot.
    if settings.bootstrap_core_records:
        from .core.bootstrap import ensure_core_records

        with SessionLocal() as boot_db:
            ensure_core_records(boot_db,
                                seed_demo_user=settings.bootstrap_demo_user,
                                demo_password=settings.bootstrap_demo_user_password)

    from .engines.reconciliation import ReconciliationEngine, ReconciliationLoop
    from .runtime import get_runtime

    # §21: in production the bus also bridges onto Redis pub/sub (the same
    # API, so nothing downstream notices). With fakeredis (dev/tests) the
    # bridge is pointless load — it wires only for a real Redis URL.
    if settings.redis_url:
        try:
            import redis as _redis

            get_bus().bridge_to_redis(
                _redis.Redis.from_url(settings.redis_url, decode_responses=True))
        except Exception:  # pragma: no cover - Redis down: local delivery holds
            logger.warning("Redis bus bridge unavailable; local delivery only")

    loop = ReconciliationLoop(ReconciliationEngine(get_runtime()), SessionLocal,
                              interval_s=settings.reconcile_interval_s)
    if settings.reconciliation_enabled:
        loop.start()
    app.state.reconciliation_loop = loop

    # §49.3's copy heartbeat: the leader-diff cycle, 2 s by default — a
    # leader fill propagates on the next tick at the latest. All engine
    # state is table state, so a restart costs at most one cycle.
    from .engines.copying import CopyEngine, CopyLoop

    copy_loop = CopyLoop(CopyEngine(get_runtime()), SessionLocal,
                         interval_s=settings.copy_interval_s)
    if settings.copy_engine_enabled:
        copy_loop.start()
    app.state.copy_loop = copy_loop

    # §14: the bot pool — the normal lane and the HFT lane
    from .engines.bots import BotPool, BotPoolLoop

    pool_loop = BotPoolLoop(BotPool(get_runtime()), SessionLocal,
                            normal_s=settings.bot_pool_interval_s)
    if settings.bot_pool_enabled:
        pool_loop.start()
    app.state.bot_pool_loop = pool_loop

    # §26.2 + §35.8: the alert ladder and the price-rule scanner. Both existed
    # as code that only tests called; these loops are what make them real.
    from .core.hotstore import get_hotstore
    from .engines.alerts import AlertLoop, PriceAlertLoop, get_alert_engine

    alert_loop = AlertLoop(get_alert_engine(), SessionLocal,
                           interval_s=settings.alert_escalation_interval_s)
    price_loop = PriceAlertLoop(SessionLocal, get_hotstore(),
                                interval_s=settings.alert_evaluator_interval_s)
    if settings.alerts_enabled:
        alert_loop.start()
        price_loop.start()
    app.state.alert_loop = alert_loop
    app.state.price_alert_loop = price_loop

    # §50's feeds: who calls ingest_raw. The demo ring runs by default
    # (paper-first, §35.1); the MT5 bridge and a venue WebSocket feed
    # are named by FEEDS and configured by FEED_WS_* (docs/feeds.md).
    from .data.pipeline import IngestionPipeline
    from .feeds import get_feed_registry, start_feeds
    from .models.market import Instrument

    archive_root = settings.archive_root
    os.makedirs(archive_root, exist_ok=True)
    feed_pipeline = IngestionPipeline(SessionLocal, get_hotstore(), archive_root,
                                      on_tick=get_runtime().work_paper_orders)
    with SessionLocal() as probe_db:
        feed_symbols = [row.symbol for row in
                        probe_db.query(Instrument).limit(64).all()]
    start_feeds(feed_pipeline, feed_symbols or ["EURUSD", "GBPUSD", "XAUUSD"])
    app.state.feed_pipeline = feed_pipeline
    app.state.feed_registry = get_feed_registry()
    yield
    loop.stop()
    copy_loop.stop()
    pool_loop.stop()
    alert_loop.stop()
    price_loop.stop()
    get_feed_registry().stop()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)

    # The API is its own service: any consumer may bind to it (the OpenAPI
    # surface at /docs is the bridge). Origins are an environment decision
    # (CORS_ORIGINS, comma-separated) — same-origin in production rides
    # D43's Caddy edge, so the default only opens the local dev ports.
    origins = settings.cors_origin_list
    app.add_middleware(
        CORSMiddleware, allow_origins=origins,
        allow_methods=["*"], allow_headers=["*"],
    )

    app.include_router(auth_router)
    app.include_router(copiers_router)
    app.include_router(copier_logs_router)
    app.include_router(alerts_router)
    app.include_router(monitor_router)
    app.include_router(trading_router)
    app.include_router(fleet_router)
    app.include_router(market_router)
    app.include_router(bots_router)
    app.include_router(hardening_router)
    app.include_router(community_router)
    app.include_router(replay_router)
    app.include_router(practice_router)
    app.include_router(analysis_router)
    app.include_router(social_router)
    app.include_router(library_router)
    app.include_router(strategies_router)

    @app.get("/api/health")
    def health() -> dict:
        """Liveness plus the two facts a fresh install gets wrong silently.

        A deployment with no venues or no instruments *looks* healthy: the
        process is up, `/docs` renders, and the terminal shows an empty
        ticket. `core` mirrors them here so a compose healthcheck, a CI job,
        or a human with `curl` can tell "running" from "usable".
        """
        from sqlalchemy import func, select

        from .core.config import get_settings as _settings
        from .core.db import SessionLocal
        from .core.hotstore import get_hotstore
        from .models.market import Instrument
        from .models.trading import Venue

        settings = _settings()
        core = {"bootstrap": settings.bootstrap_core_records}
        try:
            with SessionLocal() as db:
                core["venues"] = db.scalar(select(func.count()).select_from(Venue))
                core["instruments"] = db.scalar(
                    select(func.count()).select_from(Instrument))
        except Exception as exc:      # a health probe never 500s on its own probe
            core["error"] = str(exc)[:200]
        usable = bool(core.get("venues")) and bool(core.get("instruments"))
        return {"status": "ok" if usable else "degraded",
                "hot_store": get_hotstore().ping(),
                "core": core, "version": app.version}

    @app.get("/api/audit/verify")
    def audit_verify(user=Depends(require_operator),
                     db: Session = Depends(get_db)) -> dict:
        """§23.4: walk the hash chain and report what broke, if anything.

        Verification existed as a function only the tests called, and §23.4's
        daily off-host anchoring had no producer at all. An operator can now
        ask the question the chain was built to answer, and the response is
        the anchor a backup job records.
        """
        from .engines.relay.audit import head_anchor, verify_chain

        return {**verify_chain(db), **head_anchor(db)}

    return app


app = create_app()
