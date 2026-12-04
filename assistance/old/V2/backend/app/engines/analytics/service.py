"""Analytics engine — journal, MFE/MAE, equity curves, reports, overview.

``overview_stats()`` is THE aggregate consumed by the ``/api/v1/overview``
router: total revenue/pnl, win rate, Sharpe, max drawdown, per-category
breakdown (copier / strategies / lab / backtest / quant / ai / marketplace /
risk / monitoring), the platform equity curve and the latest alerts.  All
values are computed from the real v2/v3 tables; missing data degrades to
zeros, never to errors.
"""
from __future__ import annotations

import contextlib

from ...database import Database, now
from ...events import EventBus
from . import equity, journal, reports


def _count(db: Database, sql: str, params: list = ()) -> int:
    try:
        row = db.one(sql, params)
        return int(row["n"]) if row else 0
    except Exception:  # noqa: BLE001 — optional v3 tables -> zero
        return 0


class AnalyticsEngine:
    """Journaling & platform-ops supervisor."""

    name = "analytics"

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
        """Supervision tick — deliberately light (aggregates are on-demand)."""
        self.cycles += 1
        self.last_cycle_at = now()
        return {"ok": True}

    # ------------------------------------------------------------ journal
    def sync_journal(self, user_id: str | None = None) -> dict:
        """Sync closed deals into the journal (idempotent)."""
        return journal.sync_from_deals(self.db, hub=self.hub, user_id=user_id)

    def add_journal_entry(self, user_id: str, entry: dict) -> dict:
        return journal.create_entry(self.db, user_id, entry or {})

    def journal_entries(self, user_id: str | None = None,
                        symbol: str | None = None, tags: list[str] | None = None,
                        limit: int = 200) -> list[dict]:
        return journal.list_entries(self.db, user_id=user_id, symbol=symbol,
                                    tags=tags, limit=limit)

    def journal_entry(self, entry_id: str) -> dict | None:
        return journal.get_entry(self.db, entry_id)

    def update_journal_entry(self, entry_id: str, notes: str | None = None,
                             tags: list[str] | None = None) -> dict | None:
        return journal.update_entry(self.db, entry_id, notes=notes, tags=tags)

    # ------------------------------------------------------------ MFE/MAE
    def mfe_mae(self, entry: dict) -> dict:
        """Max favorable/adverse excursion for a trade.

        Uses data-engine candles between ``opened_at`` and ``closed_at`` when
        available; falls back to deriving both from entry/exit prices only.
        """
        entry = entry or {}
        symbol = str(entry.get("symbol") or "")
        side = str(entry.get("side") or "buy")
        entry_price = entry.get("entry_price")
        if entry_price is None:
            return {"mfe": None, "mae": None}
        candles = journal._candles_between(self.hub, symbol,
                                           entry.get("opened_at"),
                                           entry.get("closed_at"))
        if candles:
            return journal.compute_mfe_mae(candles, side, entry_price)
        # fallback: derive from entry/exit prices only
        exit_price = entry.get("exit_price")
        if exit_price is None:
            return {"mfe": None, "mae": None}
        try:
            e, x = float(entry_price), float(exit_price)
        except (TypeError, ValueError):
            return {"mfe": None, "mae": None}
        diff = (x - e) if side.lower() in ("buy", "long") else (e - x)
        return {"mfe": round(max(diff, 0.0), 5), "mae": round(max(-diff, 0.0), 5)}

    # ------------------------------------------------------------ equity
    def equity_curve(self, user_id: str | None = None) -> list[dict]:
        return equity.equity_curve(self.db, user_id)

    def drawdown_series(self, user_id: str | None = None) -> list[dict]:
        return equity.drawdown_series(self.equity_curve(user_id))

    def correlation_matrix(self, returns_by_key: dict[str, list[float]]) -> dict:
        """Pearson correlation matrix between return series (e.g. strategies)."""
        return equity.pearson_matrix(returns_by_key)

    def strategy_correlation(self, user_id: str | None = None) -> dict:
        """Daily-returns correlation between strategies with executed signals."""
        try:
            rows = self.db.query(
                "SELECT strategy_id, substr(ts,1,10) AS day, COUNT(*) AS n "
                "FROM strategy_signals WHERE 1=1"
                + (" AND user_id=?" if user_id else "")
                + " GROUP BY strategy_id, day ORDER BY day", 
                ([user_id] if user_id else []))
        except Exception:  # noqa: BLE001
            rows = []
        by_strategy: dict[str, dict[str, float]] = {}
        for r in rows:
            by_strategy.setdefault(r["strategy_id"], {})[r["day"]] = float(r["n"])
        if not by_strategy:
            return {"keys": [], "matrix": [], "by_pair": {}}
        series = {sid: list(days.values()) for sid, days in by_strategy.items()}
        return equity.pearson_matrix(series)

    # ------------------------------------------------------------ reports
    def period_report(self, user_id: str | None = None,
                      period: str = "daily") -> dict:
        return reports.period_report(self.db, user_id=user_id, period=period)

    def category_breakdown(self, user_id: str | None = None) -> dict:
        return reports.category_breakdown(self.db, user_id=user_id)

    # ------------------------------------------------------------ overview
    def overview_stats(self) -> dict:
        """THE dashboard aggregate — exact shape consumed by /api/v1/overview."""
        db = self.db

        # --- headline numbers (platform-wide, realized) ---
        row = db.one(
            "SELECT COALESCE(SUM(profit - commission - swap), 0) AS pnl, "
            "COUNT(*) AS n, SUM(CASE WHEN (profit - commission - swap) > 0 "
            "THEN 1 ELSE 0 END) AS wins FROM deals WHERE kind='exit'")
        total_pnl = round(float(row["pnl"] or 0.0), 2) if row else 0.0
        trades = int(row["n"] or 0) if row else 0
        wins = int(row["wins"] or 0) if row else 0
        win_rate = round(wins / trades, 4) if trades else 0.0

        daily = equity.daily_pnl_series(db)
        sharpe = equity.sharpe_ratio([d["pnl"] for d in daily])
        curve = equity.equity_curve(db)
        max_dd = equity.max_drawdown(curve)
        open_positions = _count(
            db, "SELECT COUNT(*) AS n FROM positions WHERE status='open'")

        # --- by category ---
        cat = reports.category_breakdown(db)
        best_sharpe = None
        with contextlib.suppress(Exception):
            for r in db.query("SELECT metrics FROM backtests WHERE status='done'"):
                metrics = db.pj(r["metrics"], {}) or {}
                value = metrics.get("sharpe")
                if isinstance(value, (int, float)) \
                        and (best_sharpe is None or value > best_sharpe):
                    best_sharpe = round(float(value), 3)

        kill_switch = db.get_state("kill_switch") == "1"
        by_category = {
            "copier": {"label": "Copy Trading", "pnl": cat["copier"]["pnl"],
                       "trades": cat["copier"]["trades"],
                       "active": cat["copier"]["active"]},
            "strategies": {"label": "Strategies", "pnl": cat["strategies"]["pnl"],
                           "trades": cat["strategies"]["trades"],
                           "active": cat["strategies"]["active"]},
            "lab": {"label": "Strategy Lab", "pnl": cat["lab"]["pnl"],
                    "trades": cat["lab"]["trades"], "active": cat["lab"]["active"]},
            "backtest": {"label": "Backtests",
                         "runs": _count(db, "SELECT COUNT(*) AS n FROM backtests"),
                         "best_sharpe": best_sharpe},
            "quant": {"label": "Quant",
                      "jobs": _count(db, "SELECT COUNT(*) AS n FROM quant_jobs")},
            "ai": {"label": "AI Agents",
                   "committee_runs": _count(
                       db, "SELECT COUNT(*) AS n FROM ai_committee_runs")},
            "marketplace": {"label": "Marketplace", "revenue": 0.0,
                            "listings": _count(
                                db, "SELECT COUNT(*) AS n FROM "
                                "marketplace_listings WHERE active=1"),
                            "subs": _count(
                                db, "SELECT COUNT(*) AS n FROM "
                                "marketplace_subs WHERE status='active'")},
            "risk": {"label": "Risk", "kill_switch": kill_switch,
                     "automation_rules": _count(
                         db, "SELECT COUNT(*) AS n FROM automation_rules "
                         "WHERE enabled=1")},
            "monitoring": {"label": "Monitoring",
                           "alerts": _count(
                               db, "SELECT COUNT(*) AS n FROM monitor_alerts "
                               "WHERE resolved_at IS NULL"),
                           **self._engines_health()},
        }

        # --- alerts (latest 10) ---
        alerts: list[dict] = []
        with contextlib.suppress(Exception):
            for r in db.query("SELECT * FROM monitor_alerts ORDER BY id DESC "
                              "LIMIT 10"):
                alerts.append({
                    "id": r["id"], "user_id": r["user_id"],
                    "severity": r["severity"], "source": r["source"],
                    "code": r["code"], "message": r["message"],
                    "payload": db.pj(r["payload"], {}),
                    "created_at": r["created_at"], "resolved_at": r["resolved_at"],
                })

        return {
            "total_revenue": total_pnl,   # beta: revenue == realized pnl
            "total_pnl": total_pnl,
            "win_rate": win_rate,
            "sharpe": sharpe,
            "max_dd": max_dd,
            "open_positions": open_positions,
            "by_category": by_category,
            "equity_curve": curve,
            "alerts": alerts,
            "generated_at": now(),
        }

    def _engines_health(self) -> dict:
        """engines_up/engines_total from the hub status (zeros without hub)."""
        up = total = 0
        with contextlib.suppress(Exception):
            if self.hub is not None and hasattr(self.hub, "status"):
                statuses = self.hub.status() or {}
                total = len(statuses)
                for st in statuses.values():
                    if not isinstance(st, dict):
                        continue
                    if st.get("state") == "failed" or st.get("error"):
                        continue
                    if st.get("running") is True \
                            or st.get("state") in ("running", "idle"):
                        up += 1
        return {"engines_up": up, "engines_total": total}

    # ------------------------------------------------------------ status
    def status(self) -> dict:
        entries = 0
        with contextlib.suppress(Exception):
            entries = _count(
                self.db, "SELECT COUNT(*) AS n FROM journal_entries")
        return {
            "engine": self.name,
            "name": self.name,
            "state": "running" if self.started_at else "idle",
            "journal_entries": entries,
            "started_at": self.started_at,
            "last_cycle_at": self.last_cycle_at,
            "last_error": self.last_error,
        }
