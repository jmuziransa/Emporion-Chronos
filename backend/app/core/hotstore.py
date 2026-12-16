"""The hot store — Redis in production, fakeredis when no URL is configured
(decision B3). Holds the per-instrument tick rings, forming bars, the bar
cache, and the DOM ladders (§50.1–§50.2). The record rebuilds the hot store
after a Redis restart — Redis is a cache, never a source of truth (§24.1)."""

from __future__ import annotations

import json
from typing import Any

from .config import get_settings

_REDIS = None


def _client():
    global _REDIS
    if _REDIS is None:
        settings = get_settings()
        if settings.redis_url:
            import redis

            _REDIS = redis.Redis.from_url(settings.redis_url, decode_responses=True)
        else:
            import fakeredis

            _REDIS = fakeredis.FakeRedis(decode_responses=True)
    return _REDIS


class HotStore:
    """A thin wrapper: same API on Redis and fakeredis. Nothing here is the
    record — a lost key costs seconds of stale display, never data (§30.1)."""

    def __init__(self) -> None:  # pragma: no cover - thin shim
        self.client = _client()

    # -- raw passthroughs --------------------------------------------------

    def ping(self) -> bool:
        try:
            return bool(self.client.ping())
        except Exception:
            return False

    # -- tick rings (§50.6): the fixed-size hot window ----------------------

    def push_tick(self, instrument: str, tick: dict[str, Any], ring_size: int = 10_000) -> int:
        """Append to the instrument's ring; returns the ring length."""
        key = f"ring:{instrument}"
        n = self.client.rpush(key, json.dumps(tick, separators=(",", ":")))
        if n > ring_size:
            self.client.ltrim(key, -ring_size, -1)
        return min(n, ring_size)

    def last_ticks(self, instrument: str, count: int = 100) -> list[dict[str, Any]]:
        raw = self.client.lrange(f"ring:{instrument}", -count, -1)
        return [json.loads(r) for r in raw]

    # -- forming bars (§50.2) ----------------------------------------------

    def set_forming_bar(self, instrument: str, timeframe: str, bar: dict[str, Any]) -> None:
        self.client.set(f"bar:{instrument}:{timeframe}:forming", json.dumps(bar, separators=(",", ":")))

    def get_forming_bar(self, instrument: str, timeframe: str) -> dict[str, Any] | None:
        raw = self.client.get(f"bar:{instrument}:{timeframe}:forming")
        return json.loads(raw) if raw else None

    def append_closed_bar(self, instrument: str, timeframe: str, bar: dict[str, Any], cache: int = 8_000) -> int:
        """The completed-bar write to the Redis bar cache (§50.2's append)."""
        key = f"bars:{instrument}:{timeframe}"
        n = self.client.rpush(key, json.dumps(bar, separators=(",", ":")))
        if n > cache:
            self.client.ltrim(key, -cache, -1)
        return min(n, cache)

    def last_bars(self, instrument: str, timeframe: str, count: int = 500) -> list[dict[str, Any]]:
        raw = self.client.lrange(f"bars:{instrument}:{timeframe}", -count, -1)
        return [json.loads(r) for r in raw]

    # -- state --------------------------------------------------------------

    def set_state(self, name: str, value: Any, ttl: int | None = None) -> None:
        self.client.set(f"state:{name}", json.dumps(value, separators=(",", ":")), ex=ttl)

    def get_state(self, name: str) -> Any | None:
        raw = self.client.get(f"state:{name}")
        return json.loads(raw) if raw else None


_HOT: HotStore | None = None


def get_hotstore() -> HotStore:
    global _HOT
    if _HOT is None:
        _HOT = HotStore()
    return _HOT
