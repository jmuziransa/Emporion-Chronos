"""The reconciliation cycle (Plan §24.2, §55.1) — the platform's memory of
what it owns is corrected by the venue's word, on a cycle:

1. pull venue truth through the account's adapter (positions, working
   orders, and whatever balance the venue states directly);
2. compare against the platform's positions;
3. correct the platform toward the venue — one-directional, always. The
   platform never "corrects" the venue, and a divergence never silently
   resolves in the platform's favor;
4. label everything with the venue's confidence word (§55.6: declared |
   inferred | computed | simulated) — a label is never upgraded without
   the venue saying so, and paper is 'simulated' forever;
5. every correction lands on the hash-chained audit chain as a correction
   event, and every cycle writes a reconciliation_events row — the
   disagreement metric (§62, budget <0.5% of cycles) is computed from
   those rows, never from a counter the process can forget.

The cycle runs every 60 seconds by default (the heartbeat), per account.
It is deliberately boring: no clever reconciliation, just "the venue
said, the platform obeys, the record shows it"."""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.events import get_bus
from ..models.identity import utcnow
from ..models.trading import Account, Position, ReconciliationEvent
from ..runtime import Runtime
from ..engines.relay.audit import AuditChain

logger = logging.getLogger(__name__)

DISAGREEMENT_BUDGET = 0.005  # §62: <0.5% of cycles divergent


