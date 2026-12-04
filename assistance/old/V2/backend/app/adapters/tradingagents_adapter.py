"""TradingAgents — TauricResearch multi-agent LLM framework (TypeScript now).

Facts (integration matrix): v1.0.1 is a **Node>=22 TypeScript rewrite** — the
repo we cloned is TS (``src/agents``, ``src/engine``, ``src/cli`` ink/React
TUI, ``src/headless``, npm bin ``tradingagents``).  LLMs via Vercel AI-SDK
providers (anthropic/openai/google, openrouter, deepseek); market data via
yahoo-finance2; YAML config; zod schemas.  The old Python package on PyPI
still exists but is NOT this repo.  Apache-2.0.

Integration plan: run as a CLI subprocess (headless JSON in/out) or wrap it
in our own HTTP microservice.  The paper (arXiv 2412.20138) describes the
original Python design — analyst->research->debate->trader pipeline we mirror
heuristically in the ai engine committee.
"""
from __future__ import annotations

SPEC: dict = {
    "id": "tradingagents",
    "repo": "TauricResearch/TradingAgents",
    "license": "Apache-2.0",
    "language": "TypeScript (Node>=22) — NOT python anymore",
    "integration": {
        "type": "cli-subprocess (npm) / future http-service",
        "effort": "hard",
        "priority": "P1",
    },
    "install": "npm i -g tradingagents",
    "plan": [
        "subprocess: `tradingagents --headless` style JSON in/out from the ai engine",
        "map its analyst/research/debate roles onto our 5-analyst committee",
        "long term: dedicated microservice + MCP exposure",
    ],
    "gotchas": [
        "Node>=22 runtime required",
        "LLM API keys needed for every provider it supports",
        "PyPI 'tradingagents' package is the OLD python design — not this repo",
        "paper: arXiv 2412.20138",
    ],
}
