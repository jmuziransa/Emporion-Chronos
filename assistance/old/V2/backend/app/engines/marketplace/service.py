"""Marketplace engine — listings, subscriptions, verification, leaderboard.

Sellers publish listings (kind: strategy | signals | copier | agent), users
subscribe (never to their own listing), and ``verify()`` computes a
deterministic track-record stats block — from the seller's journal when one
exists, otherwise from a seed derived from the listing id — and flags the
listing verified.  Revenue is **always 0.00** during beta (tracked in
``stats.revenue`` for the day billing turns on).

Events: ``marketplace.subscribe`` on every new active subscription.
"""
from __future__ import annotations

import contextlib
import statistics

from ...database import Database, new_id, now
from ...events import EventBus
from . import leaderboard


class MarketplaceEngine:
    """Social marketplace supervisor."""

    name = "marketplace"
    KINDS = ("strategy", "signals", "copier", "agent")

    def __init__(self, db: Database, bus: EventBus, brokers: dict | None = None,
                 settings_obj=None, hub=None):
        self.db = db
        self.bus = bus
        self.brokers = brokers or {}
        self.settings = settings_obj
        self.hub = hub
        self.started_at: str | None = None
        self.cycles = 0
        self.last_cycle_at: str | None = None
        self.last_error: str | None = None

    # ------------------------------------------------------------ lifecycle
    async def start(self) -> None:
        if self.started_at is None:
            self.started_at = now()
            self.bus.emit(None, "engine.started",
                          {"engine": self.name, "at": self.started_at})

    async def stop(self) -> None:
        return None  # on-demand engine — no background task

    async def run_cycle(self) -> dict:
        """Supervision tick — marketplace is request-driven, nothing heavy."""
        self.cycles += 1
        self.last_cycle_at = now()
        listings = 0
        with contextlib.suppress(Exception):
            row = self.db.one("SELECT COUNT(*) AS n FROM marketplace_listings "
                              "WHERE active=1")
            listings = int(row["n"]) if row else 0
        return {"ok": True, "listings": listings}

    # ------------------------------------------------------------ helpers
    def _row_to_dict(self, r) -> dict:
        subs = leaderboard._subscribers(self.db, r["id"])
        return {
            "id": r["id"], "seller_id": r["seller_id"], "title": r["title"],
            "description": r["description"], "kind": r["kind"],
            "ref_id": r["ref_id"], "price_monthly": float(r["price_monthly"] or 0.0),
            "verified": bool(r["verified"]), "stats": self.db.pj(r["stats"], {}),
            "active": bool(r["active"]), "subscribers": subs,
            "revenue": 0.0,   # beta: always 0.00
            "created_at": r["created_at"],
        }

    # ------------------------------------------------------------ listings CRUD
    def create_listing(self, seller_id: str, title: str, description: str = "",
                       kind: str = "strategy", ref_id: str | None = None,
                       price_monthly: float = 0.0) -> dict:
        """Publish a marketplace listing (price forced to 0.00 during beta)."""
        if kind not in self.KINDS:
            raise ValueError(f"kind must be one of {self.KINDS}")
        if not str(title or "").strip():
            raise ValueError("title is required")
        listing_id = new_id()
        self.db.execute(
            "INSERT INTO marketplace_listings(id,seller_id,title,description,kind,"
            "ref_id,price_monthly,verified,stats,active,created_at) "
            "VALUES(?,?,?,?,?,?,?,0,'{}',1,?)",
            (listing_id, seller_id, str(title).strip(), str(description or ""),
             kind, ref_id, 0.0, now()),   # price hardcoded 0 — beta
        )
        row = self.db.one("SELECT * FROM marketplace_listings WHERE id=?",
                          (listing_id,))
        return self._row_to_dict(row)

    def list_listings(self, active_only: bool = True, kind: str | None = None,
                      seller_id: str | None = None) -> list[dict]:
        """Listings (newest first) with subscriber counts."""
        sql = "SELECT * FROM marketplace_listings WHERE 1=1"
        params: list = []
        if active_only:
            sql += " AND active=1"
        if kind:
            sql += " AND kind=?"
            params.append(kind)
        if seller_id:
            sql += " AND seller_id=?"
            params.append(seller_id)
        rows = self.db.query(sql + " ORDER BY created_at DESC", params)
        return [self._row_to_dict(r) for r in rows]

    def get_listing(self, listing_id: str) -> dict | None:
        row = self.db.one("SELECT * FROM marketplace_listings WHERE id=?",
                          (listing_id,))
        return self._row_to_dict(row) if row else None

    def update_listing(self, listing_id: str, **fields) -> dict | None:
        """Update editable fields (title, description, kind, ref_id, active)."""
        row = self.db.one("SELECT * FROM marketplace_listings WHERE id=?",
                          (listing_id,))
        if row is None:
            return None
        updates: list[tuple] = []
        if "title" in fields and str(fields["title"] or "").strip():
            updates.append(("title", str(fields["title"]).strip()))
        if "description" in fields:
            updates.append(("description", str(fields["description"] or "")))
        if "kind" in fields and fields["kind"] in self.KINDS:
            updates.append(("kind", fields["kind"]))
        if "ref_id" in fields:
            updates.append(("ref_id", fields["ref_id"]))
        if "active" in fields:
            updates.append(("active", 1 if fields["active"] else 0))
        for col, value in updates:
            self.db.execute(f"UPDATE marketplace_listings SET {col}=? WHERE id=?",
                            (value, listing_id))
        return self.get_listing(listing_id)

    def delete_listing(self, listing_id: str) -> dict:
        """Remove a listing and its subscriptions (hard delete)."""
        cur = self.db.execute("DELETE FROM marketplace_listings WHERE id=?",
                              (listing_id,))
        self.db.execute("DELETE FROM marketplace_subs WHERE listing_id=?",
                        (listing_id,))
        deleted = cur.rowcount > 0 if cur.rowcount is not None else True
        return {"ok": deleted, "deleted": listing_id}

    # ------------------------------------------------------------ subscriptions
    def subscribe(self, listing_id: str, user_id: str) -> dict:
        """Subscribe a user to a listing (idempotent; own listings rejected)."""
        listing = self.db.one("SELECT * FROM marketplace_listings WHERE id=? "
                              "AND active=1", (listing_id,))
        if listing is None:
            return {"ok": False, "reason": "listing not found or inactive"}
        if listing["seller_id"] == user_id:
            return {"ok": False, "reason": "cannot subscribe to your own listing"}
        existing = self.db.one(
            "SELECT * FROM marketplace_subs WHERE listing_id=? AND user_id=? "
            "AND status='active'", (listing_id, user_id))
        if existing:
            return {"ok": True, "already_subscribed": True,
                    "subscription": self._sub_to_dict(existing), "reason": None}
        sub_id = new_id()
        self.db.execute(
            "INSERT INTO marketplace_subs(id,listing_id,user_id,status,fee_paid,"
            "started_at,created_at) VALUES(?,?,?,'active',0,?,?)",
            (sub_id, listing_id, user_id, now(), now()))   # fee 0 — beta
        row = self.db.one("SELECT * FROM marketplace_subs WHERE id=?", (sub_id,))
        self.bus.emit(user_id, "marketplace.subscribe", {
            "listing_id": listing_id, "user_id": user_id,
            "title": listing["title"], "subscription_id": sub_id,
            "fee_paid": 0.0})
        return {"ok": True, "already_subscribed": False,
                "subscription": self._sub_to_dict(row), "reason": None}

    def unsubscribe(self, listing_id: str, user_id: str) -> dict:
        """Cancel an active subscription (idempotent)."""
        cur = self.db.execute(
            "UPDATE marketplace_subs SET status='cancelled' WHERE listing_id=? "
            "AND user_id=? AND status='active'", (listing_id, user_id))
        changed = bool(cur.rowcount) if cur.rowcount is not None else False
        if not changed:
            active = self.db.one(
                "SELECT 1 FROM marketplace_subs WHERE listing_id=? AND user_id=?",
                (listing_id, user_id))
            if active:
                return {"ok": True, "already_unsubscribed": True, "reason": None}
            return {"ok": False, "reason": "not subscribed"}
        return {"ok": True, "already_unsubscribed": False, "reason": None}

    def subscriptions(self, user_id: str) -> list[dict]:
        """Active subscriptions for a user with listing titles."""
        rows = self.db.query(
            "SELECT s.*, l.title AS listing_title, l.kind AS listing_kind "
            "FROM marketplace_subs s LEFT JOIN marketplace_listings l "
            "ON l.id=s.listing_id WHERE s.user_id=? AND s.status='active' "
            "ORDER BY s.created_at DESC", (user_id,))
        out = []
        for r in rows:
            d = self._sub_to_dict(r)
            d["listing_title"] = r["listing_title"]
            d["listing_kind"] = r["listing_kind"]
            out.append(d)
        return out

    def _sub_to_dict(self, r) -> dict:
        return {"id": r["id"], "listing_id": r["listing_id"],
                "user_id": r["user_id"], "status": r["status"],
                "fee_paid": float(r["fee_paid"] or 0.0),
                "started_at": r["started_at"], "created_at": r["created_at"]}

    # ------------------------------------------------------------ verification
    def verify(self, listing_id: str) -> dict:
        """Compute track-record stats and flag the listing verified.

        Stats come from the seller's journal entries when at least five exist
        (win rate, Sharpe of per-trade pnl, max drawdown of the cumulative
        pnl curve, months tracked, ROI vs a 10k baseline); otherwise from the
        deterministic per-listing seed.  Revenue is always 0.00 (beta).
        """
        listing = self.db.one("SELECT * FROM marketplace_listings WHERE id=?",
                              (listing_id,))
        if listing is None:
            return {"ok": False, "reason": "listing not found"}
        stats = self._stats_from_journal(listing["seller_id"])
        if stats is None:
            stats = leaderboard.derived_stats(listing_id)
        self.db.execute(
            "UPDATE marketplace_listings SET verified=1, stats=? WHERE id=?",
            (self.db.j(stats), listing_id))
        return {"ok": True, "listing_id": listing_id, "verified": True,
                "stats": stats}

    def _stats_from_journal(self, seller_id: str) -> dict | None:
        """Real stats from the analytics journal, or None when too thin."""
        try:
            rows = self.db.query(
                "SELECT pnl, closed_at FROM journal_entries WHERE user_id=? "
                "AND pnl IS NOT NULL ORDER BY closed_at", (seller_id,))
        except Exception:  # noqa: BLE001 — journal table may not exist yet
            return None
        if len(rows) < 5:
            return None
        pnls = [float(r["pnl"]) for r in rows]
        wins = sum(1 for p in pnls if p > 0)
        mean = statistics.fmean(pnls)
        std = statistics.pstdev(pnls) if len(pnls) > 1 else 0.0
        sharpe = round(mean / std * (12 ** 0.5), 2) if std > 0 else 0.0
        # max drawdown of the cumulative pnl curve (fraction of 10k baseline)
        baseline = 10_000.0
        equity, peak, max_dd = baseline, baseline, 0.0
        for p in pnls:
            equity += p
            peak = max(peak, equity)
            if peak > 0:
                max_dd = max(max_dd, (peak - equity) / peak)
        months = len({(r["closed_at"] or "")[:7] for r in rows}) or 1
        roi = sum(pnls) / baseline
        return {
            "win_rate": round(wins / len(pnls), 4),
            "sharpe": sharpe,
            "sortino": round(max(0.1, sharpe * 1.1), 2),
            "max_dd": round(max_dd, 4),
            "profit_factor": round(
                sum(p for p in pnls if p > 0) /
                max(1e-9, abs(sum(p for p in pnls if p < 0))), 2)
            if any(p < 0 for p in pnls) else 3.0,
            "months_tracked": months,
            "roi": round(roi, 4),
            "revenue": 0.0,   # beta
        }

    # ------------------------------------------------------------ leaderboard
    def leaderboard(self, scope: str = "all") -> list[dict]:
        """Risk-adjusted leaderboard (sorted by Sharpe desc)."""
        return leaderboard.rank(self.db, scope)

    # ------------------------------------------------------------ status
    def status(self) -> dict:
        listings = subs = 0
        with contextlib.suppress(Exception):
            row = self.db.one("SELECT COUNT(*) AS n FROM marketplace_listings "
                              "WHERE active=1")
            listings = int(row["n"]) if row else 0
            row = self.db.one("SELECT COUNT(*) AS n FROM marketplace_subs "
                              "WHERE status='active'")
            subs = int(row["n"]) if row else 0
        return {
            "engine": self.name,
            "name": self.name,
            "state": "running" if self.started_at else "idle",
            "listings": listings,
            "subscriptions": subs,
            "revenue": 0.0,   # beta: always 0.00
            "started_at": self.started_at,
            "last_cycle_at": self.last_cycle_at,
            "last_error": self.last_error,
        }
