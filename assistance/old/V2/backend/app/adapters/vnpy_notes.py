"""vnpy — CN quant ecosystem framework (documented blueprint).

Facts (integration matrix): ``vnpy`` core (MIT): ``event/`` (event engine),
``gateway/`` (broker gateways live in separate ``vnpy_*`` addon repos — CTP
futures, IB, ...), ``trader/`` (VtApp, OMS), ``chart/``, ``rpc/``.  py>=3.10;
docs mostly Chinese; Windows-first history (Linux OK now).

Integration plan: **concepts + optional python-lib** — its event-engine +
gateway abstraction is the cleanest blueprint for our execution engine's
broker-gateway layer; optionally ``pip install vnpy`` + gateway addons for
CN futures connectivity later.
"""
from __future__ import annotations

SPEC: dict = {
    "id": "vnpy",
    "repo": "vnpy/vnpy",
    "license": "MIT",
    "language": "Python >=3.10",
    "integration": {
        "type": "concepts (+ optional python-lib for CN gateways)",
        "effort": "medium",
        "priority": "P1 (blueprint) / P2 (gateways)",
    },
    "install": "pip install vnpy; gateways are separate vnpy_* repos",
    "plan": [
        "mirror the EventEngine/GateWay split in the execution engine",
        "optional: CTP futures gateway via vnpy_ctp addon behind our broker registry",
    ],
    "gotchas": [
        "gateway addons are separate repos — pick per market",
        "docs mostly Chinese; Windows-first history (Linux OK now)",
    ],
}
