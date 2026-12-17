"""The core's runtime — owns one adapter instance per connected account and
hands out relays whose venue dispatch resolves through it (Plan §18, §45.1
station one).

Adapters are per-account: the paper venue's simulated fills track per-
account positions, and every live venue's session is per-credential. The
runtime memoizes them by account id; a credential change drops the cached
adapter (disconnect + connect, §45.1's two-step)."""

from __future__ import annotations

import threading

from sqlalchemy.orm import Session

from .core.hotstore import HotStore, get_hotstore
from .engines.relay.relay import Relay
from .models.trading import Account, Venue
from .venues import AdapterRegistry, VenueAdapter, get_adapter_registry


class Runtime:
    def __init__(self, registry: AdapterRegistry | None = None,
                 hot: HotStore | None = None) -> None:
        self.registry = registry or get_adapter_registry()
        self.hot = hot or get_hotstore()
        self._adapters: dict[int, VenueAdapter] = {}
        self._lock = threading.Lock()

    # -- per-account adapters ---------------------------------------------------

    def adapter_for(self, db: Session, account: Account) -> VenueAdapter:
        with self._lock:
            if account.id not in self._adapters:
                venue = db.get(Venue, account.venue_id)
                slug = venue.slug if venue else "paper"
                kwargs = {"hot": self.hot} if slug == "paper" else {}
                adapter = self.registry.create(slug, **kwargs)
                adapter.connect({})
                self._adapters[account.id] = adapter
            return self._adapters[account.id]

    def drop_adapter(self, account_id: int) -> None:
        """Credential change or disconnect: the cached adapter goes away —
        §45.1's two-step (disconnect, then connect fresh)."""
        with self._lock:
            self._adapters.pop(account_id, None)

    # -- the relay ------------------------------------------------------------

    def relay(self, db: Session) -> Relay:
        """A relay whose venue dispatch resolves per-intent to the calling
        account's own adapter (the paper venue's simulated state is
        per-account by construction)."""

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
