"""Kronos — financial K-line foundation model (documented integration plan).

Facts (integration matrix): PyTorch model by shiyu-coder — ``Kronos`` /
``KronosTokenizer`` / ``KronosPredictor`` (``model/{kronos,module}.py``),
weights on HuggingFace ("Kronos-Prediction"), deps torch>=2.0 + einops +
safetensors + transformers, webui + examples (incl. akshare/Chinese markets).
GPU strongly recommended.  MIT.

Plan: optional "foundation-model forecast" FEATURE SERVICE — normalized
OHLCV windows in, predicted future path out — run as an isolated GPU worker
(REST) so torch never enters the backend process.
"""
from __future__ import annotations

SPEC: dict = {
    "id": "kronos",
    "repo": "shiyu-coder/Kronos",
    "license": "MIT",
    "language": "Python/PyTorch (GPU strongly recommended)",
    "integration": {
        "type": "concepts — future GPU feature service",
        "effort": "hard",
        "priority": "P2",
    },
    "install": "torch>=2.0 + weights from HuggingFace (Kronos-Prediction)",
    "plan": [
        "deploy an isolated GPU worker exposing POST /predict "
        "(input: normalized OHLCV window; output: predicted path + bands)",
        "quant engine calls it as an optional 'foundation forecast' factor",
        "guardrails: treat forecasts as features only, never as orders",
    ],
    "gotchas": [
        "GPU strongly recommended — CPU inference too slow for interactive use",
        "weights via HuggingFace; Chinese-market examples included (akshare)",
        "keep torch out of the backend process tree",
    ],
}
