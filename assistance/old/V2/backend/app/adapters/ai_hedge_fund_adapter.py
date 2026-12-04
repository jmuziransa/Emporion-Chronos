"""ai-hedge-fund — virattt LLM investor agents + quant alpha (documented).

Facts (integration matrix): poetry package ``aihf`` v2.7.2 (script
``aihf = hedge_fund.run:main``), Python>=3.11, MIT, educational disclaimer.
Single ``hedge_fund/`` package: agents/, strategies/ (quant alpha models),
backtesting/, llm/ (langchain: anthropic/openai/deepseek/gemini/xai),
brokers/ (alpaca), paper/, tui/ (textual), pipeline/, signals/, risk/.  Data
via Financial Datasets API (+ x402 crypto-pay extra).

Integration plan: **concepts + selective python-lib** — copy the pure
pandas/numpy ``strategies/*`` alpha functions into our quant engine; run the
agent pipeline as a CLI subprocess for AI research reports (not designed as
an embeddable library).
"""
from __future__ import annotations

SPEC: dict = {
    "id": "ai-hedge-fund",
    "repo": "virattt/ai-hedge-fund",
    "license": "MIT (educational disclaimer)",
    "language": "Python >=3.11",
    "integration": {
        "type": "concepts + selective python-lib (alpha fns) + cli-subprocess",
        "effort": "medium",
        "priority": "P2",
    },
    "install": "poetry install; CLI entry `aihf`",
    "plan": [
        "port the pure pandas/numpy strategies/* alpha models into quant engine factors",
        "subprocess `aihf` for on-demand agent research reports (ai engine)",
        "mirror its risk/ module layout in our guardrails vocabulary",
    ],
    "gotchas": [
        "LLM-key dependent; not an embeddable library — run as a process",
        "data via Financial Datasets API (paid tier for history)",
    ],
}
