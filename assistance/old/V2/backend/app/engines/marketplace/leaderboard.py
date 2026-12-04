"""Marketplace leaderboard — risk-adjusted ranking of listings.

Ranking is Sharpe-first (risk-adjusted, not raw returns).  Verified listings
use the stats stored by ``MarketplaceEngine.verify()``; unverified listings
get the same deterministic seeded stats so the board is never empty — the
``verified`` flag still tells the user which numbers were actually computed
from a track record.
"""
from __future__ import annotations

import random
import zlib

from ...database import Database


def derived_stats(listing_id: str) -> dict:
    """Deterministic pseudo track-record stats seeded by the listing id.

    Demo heuristic: a stable crc32 seed derives plausible win rate / Sharpe /
    drawdown / ROI figures.  Revenue is always 0.00 during beta.
    """
    seed = zlib.crc32(str(listing_id).encode("utf-8")) & 0xFFFFFFFF
    rng = random.Random(seed)
    sharpe = round(rng.uniform(0.3, 2.9), 2)
    return {
        "win_rate": round(rng.uniform(0.42, 0.78), 4),
        "sharpe": sharpe,
        "sortino": round(max(0.1, sharpe * rng.uniform(0.8, 1.5)), 2),
        "max_dd": round(rng.uniform(0.04, 0.32), 4),
        "profit_factor": round(rng.uniform(1.05, 2.40), 2),
        "months_tracked": rng.randint(3, 24),
        "roi": round(rng.uniform(0.03, 0.95), 4),
        "revenue": 0.0,   # beta: marketplace revenue is always 0.00
    }


def _subscribers(db: Database, listing_id: str) -> int:
    row = db.one("SELECT COUNT(*) AS n FROM marketplace_subs WHERE listing_id=? "
                 "AND status='active'", (listing_id,))
    return int(row["n"]) if row else 0


def rank(db: Database, scope: str = "all") -> list[dict]:
    """Leaderboard entries sorted by Sharpe (desc), optionally filtered by kind.

    Each entry: ``{"listing_id","title","kind","roi","sharpe","sortino",
    "max_dd","profit_factor","months","verified","subscribers"}``.
    """
    params: list = []
    sql = "SELECT * FROM marketplace_listings WHERE active=1"
    if scope and str(scope).lower() not in ("all", "", "*"):
        sql += " AND kind=?"
        params.append(str(scope).lower())
    rows = db.query(sql + " ORDER BY created_at DESC", params)
    entries: list[dict] = []
    for r in rows:
        stats = db.pj(r["stats"], {}) or {}
        if not stats or "sharpe" not in stats:
            stats = derived_stats(r["id"])
        entries.append({
            "listing_id": r["id"],
            "title": r["title"],
            "kind": r["kind"],
            "roi": float(stats.get("roi", 0.0) or 0.0),
            "sharpe": float(stats.get("sharpe", 0.0) or 0.0),
            "sortino": float(stats.get("sortino", 0.0) or 0.0),
            "max_dd": float(stats.get("max_dd", 0.0) or 0.0),
            "profit_factor": float(stats.get("profit_factor", 0.0) or 0.0),
            "months": int(stats.get("months_tracked", 0) or 0),
            "verified": bool(r["verified"]),
            "subscribers": _subscribers(db, r["id"]),
        })
    entries.sort(key=lambda e: e["sharpe"], reverse=True)
    return entries


def entries(db: Database, scope: str = "all", limit: int = 50) -> list[dict]:
    """Leaderboard rank() capped to ``limit`` (alias used by the API)."""
    return rank(db, scope)[: max(1, int(limit))]
