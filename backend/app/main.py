"""The FastAPI application factory — tier 3's front door (Plan §12).

Routers register per domain; lifespan wires the event bus to the loop and
creates tables in dev (production uses the migration runner)."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .api import alerts_router, auth_router, copier_logs_router, copiers_router, monitor_router
from .core.config import get_settings
from .core.db import init_db
from .core.events import get_bus

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")


@asynccontextmanager
async def lifespan(app: FastAPI):
    import asyncio

    get_bus().bind_loop(asyncio.get_running_loop())
    init_db()  # dev/tests; production runs migrations
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)

    # dev only: the terminal runs same-origin in production (D43's Caddy proxy)
    app.add_middleware(
        CORSMiddleware, allow_origins=["http://localhost:3000"],
        allow_methods=["*"], allow_headers=["*"],
    )

    app.include_router(auth_router)
    app.include_router(copiers_router)
    app.include_router(copier_logs_router)
    app.include_router(alerts_router)
    app.include_router(monitor_router)

    @app.get("/api/health")
    def health() -> dict:
        from .core.hotstore import get_hotstore

        return {"status": "ok", "hot_store": get_hotstore().ping()}

    return app


app = create_app()
