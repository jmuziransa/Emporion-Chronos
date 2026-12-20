"""The core's runtime — owns one adapter instance per connected account and
hands out relays whose venue dispatch resolves through it (Plan §18, §45.1
station one).

Adapters are per-account: the paper venue's simulated fills track per-
account positions, and every live venue's session is per-credential. The
runtime memoizes them by account id; a credential change drops the cached
adapter (disconnect + connect, §45.1's two-step).

Three things this module is responsible for, all of them previously missing:

1. **Credentials reach the adapter.** The vault sealed them; §45.1 station one
   needs them. `_credentials` opens the sealed payload for the account and
   hands it to `connect()`. No credential, no live adapter — the adapter is
   built unconnected and says so, rather than pretending.
2. **Live venues get a transport.** `venues/transports.py` already had the
   Match-Trader and TradeLocker connectors (D31); nothing called them, so
   every live `connect()` answered "no transport wired". They are called here.
3. **The paper book survives a restart.** The paper adapter is hydrated from
   the record (positions + working orders) at construction, so a restart no
   longer looks like "the venue lost every position" to the reconciler.
"""

from __future__ import annotations

import logging
import threading
from typing import Any, Mapping

from sqlalchemy import select
from sqlalchemy.orm import Session

from .core.hotstore import HotStore, get_hotstore
from .engines.relay.relay import Relay
from .models.trading import Account, Order, Position, Venue
from .venues import AdapterRegistry, VenueAdapter, get_adapter_registry

logger = logging.getLogger(__name__)

# §45.1 station one: the live connectors that build an adapter from a sealed
# credential payload (venues/transports.py). A venue absent from this map is
# either paper (no credentials) or bridged (MT5 — the terminal connects in).
_LIVE_CONNECTORS: dict[str, Any] = {}


def _connectors() -> dict[str, Any]:
    """Lazy import so the transport module's httpx dependency stays optional."""
    global _LIVE_CONNECTORS
    if not _LIVE_CONNECTORS:
        from .venues.transports import matchtrader_connector, tradelocker_connector

        _LIVE_CONNECTORS = {"matchtrader": matchtrader_connector,
                            "tradelocker": tradelocker_connector}
    return _LIVE_CONNECTORS


