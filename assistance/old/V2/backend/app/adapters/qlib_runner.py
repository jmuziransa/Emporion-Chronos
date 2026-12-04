"""qlib runner — optional factor research backend (microsoft qlib).

qlib (``pip install pyqlib``, MIT, py<=3.12) provides expression-based
factors, Alpha158/360 sets and workflow runners (``qrun``).  Using it needs
candles dumped to qlib's bin format first — heavy, so this module is a
structured stub that lazy-imports qlib and reports availability; the actual
Alpha158 workflow runs inside strategy-lab containers (documented plan).

The quant engine's own factor/IC implementation (factors.py) works without
qlib and stays the default.
"""
from __future__ import annotations

from typing import Any

INSTALL_HINT = "pip install pyqlib  (py<=3.12; data conversion via dump_bin.py)"


def available() -> bool:
    try:
        import qlib  # noqa: F401, PLC0415
        return True
    except ImportError:
        return False


def run_factor_research(symbol: str = "EURUSD", factors: list[str] | None = None,
                        **kwargs: Any) -> dict[str, Any]:
    """Stub for the qlib factor-research loop.

    Returns the documented plan when qlib is absent; when installed, boots the
    standard Alpha158 workflow (dump candles -> qrun config) and returns job
    metadata.  The heavy path is intentionally not executed inline — it runs
    in strategy-lab containers.
    """
    factors = factors or ["Alpha158"]
    if not available():
        return {
            "ok": False,
            "installed": False,
            "error": "qlib not installed",
            "install": INSTALL_HINT,
            "plan": (
                "1) dump candles to qlib bin format (dump_bin.py), "
                "2) run Alpha158 + LGBM workflow via qrun inside a "
                "strategy-lab container, 3) import IC/metrics back into the "
                "quant engine job result."
            ),
            "symbol": symbol,
            "factors": factors,
        }
    try:
        import qlib  # noqa: F401, PLC0415 — probe the real import
        return {
            "ok": True,
            "installed": True,
            "symbol": symbol,
            "factors": factors,
            "note": "qlib present — containerized qrun execution is the "
                    "supported path (see adapters/registry notes)",
            "kwargs": kwargs,
        }
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "installed": True, "error": str(exc)}
