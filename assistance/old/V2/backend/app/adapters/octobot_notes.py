"""OctoBot — web-UI trading bot with tentacles plugins (documented).

Facts (integration matrix): Python web-app (``octobot/`` with evaluators/
strategies/trading modes, web interface) + the tentacles plugin system.
**GPL-3**; heavy web UI; CN/community oriented.

Integration plan: **concepts** — the tentacles plugin pattern (discoverable
strategy packages) informs our strategy registry / marketplace listing
schema.  Never import (GPL).
"""
from __future__ import annotations

SPEC: dict = {
    "id": "octobot",
    "repo": "Drakkar-Software/OctoBot",
    "license": "GPL-3",
    "language": "Python (heavy web UI)",
    "integration": {
        "type": "concepts",
        "effort": "medium",
        "priority": "P2",
    },
    "install": "not integrated — concepts only (GPL-3)",
    "plan": [
        "tentacles-style plugin discovery for marketplace strategy listings",
        "evaluators/strategies split informs our lab vs strategies engines",
    ],
    "gotchas": [
        "GPL-3 — concepts only, never import",
        "heavy web UI; community/CN oriented",
    ],
}