class ReconciliationEngine:
    """Runs the §24.2 cycle. Holds no position state of its own — state
    lives in the tables, which is why a crash mid-cycle costs at most one
    cycle and never corrupts the record."""

    def __init__(self, runtime: Runtime) -> None:
        self.runtime = runtime

    # -- one cycle: all accounts ------------------------------------------------

    def run_cycle(self, db: Session) -> dict[str, Any]:
        """One heartbeat across every account. Each account is independent:
        one account's divergence never blocks another's correction."""
        accounts = db.scalars(select(Account)).all()
        summary = {"accounts": 0, "divergent_accounts": 0, "corrections": 0}
        for account in accounts:
            try:
                result = self.reconcile_account(db, account)
            except Exception:  # pragma: no cover - a venue outage skips, never kills
                logger.exception("reconciliation failed for account %s", account.id)
                continue
            summary["accounts"] += 1
            summary["divergent_accounts"] += 1 if result["disagree"] else 0
            summary["corrections"] += result["positions_corrected"] + result["positions_closed"]
        db.commit()
        return summary

    # -- one account ------------------------------------------------------------

    def reconcile_account(self, db: Session, account: Account) -> dict[str, Any]:
        adapter = self.runtime.adapter_for(db, account)
        truth = adapter.venue_truth()
        # Guard: an adapter that has not been hydrated yet knows nothing about
        # the book, and "the venue says flat" would close every open position
        # on the next restart (the paper venue's state is now hydrated from the
        # record, so this is the belt to that suspenders). A simulated venue
        # reporting no positions while the platform holds some is a hydration
        # gap, not a flat account.
        if (truth.get("truth_label") == "simulated"
                and not truth.get("positions")
                and not getattr(adapter, "hydrated", True)):
            logger.warning("reconciliation skipped for account %s: the %s adapter is "
                           "not hydrated yet", account.id, getattr(adapter, "venue_slug", "?"))
            return {"account_id": account.id, "disagree": False, "divergences": [],
                    "positions_corrected": 0, "positions_closed": 0,
                    "venue_label": truth.get("truth_label", "simulated"),
                    "skipped": "adapter not hydrated"}
        venue_label = truth.get("truth_label", "inferred")
        venue_positions = {str(p["instrument"]): p for p in truth.get("positions", [])}
        platform_positions = {
            p.instrument: p for p in db.scalars(
                select(Position).where(Position.account_id == account.id,
                                        Position.status == "open"))
        }

        divergences: list[dict[str, Any]] = []
        corrected = closed = 0

        # (1) every venue position must exist on the platform with the
        #     venue's qty — mismatch corrects toward the venue
        for instrument, vp in venue_positions.items():
            pp = platform_positions.get(instrument)
            vqty = float(vp.get("qty") or 0.0)
            if pp is None:
                db.add(Position(account_id=account.id, instrument=instrument,
                                qty=vqty, avg_price=vp.get("avg_price"),
                                status="open" if vqty != 0 else "closed",
                                truth_label=venue_label))
                divergences.append(self._divergence(
                    instrument, 0.0, vqty, "create", venue_label))
                corrected += 1
            elif abs(pp.qty - vqty) > 1e-9:
                divergences.append(self._divergence(
                    instrument, pp.qty, vqty, "correct", venue_label))
                pp.qty = vqty
                if vp.get("avg_price") is not None:
                    pp.avg_price = float(vp["avg_price"])
                pp.truth_label = venue_label   # the venue's word carries its own label
                corrected += 1
            elif pp.truth_label != venue_label:
                # §55.6: the label itself is truth — a computed position the
                # venue confirms becomes declared; a simulated one stays
                # simulated. Never silently upgraded: this IS the venue saying so.
                pp.truth_label = venue_label

        # (2) a platform position the venue does not have is flat — venue
        #     truth wins one-directionally
        for instrument, pp in platform_positions.items():
            if instrument not in venue_positions:
                divergences.append(self._divergence(
                    instrument, pp.qty, 0.0, "close", venue_label))
                pp.qty = 0.0
                pp.status = "closed"
                pp.closed_at = utcnow()
                pp.truth_label = venue_label
                closed += 1

        # the record: a row per cycle, the audit chain gets each correction
        event = ReconciliationEvent(
            account_id=account.id, divergences=divergences,
            positions_corrected=corrected, positions_closed=closed,
            disagree=bool(divergences), venue_label=venue_label,
            finished_at=utcnow())
        db.add(event)
        db.flush()
        audit = AuditChain(db)
        for d in divergences:
            audit.append("correction", {"account_id": account.id, **d})
        if divergences:
            logger.info("reconciliation: %d divergence(s) corrected on account %s",
                        len(divergences), account.id)

        # the panels hear it as it happens (§35.3)
        payload = {"event": "reconciliation", "account_id": account.id,
                   "divergences": len(divergences), "corrected": corrected,
                   "closed": closed, "venue_label": venue_label}
        get_bus().publish_sync(f"account.{account.id}:reconciliation", payload)
        get_bus().publish_sync("reconciliation", payload)
        return {"disagree": bool(divergences), "positions_corrected": corrected,
                "positions_closed": closed, "venue_label": venue_label}

    @staticmethod
    def _divergence(instrument: str, platform: float, venue: float,
                    action: str, label: str) -> dict[str, Any]:
        return {"kind": "position", "instrument": instrument,
                "platform": platform, "venue": venue, "action": action, "label": label}

    # -- the §62 metric ---------------------------------------------------------

    def disagreement_rate(self, db: Session) -> dict[str, Any]:
        """Divergence over all recorded cycles — computed from the tables, so
        a restart (or a crash mid-cycle) cannot forget history."""
        rows = db.scalars(select(ReconciliationEvent)).all()
        total = len(rows)
        divergent = sum(1 for r in rows if r.disagree)
        rate = (divergent / total) if total else 0.0
        return {"cycles": total, "divergent": divergent, "rate": rate,
                "budget": DISAGREEMENT_BUDGET, "within_budget": rate < DISAGREEMENT_BUDGET}


# -- the 60-second heartbeat (§24.2) -----------------------------------------

class ReconciliationLoop:
    """Background thread that runs the cycle on the heartbeat. Daemon,
    fail-soft: a cycle that raises is logged and the next heartbeat
    proceeds — the venue's truth is still there to be pulled."""

    def __init__(self, engine: ReconciliationEngine, session_factory,
                 interval_s: float = 60.0) -> None:
        self.engine = engine
        self.session_factory = session_factory
        self.interval_s = interval_s
        self._stop = False
        self._thread = None

    def start(self) -> None:
        import threading

        self._thread = threading.Thread(target=self._run, name="reconciliation", daemon=True)
        self._thread.start()

    def _run(self) -> None:
        import time

        while not self._stop:
            try:
                with self.session_factory() as session:
                    self.engine.run_cycle(session)
            except Exception:  # pragma: no cover
                logger.exception("reconciliation cycle failed; next heartbeat retries")
            time.sleep(self.interval_s)

    def stop(self) -> None:
        self._stop = True
