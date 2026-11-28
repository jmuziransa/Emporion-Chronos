"""backtrader runner — CLI subprocess isolation (GPL-3 compliance).

backtrader is GPL-3 — never imported into our codebase.  ``run(cerebro_script_path)``
executes a python script that builds a ``cerebro`` (script author owns the
strategy code) and prints a JSON metrics line the runner parses:

    {"total_return": ..., "sharpe": ..., "max_dd": ..., "trades": ...}

Missing binary/deps → structured not-installed dict.  Timeout 120s.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

TIMEOUT_SEC = 120
METRICS_LINE_PREFIX = "CHRONOS_METRICS="


def installed() -> bool:
    """backtrader availability is probed in an isolated subprocess."""
    try:
        proc = subprocess.run(  # noqa: S603 — our own interpreter
            [sys.executable, "-c", "import backtrader"],
            capture_output=True, text=True, timeout=20)
        return proc.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def run(cerebro_script_path: str, cwd: str | None = None) -> dict[str, Any]:
    """Execute a cerebro script in a subprocess and harvest its metrics."""
    path = Path(cerebro_script_path)
    if not path.is_file():
        return {"ok": False, "error": f"script not found: {cerebro_script_path}",
                "install": "pip install backtrader (GPL-3 — subprocess only)"}
    try:
        proc = subprocess.run(  # noqa: S603 — user-provided script, isolated
            [sys.executable, str(path)], capture_output=True, text=True,
            timeout=TIMEOUT_SEC, cwd=cwd)
    except subprocess.TimeoutExpired:
        return {"ok": False, "installed": True, "error": "backtrader timed out (120s)"}
    except OSError as exc:
        return {"ok": False, "installed": False, "error": str(exc)}

    result: dict[str, Any] = {
        "ok": proc.returncode == 0,
        "installed": True,
        "returncode": proc.returncode,
        "stdout_tail": proc.stdout[-2000:],
        "stderr_tail": proc.stderr[-2000:],
    }
    for line in proc.stdout.splitlines():
        if line.startswith(METRICS_LINE_PREFIX):
            try:
                result["metrics"] = json.loads(line[len(METRICS_LINE_PREFIX):])
            except ValueError:
                result["metrics_error"] = "bad metrics line"
            break
    return result
