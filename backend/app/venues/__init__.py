"""The venue adapter layer (Plan §18, §45). Thin, per API: adding a venue is
a config-plus-adapter task measured in days, not a platform change. Paper
is the default state for every deploy (§44.2); live requires the ceremony."""

from .base import (VenueAdapter, Transport, Codec, CapabilityModule, StateModule,
                   FixtureTransport, Capability, DEFAULT_CAPABILITY)
from .paper import PaperAdapter
from .registry import AdapterRegistry, get_adapter_registry

__all__ = [
    "VenueAdapter", "Transport", "Codec", "CapabilityModule", "StateModule",
    "FixtureTransport", "Capability", "DEFAULT_CAPABILITY",
    "PaperAdapter", "AdapterRegistry", "get_adapter_registry",
]
