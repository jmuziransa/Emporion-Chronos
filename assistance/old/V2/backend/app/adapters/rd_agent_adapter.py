"""RD-Agent — microsoft LLM R&D automation (documented).

Facts (integration matrix): ``rdagent/`` package (Python 3.10/3.11, MIT):
``oai/`` (LLM wrappers), ``components/``, ``scenarios/`` (incl. quant: factor
mining + model tuning with qlib), ``app/`` (typer CLI ``rdagent`` + web UI).
Needs LLM keys + docker for the full loop.

Integration plan: **concepts** — its quant factor-loop
(Spec -> FactorGen -> Backtest -> Analysis) is the blueprint for our AI
strategy-lab pipeline; optionally run the ``rdagent`` CLI in a sandbox
container later.
"""
from __future__ import annotations

SPEC: dict = {
    "id": "rd-agent",
    "repo": "microsoft/RD-Agent",
    "license": "MIT",
    "language": "Python 3.10/3.11",
    "integration": {
        "type": "concepts (future sandboxed CLI)",
        "effort": "hard",
        "priority": "P2",
    },
    "install": "pip install rdagent (typer CLI + web UI); docker for the loop",
    "plan": [
        "adopt the Spec->FactorGen->Backtest->Analysis loop in the ai engine",
        "future: run `rdagent` inside a strategy-lab container, harvest factors",
        "keep the loop behind guardrails (factors are research, not orders)",
    ],
    "gotchas": [
        "needs LLM keys + docker for the full loop; heavy",
        "quant scenario couples to qlib data format (see qlib adapter)",
    ],
}
