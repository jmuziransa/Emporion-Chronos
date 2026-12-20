"""The record — SQLAlchemy 2.0 over Postgres (prod) / SQLite (tests), per Plan
§12.2 and decision B3. Postgres is the source of record; nothing else owns a
transactional truth. Fills and bars are the fast growers and get monthly RANGE
partitioning in the Postgres deployment (§28.2); nothing is ever deleted
(D28).

**Concurrency rules this module enforces** (they were learned the hard way —
the "database is locked" / `PendingRollbackError` class of failure):

- SQLite gets WAL *and* a busy timeout. WAL alone lets readers through while
  a writer holds the transaction; without `busy_timeout` the next writer fails
  immediately instead of waiting its turn.
- `pool_pre_ping` on every engine: a Postgres connection that died while the
  process slept is replaced, not handed out.
- Sessions are short-lived and never shared across threads. Background loops
  open their own session per tick (`session_scope`), which is why the feed
  pump, the reconciler, the copy engine and the bot pool can write at the same
  time without corrupting each other's transaction state.
"""

from __future__ import annotations

import contextlib
import logging
from collections.abc import Iterator
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import get_settings

logger = logging.getLogger(__name__)


def ensure_sqlite_directory(url: str) -> None:
    """Create a SQLite file's parent directory, and say so.

    The failure this replaces is `sqlalchemy.exc.OperationalError: unable to
    open database file`, raised from the middle of startup with no mention of a
    path — for a database in a directory that does not exist yet. Compose gets
    it right (`/data` is a volume); a developer pointing at a new path does
    not, and loses ten minutes to a message that names nothing.
    """
    if not url.startswith("sqlite"):
        return
    _, _, raw_path = url.partition(":///")
    if not raw_path or raw_path == ":memory:":
        return
    parent = Path(raw_path).expanduser().parent
    if parent and not parent.exists():
        parent.mkdir(parents=True, exist_ok=True)
        logger.info("created the database directory %s", parent)


class Base(DeclarativeBase):
    pass


def _make_engine():
    settings = get_settings()
    url = settings.database_url
    ensure_sqlite_directory(url)
    connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
    eng = create_engine(url, connect_args=connect_args, future=True,
                        pool_pre_ping=True)
    if url.startswith("sqlite"):
        busy_ms = int(settings.sqlite_busy_timeout_ms)

        # WAL keeps concurrent readers working while a writer holds the tx;
        # busy_timeout makes a second writer WAIT instead of raising.
        @event.listens_for(eng, "connect")
        def _sqlite_pragma(dbapi_conn, _record):
            cursor = dbapi_conn.cursor()
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute(f"PRAGMA busy_timeout={busy_ms}")
            cursor.execute("PRAGMA synchronous=NORMAL")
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


@contextlib.contextmanager
def session_scope() -> Iterator[Session]:
    """A short-lived session for background threads.

    One per tick, always closed, rolled back on any exception so a failed
    cycle can never poison the next one with a `PendingRollbackError`.
    """
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def init_db() -> None:
    """Create all tables (dev/tests). Production runs the migration runner.

    `create_all` is additive by nature: new *tables* appear on an existing
    deployment, which is why every recent model change here is a new table
    rather than a new column on a populated one.
    """
    from .. import models  # noqa: F401  (register every table on the Base)

    Base.metadata.create_all(bind=engine)
