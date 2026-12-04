"""FinRL — AI4Finance deep-RL trading framework (documented).

Facts (integration matrix): ``finrl/`` package v0.3.8 (MIT) — ``agents/``
(DRL: PPO/A2C/DDPG via ElegantRL + stable-baselines3), ``applications/``,
``main.py`` train/test pipelines on Dow-30 style universes.  Heavy: torch +
RL libs.  No torch in our stack.

Integration plan: **concepts** — future "RL trader" experiments in the ai
engine would run in an isolated container (GPU optional) exposing train/
act endpoints; policies are research artifacts behind guardrails, never
auto-traded.
"""
from __future__ import annotations

SPEC: dict = {
    "id": "finrl",
    "repo": "AI4Finance-Foundation/FinRL",
    "license": "MIT",
    "language": "Python (torch + stable-baselines3/ElegantRL)",
    "integration": {
        "type": "concepts — sandboxed RL experiments",
        "effort": "hard",
        "priority": "P2",
    },
    "install": "pip install finrl (heavy)",
    "plan": [
        "isolated container exposing /train and /act for RL policies",
        "quant engine records RL agents as strategy candidates (paper only)",
        "guardrails: RL outputs are features, never direct orders",
    ],
    "gotchas": [
        "torch is not in our base stack — keep it out of the backend process",
        "pipelines assume specific universes (Dow 30) — adapt data feeds",
        "sibling projects tensortrade (stale, py<=3.9) and FinGPT (LoRA "
        "training, heavy GPU) share these constraints",
    ],
}
