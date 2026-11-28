"""Webhook signal ingest — generic JSON alerts + TradingView compatibility.

`ingest(payload)` is a pure normaliser (no network, no DB): it accepts

  * generic:  {"secret": "...", "symbol": "BTCUSD", "side": "buy",
               "price": 67000, "size": 0.5, "type": "market"}
  * TradingView alerts: {"passphrase": "...", "action": "buy",
               "ticker": "BINANCE:BTCUSDT", "price": "...", "quantity": "0.5"}

and returns a normalised signal dict. Secrets are never stored raw — the
engine keeps only `sha256(secret)` in `lab_strategies.config.secret_hash`
(see `hash_secret`); verification happens in LabEngine.ingest_webhook.
"""
from __future__ import annotations

import hashlib
import re
from typing import Any

__all__ = ["ingest", "hash_secret", "verify_secret", "WebhookError"]


class WebhookError(ValueError):
    """Raised when a webhook payload cannot be parsed into a signal."""


def hash_secret(secret: str) -> str:
    """SHA-256 hex digest of a webhook secret (the only stored form)."""
    return hashlib.sha256(str(secret or "").encode("utf-8")).hexdigest()


def verify_secret(secret: str, secret_hash: str) -> bool:
    """Constant-shape comparison of a raw secret against its stored hash."""
    if not secret_hash:
        return False
    return hash_secret(secret) == str(secret_hash).lower()


def _num(value: Any) -> float | None:
    """Best-effort numeric coercion (TradingView sends strings)."""
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _normalise_side(raw: Any) -> str | None:
    """Map buy/long/short/sell/flat/... onto buy|sell|close."""
    if raw is None:
        return None
    token = str(raw).strip().lower()
    if token in ("buy", "long", "strategy_long", "enter_long", "bullish"):
        return "buy"
    if token in ("sell", "short", "strategy_short", "enter_short", "bearish"):
        return "sell"
    if token in ("close", "flat", "exit", "close_all", "strategy_close"):
        return "close"
    return None


def _clean_symbol(raw: Any) -> str | None:
    if raw is None:
        return None
    token = str(raw).strip().upper()
    # TradingView "BINANCE:BTCUSDT" -> "BTCUSDT" -> canonical "BTCUSD"
    token = token.split(":")[-1]
    if token.endswith("USDT"):
        token = token[:-1]          # BTCUSDT -> BTCUSD
    token = re.sub(r"[^A-Z0-9.\-]", "", token)
    return token or None


def ingest(payload: Any) -> dict:
    """Normalise a webhook payload into a signal dict.

    Raises WebhookError for unusable payloads. The returned dict:
      {"source": "tv"|"webhook", "secret": raw-secret, "action": buy|sell|close,
       "side": buy|sell|close, "symbol": str|None, "price": float|None,
       "size": float|None, "type": "market"|"limit", "order_price": float|None}
    """
    if not isinstance(payload, dict):
        raise WebhookError("payload must be a JSON object")

    secret = payload.get("secret") or payload.get("passphrase") or payload.get("token") or ""
    source = "tv" if ("passphrase" in payload or "action" in payload) else "webhook"

    side = _normalise_side(payload.get("side") or payload.get("action") or
                           payload.get("order_action") or payload.get("signal"))
    if side is None:
        raise WebhookError("no recognisable side/action (expected buy|sell|close)")

    symbol = _clean_symbol(payload.get("symbol") or payload.get("ticker") or
                           payload.get("instrument") or payload.get("s"))
    price = _num(payload.get("price") or payload.get("p"))
    size = _num(payload.get("size") or payload.get("quantity") or payload.get("qty") or
                payload.get("contracts") or payload.get("volume"))
    order_type = "limit" if str(payload.get("type", "market")).lower() == "limit" else "market"
    order_price = _num(payload.get("limit_price") or payload.get("limitPrice"))

    return {
        "source": source,
        "secret": str(secret),
        "action": side,
        "side": side,
        "symbol": symbol,
        "price": price,
        "size": size,
        "type": order_type,
        "order_price": order_price,
    }
