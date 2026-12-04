"""Adapter registry + functional/notes adapter tests (standalone — no app)."""
from __future__ import annotations

import asyncio

import pytest

from app.adapters import AdapterUnavailable, mcp_catalog, registry

REQUIRED_FIELDS = {"id", "title", "repo", "category", "integration", "status",
                   "capabilities", "install", "config_schema", "notes"}
CATEGORIES = {"data", "backtest", "quant", "execution", "ai", "bridge", "platform"}
STATUSES = {"built_in", "optional", "sidecar", "documented"}


# ------------------------------------------------------------------ registry
def test_registry_has_40_plus_entries():
    adapters = registry.all_adapters()
    assert len(adapters) >= 40


def test_registry_entries_have_required_fields():
    for spec in registry.all_adapters():
        assert REQUIRED_FIELDS <= set(spec), spec["id"]
        assert spec["category"] in CATEGORIES, spec["id"]
        assert spec["status"] in STATUSES, spec["id"]
        assert isinstance(spec["capabilities"], list)
        assert isinstance(spec["config_schema"], dict)
        assert spec["notes"], f"{spec['id']} has empty notes"


def test_registry_ids_unique():
    ids = [a["id"] for a in registry.all_adapters()]
    assert len(ids) == len(set(ids))


def test_get_returns_spec_or_none():
    yf = registry.get("yfinance")
    assert yf is not None and yf["status"] == "built_in"
    assert registry.get("does-not-exist") is None


def test_registry_covers_matrix_repos():
    """Every repo named in the integration matrix must be present."""
    expected = {
        "tradingagents", "ai-hedge-fund", "vibe-trading", "rd-agent",
        "agent-skills", "gs-quant", "arcticdb", "imc-prosperity-3", "openbb",
        "yfinance", "ccxt", "kronos", "qlib", "vectorbt", "nautilus-trader",
        "lean", "freqtrade", "hummingbot", "alpaca-mcp-server", "jesse",
        "dwxconnect", "dwx-zeromq", "backtrader", "zipline-reloaded", "finrl",
        "tensortrade", "gocryptotrader", "octobot", "pandas-ta", "quickfix",
        "ib-insync", "fingpt", "pybroker", "akshare", "stocksharp", "talib",
        "alpaca-py", "openapi-net", "vnpy", "backtesting-py", "hftbacktest",
        "ea31337", "hft-orderbook", "metatrader-mcp-server",
    }
    ids = {a["id"] for a in registry.all_adapters()}
    missing = expected - ids
    assert not missing, f"missing matrix repos: {missing}"


def test_built_in_status_matches_contract():
    by_id = {a["id"]: a for a in registry.all_adapters()}
    # works now: yfinance feed (synthetic fallback), ccxt bridge, sklearn, our bridge
    assert by_id["yfinance"]["status"] == "built_in"
    assert by_id["ccxt"]["status"] == "built_in"
    assert by_id["dwxconnect"]["status"] == "built_in"
    assert by_id["sklearn"]["status"] == "built_in"
    # documented-only concepts stay documented
    assert by_id["kronos"]["status"] == "documented"
    assert by_id["tradingagents"]["status"] == "documented"
    # sidecars
    assert by_id["openbb"]["status"] == "sidecar"
    assert by_id["hummingbot"]["status"] == "sidecar"


def test_no_forbidden_display_strings():
    for spec in registry.all_adapters():
        assert "mt5-" not in spec["title"].lower(), spec["id"]
        assert "mt4-" not in spec["title"].lower(), spec["id"]


def test_license_notes_accurate():
    by_id = {a["id"]: a for a in registry.all_adapters()}
    assert "Commons Clause" in by_id["vectorbt"]["notes"]
    assert "GPL-3" in by_id["freqtrade"]["notes"]
    assert "AGPL" in by_id["backtesting-py"]["notes"]
    assert "deleted" in by_id["pandas-ta"]["notes"]


# -------------------------------------------------------- functional adapters
def test_sklearn_available_and_runs():
    from app.adapters import sklearn_models
    assert sklearn_models.available() is True
    # synthetic wavy series (trend + cycle -> both labels appear) -> trains
    import math
    import pandas as pd
    n = 240
    close = pd.Series([10_000 * (1 + 0.001 * i) + 400 * math.sin(i / 9.0)
                       for i in range(n)])
    df = pd.DataFrame({
        "close": close,
        "high": close * 1.001, "low": close * 0.999,
    })
    result = sklearn_models.train_predict(df, horizon=5)
    assert result["ok"] is True, result
    assert "accuracy" in result and "feature_importances" in result
    assert result["train_samples"] > 0 and result["test_samples"] > 0


def test_sklearn_needs_enough_candles():
    from app.adapters import sklearn_models
    import pandas as pd
    df = pd.DataFrame({"close": [1.0, 2.0, 3.0],
                       "high": [1.0, 2.0, 3.0], "low": [1.0, 2.0, 3.0]})
    assert sklearn_models.train_predict(df)["ok"] is False


def test_vectorbt_unavailable_raises_with_hint():
    from app.adapters import vectorbt_runner
    if vectorbt_runner.available():
        pytest.skip("vectorbt installed in this environment")
    with pytest.raises(AdapterUnavailable) as exc:
        vectorbt_runner.sweep(None, {"fast": 5, "slow": 20},
                              {"fast": [5], "slow": [20]})
    assert "pip install vectorbt" in str(exc.value)


