"""The FastAPI application factory — tier 3's front door (Plan §12).

Routers register per domain; lifespan wires the event bus to the loop,
creates tables in dev (production uses the migration runner), and starts
§24.2's reconciliation heartbeat."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .api import (alerts_router, analysis_router, auth_router, bots_router,
                  community_router, copier_logs_router, copiers_router, fleet_router,
                  hardening_router, library_router, market_router, monitor_router,
                  practice_router, replay_router, social_router, strategies_router,
                  trading_router)
from .core.config import get_settings
from .core.db import init_db
from .core.events import get_bus

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")


@asynccontextmanager
async def lifespan(app: FastAPI):
    import asyncio

    get_bus().bind_loop(asyncio.get_running_loop())
    init_db()  # dev/tests; production runs migrations

    # D16's bridge: the hub needs the loop to send commands from the relay's
    # sync threads onto the terminal sockets
    from .bridge.hub import get_bridge_hub

    get_bridge_hub().bind_loop(asyncio.get_running_loop())

    # §24.2's heartbeat: the reconciliation cycle, 60 s by default. Fail-soft
    # daemon — a cycle that raises is logged and the next heartbeat retries.
    settings = get_settings()
    from .core.db import SessionLocal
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
            pass

    loop = ReconciliationLoop(ReconciliationEngine(get_runtime()), SessionLocal,
                              interval_s=getattr(settings, "reconciliation_interval_s", 60.0))
    if getattr(settings, "reconciliation_enabled", True):
        loop.start()
    app.state.reconciliation_loop = loop

    # §49.3's copy heartbeat: the leader-diff cycle, 2 s by default — a
    # leader fill propagates on the next tick at the latest. All engine
    # state is table state, so a restart costs at most one cycle.
    from .engines.copying import CopyEngine, CopyLoop

    copy_loop = CopyLoop(CopyEngine(get_runtime()), SessionLocal,
                         interval_s=getattr(settings, "copy_interval_s", 2.0))
    if getattr(settings, "copy_engine_enabled", True):
        copy_loop.start()
    app.state.copy_loop = copy_loop

    # §14: the bot pool — the normal lane and the HFT lane
    from .engines.bots import BotPool, BotPoolLoop

    pool_loop = BotPoolLoop(BotPool(get_runtime()), SessionLocal,
                            normal_s=getattr(settings, "bot_pool_interval_s", 5.0))
    if getattr(settings, "bot_pool_enabled", True):
        pool_loop.start()
    app.state.bot_pool_loop = pool_loop

    # §50's feeds: who calls ingest_raw. The demo ring runs by default
    # (paper-first, §35.1); the MT5 bridge and a venue WebSocket feed
    # are named by FEEDS and configured by FEED_WS_* (docs/feeds.md).
    from .core.hotstore import get_hotstore
    from .data.pipeline import IngestionPipeline
    from .feeds import start_feeds, get_feed_registry
    from .models.market import Instrument

    feed_db = SessionLocal()
    feed_pipeline = IngestionPipeline(
        feed_db, get_hotstore(),
        getattr(settings, "archive_root", "data"))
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
    get_feed_registry().stop()
    feed_db.close()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)

    # The API is its own service: any consumer may bind to it (the OpenAPI
    # surface at /docs is the bridge). Origins are an environment decision
    # (CORS_ORIGINS, comma-separated) — same-origin in production rides
    # D43's Caddy edge, so the default only opens the local dev ports.
    import os

    origins = [o.strip() for o in
               os.environ.get("CORS_ORIGINS",
                              "http://localhost:3000,http://127.0.0.1:3000").split(",")
               if o.strip()]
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
        from .core.hotstore import get_hotstore

        return {"status": "ok", "hot_store": get_hotstore().ping()}

    return app


app = create_app()
