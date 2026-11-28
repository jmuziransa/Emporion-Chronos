"""Billing engine — plans, subscriptions, zero-amount invoices, usage metering.

ALL ZERO DURING BETA (architecture §3.10):
  * plans free / pro / enterprise all cost $0.00 (pro/enterprise are "beta")
  * invoices always amount 0.00 (currency USD, status paid)
  * no payment provider integration — placeholders documented below

Plans and limits (seeded by ``ensure_plans`` / ``start``):
    free       max_accounts 3,   max_copiers 2,   max_strategies 5,   api_rpm 60
    pro        max_accounts 25,  max_copiers 20,  max_strategies 50,  api_rpm 600
    enterprise max_accounts 100, max_copiers 100, max_strategies 500, api_rpm 6000

Usage metering: ``record_usage(user, metric, value)`` upserts a
``billing_usage`` counter per (user, metric, period) where period is the
UTC ``YYYY-MM`` month; ``usage(user)`` returns the current period counters.

Payment provider integration (placeholder for post-beta): swap
``invoice()`` for Stripe Billing / Paddle calls — the schema already has
``billing_invoices.amount/currency/status`` so only this service changes.
"""
from __future__ import annotations

import time
from collections import deque
from datetime import datetime, timezone
from typing import Any

from ...database import Database, new_id, now
from ...events import EventBus

PLAN_SPECS: list[dict[str, Any]] = [
    {"code": "free", "name": "Free", "price_monthly": 0.0,
     "limits": {"max_accounts": 3, "max_copiers": 2, "max_strategies": 5, "api_rpm": 60}},
    {"code": "pro", "name": "Pro (beta)", "price_monthly": 0.0,
     "limits": {"max_accounts": 25, "max_copiers": 20, "max_strategies": 50, "api_rpm": 600}},
    {"code": "enterprise", "name": "Enterprise (beta)", "price_monthly": 0.0,
     "limits": {"max_accounts": 100, "max_copiers": 100, "max_strategies": 500,
                "api_rpm": 6000}},
]


def current_period(now_ts: str | None = None) -> str:
    """UTC YYYY-MM period key for usage metering."""
    ts = now_ts or now()
    return ts[:7]


