"""Automation engine — no-code trigger rules supervisor.

Every cycle (15 s by default) the engine evaluates each enabled rule against
a per-user metrics snapshot (daily pnl / drawdown, equity, open positions,
engine health, UTC time, high-impact news window).  A firing rule:

1. respects its cooldown (``last_run + cooldown_sec``) — refires within the
   window are recorded as ``triggered=0, detail="cooldown"`` and skipped,
2. executes its actions (see ``rules.py``), persisting an ``automation_runs``
   row with ``triggered=1`` and the actions taken,
3. emits ``automation.fired`` and (through the notify action) alerts the user.

All failures are suppressed and logged — a broken rule never kills the loop.
"""
from __future__ import annotations

import asyncio
import contextlib
import logging
from datetime import datetime, timezone

from ..core.pausing import engine_paused
from ...database import Database, new_id, now
from ...events import EventBus
from . import rules as rules_mod

log = logging.getLogger("emporion.automation")

DEFAULT_INTERVAL_SEC = 15.0


class AutomationEngine:
    """No-code triggers supervisor."""

    name = "automation"

    def __init__(self, db: Database, bus: EventBus, brokers: dict | None = None,
                 settings_obj=None, hub=None):
        self.db = db
        self.bus = bus
        self.brokers = brokers or {}
        self.settings = settings_obj
        self.hub = hub
        self._task: asyncio.Task | None = None
        self._stop = asyncio.Event()
        self.cycles = 0
        self.started_at: str | None = None
        self.last_cycle_at: str | None = None
        self.last_error: str | None = None

    # ------------------------------------------------------------ lifecycle
    async def start(self) -> None:
        if self._task is not None:
            return
        self._stop.clear()
        self.started_at = now()
        interval = DEFAULT_INTERVAL_SEC
        if self.settings:
            interval = float(
                getattr(self.settings, "automation_interval_sec",
                        getattr(self.settings, "monitor_interval_sec",
                                DEFAULT_INTERVAL_SEC)) or DEFAULT_INTERVAL_SEC)
        self._task = asyncio.create_task(self._run(interval))
        self.bus.emit(None, "engine.started", {"engine": self.name, "at": self.started_at})

    async def stop(self) -> None:
        self._stop.set()
        if self._task:
            with contextlib.suppress(asyncio.CancelledError):
                self._task.cancel()
                await asyncio.gather(self._task, return_exceptions=True)
        self._task = None

    async def _run(self, interval: float) -> None:
        while not self._stop.is_set():
            try:
                if not engine_paused(self.db, self.name):
                    await self.run_cycle()
            except Exception as exc:  # noqa: BLE001 — keep the loop alive
                self.last_error = f"{type(exc).__name__}: {exc}"
            try:
                await asyncio.wait_for(self._stop.wait(), timeout=interval)
            except asyncio.TimeoutError:
                pass

    # ------------------------------------------------------------ rules CRUD
    def create_rule(self, user_id: str, name: str, trigger: dict,
                    actions: list, cooldown_sec: int = 300,
                    enabled: bool = True) -> dict:
        """Create an automation rule (trigger DSL + action list)."""
        if not isinstance(trigger, dict) or not trigger.get("metric"):
            raise ValueError("trigger must be {'metric','op','value'}")
        if not isinstance(actions, list) or not actions:
            raise ValueError("actions must be a non-empty list")
        rule_id = new_id()
        self.db.execute(
            "INSERT INTO automation_rules(id,user_id,name,trigger,actions,"
            "cooldown_sec,enabled,last_run,created_at) VALUES(?,?,?,?,?,?,?,NULL,?)",
            (rule_id, user_id, str(name or "rule"), self.db.j(trigger),
             self.db.j(actions), max(0, int(cooldown_sec)), 1 if enabled else 0,
             now()))
        return self.get_rule(rule_id) or {}

    def list_rules(self, user_id: str | None = None,
                   enabled: bool | None = None) -> list[dict]:
        sql = "SELECT * FROM automation_rules WHERE 1=1"
        params: list = []
        if user_id:
            sql += " AND user_id=?"
            params.append(user_id)
        if enabled is not None:
            sql += " AND enabled=?"
            params.append(1 if enabled else 0)
        return [self._row_to_dict(r)
                for r in self.db.query(sql + " ORDER BY created_at DESC", params)]

    def get_rule(self, rule_id: str) -> dict | None:
        row = self.db.one("SELECT * FROM automation_rules WHERE id=?", (rule_id,))
        return self._row_to_dict(row) if row else None

    def update_rule(self, rule_id: str, **fields) -> dict | None:
        row = self.db.one("SELECT * FROM automation_rules WHERE id=?", (rule_id,))
        if row is None:
            return None
        if "name" in fields and str(fields["name"] or "").strip():
            self.db.execute("UPDATE automation_rules SET name=? WHERE id=?",
                            (str(fields["name"]).strip(), rule_id))
        if isinstance(fields.get("trigger"), dict):
            self.db.execute("UPDATE automation_rules SET trigger=? WHERE id=?",
                            (self.db.j(fields["trigger"]), rule_id))
        if isinstance(fields.get("actions"), list):
            self.db.execute("UPDATE automation_rules SET actions=? WHERE id=?",
                            (self.db.j(fields["actions"]), rule_id))
        if "cooldown_sec" in fields:
            with contextlib.suppress(TypeError, ValueError):
                self.db.execute(
                    "UPDATE automation_rules SET cooldown_sec=? WHERE id=?",
                    (max(0, int(fields["cooldown_sec"])), rule_id))
        if "enabled" in fields:
            self.db.execute("UPDATE automation_rules SET enabled=? WHERE id=?",
                            (1 if fields["enabled"] else 0, rule_id))
        return self.get_rule(rule_id)

    def delete_rule(self, rule_id: str) -> dict:
        cur = self.db.execute("DELETE FROM automation_rules WHERE id=?", (rule_id,))
        deleted = bool(cur.rowcount) if cur.rowcount is not None else False
        return {"ok": deleted, "deleted": rule_id}

    def runs(self, user_id: str | None = None, rule_id: str | None = None,
             limit: int = 50) -> list[dict]:
        """Recent automation runs (newest first)."""
        sql = "SELECT * FROM automation_runs WHERE 1=1"
        params: list = []
        if user_id:
            sql += " AND user_id=?"
            params.append(user_id)
        if rule_id:
            sql += " AND rule_id=?"
            params.append(rule_id)
        rows = self.db.query(sql + " ORDER BY rowid DESC LIMIT ?",
                             params + [max(1, int(limit))])
        return [{"id": r["id"], "rule_id": r["rule_id"], "user_id": r["user_id"],
                 "triggered": bool(r["triggered"]),
                 "actions_taken": self.db.pj(r["actions_taken"], []),
                 "detail": r["detail"], "created_at": r["created_at"]}
                for r in rows]

    def _row_to_dict(self, r) -> dict:
        return {"id": r["id"], "user_id": r["user_id"], "name": r["name"],
                "trigger": self.db.pj(r["trigger"], {}),
                "actions": self.db.pj(r["actions"], []),
                "cooldown_sec": int(r["cooldown_sec"] or 0),
                "enabled": bool(r["enabled"]), "last_run": r["last_run"],
                "created_at": r["created_at"]}

    # ------------------------------------------------------------ metrics
    def metrics_for(self, user_id: str) -> dict:
        """Per-user metrics snapshot the trigger DSL evaluates against."""
        db = self.db
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        metrics: dict = {}

        with contextlib.suppress(Exception):
            row = db.one(
                "SELECT COALESCE(SUM(profit - commission - swap), 0) AS pnl "
                "FROM deals WHERE kind='exit' AND user_id=? AND substr(ts,1,10)=?",
                (user_id, today))
            metrics["daily_pnl"] = round(float(row["pnl"] or 0.0), 2)

        with contextlib.suppress(Exception):
            row = db.one(
                "SELECT COUNT(*) AS n FROM positions WHERE user_id=? "
                "AND status='open'", (user_id,))
            metrics["open_positions"] = int(row["n"]) if row else 0

        equity_total = 0.0
        with contextlib.suppress(Exception):
            for acc in db.query("SELECT initial_balance, equity FROM "
                                "broker_accounts WHERE user_id=?", (user_id,)):
                equity_total += float(acc["equity"] or 0.0)
        if equity_total <= 0:
            with contextlib.suppress(Exception):
                for acc in db.query(
                        "SELECT id, initial_balance FROM broker_accounts "
                        "WHERE user_id=?", (user_id,)):
                    snap = db.one(
                        "SELECT equity FROM equity_snapshots WHERE account_id=? "
                        "ORDER BY ts DESC LIMIT 1", (acc["id"],))
                    if snap:
                        equity_total += float(snap["equity"] or 0.0)
        metrics["equity"] = round(equity_total, 2)

        # day-start equity: first snapshot of today per account, else initial
        day_start = 0.0
        with contextlib.suppress(Exception):
            for acc in db.query("SELECT id, initial_balance FROM broker_accounts "
                                "WHERE user_id=?", (user_id,)):
                snap = db.one(
                    "SELECT equity FROM equity_snapshots WHERE account_id=? AND "
                    "substr(ts,1,10)=? ORDER BY ts ASC LIMIT 1", (acc["id"], today))
                day_start += float(snap["equity"]) if snap \
                    else float(acc["initial_balance"] or 0.0)
        metrics["daily_drawdown_pct"] = round(
            max(0.0, (day_start - equity_total) / day_start * 100.0), 4) \
            if day_start > 0 else 0.0

        metrics["engine_down"] = self._engine_down()
        metrics["time_utc_hhmm"] = datetime.now(timezone.utc).strftime("%H:%M")
        metrics["news_window"] = self._news_window()
        return metrics

    def _engine_down(self) -> bool:
        with contextlib.suppress(Exception):
            if self.hub is not None and hasattr(self.hub, "status"):
                for st in (self.hub.status() or {}).values():
                    if isinstance(st, dict) and (st.get("state") == "failed"
                                                 or st.get("error")):
                        return True
        return False

    def _news_window(self) -> bool:
        """High-impact economic event within +/-15 minutes (via data engine)."""
        with contextlib.suppress(Exception):
            data = getattr(self.hub, "data", None) if self.hub else None
            if data is None:
                return False
            if hasattr(data, "news_window"):
                return bool(data.news_window(15))
            if hasattr(data, "next_events"):
                now_dt = datetime.now(timezone.utc)
                for ev in data.next_events(hours=2):
                    at = None
                    with contextlib.suppress(ValueError, TypeError):
                        at = datetime.fromisoformat(str(ev.get("at") or ""))
                    if at is None or ev.get("impact") != "high":
                        continue
                    if at.tzinfo is None:
                        at = at.replace(tzinfo=timezone.utc)
                    if abs((at - now_dt).total_seconds()) <= 15 * 60:
                        return True
        return False

    # ------------------------------------------------------------ cycle
    async def run_cycle(self) -> dict:
        """Evaluate every enabled rule; fire (or cooldown-block) as needed."""
        self.cycles += 1
        self.last_cycle_at = now()
        fired = actions_total = 0
        rules = []
        with contextlib.suppress(Exception):
            rules = self.db.query("SELECT * FROM automation_rules WHERE enabled=1")
        for rule in rules:
            try:
                outcome = await self._evaluate_rule(rule)
                fired += 1 if outcome.get("fired") else 0
                actions_total += len(outcome.get("actions", []))
            except Exception as exc:  # noqa: BLE001 — one rule never kills all
                self.last_error = f"{type(exc).__name__}: {exc}"
                log.warning("rule %s evaluation failed: %s", rule["id"], exc)
        return {"ok": True, "rules": len(rules), "fired": fired,
                "actions": actions_total, "cycle": self.cycles}

    async def _evaluate_rule(self, rule) -> dict:
        """Evaluate one rule: returns {"fired", "actions"} (persists runs)."""
        db = self.db
        user_id = rule["user_id"]
        trigger = db.pj(rule["trigger"], {})
        metrics = self.metrics_for(user_id)
        if not rules_mod.evaluate_trigger(trigger, metrics):
            return {"fired": False, "actions": []}

        # cooldown gate (last_run + cooldown_sec)
        last_run = rule["last_run"]
        if last_run:
            with contextlib.suppress(ValueError):
                last_dt = datetime.fromisoformat(last_run)
                if last_dt.tzinfo is None:
                    last_dt = last_dt.replace(tzinfo=timezone.utc)
                elapsed = (datetime.now(timezone.utc) - last_dt).total_seconds()
                if elapsed < float(rule["cooldown_sec"] or 0):
                    db.execute(
                        "INSERT INTO automation_runs(id,rule_id,user_id,triggered,"
                        "actions_taken,detail,created_at) "
                        "VALUES(?,?,?,?,?,?,?)",
                        (new_id(), rule["id"], user_id, 0, "[]",
                         f"cooldown: {elapsed:.0f}s < {rule['cooldown_sec']}s",
                         now()))
                    return {"fired": False, "actions": [], "cooldown": True}

        actions = db.pj(rule["actions"], [])
        ctx = {"db": db, "bus": self.bus, "hub": self.hub,
               "brokers": self.brokers, "user_id": user_id,
               "rule_id": rule["id"], "metrics": metrics}
        taken = await rules_mod.execute_actions(actions, ctx)

        db.execute(
            "INSERT INTO automation_runs(id,rule_id,user_id,triggered,"
            "actions_taken,detail,created_at) VALUES(?,?,?,?,?,?,?)",
            (new_id(), rule["id"], user_id, 1, db.j(taken),
             f"trigger {db.j(trigger)} matched: " +
             ", ".join(f"{k}={v}" for k, v in metrics.items()), now()))
        db.execute("UPDATE automation_rules SET last_run=? WHERE id=?",
                   (now(), rule["id"]))
        self.bus.emit(user_id, "automation.fired", {
            "rule_id": rule["id"], "rule": rule["name"], "user_id": user_id,
            "actions": taken, "metrics": metrics})
        return {"fired": True, "actions": taken}

    # ------------------------------------------------------------ status
    def status(self) -> dict:
        rules_n = runs_n = 0
        with contextlib.suppress(Exception):
            row = self.db.one("SELECT COUNT(*) AS n FROM automation_rules")
            rules_n = int(row["n"]) if row else 0
            row = self.db.one("SELECT COUNT(*) AS n FROM automation_runs "
                              "WHERE triggered=1")
            runs_n = int(row["n"]) if row else 0
        return {
            "engine": self.name,
            "name": self.name,
            "state": "running" if self._task is not None else "idle",
            "cycles": self.cycles,
            "rules": rules_n,
            "runs": runs_n,
            "started_at": self.started_at,
            "last_cycle_at": self.last_cycle_at,
            "last_error": self.last_error,
        }
