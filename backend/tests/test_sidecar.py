"""The core's sidecar client, tested against the real Node sidecar (§13):
the Phase 0.5 gate's script half — a script validates, and a headless
backtest runs against the unmodified core."""

import math
import os
import socket
import subprocess
import time
from pathlib import Path

import pytest

from app.sidecar_client import SidecarClient, SidecarError

REPO = Path(__file__).resolve().parents[2]
# The sidecar loads the vendored, unmodified PineTS core from
# ../assistance/PineTS (D30). A checkout without that tree still boots — the
# sidecar is honest about being degraded — but it cannot validate or backtest,
# so those tests skip with the reason instead of failing as if the glue broke.
CORE_BUNDLE = REPO / "assistance" / "PineTS" / "dist" / "pinets.dev.cjs"
needs_core = pytest.mark.skipif(
    not CORE_BUNDLE.exists(),
    reason=f"vendored PineTS core missing at {CORE_BUNDLE} (D30) — see docs/README runbook")

CROSS = """//@version=6
strategy("MA Cross", overlay=true)
fast = ta.sma(close, 5)
slow = ta.sma(close, 20)
if ta.crossover(fast, slow)
    strategy.entry("L", strategy.long)
if ta.crossunder(fast, slow)
    strategy.close("L")
"""


@pytest.fixture(scope="module")
def sidecar():
    """Start the real sidecar on an ephemeral port."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    env = dict(os.environ, SIDECAR_PORT=str(port))
    proc = subprocess.Popen(
        ["node", "server.js"],
        cwd=REPO / "sidecar",
        env=env,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        client = SidecarClient(base_url=f"http://127.0.0.1:{port}", timeout=20.0)
        deadline = time.time() + 20
        while time.time() < deadline:
            try:
                if client.health().get("status") in ("ok", "degraded"):
                    break
            except Exception:
                time.sleep(0.2)
        yield client
    finally:
        proc.terminate()
        proc.wait(timeout=10)


def _candles(n=160):
    candles = []
    price = 100.0
    for i in range(n):
        close = price + math.sin(i / 12) * 0.8
        candles.append({
            "open": price, "high": max(price, close) + 0.2, "low": min(price, close) - 0.2,
            "close": close, "volume": 1000, "openTime": 1704067200000 + i * 3600000,
        })
        price = close
    return candles


def test_health(sidecar):
    health = sidecar.health()
    assert health["tier"].startswith("sidecar")


@needs_core
def test_validate_ok(sidecar):
    result = sidecar.validate(CROSS, version=6)
    assert result["ok"] is True
    assert result["errors"] == []


@needs_core
def test_validate_reports_line_and_col(sidecar):
    result = sidecar.validate('//@version=6\nindicator("Broken"\nplot(close)', version=6)
    assert result["ok"] is False
    err = result["errors"][0]
    assert err["line"] >= 1 and err["col"] >= 1
    assert len(err["message"]) > 0


@needs_core
def test_backtest_envelope_is_honest(sidecar):
    result = sidecar.backtest(CROSS, _candles(160))
    assert result["envelope"]["truth_label"] == "simulated"   # §55.6
    assert result["envelope"]["bars"] == 160
    assert result["metrics"]["trades"] >= 1
    trades = result["trades"]
    assert trades[0]["exit_bar_index"] > trades[0]["entry_bar_index"]
    # the metrics block carries the tester report's source numbers (§36.1)
    for key in ("net_profit", "max_drawdown", "sharpe_ratio", "equity"):
        assert key in result["metrics"]


def test_backtest_error_raises(sidecar):
    with pytest.raises(SidecarError):
        sidecar.backtest('//@version=6\nstrategy("Broken"\n', _candles(10))
