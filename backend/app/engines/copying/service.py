"""Copying engine — the copier supervisor.

Owns every platform connection through the adapter registry (one socket /
client per account — the original trading-bot invariant).  Each cycle it:

  1. reads every ACTIVE copier's master (leader) positions — including group
     copiers auto-synced from account groups ("follow the leader")
  2. diffs them against known copy_links -> open / modify / partial-close /
     close events (partial closes on the leader are mirrored proportionally)
  3. plans follower intents (filters -> symbol mapping -> reverse -> sizing)
  4. executes through the trading service with idempotent client_order_ids
  5. runs the equity-guard (24/7 protection) and copy-expiry checks
  6. records copier_logs + events and takes equity snapshots
"""
from __future__ import annotations

import asyncio
import contextlib
import logging
from datetime import datetime, timezone

from ..core.pausing import engine_paused
from ...brokers import context_for
from ...brokers.paper import contract_size
from ...database import Database, new_id, now
from ...events import EventBus
from ...services import copiers as copiers_svc
from ...services import trading
from ..core.planner import (comment_allowed, in_delay_window, in_trading_hours,
                            magic_allowed, map_symbol, symbol_allowed)
from .sizing import SizingInput, compute_volume

log = logging.getLogger("emporion.copying")


class CopyEngine:
    name = "copying"

    def __init__(self, db: Database, bus: EventBus, brokers: dict, settings_obj=None,
                 hub=None):
        self.db = db
        self.bus = bus
        self.brokers = brokers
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
        interval = getattr(self.settings, "engine_interval_sec", 2.0) if self.settings else 2.0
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

    # ------------------------------------------------------------ cycle
    async def run_cycle(self) -> dict:
        self.cycles += 1
        self.last_cycle_at = now()
        kill_on = self.db.get_state("kill_switch") == "1"
        summary = {"copiers": 0, "opened": 0, "closed": 0, "partial": 0, "skipped": 0,
                   "guards": 0, "kill_switch": kill_on, "timed_pauses": 0}
        rows = self.db.query(
            "SELECT * FROM copiers WHERE status IN ('active','monitor')")
        for copier in rows:
            # timed pause: an active copier with paused_until in the future is
            # fully idle this cycle; the timestamp clears itself once elapsed.
            if self._timed_pause_active(copier):
                summary["timed_pauses"] += 1
                continue
            try:
                res = await self._process_copier(copier, kill_on)
            except Exception as exc:  # noqa: BLE001 — one bad copier never kills the loop
                copiers_svc.log(self.db, copier["id"], None, "cycle_error",
                                f"{type(exc).__name__}: {exc}", "failed")
                self.last_error = f"{type(exc).__name__}: {exc}"
                res = {"opened": 0, "closed": 0, "partial": 0, "skipped": 0}
            summary["copiers"] += 1
            summary["opened"] += res.get("opened", 0)
            summary["closed"] += res.get("closed", 0)
            summary["partial"] += res.get("partial", 0)
            summary["skipped"] += res.get("skipped", 0)
        summary["guards"] = await self._run_equity_guards()
        return summary

    def _timed_pause_active(self, copier) -> bool:
        """True while a quick-pause window is still running (UTC ISO ts)."""
        until = copier["paused_until"] if "paused_until" in copier.keys() else None
        if not until:
            return False
        try:
            until_dt = datetime.fromisoformat(str(until).replace("Z", "+00:00"))
        except ValueError:
            return False
        if until_dt.tzinfo is None:
            until_dt = until_dt.replace(tzinfo=timezone.utc)
        if datetime.now(timezone.utc) >= until_dt:
            # window elapsed -> auto-resume and clear the timestamp
            self.db.execute("UPDATE copiers SET paused_until=NULL, updated_at=? "
                            "WHERE id=?", (now(), copier["id"]))
            copiers_svc.log(self.db, copier["id"], None, "resume",
                            "timed pause elapsed — copier auto-resumed", "ok")
            self.bus.emit(copier["user_id"], "copier.resumed", {
                "copier_id": copier["id"], "reason": "timed_pause_elapsed"})
            return False
        return True

    # ------------------------------------------------------------ per copier
    async def _process_copier(self, copier, kill_on: bool) -> dict:
        db = self.db
        out = {"opened": 0, "closed": 0, "partial": 0, "skipped": 0}

        master = db.one("SELECT * FROM broker_accounts WHERE id=?", (copier["master_account_id"],))
        if not master:
            return out
        adapter = self.brokers.get(master["platform"])
        if adapter is None:
            return out

        master_positions = await adapter.list_positions(context_for(master))
        live_master = {p.ticket: p for p in master_positions}

        followers = db.query(
            "SELECT cf.* FROM copier_followers cf WHERE cf.copier_id=? AND cf.enabled=1",
            (copier["id"],),
        )
        follower_rows = []
        for f in followers:
            row = db.one("SELECT * FROM broker_accounts WHERE id=?", (f["account_id"],))
            if row:
                follower_rows.append((row, db.pj(f["risk_override"], None)))

        open_links = db.query(
            "SELECT * FROM copy_links WHERE copier_id=? AND status IN "
            "('planned','sent','confirmed')", (copier["id"],),
        )
        by_master: dict[str, list] = {}
        for l in open_links:
            by_master.setdefault(l["master_ref"], []).append(l)

        # ---- live master positions: new opens, modifies, partial closes ----
        monitor_only = copier["status"] == "monitor"
        for ticket, mp in live_master.items():
            links = by_master.get(str(ticket))
            if links:
                await self._propagate_modifications(copier, master, mp, links, follower_rows,
                                                    out)
                continue
            if kill_on or monitor_only:
                # kill switch: never open; monitor mode: watch existing legs only
                out["skipped"] += len(follower_rows)
                continue
            if (mp.comment or "").startswith("EC-"):
                # loop protection: this position is itself a copier leg placed by
                # Emporion-Chronos — never re-broadcast it (documented in README)
                copiers_svc.log(self.db, copier["id"], None, "skip",
                                f"{mp.symbol}: copy leg (loop protection)", "skipped")
                out["skipped"] += 1
                continue
            res = await self._copy_open(copier, master, mp, follower_rows)
            out["opened"] += res["opened"]
            out["skipped"] += res["skipped"]

        # ---- master positions gone -> close legs ----
        for master_ref, links in by_master.items():
            if master_ref not in live_master:
                res = await self._close_legs(copier, master, links, follower_rows)
                out["closed"] += res

        # ---- copy expiry ----
        await self._expire_links(copier, open_links)

        # ---- equity snapshots (analytics feed) ----
        for row, _ovr in follower_rows:
            self.db.execute(
                "INSERT INTO equity_snapshots(account_id,balance,equity,ts) VALUES(?,?,?,?)",
                (row["id"], row["balance"], row["equity"], now()),
            )
        return out

    # ------------------------------------------------------------ copy an open
    async def _copy_open(self, copier, master, mp, follower_rows) -> dict:
        db = self.db
        out = {"opened": 0, "skipped": 0}
        symbol_filter = db.pj(copier["symbol_filter"], {})
        symbol_map = db.pj(copier["symbol_map"], {})
        trading_windows = db.pj(copier["trading_hours"], [])

        if not symbol_allowed(mp.symbol, symbol_filter):
            self._skip(copier, None, mp, "symbol filtered", out)
            return out
        if trading_windows and not in_trading_hours(trading_windows):
            self._skip(copier, None, mp, "outside trading hours", out)
            return out
        magic_filter = db.pj(copier["magic_filter"], {}) if "magic_filter" in copier.keys() else {}
        if not magic_allowed(getattr(mp, "magic", ""), magic_filter):
            self._skip(copier, None, mp, "magic filtered", out)
            return out
        comment_filter = (db.pj(copier["comment_filter"], {})
                          if "comment_filter" in copier.keys() else {})
        if not comment_allowed(mp.comment or "", comment_filter):
            self._skip(copier, None, mp, "comment filtered", out)
            return out
        delay_min = copier["delay_min_sec"] if "delay_min_sec" in copier.keys() else 0
        delay_max = copier["delay_max_sec"] if "delay_max_sec" in copier.keys() else 0
        if not in_delay_window(getattr(mp, "opened_at", None),
                               float(delay_min or 0), float(delay_max or 0)):
            self._skip(copier, None, mp, "outside copy-delay window", out)
            return out

        for follower, override in follower_rows:
            fid = follower["id"]
            try:
                opened = await self._copy_to_follower(copier, master, mp, follower, override,
                                                      symbol_filter, symbol_map, trading_windows,
                                                      out)
            except Exception as exc:  # noqa: BLE001 — one broken follower never kills the rest
                self._link(copier, fid, mp, mp.symbol, mp.side, 0.0, "failed",
                           f"{type(exc).__name__}: {exc}")
                copiers_svc.log(self.db, copier["id"], fid, "copy_failed",
                                f"{type(exc).__name__}: {exc}", "failed")
                self.bus.emit(copier["user_id"], "copy.failed", {
                    "copier_id": copier["id"], "follower_account_id": fid,
                    "symbol": mp.symbol, "detail": str(exc),
                })
                out["skipped"] += 1
        return out

    async def _copy_to_follower(self, copier, master, mp, follower, override,
                                symbol_filter, symbol_map, trading_windows,
                                out) -> None:
        db = self.db
        user_id = copier["user_id"]
        fid = follower["id"]

        # plan: symbol mapping
        follower_symbols = None
        if follower["platform"] == "paper":
            from ...brokers.paper import SYMBOLS
            follower_symbols = set(SYMBOLS.keys())
        symbol, ok = map_symbol(mp.symbol, symbol_map, follower_symbols)
        if not ok:
            self._skip(copier, fid, mp, f"symbol {mp.symbol} not mapped on follower", out)
            self._link(copier, fid, mp, mp.symbol, mp.side, 0.0, "skipped",
                       f"symbol {mp.symbol} not mapped on follower")
            return

        # plan: sizing (risk type, with per-follower then per-symbol overrides)
        risk_type = copier["risk_type"]
        risk_params = db.pj(copier["risk_params"], {})
        if override and isinstance(override, dict) and "risk_type" in override:
            risk_type = override["risk_type"]
            risk_params = {**risk_params, **(override.get("risk_params") or {})}
        # per-symbol override: every copier option can be specialised per symbol
        symbol_overrides = (db.pj(copier["symbol_overrides"], {})
                            if "symbol_overrides" in copier.keys() else {})
        sym_ovr = symbol_overrides.get(mp.symbol) or symbol_overrides.get(symbol)
        if isinstance(sym_ovr, dict):
            if sym_ovr.get("risk_type"):
                risk_type = sym_ovr["risk_type"]
            if sym_ovr.get("risk_params"):
                risk_params = {**risk_params, **sym_ovr["risk_params"]}
        reverse_mode = bool(copier["reverse_mode"]) ^ bool(
            isinstance(sym_ovr, dict) and sym_ovr.get("reverse_mode"))

        snap = await self._snapshot(follower)
        sizing = compute_volume(
            SizingInput(
                risk_type=risk_type, params=risk_params,
                master_volume=mp.volume,
                master_balance=master["balance"] or 0.0,
                follower_balance=snap["balance"], follower_equity=snap["equity"],
                entry_price=mp.open_price, master_sl=mp.sl,
                contract_size=contract_size(symbol),
            ),
            min_lot=copier["min_lot"], max_lot=copier["max_lot"],
        )
        side = ("sell" if mp.side == "buy" else "buy") if reverse_mode else mp.side

        if not sizing.ok:
            self._link(copier, fid, mp, symbol, side, 0.0, "skipped", sizing.detail)
            copiers_svc.log(db, copier["id"], fid, "skip", sizing.detail, "skipped")
            self.bus.emit(user_id, "copy.skipped", {
                "copier_id": copier["id"], "follower_account_id": fid,
                "symbol": mp.symbol, "reason": sizing.detail,
            })
            out["skipped"] += 1
            return

        sl = mp.sl if copier["copy_sl"] and mp.sl else None
        tp = mp.tp if copier["copy_tp"] and mp.tp else None

        link_id = new_id()
        client_order_id = f"ec-c{copier['id'][:8]}-m{mp.ticket}-f{fid[:8]}"
        db.execute(
            "INSERT INTO copy_links(id,copier_id,follower_account_id,master_ref,"
            "master_symbol,master_side,master_volume,symbol,side,volume,sl_sent,tp_sent,"
            "status,detail,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (link_id, copier["id"], fid, str(mp.ticket), mp.symbol, mp.side, mp.volume,
             symbol, side, sizing.volume, sl, tp, "planned", "", now(), now()),
        )
        result = await trading.place_order(
            db, self.bus, self.brokers, user_id, fid,
            symbol=symbol, side=side, volume=sizing.volume, order_type="market",
            sl=sl, tp=tp, deviation=copier["max_deviation"],
            comment=(copier["custom_comment"] or f"EC-{copier['id'][:8]}-{mp.ticket}"),
            client_order_id=client_order_id, source="copier",
            copier_row=copier, copy_link_id=link_id,
        )
        order = result.get("order") or {}
        status = "failed"
        detail = order.get("reason") or ""
        if result.get("risk_blocked"):
            detail = f"risk: {result['risk']['check']} — {result['risk']['detail']}"
        elif order.get("status") == "filled":
            status = "confirmed"
        elif order.get("status") == "pending":
            status = "sent"
        db.execute(
            "UPDATE copy_links SET status=?, detail=?, order_id=?, position_id=?,"
            " updated_at=? WHERE id=?",
            (status, detail, order.get("id"),
             (result.get("position") or {}).get("id"), now(), link_id),
        )
        # usage metering (plan `copier_trades` counter; never breaks a copy)
        if status == "confirmed" and self.hub is not None:
            with contextlib.suppress(Exception):
                billing = getattr(self.hub, "billing", None)
                if billing is not None:
                    billing.record_usage(user_id, "copier_trades", 1)
        copiers_svc.log(db, copier["id"], fid, f"copy_{status}" if status != "confirmed"
                        else "copy_filled",
                        f"{symbol} {side} {sizing.volume} (master {mp.symbol} "
                        f"{mp.side} {mp.volume}): {detail}", status)
        self.bus.emit(user_id, f"copy.{status}", {
            "copier_id": copier["id"], "follower_account_id": fid, "symbol": symbol,
            "side": side, "volume": sizing.volume, "detail": detail,
            "master_ref": str(mp.ticket),
        })
        if status in ("confirmed", "sent"):
            out["opened"] += 1
        else:
            out["skipped"] += 1

    # ------------------------------------------------------------ modify + partial close
    async def _propagate_modifications(self, copier, master, mp, links, follower_rows,
                                       out) -> None:
        for link in links:
            if link["status"] != "confirmed" or not link["position_id"]:
                continue

            # ---- partial close on the master -> mirror proportionally ----
            master_vol = float(link["master_volume"] or mp.volume or 0.0)
            live_vol = float(mp.volume or 0.0)
            if master_vol > 0 and live_vol > 0 and live_vol < master_vol - 1e-9:
                done = await self._partial_close_leg(copier, link, master_vol, live_vol)
                if done:
                    out["partial"] += 1
                continue

            # ---- SL/TP modifications ----
            if not (copier["copy_sl"] or copier["copy_tp"]):
                continue
            want_sl = mp.sl if copier["copy_sl"] else None
            want_tp = mp.tp if copier["copy_tp"] else None
            if (want_sl or 0) != (link["sl_sent"] or 0) or (want_tp or 0) != (link["tp_sent"] or 0):
                try:
                    await trading.modify_position(
                        self.db, self.bus, self.brokers, copier["user_id"],
                        link["position_id"], sl=want_sl, tp=want_tp,
                    )
                    self.db.execute(
                        "UPDATE copy_links SET sl_sent=?, tp_sent=?, updated_at=? WHERE id=?",
                        (want_sl, want_tp, now(), link["id"]),
                    )
                    copiers_svc.log(self.db, copier["id"], link["follower_account_id"],
                                    "modify_propagated",
                                    f"SL/TP -> sl={want_sl} tp={want_tp}", "ok")
                except trading.TradingError as exc:
                    copiers_svc.log(self.db, copier["id"], link["follower_account_id"],
                                    "modify_failed", str(exc), "failed")

    async def _partial_close_leg(self, copier, link, master_vol_before: float,
                                 master_vol_now: float) -> bool:
        """Master partially closed -> close the same fraction of the follower leg."""
        fraction = (master_vol_before - master_vol_now) / master_vol_before
        if fraction <= 0:
            return False
        pos = self.db.one("SELECT * FROM positions WHERE id=?", (link["position_id"],))
        if not pos or pos["status"] != "open":
            return False
        close_vol = round(pos["volume"] * fraction, 2)
        if close_vol < 0.01:
            # too small to partial-close; keep the leg but remember the shrink
            self.db.execute(
                "UPDATE copy_links SET master_volume=?, updated_at=? WHERE id=?",
                (master_vol_now, now(), link["id"]),
            )
            return False
        close_vol = min(close_vol, pos["volume"])
        try:
            await trading.close_position(self.db, self.bus, self.brokers,
                                         copier["user_id"], link["position_id"],
                                         volume=close_vol)
            remaining = round(pos["volume"] - close_vol, 2)
            self.db.execute(
                "UPDATE copy_links SET master_volume=?, volume=?, updated_at=? WHERE id=?",
                (master_vol_now, max(remaining, 0.0), now(), link["id"]),
            )
            copiers_svc.log(self.db, copier["id"], link["follower_account_id"],
                            "partial_close_propagated",
                            f"master {master_vol_before}->{master_vol_now} -> closed "
                            f"{close_vol} of {pos['volume']} (remaining {max(remaining, 0)})",
                            "ok")
            self.bus.emit(copier["user_id"], "copy.partial_closed", {
                "copier_id": copier["id"], "follower_account_id": link["follower_account_id"],
                "master_ref": link["master_ref"], "closed_volume": close_vol,
                "remaining_volume": max(remaining, 0.0),
            })
            return True
        except trading.TradingError as exc:
            copiers_svc.log(self.db, copier["id"], link["follower_account_id"],
                            "partial_close_failed", str(exc), "failed")
            return False

    # ------------------------------------------------------------ close legs
    async def _close_legs(self, copier, master, links, follower_rows) -> int:
        closed = 0
        for link in links:
            if link["status"] not in ("confirmed", "sent"):
                self.db.execute("UPDATE copy_links SET status='closed', updated_at=? WHERE id=?",
                                (now(), link["id"]))
                continue
            if not copier["strict_close"] and link["status"] != "confirmed":
                continue
            try:
                if link["position_id"]:
                    await trading.close_position(self.db, self.bus, self.brokers,
                                                 copier["user_id"], link["position_id"])
                closed += 1
                self.db.execute("UPDATE copy_links SET status='closed', updated_at=? WHERE id=?",
                                (now(), link["id"]))
                copiers_svc.log(self.db, copier["id"], link["follower_account_id"],
                                "copy_closed",
                                f"master {link['master_symbol']} closed -> follower leg closed", "ok")
                self.bus.emit(copier["user_id"], "copy.closed", {
                    "copier_id": copier["id"], "follower_account_id": link["follower_account_id"],
                    "master_ref": link["master_ref"],
                })
            except trading.TradingError as exc:
                copiers_svc.log(self.db, copier["id"], link["follower_account_id"],
                                "close_failed", str(exc), "failed")
        return closed

    # ------------------------------------------------------------ expiry + guards
    async def _expire_links(self, copier, open_links) -> None:
        expiry_min = copier["copy_expiry_min"] or 0
        if expiry_min <= 0:
            return
        for link in open_links:
            if link["status"] != "planned":
                continue
            created = datetime.fromisoformat(link["created_at"])
            age_min = (datetime.now(timezone.utc) - created).total_seconds() / 60.0
            if age_min > expiry_min:
                self.db.execute("UPDATE copy_links SET status='skipped', detail='copy expiry',"
                                " updated_at=? WHERE id=?", (now(), link["id"]))
                copiers_svc.log(self.db, copier["id"], link["follower_account_id"], "expired",
                                f"planned link older than {expiry_min} min", "skipped")

    async def _run_equity_guards(self) -> int:
        """24/7 equity protection for every follower with a guard configured."""
        triggered = 0
        rows = self.db.query(
            "SELECT c.* FROM copiers c JOIN copier_followers cf ON cf.copier_id=c.id "
            "WHERE c.status='active' GROUP BY c.id"
        )
        for copier in rows:
            guard = self.db.pj(copier["equity_guard"], {}) or {}
            if not guard.get("enabled"):
                continue
            followers = self.db.query(
                "SELECT ba.* FROM copier_followers cf JOIN broker_accounts ba ON ba.id=cf.account_id"
                " WHERE cf.copier_id=? AND cf.enabled=1", (copier["id"],),
            )
            for f in followers:
                try:
                    snap = await self._snapshot(f)
                except Exception as exc:  # noqa: BLE001
                    # A follower whose broker errors must not silently lose
                    # equity protection — record it, then retry next cycle.
                    log.warning("equity guard: snapshot for account %s failed: %s",
                                f["id"], exc)
                    copiers_svc.log(self.db, copier["id"], f["id"], "equity_guard",
                                    f"snapshot failed: {type(exc).__name__}: {exc}",
                                    "failed")
                    self.bus.emit(copier["user_id"], "equity_guard.snapshot_failed", {
                        "copier_id": copier["id"], "account_id": f["id"],
                        "error": f"{type(exc).__name__}: {exc}",
                    })
                    continue
                equity = snap["equity"]
                breach = None
                loss_pct = 0.0
                if guard.get("min_equity") is not None and equity <= float(guard["min_equity"]):
                    breach = f"equity {equity:.2f} <= floor {guard['min_equity']}"
                if guard.get("max_daily_loss_pct"):
                    day_start = trading._day_start_equity(self.db, f["id"])
                    if day_start > 0:
                        loss_pct = (day_start - equity) / day_start * 100.0
                        if loss_pct >= float(guard["max_daily_loss_pct"]):
                            breach = (f"daily loss {loss_pct:.2f}% >= "
                                      f"{guard['max_daily_loss_pct']}%")
                if not breach:
                    continue
                triggered += 1
                action = guard.get("action", "close_all")
                copiers_svc.log(self.db, copier["id"], f["id"], "equity_guard",
                                f"{breach} -> {action}", "failed")
                self.bus.emit(copier["user_id"], "equity_guard.triggered", {
                    "copier_id": copier["id"], "account_id": f["id"],
                    "breach": breach, "action": action,
                })
                # drawdown_alert notification (best-effort, zeroed beta lands
                # in the outbox)
                with contextlib.suppress(Exception):
                    from ..notifications.service import notify_template

                    await notify_template(self.hub, copier["user_id"], "drawdown_alert", {
                        "account": f["label"] or f["id"],
                        "drawdown_pct": round(loss_pct, 2),
                        "equity": round(float(equity), 2),
                        "balance": round(float(snap.get("balance") or equity), 2),
                    })
                if action in ("close_all", "close_all_and_pause"):
                    positions = self.db.query(
                        "SELECT * FROM positions WHERE account_id=? AND status='open'", (f["id"],)
                    )
                    for p in positions:
                        with contextlib.suppress(trading.TradingError):
                            await trading.close_position(self.db, self.bus, self.brokers,
                                                         copier["user_id"], p["id"])
                if action in ("pause", "close_all_and_pause"):
                    self.db.execute("UPDATE copiers SET status='paused', updated_at=? WHERE id=?",
                                    (now(), copier["id"]))
                break   # copier paused or handled; move to next copier
        return triggered

    # ------------------------------------------------------------ helpers
    async def _snapshot(self, account_row) -> dict:
        adapter = self.brokers.get(account_row["platform"])
        snap = await adapter.get_account(context_for(account_row))
        self.db.execute(
            "UPDATE broker_accounts SET balance=?, equity=?, last_synced_at=? WHERE id=?",
            (snap.balance, snap.equity, now(), account_row["id"]),
        )
        return {"balance": snap.balance, "equity": snap.equity}

    def _skip(self, copier, follower_id, mp, reason, out) -> None:
        copiers_svc.log(self.db, copier["id"], follower_id, "skip",
                        f"{mp.symbol}: {reason}", "skipped")
        self.bus.emit(copier["user_id"], "copy.skipped", {
            "copier_id": copier["id"], "follower_account_id": follower_id,
            "symbol": mp.symbol, "reason": reason,
        })
        out["skipped"] += 1

    def _link(self, copier, fid, mp, symbol, side, volume, status, detail) -> None:
        self.db.execute(
            "INSERT INTO copy_links(id,copier_id,follower_account_id,master_ref,master_symbol,"
            "master_side,master_volume,symbol,side,volume,status,detail,created_at,updated_at)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (new_id(), copier["id"], fid, str(mp.ticket), mp.symbol, mp.side, mp.volume,
             symbol, side, volume, status, detail, now(), now()),
        )

    # ------------------------------------------------------------ status
    def status(self) -> dict:
        return {
            "engine": self.name,
            "running": self._task is not None,
            "cycles": self.cycles,
            "started_at": self.started_at,
            "last_cycle_at": self.last_cycle_at,
            "last_error": self.last_error,
            "kill_switch": self.db.get_state("kill_switch") == "1",
            "interval_sec": getattr(self.settings, "engine_interval_sec", 2.0)
            if self.settings else 2.0,
        }
