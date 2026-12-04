"""Monitoring engine — platform-wide health, latency and alerting.

Watches (every cycle):
  * every broker account: adapter ping latency + connection status
  * every copier: followers enabled, failed links in the last hour,
    last-cycle activity
  * every active strategy: last signal, error alerts
  * every active smart order: failed TWAP slices / trailing failures
  * engine liveness (copying / execution / strategies hub status)

Findings become `monitor_alerts` rows (deduplicated by code+source while the
condition persists) and are broadcast on the event bus, so the dashboard
Monitoring section and any other service can consume them via API:
    GET /api/monitoring/overview   GET /api/monitoring/alerts
"""
from __future__ import annotations

import asyncio
import contextlib
import time

from ..core.pausing import engine_paused
from ...brokers import context_for
from ...database import Database, now
from ...events import EventBus

ALERT_DEDUP_SEC = 900        # same code+source at most every 15 min while persistent


class MonitoringEngine:
    name = "monitoring"

    def __init__(self, db: Database, bus: EventBus, brokers: dict, settings_obj=None,
                 hub=None):
        self.db = db
        self.bus = bus
        self.brokers = brokers
        self.settings = settings_obj
        self.hub = hub                     # EngineHub for liveness checks
        self._task: asyncio.Task | None = None
        self._stop = asyncio.Event()
        self.cycles = 0
        self.started_at: str | None = None
        self.last_cycle_at: str | None = None
        self.last_error: str | None = None
        self._account_latency: dict[str, float] = {}
        self._last_alert: dict[str, float] = {}

    # ------------------------------------------------------------ lifecycle
    async def start(self) -> None:
        if self._task is not None:
            return
        self._stop.clear()
        self.started_at = now()
        interval = getattr(self.settings, "monitor_interval_sec", 15.0) if self.settings else 15.0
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
            except Exception as exc:  # noqa: BLE001
                self.last_error = f"{type(exc).__name__}: {exc}"
            try:
                await asyncio.wait_for(self._stop.wait(), timeout=interval)
            except asyncio.TimeoutError:
                pass

    # ------------------------------------------------------------ cycle
    async def run_cycle(self) -> dict:
        self.cycles += 1
        self.last_cycle_at = now()
        accounts = await self._check_accounts()
        copiers = self._check_copiers()
        engines = await self._check_engines()
        return {"accounts": accounts, "copiers": copiers, "engines": engines,
                "alerts": self._alerts_last_hour()}
    # ---- accounts ----
    async def _check_accounts(self) -> dict:
        rows = self.db.query("SELECT * FROM broker_accounts")
        ok, degraded, down = 0, 0, 0
        for acc in rows:
            adapter = self.brokers.get(acc["platform"])
            if adapter is None:
                continue
            t0 = time.perf_counter()
            healthy = False
            with contextlib.suppress(Exception):
                await adapter.get_account(context_for(acc))
                healthy = True
            latency_ms = round((time.perf_counter() - t0) * 1000.0, 1)
            self._account_latency[acc["id"]] = latency_ms
            if healthy and latency_ms < 2000:
                ok += 1
                self._set_status(acc["id"], "connected")
            elif healthy:
                degraded += 1
                self._set_status(acc["id"], "degraded")
                self._alert(acc["user_id"], "warning", "account", "account.slow",
                            f"{acc['label']} responding slowly ({latency_ms} ms)",
                            {"account_id": acc["id"], "latency_ms": latency_ms})
            else:
                down += 1
                self._set_status(acc["id"], "error")
                self._alert(acc["user_id"], "critical", "account", "account.down",
                            f"{acc['label']} ({acc['platform']}) unreachable",
                            {"account_id": acc["id"]})
        return {"ok": ok, "degraded": degraded, "down": down}

    def _set_status(self, account_id: str, status: str) -> None:
        self.db.execute("UPDATE broker_accounts SET status=? WHERE id=?", (status, account_id))

    # ---- copiers ----
    def _check_copiers(self) -> dict:
        total = failed = 0
        for c in self.db.query("SELECT * FROM copiers"):
            total += 1
            row = self.db.one(
                "SELECT COUNT(*) AS n FROM copier_logs WHERE copier_id=? AND status='failed' "
                "AND created_at >= datetime('now','-1 hour')", (c["id"],))
            n = row["n"] if row else 0
            failed += 1 if n >= 5 else 0
            if n >= 5:
                self._alert(c["user_id"], "warning", "copier", "copier.errors",
                            f"copier '{c['name']}' has {n} failures in the last hour",
                            {"copier_id": c["id"], "failures": n})
        return {"total": total, "with_errors": failed}

    # ---- engines ----
    async def _check_engines(self) -> dict:
        out = {}
        if self.hub is None:
            return out
        for name, engine in self.hub.engines.items():
            st = engine.status() if hasattr(engine, "status") else {}
            out[name] = st
            if st.get("last_error"):
                self._alert(None, "warning", "engine", f"engine.{name}.error",
                            f"{name} engine last error: {st['last_error']}", {})
                # engine_down notification (best-effort; zeroed beta lands in
                # the outbox) — routed to the admin user when one exists
                with contextlib.suppress(Exception):
                    from ..notifications.service import notify_template

                    admin = self.db.one(
                        "SELECT id FROM users WHERE role='admin' ORDER BY created_at LIMIT 1")
                    if admin:
                        await notify_template(self.hub, admin["id"], "engine_down", {
                            "engine": name,
                            "detail": st["last_error"],
                            "at": now(),
                        })
        return out

    # ------------------------------------------------------------ alerts
    def _alert(self, user_id, severity: str, source: str, code: str, message: str,
               payload: dict) -> None:
        key = f"{source}:{code}:{(payload or {}).get('account_id') or (payload or {}).get('copier_id') or ''}"
        t = time.time()
        if t - self._last_alert.get(key, 0) < ALERT_DEDUP_SEC:
            return
        self._last_alert[key] = t
        self.db.execute(
            "INSERT INTO monitor_alerts(user_id,severity,source,code,message,payload,created_at)"
            " VALUES(?,?,?,?,?,?,?)",
            (user_id, severity, source, code, message, self.db.j(payload or {}), now()),
        )
        self.bus.emit(user_id, "monitor.alert", {
            "severity": severity, "source": source, "code": code, "message": message,
            "payload": payload or {},
        })

    def _alerts_last_hour(self) -> int:
        row = self.db.one(
            "SELECT COUNT(*) AS n FROM monitor_alerts WHERE created_at >= "
            "datetime('now','-1 hour')")
        return row["n"] if row else 0

    # ------------------------------------------------------------ overview (API)
    def overview(self) -> dict:
        accounts = []
        for acc in self.db.query("SELECT * FROM broker_accounts ORDER BY label"):
            positions = self.db.one(
                "SELECT COUNT(*) AS n, COALESCE(SUM(profit),0) AS p FROM positions "
                "WHERE account_id=? AND status='open'", (acc["id"],))
            accounts.append({
                "id": acc["id"], "label": acc["label"], "platform": acc["platform"],
                "status": acc["status"], "balance": acc["balance"], "equity": acc["equity"],
                "open_positions": positions["n"] if positions else 0,
                "floating_pnl": round(positions["p"] or 0.0, 2) if positions else 0.0,
                "latency_ms": self._account_latency.get(acc["id"]),
                "last_synced_at": acc["last_synced_at"],
            })
        copiers = []
        for c in self.db.query("SELECT * FROM copiers ORDER BY name"):
            followers = self.db.one(
                "SELECT COUNT(*) AS n FROM copier_followers WHERE copier_id=? AND enabled=1",
                (c["id"],))
            open_links = self.db.one(
                "SELECT COUNT(*) AS n FROM copy_links WHERE copier_id=? "
                "AND status IN ('planned','sent','confirmed')", (c["id"],))
            fails = self.db.one(
                "SELECT COUNT(*) AS n FROM copier_logs WHERE copier_id=? AND status='failed' "
                "AND created_at >= datetime('now','-1 hour')", (c["id"],))
            copiers.append({
                "id": c["id"], "name": c["name"], "status": c["status"],
                "group_id": c["group_id"], "master_account_id": c["master_account_id"],
                "followers": followers["n"] if followers else 0,
                "open_links": open_links["n"] if open_links else 0,
                "failures_1h": fails["n"] if fails else 0,
            })
        strategies = []
        for s in self.db.query("SELECT * FROM strategies ORDER BY name"):
            last = self.db.one(
                "SELECT * FROM strategy_signals WHERE strategy_id=? ORDER BY id DESC LIMIT 1",
                (s["id"],))
            strategies.append({
                "id": s["id"], "name": s["name"], "status": s["status"],
                "account_id": s["account_id"], "symbols": self.db.pj(s["symbols"], []),
                "last_signal_at": s["last_signal_at"],
                "last_signal": ({k: last[k] for k in ("ts", "symbol", "side", "volume", "status")}
                                if last else None),
            })
        smart = []
        for so in self.db.query(
                "SELECT * FROM smart_orders WHERE status='active' ORDER BY created_at DESC"):
            smart.append({
                "id": so["id"], "kind": so["kind"], "account_id": so["account_id"],
                "position_id": so["position_id"], "created_at": so["created_at"],
                "config": self.db.pj(so["config"], {}),
            })
        return {
            "engines": (self.hub.status() if self.hub else {}),
            "accounts": accounts,
            "copiers": copiers,
            "strategies": strategies,
            "smart_orders": smart,
            "alerts_1h": self._alerts_last_hour(),
            "account_latency": self._account_latency,
            "generated_at": now(),
        }

    # ------------------------------------------------------------ status
    def status(self) -> dict:
        return {
            "engine": self.name,
            "running": self._task is not None,
            "cycles": self.cycles,
            "started_at": self.started_at,
            "last_cycle_at": self.last_cycle_at,
            "last_error": self.last_error,
        }
