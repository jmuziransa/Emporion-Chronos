"""The bootstrap — what a fresh install needs before anything works.

The platform never shipped this, and the gap was invisible from the author's
machine: their database already had the `paper` venue and the instrument rows.
On a clean database `POST /api/accounts` answered **422 "unknown venue
'paper'"**, `/api/market/instruments` answered `[]`, and the demo feed died
silently on its first closed bar (`pipeline._instrument_id` raises `KeyError`,
the pump's `except Exception` swallows it). Nothing in the product said why.

This module is the honest seed:

- **venues** — one row per registered adapter (the registry's declarations are
  the source, §66.1: generated tables do not drift), with paper as default;
- **instruments** — a small, real core set the demo feed and the chart can
  serve immediately, each with the metadata the registry requires (lot step,
  units per lot, precision, session), owned by the paper venue;
- optionally **a demo user** (`bootstrap_demo_user`) for a dev box.

It is idempotent and additive: existing rows are never modified or deleted, so
calling it on every startup is safe. `python -m app.core.bootstrap` runs it
explicitly.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models.market import Instrument
from ..models.trading import Venue

logger = logging.getLogger(__name__)

# The venue metadata each slug needs beyond its declaration. Slugs are the
# adapter registry's; an adapter without a row here still gets a venue row,
# with conservative defaults.
_VENUE_META: dict[str, dict[str, Any]] = {
    "paper": {"name": "Paper", "kind": "paper", "auth_model": "none", "paper_default": True},
    "mt5": {"name": "MetaTrader 5", "kind": "mt5", "auth_model": "token"},
    "matchtrader": {"name": "Match-Trader", "kind": "prop_cfd", "auth_model": "token"},
    "tradelocker": {"name": "TradeLocker", "kind": "prop_cfd", "auth_model": "jwt_password"},
}

_FOREX_SESSION = {"timezone": "UTC", "days": "mon-fri", "open": "22:00", "close": "22:00",
                  "holidays": []}
_CRYPTO_SESSION = {"timezone": "UTC", "days": "mon-sun", "open": "00:00", "close": "23:59",
                   "holidays": []}

# A deliberately small core set: the majors, gold, one index and one crypto.
# Every value is metadata a venue declares (units per lot, lot step, precision)
# — nothing here is a price. Prices come from the feed.
CORE_INSTRUMENTS: tuple[dict[str, Any], ...] = (
    {"symbol": "EURUSD", "kind": "forex", "units_per_lot": 100_000.0, "lot_step": 0.01,
     "price_precision": 5, "session": _FOREX_SESSION},
    {"symbol": "GBPUSD", "kind": "forex", "units_per_lot": 100_000.0, "lot_step": 0.01,
     "price_precision": 5, "session": _FOREX_SESSION},
    {"symbol": "USDJPY", "kind": "forex", "units_per_lot": 100_000.0, "lot_step": 0.01,
     "price_precision": 3, "session": _FOREX_SESSION},
    {"symbol": "XAUUSD", "kind": "cfd", "units_per_lot": 100.0, "lot_step": 0.01,
     "price_precision": 2, "session": _FOREX_SESSION},
    {"symbol": "US30", "kind": "index", "units_per_lot": 1.0, "lot_step": 0.1,
     "price_precision": 1, "session": _FOREX_SESSION},
    {"symbol": "BTCUSD", "kind": "crypto", "units_per_lot": 1.0, "lot_step": 0.01,
     "price_precision": 2, "session": _CRYPTO_SESSION},
)


def ensure_venues(db: Session) -> list[Venue]:
    """One venue row per registered adapter — the deploy form's venue list."""
    from ..venues import get_adapter_registry

    registry = get_adapter_registry()
    rows: list[Venue] = []
    for slug in registry.slugs():
        existing = db.scalars(select(Venue).where(Venue.slug == slug)).first()
        if existing is not None:
            continue                    # returns what it *created*, not what exists
        meta = _VENUE_META.get(slug, {})
        venue = Venue(
            slug=slug,
            name=str(meta.get("name", slug.replace("-", " ").title())),
            kind=str(meta.get("kind", "cfd")),
            auth_model=str(meta.get("auth_model", "token")),
            paper_default=bool(meta.get("paper_default", False)),
            capability=registry.declaration(slug) or {},
        )
        db.add(venue)
        rows.append(venue)
    db.flush()
    return rows


def ensure_instruments(db: Session) -> list[Instrument]:
    """The core instrument set, owned by the paper venue (the default venue).

    Venue-instrument pairs are unique per (venue, native symbol) — so this is
    safe to re-run, and a venue that later proposes a richer metadata set for
    the same symbol wins on its own row, not this one.
    """
    paper = db.scalars(select(Venue).where(Venue.slug == "paper")).first()
    if paper is None:
        return []
    created: list[Instrument] = []
    for spec in CORE_INSTRUMENTS:
        symbol = str(spec["symbol"])
        existing = db.scalars(select(Instrument).where(
            Instrument.venue_id == paper.id,
            Instrument.native_symbol == symbol)).first()
        if existing is not None:
            continue
        instrument = Instrument(
            venue_id=paper.id, native_symbol=symbol, symbol=symbol,
            kind=str(spec["kind"]),
            units_per_lot=float(spec["units_per_lot"]),
            lot_step=float(spec["lot_step"]),
            price_precision=int(spec["price_precision"]),
            session=dict(spec["session"]),
        )
        db.add(instrument)
        created.append(instrument)
    db.flush()
    return created


DEMO_EMAIL = "demo@emporion.local"


def ensure_demo_user(db: Session, email: str = DEMO_EMAIL,
                     password: str = "demo-password-1") -> Any | None:
    """A dev-box login so the terminal is usable on first boot.

    Never enabled by default in production; `bootstrap_demo_user` is the
    opt-in. Returns the user (existing or created).
    """
    from ..models.identity import User
    from .security import hash_password

    existing = db.scalars(select(User).where(User.email == email)).first()
    if existing is not None:
        return existing
    user = User(email=email, hashed_password=hash_password(password),
                display_name="Demo Trader")
    db.add(user)
    db.flush()
    logger.warning("bootstrap: created the demo user %s — disable "
                   "EMPORION_BOOTSTRAP_DEMO_USER in production", email)
    return user


def ensure_core_records(db: Session, seed_demo_user: bool = False,
                        demo_password: str = "demo-password-1") -> dict[str, int]:
    """The whole bootstrap, idempotent. Returns what was created."""
    venues = ensure_venues(db)
    instruments = ensure_instruments(db)
    created = {"venues": len(venues), "instruments": len(instruments)}
    if seed_demo_user:
        user = ensure_demo_user(db, password=demo_password)
        created["demo_user"] = 1 if user is not None else 0
    db.commit()
    logger.info("bootstrap: %s venues, %s new instruments",
                created["venues"], created["instruments"])
    return created


def main() -> None:  # pragma: no cover - the CLI path
    """`python -m app.core.bootstrap` — seed a database explicitly."""
    from .db import SessionLocal, init_db

    init_db()
    with SessionLocal() as db:
        print(ensure_core_records(db))
        print(f"demo login: {DEMO_EMAIL} (only if EMPORION_BOOTSTRAP_DEMO_USER=true)")


if __name__ == "__main__":  # pragma: no cover
    main()


def utc_today() -> str:
    """The trading day's key for the equity anchor (§48.2 rail 3)."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")
