"""FastAPI application factory — Emporion-Chronos backend."""
from __future__ import annotations

import asyncio
import contextlib
from collections.abc import AsyncIterator
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import __version__
from .api import ALL_ROUTERS
from .brokers import build_registry
from .config import settings
from .database import Database
from .engines import EngineHub
from .events import EventBus
from .seed import seed_if_fresh

try:  # v3: Chronos Bridge (MetaTrader 5 / MetaTrader 4 terminals poll these)
    from .bridges.server import create_bridge_server
except Exception:  # pragma: no cover — bridge module optional during dev
    create_bridge_server = None


def create_app(*, db_path: str | None = None, start_engine: bool = True,
               seed: bool | None = None) -> FastAPI:
    if db_path:
        settings.db_path = db_path
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)

    # singletons created once at app build (testable: engine started only on startup)
    db = Database(settings.db_path)
    bus = EventBus(db)
    brokers = build_registry()
    engines = EngineHub(db, bus, brokers, settings_obj=settings)
    engine = engines  # app.state.engine keeps the hub (back-compat alias .engine)
    do_seed = seed is None or seed

    @contextlib.asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        bus.bind_loop(asyncio.get_running_loop())
        if do_seed:
            with contextlib.suppress(Exception):
                await seed_if_fresh(db, bus, brokers)
        if start_engine and settings.engine_enabled:
            await engines.start()
        yield
        await engines.stop()
        db.close()

    app = FastAPI(
        title=settings.app_name,
        version=__version__,
        description=(
            "Emporion-Chronos — trading platform: copier, account groups "
            "(follow-the-leader), strategies, smart order routing (TWAP / trailing / "
            "TP ladders), monitoring and market intelligence. MT5 via mt5-httpapi."
        ),
        lifespan=lifespan,
    )

    app.state.db = db
    app.state.bus = bus
    app.state.brokers = brokers
    app.state.engine = engine
    app.state.engines = engines

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    for router in ALL_ROUTERS:
        app.include_router(router)

    # v3: Chronos Bridge endpoints (MetaTrader 5 / MetaTrader 4 terminals poll these)
    if create_bridge_server is not None:
        app.include_router(create_bridge_server("mt5", db, bus))
        app.include_router(create_bridge_server("mt4", db, bus))

    @app.get("/health", tags=["system"])
    async def health():
        return {
            "status": "ok",
            "version": __version__,
            "engine": engines.copying.status(),
            "engines": engines.status(),
        }

    return app


app = create_app()


def main() -> None:  # pragma: no cover — manual launch helper
    import uvicorn

    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=False)


if __name__ == "__main__":  # pragma: no cover
    main()
