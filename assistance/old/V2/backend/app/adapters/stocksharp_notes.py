"""StockSharp — C# trading platform (documented sidecar study).

Facts (integration matrix): C# solution — ``Algo/``, ``Algo.Analytics/``,
``Algo.Strategies/``, ``Algo.HistorySources/``, connectors to ~40 brokers/
exchanges, own designer GUI.  **Custom "StockSharp Custom License"** — free
for some use, commercial for others; must read LICENSE before any use.

Integration plan: **concepts only** — the connector matrix + designer UX are
reference material for our platform; not embeddable (C# + license).
"""
from __future__ import annotations

SPEC: dict = {
    "id": "stocksharp",
    "repo": "StockSharp/StockSharp",
    "license": "StockSharp Custom License (verify redistribution terms!)",
    "language": "C#",
    "integration": {
        "type": "concepts",
        "effort": "hard",
        "priority": "P2",
    },
    "install": "not embeddable — C# solution with its own GUI",
    "plan": [
        "study the connector matrix when adding exotic broker classes",
        "designer GUI patterns inform our strategy-builder UX",
    ],
    "gotchas": [
        "custom license — free for some use, commercial for others",
        "C# codebase cannot be vendored into a python backend",
    ],
}
