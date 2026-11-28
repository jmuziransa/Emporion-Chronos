"""freqtrade runner — CLI subprocess isolation (GPL-3 compliance).

freqtrade is GPL-3: it must NEVER be imported into our codebase.  All runs go
through ``subprocess``: ``run_backtest(config_dict, tmpdir)`` writes the JSON
config to ``tmpdir/config.json`` and invokes::

    <settings.freqtrade_bin> backtesting -c <config.json> --strategy X --export trades

then parses the exported artifacts (``.last_result.json`` + backtest result
JSON) into our metrics shape.  When the binary is missing (FileNotFoundError)
a structured ``not installed`` dict is returned — never an exception.  Timeout
120s.  Python >=3.12 required by freqtrade itself.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

from ..config import settings

TIMEOUT_SEC = 120


def installed() -> bool:
    """True when the configured freqtrade binary exists."""
    binary = settings.freqtrade_bin
    if not binary:
        return False
    from shutil import which
    return which(binary) is not None


def run_backtest(config_dict: dict, tmpdir: str | Path,
                 strategy: str | None = None) -> dict[str, Any]:
    """Run ``freqtrade backtesting`` in a temp dir; return a structured result."""
    tmp = Path(tmpdir)
    tmp.mkdir(parents=True, exist_ok=True)
    config_path = tmp / "config.json"
    config_path.write_text(json.dumps(config_dict, indent=2))
    strategy = strategy or config_dict.get("strategy_name") or "Strategy001"

    cmd = [settings.freqtrade_bin, "backtesting",
           "-c", str(config_path),
           "--strategy", strategy,
           "--export", "trades"]
    try:
        proc = subprocess.run(  # noqa: S603 — fixed binary from settings
            cmd, capture_output=True, text=True, timeout=TIMEOUT_SEC,
            cwd=str(tmp))
    except FileNotFoundError:
        return {"ok": False, "installed": False,
                "error": f"freqtrade binary '{settings.freqtrade_bin}' not found",
                "install": "pip install freqtrade (GPL-3 — subprocess only)"}
    except subprocess.TimeoutExpired:
        return {"ok": False, "installed": True, "error": "freqtrade timed out (120s)"}

    result: dict[str, Any] = {
        "ok": proc.returncode == 0,
        "installed": True,
        "returncode": proc.returncode,
        "strategy": strategy,
        "stdout_tail": proc.stdout[-2000:],
        "stderr_tail": proc.stderr[-2000:],
    }

    # parse exported artifacts when present
    last_result = tmp / "user_data" / "backtest_results" / ".last_result.json"
    if last_result.is_file():
        try:
            marker = json.loads(last_result.read_text())
            latest = marker.get("latest_backtest")
            if latest:
                payload = (last_result.parent / latest).with_suffix(".json")
                if payload.is_file():
                    data = json.loads(payload.read_text())
                    strat = (data.get("strategy", {}).get(strategy, {})
                             if isinstance(data.get("strategy"), dict) else {})
                    result["metrics"] = {
                        "total_trades": strat.get("total_trades"),
                        "profit_total": strat.get("profit_total"),
                        "profit_total_abs": strat.get("profit_total_abs"),
                        "max_drawdown": strat.get("max_drawdown_account"),
                        "winrate": strat.get("wins", 0) / max(
                            strat.get("total_trades", 1) or 1, 1),
                        "sharpe": strat.get("sharpe"),
                    }
                    result["artifact"] = str(payload)
        except (ValueError, OSError):
            result["metrics_error"] = "failed to parse freqtrade artifacts"
    return result
