"""GoCryptoTrader — Go multi-exchange bot (documented).

Facts (integration matrix): Go monorepo (``exchange/`` ~30 venues,
``engine/``, websocket manager, cron scheduler, telegram bot), MIT, active
(2026-10 commits).  Org renamed thrasher-corp -> thrasher- (GitHub star
counts conflict: 11 vs 3,470; module path stays
``github.com/thrasher-corp/gocryptotrader``).  Go binary — not embeddable in
Python.

Integration plan: **concepts** — its exchange-normalizer design + websocket
orderbook handling are study material; a sidecar service only if a Go-native
venue integration ever becomes necessary.
"""
from __future__ import annotations

SPEC: dict = {
    "id": "gocryptotrader",
    "repo": "thrasher-/gocryptotrader (module github.com/thrasher-corp/gocryptotrader)",
    "license": "MIT",
    "language": "Go",
    "integration": {
        "type": "concepts (Go binary)",
        "effort": "hard",
        "priority": "P2",
    },
    "install": "go install / release binaries",
    "plan": [
        "study the exchange-normalizer + websocket orderbook design",
        "only-if-needed: run as a sidecar service behind the execution engine",
    ],
    "gotchas": [
        "org rename confusion (thrasher-corp -> thrasher-) — module path unchanged",
        "Go binary, not embeddable in the python backend",
    ],
}
