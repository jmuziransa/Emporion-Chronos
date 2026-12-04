"""gs-quant — Goldman Sachs risk/analytics API (documented patterns).

Facts (integration matrix): ``gs_quant`` package (py>=3.10, Apache-2.0) with
``markets/``, ``instrument/``, ``risk/``, ``timeseries/``, ``backtests/``,
``api/`` + a built-in MCP server (``gs_quant/mcp``: client.py, run.py,
tools/) and ``skills/`` (SKILL.md packs).  Auth-gated: a GS Marquee client
id/secret is required — without a GS account there is no data.

What we take from it (concepts, not imports):
  * the timeseries algebra + instrument pricing API design;
  * their MCP packaging pattern (tools/ + ``__main__.py``) — the template our
    own MCP gateway follows;
  * the risk-analytics vocabulary for our analytics engine.

SPEC is consumed by the adapters registry.
"""
from __future__ import annotations

SPEC: dict = {
    "id": "gs-quant",
    "repo": "goldmansachs/gs-quant",
    "license": "Apache-2.0",
    "language": "Python >=3.10",
    "integration": {
        "type": "concepts (+ mcp peer)",
        "effort": "medium",
        "priority": "P2",
    },
    "install": "pip install gs-quant  (needs GS Marquee client id/secret)",
    "plan": [
        "adopt the timeseries/instrument API shape in the quant engine",
        "mirror their MCP server packaging for our /api/v1/ai/mcp gateway",
        "optional: run their MCP server as a peer when GS creds exist",
    ],
    "gotchas": [
        "auth-gated — no data without a GS Marquee account",
        "skills/ packs use the SKILL.md convention (see agent_skills adapter)",
    ],
}