class BillingEngine:
    """Plan/subscription/invoice/usage service — every amount is 0.00."""

    name = "billing"

    def __init__(self, db: Database, bus: EventBus, brokers: dict | None = None,
                 settings_obj: Any = None, hub: Any = None):
        self.db = db
        self.bus = bus
        self.brokers = brokers or {}
        self.settings = settings_obj
        self.hub = hub
        self._started = False
        self.started_at: str | None = None

    # ------------------------------------------------------------ lifecycle
    async def start(self) -> None:
        if self._started:
            return
        self.ensure_plans()
        self._started = True
        self.started_at = now()

    async def stop(self) -> None:
        self._started = False

    async def run_cycle(self) -> dict | None:
        """Billing is request-driven — the supervision tick is a no-op."""
        return {"noop": True}

    def status(self) -> dict:
        try:
            plans = self.db.one("SELECT COUNT(*) AS n FROM billing_plans")["n"]
            subs = self.db.one(
                "SELECT COUNT(*) AS n FROM billing_subscriptions WHERE status='active'")["n"]
        except Exception:  # noqa: BLE001 — status never raises
            plans = subs = 0
        return {"name": self.name,
                "state": "running" if self._started else "idle",
                "plans": plans, "subscriptions": subs,
                "beta_zero": True}

    # ------------------------------------------------------------ plans
    def ensure_plans(self) -> list[dict[str, Any]]:
        """Create free/pro/enterprise plans if missing (idempotent)."""
        out: list[dict[str, Any]] = []
        for spec in PLAN_SPECS:
            row = self.db.one("SELECT * FROM billing_plans WHERE code=?", (spec["code"],))
            if row is None:
                self.db.execute(
                    "INSERT INTO billing_plans(id, code, name, price_monthly, limits, "
                    "active, created_at) VALUES(?,?,?,?,?,1,?)",
                    (new_id(), spec["code"], spec["name"], spec["price_monthly"],
                     Database.j(spec["limits"]), now()),
                )
                row = self.db.one("SELECT * FROM billing_plans WHERE code=?", (spec["code"],))
            out.append(self._plan_row(row))
        return out

    def list_plans(self) -> list[dict[str, Any]]:
        rows = self.db.query("SELECT * FROM billing_plans WHERE active=1 ORDER BY created_at")
        return [self._plan_row(r) for r in rows]

    def plan_by_code(self, code: str) -> dict[str, Any] | None:
        row = self.db.one("SELECT * FROM billing_plans WHERE code=?", (code,))
        return self._plan_row(row) if row else None

    @staticmethod
    def _plan_row(row: Any) -> dict[str, Any]:
        return {
            "id": row["id"], "code": row["code"], "name": row["name"],
            "price_monthly": float(row["price_monthly"] or 0.0),
            "limits": Database.pj(row["limits"], {}) or {},
            "active": bool(row["active"]),
            "created_at": row["created_at"],
        }

    # ------------------------------------------------------------ subscriptions
    def subscribe(self, user_id: str, plan_code: str) -> dict[str, Any]:
        """(Re)subscribe a user to a plan — cancels the previous active sub."""
        plan = self.plan_by_code(plan_code)
        if plan is None:
            raise ValueError(f"unknown plan code '{plan_code}' "
                             f"(available: free, pro, enterprise)")
        self.db.execute(
            "UPDATE billing_subscriptions SET status='cancelled' "
            "WHERE user_id=? AND status='active'", (user_id,))
        sub_id = new_id()
        ts = now()
        self.db.execute(
            "INSERT INTO billing_subscriptions(id, user_id, plan_id, status, started_at, "
            "renewed_at) VALUES(?,?,?,'active',?,?)", (sub_id, user_id, plan["id"], ts, ts))
        self.bus.emit(user_id, "billing.subscribed",
                      {"user_id": user_id, "plan": plan_code, "at": ts})
        out = self.current(user_id)
        assert out["subscription"] is not None
        return out

    def unsubscribe(self, user_id: str) -> dict[str, Any]:
        """Cancel the active subscription (user falls back to free)."""
        self.db.execute(
            "UPDATE billing_subscriptions SET status='cancelled' "
            "WHERE user_id=? AND status='active'", (user_id,))
        return self.current(user_id)

    def current(self, user_id: str) -> dict[str, Any]:
        """Active subscription + plan of a user (free plan when none)."""
        row = self.db.one(
            "SELECT s.* FROM billing_subscriptions s WHERE s.user_id=? AND "
            "s.status='active' ORDER BY s.started_at DESC LIMIT 1", (user_id,))
        if row is None:
            plan = self.plan_by_code("free")
            if plan is None:
                plan = self.ensure_plans()[0]
            return {"plan": plan, "subscription": None}
        plan_row = self.db.one("SELECT * FROM billing_plans WHERE id=?", (row["plan_id"],))
        return {
            "plan": self._plan_row(plan_row) if plan_row else self.plan_by_code("free"),
            "subscription": {
                "id": row["id"], "user_id": row["user_id"], "plan_id": row["plan_id"],
                "status": row["status"], "started_at": row["started_at"],
                "renewed_at": row["renewed_at"],
            },
        }

    # ------------------------------------------------------------ invoices
    def invoice(self, user_id: str, period_start: str | None = None,
                period_end: str | None = None) -> dict[str, Any]:
        """Create (or return the existing) invoice for a period — amount 0.00.

        period defaults to the current UTC month.  Line items are returned
        in the payload (beta: single $0.00 line).
        """
        ps, pe = self._period_bounds(period_start, period_end)
        row = self.db.one(
            "SELECT * FROM billing_invoices WHERE user_id=? AND period_start=? AND "
            "period_end=?", (user_id, ps, pe))
        if row is not None:
            return self._invoice_row(row)
        sub = self.current(user_id)
        iid = new_id()
        ts = now()
        self.db.execute(
            "INSERT INTO billing_invoices(id, user_id, subscription_id, period_start, "
            "period_end, amount, currency, status, created_at) VALUES(?,?,?,?,?,?,?,?,?)",
            (iid, user_id, (sub.get("subscription") or {}).get("id"), ps, pe,
             0.0, "USD", "paid", ts))
        row = self.db.one("SELECT * FROM billing_invoices WHERE id=?", (iid,))
        assert row is not None
        return self._invoice_row(row)

    def invoices(self, user_id: str, limit: int = 50) -> list[dict[str, Any]]:
        rows = self.db.query(
            "SELECT * FROM billing_invoices WHERE user_id=? ORDER BY created_at DESC "
            "LIMIT ?", (user_id, limit))
        return [self._invoice_row(r) for r in rows]

    @staticmethod
    def _invoice_row(row: Any) -> dict[str, Any]:
        return {
            "id": row["id"], "user_id": row["user_id"],
            "subscription_id": row["subscription_id"],
            "period_start": row["period_start"], "period_end": row["period_end"],
            "amount": float(row["amount"] or 0.0), "currency": row["currency"],
            "status": row["status"], "created_at": row["created_at"],
            "lines": [{"item": "platform access (beta)", "amount": 0.0}],
        }

    @staticmethod
    def _period_bounds(period_start: str | None, period_end: str | None,
                       ) -> tuple[str, str]:
        if period_start and period_end:
            return str(period_start), str(period_end)
        start = datetime.now(timezone.utc).replace(day=1, hour=0, minute=0, second=0,
                                                   microsecond=0)
        nxt_month = (start.month % 12) + 1
        nxt_year = start.year + (1 if nxt_month == 1 else 0)
        end = start.replace(year=nxt_year, month=nxt_month)
        if period_start:
            return str(period_start), end.isoformat(timespec="seconds")
        return (start.isoformat(timespec="seconds"),
                end.isoformat(timespec="seconds"))

    # ------------------------------------------------------------ usage
    def record_usage(self, user_id: str, metric: str, value: float = 1) -> dict[str, Any]:
        """Upsert a usage counter for (user, metric, current UTC month)."""
        metric = str(metric)
        period = current_period()
        row = self.db.one(
            "SELECT id, value FROM billing_usage WHERE user_id=? AND metric=? AND period=?",
            (user_id, metric, period))
        if row is None:
            self.db.execute(
                "INSERT INTO billing_usage(id, user_id, metric, value, period, created_at) "
                "VALUES(?,?,?,?,?,?)",
                (new_id(), user_id, metric, float(value), period, now()))
            total = float(value)
        else:
            total = round(float(row["value"] or 0.0) + float(value), 4)
            self.db.execute("UPDATE billing_usage SET value=? WHERE id=?",
                            (total, row["id"]))
        return {"user_id": user_id, "metric": metric, "value": total, "period": period}

    # ------------------------------------------------------------ limits
    def plan_limits(self, user_id: str) -> dict[str, Any]:
        """Effective plan limits for a user (active subscription, else free)."""
        row = self.db.one(
            "SELECT p.limits AS limits FROM billing_subscriptions s "
            "JOIN billing_plans p ON p.id = s.plan_id "
            "WHERE s.user_id=? AND s.status='active' "
            "ORDER BY s.started_at DESC LIMIT 1", (user_id,))
        if row:
            limits = self.db.pj(row["limits"], {}) or {}
            if limits:
                return limits
        return dict(PLAN_SPECS[0]["limits"])

    def check_limit(self, user_id: str, kind: str) -> tuple[bool, str]:
        """True when one more of ``kind`` (accounts|copiers|strategies) fits
        the plan; (False, reason) when the cap is already reached."""
        limits = self.plan_limits(user_id)
        cap = limits.get(f"max_{kind}")
        if cap is None:
            return True, ""
        table = {"accounts": "broker_accounts", "copiers": "copiers",
                 "strategies": "strategies"}.get(kind)
        if table is None:
            return True, ""
        n = self.db.one(
            f"SELECT COUNT(*) AS n FROM {table} WHERE user_id=?", (user_id,))["n"]
        if int(n) >= int(cap):
            return False, f"plan limit reached: {kind} {n}/{cap} (upgrade plan)"
        return True, ""

    def usage(self, user_id: str, period: str | None = None) -> dict[str, float]:
        """Usage counters {metric: value} for a period (default: this month)."""
        rows = self.db.query(
            "SELECT metric, value FROM billing_usage WHERE user_id=? AND period=?",
            (user_id, period or current_period()))
        return {r["metric"]: float(r["value"] or 0.0) for r in rows}

    # ------------------------------------------------------------ summary
    def summary(self, user_id: str) -> dict[str, Any]:
        """Settings-page aggregate: plan, usage, invoices, amount due (0.0)."""
        cur = self.current(user_id)
        invoices = self.invoices(user_id)
        amount_due = round(sum(i["amount"] for i in invoices
                               if i.get("status") != "paid"), 2)
        return {
            "plan": cur["plan"],
            "subscription": cur["subscription"],
            "usage": self.usage(user_id),
            "invoices": invoices,
            "amount_due": amount_due,  # beta: always 0.0 (all invoices paid @ 0.00)
        }


