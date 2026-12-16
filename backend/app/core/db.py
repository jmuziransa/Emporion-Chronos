"""The record — SQLAlchemy 2.0 over Postgres (prod) / SQLite (tests), per Plan
§12.2 and decision B3. Postgres is the source of record; nothing else owns a
transactional truth. Fills and bars are the fast growers and get monthly RANGE
partitioning in the Postgres deployment (§28.2); nothing is ever deleted
(D28)."""

from __future__ import annotations

from collections.abc import Iterator

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import get_settings


class Base(DeclarativeBase):
    pass


def _make_engine():
    settings = get_settings()
    url = settings.database_url
    connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
    eng = create_engine(url, connect_args=connect_args, future=True)
    if url.startswith("sqlite"):
        # WAL keeps concurrent readers working while a writer holds the tx
        @event.listens_for(eng, "connect")
        def _sqlite_pragma(dbapi_conn, _record):
            cursor = dbapi_conn.cursor()
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()
    return eng


engine = _make_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, future=True)


def get_db() -> Iterator[Session]:
    """FastAPI dependency: one session per request, always closed."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """Create all tables (dev/tests). Production uses the migration runner."""
    from .. import models  # noqa: F401  (register every table on the Base)

    Base.metadata.create_all(bind=engine)
