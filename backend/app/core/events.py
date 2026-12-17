"""The event bus — the platform's nervous system (Plan §31.1, §45.4).

In-process asyncio fan-out with the same shape as Redis pub/sub: every venue
stream, every rail decision, every fill, every copy-leg event publishes here,
and consumers (panels via WebSocket, the copy engine, the alert engine, the
journal auto-feeder, the SSE tails) subscribe by topic. In production the bus
bridges onto Redis pub/sub for cross-process delivery; the API is identical so
nothing downstream notices (§21's boundary discipline).
"""

from __future__ import annotations

import asyncio
import contextlib
import json
from collections import defaultdict
from collections.abc import AsyncIterator, Callable
from typing import Any

Topic = str
Payload = dict[str, Any]


class EventBus:
    """Publish/subscribe with per-subscriber queues and replayable topics.

    `subscribe()` yields payloads as they arrive; `history` topics keep the
    last `keepalive` payloads so a late subscriber still sees the current
    state (the positions-panel pattern of §35.4 — surfaces read the state,
    they never guess)."""

    def __init__(self) -> None:
        self._subs: dict[Topic, set[asyncio.Queue[Payload]]] = defaultdict(set)
        self._recent: dict[Topic, list[Payload]] = defaultdict(list)
        self._keepalive: dict[Topic, int] = defaultdict(lambda: 0)
        self._loop: asyncio.AbstractEventLoop | None = None
        self._redis: Any = None            # §21's bridge, set by bridge_to_redis
        self._redis_channel = "emporion:events"

    # -- wiring ----------------------------------------------------------

    def bind_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    def bridge_to_redis(self, redis_client: Any, channel: str = "emporion:events") -> None:
        """§21's boundary discipline: in production the bus ALSO publishes
        onto Redis pub/sub so other processes (a second core, sidecars,
        monitoring) see the same events without touching the internals.
        The Redis side is best-effort — a Redis outage degrades to local
        delivery only, it never kills it (§24.1: fail the leg, not the
        platform)."""
        self._redis = redis_client
        self._redis_channel = channel

    def _redis_publish(self, topic: Topic, payload: Payload) -> None:
        if self._redis is None:
            return
        try:
            self._redis.publish(self._redis_channel,
                                json.dumps({"topic": topic, "payload": payload},
                                           separators=(",", ":")))
        except Exception:
            pass    # the local delivery below is the source of truth here

    # -- publishing ------------------------------------------------------

    async def publish(self, topic: Topic, payload: Payload) -> None:
        self._recent[topic].append(payload)
        keep = self._keepalive[topic]
        if keep:
            self._recent[topic] = self._recent[topic][-keep:]
        self._redis_publish(topic, payload)
        for q in tuple(self._subs[topic]):
            if self._loop and self._loop is not _running_loop():
                self._loop.call_soon_threadsafe(q.put_nowait, payload)
            else:
                q.put_nowait(payload)

    def publish_sync(self, topic: Topic, payload: Payload) -> None:
        """Publish from sync code (engine cycles) — delivers onto whichever
        loop the subscribers live on:
        - a bound loop in another thread (the app's): schedule onto it safely;
        - no bound loop but a running one (library/tests): deliver directly;
        - no loop at all (pure sync callers): fan out to any live subscribers.
        """
        self._recent[topic].append(payload)
        keep = self._keepalive[topic]
        if keep:
            self._recent[topic] = self._recent[topic][-keep:]
        self._redis_publish(topic, payload)
        try:
            current: asyncio.AbstractEventLoop | None = asyncio.get_running_loop()
        except RuntimeError:
            current = None
        if self._loop is not None and current is not self._loop:
            asyncio.run_coroutine_threadsafe(self.publish(topic, payload), self._loop)
            return
        for q in tuple(self._subs[topic]):
            q.put_nowait(payload)

    # -- subscribing -----------------------------------------------------

    def keepalive(self, topic: Topic, n: int) -> None:
        """Keep the last n payloads of a topic for late subscribers."""
        self._keepalive[topic] = n
        self._recent[topic] = self._recent[topic][-n:]

    @contextlib.asynccontextmanager
    async def subscribe(self, *topics: Topic, replay: bool = False) -> AsyncIterator[Callable[[], Payload | None]]:
        """Yield a `next_payload()` callable; `replay=True` drains the kept
        recent payloads first (state topics)."""
        queue: asyncio.Queue[Payload | None] = asyncio.Queue()
        for topic in topics:
            self._subs[topic].add(queue)
        try:
            if replay:
                for topic in topics:
                    for payload in self._recent[topic]:
                        queue.put_nowait(payload)

            def next_payload() -> Payload | None:
                try:
                    item = queue.get_nowait()
                    return item  # type: ignore[return-value]
                except asyncio.QueueEmpty:
                    return None

            yield next_payload
        finally:
            for topic in topics:
                self._subs[topic].discard(queue)


def _running_loop() -> asyncio.AbstractEventLoop | None:
    try:
        return asyncio.get_running_loop()
    except RuntimeError:
        return None


_BUS: EventBus | None = None


def get_bus() -> EventBus:
    global _BUS
    if _BUS is None:
        _BUS = EventBus()
    return _BUS