class UsageMeter:
    """Per-process API-call meter + plan rate limiter (wired in main.py).

    ``allow(user_id, rpm)`` — sliding 60s window over request timestamps;
    returns False when the plan's requests-per-minute cap is hit.

    ``count(user_id)`` — buffers an api_calls increment, flushed to
    ``billing_usage`` in batches (20 users or 30s, whichever first) so
    metering adds one upsert per batch instead of one per request.
    """

    BATCH_USERS = 20
    BATCH_SECONDS = 30.0

    def __init__(self, billing: BillingEngine | None):
        self.billing = billing
        self._buf: dict[str, int] = {}
        self._flushed_at = time.monotonic()
        self._window: dict[str, deque[float]] = {}

    def allow(self, user_id: str, rpm: int | float | None) -> bool:
        """True when one more request fits the plan's per-minute cap."""
        if not rpm or int(rpm) <= 0:
            return True
        now_t = time.monotonic()
        win = self._window.setdefault(user_id, deque())
        while win and now_t - win[0] >= 60.0:
            win.popleft()
        if len(win) >= int(rpm):
            return False
        win.append(now_t)
        return True

    def count(self, user_id: str) -> None:
        """Buffer an api_calls increment (flushed in batches)."""
        self._buf[user_id] = self._buf.get(user_id, 0) + 1
        if (len(self._buf) >= self.BATCH_USERS
                or time.monotonic() - self._flushed_at >= self.BATCH_SECONDS):
            self.flush()

    def flush(self) -> None:
        """Persist buffered counters (never raises; resets the buffer)."""
        buf, self._buf = self._buf, {}
        self._flushed_at = time.monotonic()
        if self.billing is None or not buf:
            return
        for user_id, n in buf.items():
            try:
                self.billing.record_usage(user_id, "api_calls", n)
            except Exception:  # noqa: BLE001 — metering must never break a request
                continue
