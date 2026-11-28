"""jesse runner — CLI subprocess pattern (settings.jesse_bin).

jesse (MIT core) is a research-first framework; live trading needs the paid
``jesse-live`` plugin and the full stack (Redis + Postgres/Timescale).  We
invoke its CLI in a subprocess — ``jesse run`` boots a FastAPI server, so the
runner also documents the HTTP mode (POST to its backtest controller).

Missing binary → structured not-installed dict.  Timeout 120s.
"""
from __future__ import annotations

import subprocess
from typing import Any

from ..config import settings

TIMEOUT_SEC = 120


def installed() -> bool:
    binary = settings.jesse_bin
    if not binary:
        return False
    from shutil import which
    return which(binary) is not None


def run(*args: str, cwd: str | None = None) -> dict[str, Any]:
    """Run ``<settings.jesse_bin> *args`` (e.g. ``run("backtest", "0x strategY")``)."""
    cmd = [settings.jesse_bin, *args]
    try:
        proc = subprocess.run(  # noqa: S603 — fixed binary from settings
            cmd, capture_output=True, text=True, timeout=TIMEOUT_SEC, cwd=cwd)
    except FileNotFoundError:
        return {"ok": False, "installed": False,
                "error": f"jesse binary '{settings.jesse_bin}' not found",
                "install": "pip install jesse (needs Redis + Postgres for the full stack)"}
    except subprocess.TimeoutExpired:
        return {"ok": False, "installed": True, "error": "jesse timed out (120s)"}
    return {
        "ok": proc.returncode == 0,
        "installed": True,
        "returncode": proc.returncode,
        "stdout_tail": proc.stdout[-2000:],
        "stderr_tail": proc.stderr[-2000:],
    }
