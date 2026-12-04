"""Vibe-Trading — HKUDS agentic trading product with MCP server (documented).

Facts (integration matrix): Python + TS frontend + Electron desktop + zimaos;
entry points ``vibe-trading`` (cli) and ``vibe-trading-mcp`` (MCP server) per
pyproject ``[project.scripts]``; 179 MB clone — a heavy multi-component
PRODUCT.  Apache-2.0.

Integration plan: expose/consume its MCP server as one optional agent
backend; study its skill-pack format.  More a competitor/reference than a
library.
"""
from __future__ import annotations

SPEC: dict = {
    "id": "vibe-trading",
    "repo": "HKUDS/Vibe-Trading",
    "license": "Apache-2.0",
    "language": "Python + TypeScript frontend (+ Electron/zimaos)",
    "integration": {
        "type": "mcp (peer server)",
        "effort": "hard",
        "priority": "P2",
    },
    "install": "pip install vibe-trading  (entry: vibe-trading-mcp)",
    "plan": [
        "ai engine may attach its MCP server as an optional agent backend",
        "study the skills/ pack format for our agent_skills import",
    ],
    "gotchas": [
        "179 MB clone; heavy multi-component product",
        "more a competitor/reference than a library — do not vendor",
    ],
}
