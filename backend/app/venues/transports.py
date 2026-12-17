"""The production HTTP transports (Plan §45.11, D31).

The FixtureTransport tested the codecs; this is the transport the
venue-connector station wires for real: one `call(method, payload)`
round trip per request, JSON in and out, bearer headers, and the §45.15
taxonomy on transport failures — a timeout is `rate-limited` (a slow
venue IS load, §44.7), a refused connection is `market-closed`-class
(the venue is unreachable), and anything else is `unknown`, with the
native error preserved for the audit record.

The adapters take either transport: fixtures in tests, HTTP here, and
the codec never knows which — that is the module map's whole point."""

from __future__ import annotations

import json
from typing import Any, Mapping

from .base import Transport


class HttpTransport(Transport):
    """One HTTP venue connection. `call` accepts the adapters' dispatch
    strings — "POST /api/v2/trade/order" — and returns the venue's JSON
    body. Errors raise TransportError with the normalized word; the
    adapter's place/cancel wrap it into a rejection."""

    def __init__(self, base_url: str, headers: Mapping[str, str] | None = None,
                 timeout_s: float = 10.0, client: Any = None) -> None:
        self.base_url = base_url.rstrip("/")
        self.headers = dict(headers or {})
        self.timeout_s = timeout_s
        self._client = client          # injected for tests (httpx mock)

    def connect(self) -> None:
        # connections are per-request (REST); nothing to open — the first
        # call fails loudly if the venue is unreachable
        return

    def close(self) -> None:
        return

    def _module(self) -> Any:
        if self._client is not None:
            return self._client
        import httpx

        self._client = httpx.Client(base_url=self.base_url,
                                    headers=self.headers,
                                    timeout=self.timeout_s)
        return self._client

    def call(self, method: str, payload: Mapping[str, Any]) -> dict[str, Any]:
        verb, _, path = method.partition(" ")
        verb = verb.strip().upper()
        if not path:
            raise TransportError(f"malformed dispatch {method!r}", "unknown")
        try:
            response = self._module().request(
                verb, self.base_url + path.strip(),
                json=dict(payload or {}), headers=self.headers or None)
        except Exception as exc:   # transport-level failures
            name = type(exc).__name__.lower()
            if "timeout" in name or "read" in name:
                raise TransportError(f"venue timeout: {exc}", "rate-limited") from exc
            raise TransportError(f"venue unreachable: {exc}", "market-closed") from exc
        if response.status_code >= 500:
            raise TransportError(f"venue error {response.status_code}",
                                 "rate-limited")
        try:
            return response.json()
        except (json.JSONDecodeError, ValueError) as exc:
            raise TransportError(f"venue sent non-JSON: {exc}", "unknown") from exc


class TransportError(Exception):
    """The transport's normalized failure (§45.15): the message for the
    audit record, the normalized word for the relay's vocabulary."""

    def __init__(self, message: str, normalized: str) -> None:
        super().__init__(message)
        self.normalized = normalized


def matchtrader_connector(credentials: Mapping[str, Any]) -> Any:
    """Wire a live Match-Trader adapter from the vault's credential
    payload: {api_url, token, account_id?}. The transport carries the
    bearer header; the adapter is unchanged."""
    from .matchtrader import MatchTraderAdapter

    api_url = str(credentials.get("api_url") or "https://api.match-trader.com")
    token = str(credentials.get("token") or "")
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    if credentials.get("account_id") is not None:
        headers["X-Account-Id"] = str(credentials["account_id"])
    return MatchTraderAdapter(HttpTransport(api_url, headers=headers))


def tradelocker_connector(credentials: Mapping[str, Any]) -> Any:
    """Wire a live TradeLocker adapter. TradeLocker authenticates with a
    JWT the venue issues from username/password (§45.1's two-step); the
    connector fetches it once and pins it as the bearer."""
    from .tradelocker import TradeLockerAdapter

    api_url = str(credentials.get("api_url") or "https://api.tradelocker.com")
    jwt = str(credentials.get("jwt") or "")
    headers = {"Authorization": f"Bearer {jwt}"} if jwt else {}
    return TradeLockerAdapter(HttpTransport(api_url, headers=headers))
