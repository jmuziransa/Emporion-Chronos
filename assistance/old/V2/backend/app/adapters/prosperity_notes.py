"""imc-prosperity-3 — 2nd-place market-making competition writeup (documented).

Facts (integration matrix): TimoDiehm's IMC Prosperity 3 writeup + per-round
Python strategies (market making, stat-arb, options on "volcanic rock").
No package file — ``strategies/`` code per round + README lessons.

Integration plan: **concepts** — copy the market-making heuristics
(fair-value + inventory skew + mm-penalty detection) into the strategy lab
as builder-DSL seeds.
"""
from __future__ import annotations

SPEC: dict = {
    "id": "imc-prosperity-3",
    "repo": "TimoDiehm/imc-prosperity-3",
    "license": "none stated (educational, BSD-style)",
    "language": "Python (per-round strategy scripts)",
    "integration": {
        "type": "concepts — strategy seeds",
        "effort": "easy",
        "priority": "P2",
    },
    "install": "nothing — copy heuristics",
    "plan": [
        "port fair-value + inventory-skew quoting into a lab builder strategy seed",
        "add an 'mm-penalty detection' rule template (spread widening guard)",
    ],
    "gotchas": [
        "game-specific mechanics (island economy) — keep only the generic parts",
    ],
    "seed_ideas": [
        {"name": "Fair-value MM", "rules": "quote around mid ± inventory_skew"},
        {"name": "Vol-crash guard", "rules": "pause quoting when spread > k*median"},
    ],
}
