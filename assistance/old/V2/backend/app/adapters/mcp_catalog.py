"""MCP server catalog — ours + peers.

Each descriptor: {id, title, url, protocol, status, usage}.  ``status``
mirrors the adapter registry (built_in / sidecar / documented).
"""
from __future__ import annotations


def catalog() -> list[dict]:
    return [
        {
            "id": "emporion-chronos",
            "title": "Emporion-Chronos MCP",
            "url": "/api/v1/ai/mcp",
            "protocol": "mcp",
            "status": "built_in",
            "usage": (
                "Our own tool gateway over the EngineHub: list_accounts, "
                "get_portfolio, read_market, run_backtest, place_paper_order, "
                "list_strategies, get_risk_state, send_alert. Point Claude/"
                "Cursor at GET /api/v1/ai/mcp for the manifest; invoke tools "
                "via POST /api/v1/ai/mcp/tools/{tool}/invoke (API-key auth)."
            ),
        },
        {
            "id": "alpaca-mcp-server",
            "title": "Alpaca MCP Server (official)",
            "url": "https://github.com/alpacahq/alpaca-mcp-server",
            "protocol": "mcp",
            "status": "sidecar",
            "usage": (
                "Official Alpaca toolsets (market data / trading / account). "
                "Run with APCA_API_KEY_ID + APCA_API_SECRET_KEY (paper base URL "
                "for tests); a peer of our gateway — the AI engine may call its "
                "tools for US equity flows."
            ),
        },
        {
            "id": "jesse",
            "title": "jesse MCP (built-in)",
            "url": "https://github.com/jesse-ai/jesse (jesse/mcp/server.py)",
            "protocol": "mcp",
            "status": "sidecar",
            "usage": (
                "jesse ships an MCP server with its FastAPI app — backtest, "
                "optimization and candle tools. Requires the full jesse stack "
                "(Redis + Postgres); peer for research-heavy agents."
            ),
        },
        {
            "id": "gs-quant",
            "title": "gs-quant MCP",
            "url": "https://github.com/goldmansachs/gs-quant (gs_quant/mcp)",
            "protocol": "mcp",
            "status": "documented",
            "usage": (
                "Goldman's gs-quant packages an MCP server (client.py/run.py + "
                "tools/) — but every tool is auth-gated behind a GS Marquee "
                "client id/secret. Also the packaging template we followed."
            ),
        },
        {
            "id": "vibe-trading",
            "title": "Vibe-Trading MCP",
            "url": "https://github.com/HKUDS/Vibe-Trading (vibe-trading-mcp entry)",
            "protocol": "mcp",
            "status": "sidecar",
            "usage": (
                "HKUDS Vibe-Trading ships an MCP server (vibe-trading-mcp). "
                "Heavy multi-component product; usable as one optional agent "
                "backend / skill-pack reference."
            ),
        },
        {
            "id": "metatrader-mcp-server",
            "title": "MetaTrader MCP Server",
            "url": "https://github.com/ariadng/metatrader-mcp-server",
            "protocol": "mcp",
            "status": "sidecar",
            "usage": (
                "Community MCP + HTTP servers driving an MT5 terminal via "
                "pymt5linux. Needs MT5 terminal + Python on the same Windows "
                "box (or wine). Alternative MT5 connectivity while our own "
                "Chronos Bridge (MetaTrader 5 / MetaTrader 4) matures."
            ),
        },
    ]
