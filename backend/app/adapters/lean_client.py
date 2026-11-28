"""QuantConnect Lean CLI wrapper — institutional backtests in docker.

``lean_client.run(cmd_args)`` shells out to ``settings.lean_cli_path``
(default ``lean``) — e.g. ``run("backtest", "MyProject", "--data-folder", ...)``.
Lean is a C# monolith driven by the lean CLI through docker images; results
are parsed from the JSON artifacts the CLI emits.

Missing binary → structured not-installed dict.  Timeout 120s.
"""
from __future__ import annotations

import subprocess
from typing import Any

from ..config import settings

TIMEOUT_SEC = 120


def installed() -> bool:
    binary = settings.lean_cli_path
    if not binary:
        return False
    from shutil import which
    return which(binary) is not None


def run(cmd_args: list[str], cwd: str | None = None) -> dict[str, Any]:
    """Run ``lean <cmd_args...>`` and capture the result."""
    cmd = [settings.lean_cli_path, *cmd_args]
    try:
        proc = subprocess.run(  # noqa: S603 — fixed binary from settings
            cmd, capture_output=True, text=True, timeout=TIMEOUT_SEC, cwd=cwd)
    except FileNotFoundError:
        return {"ok": False, "installed": False,
                "error": f"lean CLI '{settings.lean_cli_path}' not found",
                "install": "pip install lean (drives docker images)"}
    except subprocess.TimeoutExpired:
        return {"ok": False, "installed": True, "error": "lean timed out (120s)"}
    return {
        "ok": proc.returncode == 0,
        "installed": True,
        "returncode": proc.returncode,
        "stdout_tail": proc.stdout[-2000:],
        "stderr_tail": proc.stderr[-2000:],
    }
