"""The adapter registry — the deploy form's venue list, generated from the
registered adapters' live declarations rather than hand-maintained (§66.1:
hand-maintained capability tables drift; generated ones do not)."""

from __future__ import annotations

from typing import Any

from .base import VenueAdapter
from .matchtrader import MatchTraderAdapter
from .mt5 import MT5Adapter
from .paper import PaperAdapter
from .tradelocker import TradeLockerAdapter

_ADAPTERS: dict[str, type[VenueAdapter]] = {}


def register(adapter_cls: type[VenueAdapter]) -> type[VenueAdapter]:
    _ADAPTERS[adapter_cls.venue_slug] = adapter_cls
    return adapter_cls


register(PaperAdapter)
register(MT5Adapter)
register(MatchTraderAdapter)     # D31: adapter + fixture suite; the HTTP
register(TradeLockerAdapter)    # transport wires at the venue station


class AdapterRegistry:
    """The venue table (§18.2): every broker/exchange with a usable adapter,
    plus paper as the default venue. Adding a venue is registering its
    adapter class here — the demand-gated venues (Match-Trader, TradeLocker,
    cTrader, DXtrade) register in Phase 2."""

    def slugs(self) -> list[str]:
        return sorted(_ADAPTERS)

    def declaration(self, slug: str) -> dict[str, Any] | None:
        cls = _ADAPTERS.get(slug)
        if cls is None:
            return None
        return cls.capability.to_dict()

    def create(self, slug: str, **kwargs: Any) -> VenueAdapter:
        cls = _ADAPTERS.get(slug)
        if cls is None:
            raise KeyError(f"no adapter for venue {slug!r} (§61.3: the demand "
                           "counter records the attempt and says not-yet-supported)")
        return cls(**kwargs)


_REGISTRY = AdapterRegistry()


def get_adapter_registry() -> AdapterRegistry:
    return _REGISTRY
