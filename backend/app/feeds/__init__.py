"""The streaming market-data feeds (Plan §50's extension: who calls
ingest_raw).

The data plane already knew how to RECEIVE a tick — the quality gate,
the rings, the bar rollup, the three stores. What was missing was the
layer that PRODUCES them: this module. Every feed drives the same
motion (`pipeline.ingest_raw`), so a tick from the demo ring, from the
MT5 bridge, or from a live venue WebSocket takes the identical path
through the gate — a quarantined tick is quarantined wherever it came
from (§50.1), and a closed bar lands in the record, the cache and the
archive whatever produced it.

Feeds never guess prices. A feed without a live source says so in its
status; the terminal renders that status, never a synthesized quote.

Which feeds run is an environment decision (FEEDS, comma list; default
`demo`) — see docs/feeds.md for the full wiring guide.
"""

from .registry import FeedRegistry, feed_status, get_feed_registry, start_feeds

__all__ = ["FeedRegistry", "feed_status", "get_feed_registry", "start_feeds"]