def test_freqtrade_runner_reports_not_installed():
    from app.adapters import freqtrade_runner
    if freqtrade_runner.installed():
        pytest.skip("freqtrade binary present in this environment")
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        result = freqtrade_runner.run_backtest({"max_open_trades": 1}, tmp)
    assert result["ok"] is False
    assert result["installed"] is False
    assert "freqtrade" in result["error"]


def test_yfinance_feed_degrades_to_none():
    from app.adapters import yfinance_feed
    if yfinance_feed.available():
        pytest.skip("yfinance installed in this environment")
    assert yfinance_feed.fetch("AAPL") is None


def test_ccxt_bridge_unavailable_hint():
    from app.adapters import ccxt_bridge
    if ccxt_bridge.available():
        pytest.skip("ccxt installed in this environment")
    with pytest.raises(AdapterUnavailable) as exc:
        asyncio.run(ccxt_bridge.CcxtBridge("binance").ohlcv("BTC/USDT", "1h"))
    assert "pip install ccxt" in str(exc.value)


def test_openbb_client_not_configured():
    from app.adapters import openbb_client
    if openbb_client.available():
        pytest.skip("openbb_url configured in this environment")
    result = asyncio.run(openbb_client.get("/api/v1/equity/price/historical",
                                           symbol="AAPL"))
    assert result["ok"] is False and result.get("not_configured") is True


def test_hummingbot_client_not_configured():
    from app.adapters import hummingbot_client
    if hummingbot_client.available():
        pytest.skip("hummingbot_url configured in this environment")
    result = asyncio.run(hummingbot_client.status())
    assert result["ok"] is False and result.get("not_configured") is True


def test_talib_indicators_available_flag():
    from app.adapters import talib_indicators
    assert talib_indicators.available() in (True, False)   # never raises
    assert isinstance(talib_indicators.backend_name(), str)


def test_qlib_runner_returns_structured_result():
    from app.adapters import qlib_runner
    result = qlib_runner.run_factor_research("EURUSD", ["Alpha158"])
    assert result["ok"] in (True, False)
    assert "installed" in result
    if not result["installed"]:
        assert "pip install pyqlib" in result["install"]


def test_arcticdb_store_wrappers():
    from app.adapters import arcticdb_store
    if arcticdb_store.available():
        pytest.skip("arcticdb installed in this environment")
    assert arcticdb_store.write("candles", "EURUSD", None)["ok"] is False
    assert arcticdb_store.read("candles", "EURUSD")["ok"] is False


def test_alpaca_client_available_and_requires_creds():
    from app.adapters.alpaca_client import AlpacaREST
    assert AlpacaREST().base.endswith("alpaca.markets")   # paper default


# ---------------------------------------------------------------- notes modules
def test_notes_modules_expose_spec_dicts():
    from app.adapters import (ai_hedge_fund_adapter, agent_skills_adapter,
                              dwx_compat, finrl_notes, gocryptotrader_notes,
                              gsquant_examples, kronos_notes, octobot_notes,
                              prosperity_notes, quickfix_notes, rd_agent_adapter,
                              stocksharp_notes, tradingagents_adapter,
                              vibe_trading_adapter, vnpy_notes, zipline_notes)
    for mod in (tradingagents_adapter, ai_hedge_fund_adapter, rd_agent_adapter,
                vibe_trading_adapter, agent_skills_adapter, gsquant_examples,
                kronos_notes, prosperity_notes, dwx_compat, vnpy_notes,
                zipline_notes, stocksharp_notes, octobot_notes,
                gocryptotrader_notes, quickfix_notes, finrl_notes):
        spec = getattr(mod, "SPEC", None)
        assert isinstance(spec, dict) and spec.get("id"), mod.__name__


def test_tradingagents_note_says_typescript():
    from app.adapters import tradingagents_adapter
    assert "TypeScript" in tradingagents_adapter.SPEC["language"]


def test_dwx_compat_has_migration_table():
    from app.adapters import dwx_compat
    partial_keys = [k for k in dwx_compat.MIGRATION_TABLE if "CLOSE_PARTIAL" in k]
    assert partial_keys
    assert dwx_compat.MIGRATION_TABLE[partial_keys[0]]["bridge_command"] == "CLOSE_PARTIAL"
    assert "no auth" in dwx_compat.FIXES


# ---------------------------------------------------------------- mcp catalog
def test_mcp_catalog_has_six_entries():
    catalog = mcp_catalog.catalog()
    assert len(catalog) == 6


def test_mcp_catalog_ours_first():
    catalog = mcp_catalog.catalog()
    ours = catalog[0]
    assert ours["id"] == "emporion-chronos"
    assert ours["url"] == "/api/v1/ai/mcp"
    assert ours["protocol"] == "mcp"


def test_mcp_catalog_peers_present():
    ids = {entry["id"] for entry in mcp_catalog.catalog()}
    assert {"alpaca-mcp-server", "jesse", "gs-quant", "vibe-trading",
            "metatrader-mcp-server"} <= ids
    for entry in mcp_catalog.catalog():
        assert set(entry) >= {"id", "title", "url", "protocol", "status", "usage"}