class Runtime:
    def __init__(self, registry: AdapterRegistry | None = None,
                 hot: HotStore | None = None) -> None:
        self.registry = registry or get_adapter_registry()
        self.hot = hot or get_hotstore()
        self._adapters: dict[int, VenueAdapter] = {}
        self._lock = threading.Lock()

    # -- credentials (§56 → §45.1) ---------------------------------------------

    def credentials_for(self, db: Session, account: Account,
                        slug: str) -> dict[str, Any]:
        """Open the account's sealed credential for this venue, if any.

        Failures are non-fatal by design: a missing vault key must not take
        the paper venue down with it. The adapter is told (empty dict), and
        the live connect path reports "no credentials" instead of guessing.
        """
        from .core.vault import CredentialVault, VaultError, get_vault
        from .models.hardening import SealedSecret

        row = db.scalars(select(SealedSecret).where(
            SealedSecret.scope == "account", SealedSecret.ref_id == account.id,
            SealedSecret.name == slug)).first()
        if row is None:
            return {}
        try:
            return CredentialVault(get_vault(), db).load("account", account.id, slug) or {}
        except VaultError as exc:  # vault locked / wrong key — never fall back to plaintext
            logger.warning("credentials for account %s (%s) did not open: %s",
                           account.id, slug, exc)
            return {}

    # -- per-account adapters ---------------------------------------------------

    def adapter_for(self, db: Session, account: Account) -> VenueAdapter:
        with self._lock:
            if account.id not in self._adapters:
                venue = db.get(Venue, account.venue_id)
                slug = venue.slug if venue else "paper"
                if slug == "paper":
                    adapter = self.registry.create(
                        slug, hot=self.hot,
                        hydrate_positions=self._position_rows(db, account.id),
                        hydrate_orders=self._working_order_rows(db, account.id))
                    adapter.connect({})
                elif slug == "mt5":
                    # §46: an MT5 terminal IS an account — the adapter is the
                    # bridge command path to that terminal's EA
                    from .bridge.hub import get_bridge_hub
                    from .models.fleet import Terminal

                    terminal = db.scalars(
                        select(Terminal).where(Terminal.account_id == account.id)).first()
                    if terminal is None:
                        raise KeyError(
                            f"account {account.id} has no linked MT5 terminal (§15: link "
                            "a terminal to trade this account)")
                    adapter = self.registry.create(slug, hub=get_bridge_hub(),
                                                   terminal_id=terminal.id)
                    adapter.connect({})
                else:
                    adapter = self._live_adapter(db, account, slug)
                self._adapters[account.id] = adapter
            return self._adapters[account.id]

    def _live_adapter(self, db: Session, account: Account, slug: str) -> VenueAdapter:
        """A live venue: credentials from the vault, transport from D31."""
        credentials = self.credentials_for(db, account, slug)
        connector = _connectors().get(slug)
        if connector is None:
            adapter = self.registry.create(slug)
            adapter.connect(credentials)
            return adapter
        if not credentials:
            # no sealed credential: build the adapter without a transport so
            # `connect` answers honestly ("no transport wired") instead of
            # opening an anonymous session against the venue
            adapter = self.registry.create(slug)
            adapter.connect({})
            logger.info("account %s: no sealed %s credential — adapter unconnected",
                        account.id, slug)
            return adapter
        adapter = connector(credentials)
        result = adapter.connect(credentials)
        if not result.get("connected"):
            logger.warning("account %s: %s connect failed: %s",
                           account.id, slug, result.get("detail"))
        return adapter

    def _position_rows(self, db: Session, account_id: int) -> list[dict[str, Any]]:
        rows = db.scalars(select(Position).where(
            Position.account_id == account_id, Position.status == "open")).all()
        return [{"instrument": p.instrument, "qty": p.qty, "avg_price": p.avg_price}
                for p in rows]

    def _working_order_rows(self, db: Session, account_id: int) -> list[dict[str, Any]]:
        rows = db.scalars(select(Order).where(
            Order.account_id == account_id,
            Order.status.in_(("working", "dispatched")))).all()
        out = []
        for o in rows:
            if not o.venue_order_id:
                continue
            out.append({"venue_order_id": o.venue_order_id, "instrument": o.instrument,
                        "side": o.side, "type": o.type, "quantity": o.quantity,
                        "price": o.limit_price or o.stop_price, "status": "working"})
        return out

    def drop_adapter(self, account_id: int) -> None:
        """Credential change or disconnect: the cached adapter goes away —
        §45.1's two-step (disconnect, then connect fresh)."""
        with self._lock:
            self._adapters.pop(account_id, None)

    # -- the paper book's resting orders ---------------------------------------

    def work_paper_orders(self, symbol: str, mid: float) -> list[int]:
        """Work every cached paper adapter's resting book against a new mid.

        A paper limit order placed away from the market used to be evaluated
        exactly once, at placement — so it could never fill. The ingestion
        pipeline calls this on each accepted tick (wired in `main.py`), and a
        fill is journaled through the same relay path as an inline one.
        """
        filled_orders: list[int] = []
        with self._lock:
            adapters = [(account_id, adapter) for account_id, adapter
                        in self._adapters.items()
                        if getattr(adapter, "venue_slug", "") == "paper"]
        for account_id, adapter in adapters:
            on_tick = getattr(adapter, "on_tick", None)
            if on_tick is None:
                continue
            try:
                fills = on_tick(symbol, mid)
            except Exception:      # one adapter's book never stops the feed
                logger.exception("paper book failed to work %s on account %s",
                                 symbol, account_id)
                continue
            for fill in fills:
                try:
                    self._journal_external_fill(account_id, fill)
                except Exception:
                    logger.exception("could not journal paper fill on account %s",
                                     account_id)
        return filled_orders

    def _journal_external_fill(self, account_id: int, fill: Mapping[str, Any]) -> None:
        """Journal a fill the venue produced on its own schedule (§48.3)."""
        from .core.db import session_scope
        from .models.trading import Order

        with session_scope() as db:
            order = db.scalars(select(Order).where(
                Order.account_id == account_id,
                Order.venue_order_id == fill.get("venue_order_id"))).first()
            if order is None:
                return
            order.status = "filled"
            db.flush()
            self.relay(db).record_external_fill(order, fill)

    # -- the relay ------------------------------------------------------------

    def relay(self, db: Session) -> Relay:
        """A relay whose venue dispatch resolves per-intent to the calling
        account's own adapter (the paper venue's simulated state is
        per-account by construction).

        The relay's per-account serialization is process-wide (see
        `engines.relay.locks`), not per-instance: two HTTP requests for the
        same account must contend for the same lock, or the rails are
        decorative.
        """

        def resolve(intent_account_id: int, slug: str) -> VenueAdapter:
            account = db.get(Account, intent_account_id)
            if account is None:
                raise KeyError("unknown account")
            return self.adapter_for(db, account)

        return Relay(db, adapter_resolver=resolve)


_RUNTIME: Runtime | None = None


def get_runtime() -> Runtime:
    global _RUNTIME
    if _RUNTIME is None:
        _RUNTIME = Runtime()
    return _RUNTIME


def reset_runtime() -> Runtime:
    """Test isolation / settings change: a fresh runtime with a fresh cache."""
    global _RUNTIME
    _RUNTIME = Runtime()
    return _RUNTIME
