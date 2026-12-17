"""The copy engine v2 (Plan §46, §49) — the account-generalized leader-diff.

The engine does not copy trades one by one; it converges POSITIONS. Every
cycle it reads the leader's venue truth (§46.5: the leader's word, not our
record of it), computes each leg's target net per instrument (filters →
sizing → ceiling → rebase offset), and submits only the diff between
target and the follower's actual net. A missed fill is not an error state
to babysit — the next cycle's diff covers it, which is what makes the
copy path robust to restarts, rejections, and venue quirks.

The netting shadow (§46.5): per (leg, instrument) the engine keeps its own
book of the net it has submitted. If the follower's actual net drifts from
the shadow — someone traded the follower manually, or a fill was missed
between our record and the venue — the leg HALTS: the engine never guesses
whether drift was deliberate. Recovery is an explicit choice:

- resync (batch): submit the converging diffs, offset := 0 — the follower
  is forced back to the leader's shape;
- rebase: accept the deviation — the offset is set so the target preserves
  it, and copying continues from the new baseline (delta behavior, §46.4).

All engine state is table state (copy_shadows, deferred_intents, leg
state) — §49.12's invariants: a crashed engine resumes, it does not
reconstruct."""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ...models.copying import CopyEvent, CopyGroup, CopyLeg, CopyShadow, DeferredIntent
from ...models.trading import Account, Position
from ...runtime import Runtime
from ..relay.relay import build_intent
from . import apply_filters, size_from_profiles
from .planner import log_decision

logger = logging.getLogger(__name__)

UNITS_PER_LOT = 100_000.0     # paper/forex convention; the mapping profile's
                              # contract_ratio handles cross-venue translation


class CopyEngine:
    """Runs the leader-diff cycle. Stateless by itself — every decision
    input and output lands in the tables in the same motion."""

    def __init__(self, runtime: Runtime) -> None:
        self.runtime = runtime

    # -- one cycle over every active group ---------------------------------

    def run_cycle(self, db: Session) -> dict[str, Any]:
        summary = {"groups": 0, "diffs_submitted": 0, "halts": 0,
                   "deferred_applied": 0, "deferred_failed": 0}
        groups = db.scalars(select(CopyGroup).where(CopyGroup.closed_at.is_(None))).all()
        for group in groups:
            summary["groups"] += 1
            try:
                self.cycle_group(db, group, summary)
            except Exception:  # pragma: no cover - one group never blocks the rest
                logger.exception("copy cycle failed for group %s", group.id)
        db.commit()
        return summary

    def cycle_group(self, db: Session, group: CopyGroup,
                    summary: dict[str, Any] | None = None) -> dict[str, Any]:
        summary = summary or {"groups": 1, "diffs_submitted": 0, "halts": 0,
                              "deferred_applied": 0, "deferred_failed": 0}
        leader = db.get(Account, group.leader_account_id)
        if leader is None:
            return summary
        # §46.5: the leader's own word — venue truth, not our journal's view
        adapter = self.runtime.adapter_for(db, leader)
        leader_positions = {str(p["instrument"]): float(p.get("qty") or 0.0)
                            for p in adapter.positions()}

        for leg in group.legs:
            if leg.state == "closed":
                continue
            self.converge_leg(db, group, leg, leader_positions, summary)
        self.submit_due_deferred(db, group, summary)
        return summary

    # -- one leg: converge the follower to the target shape ------------------

    def converge_leg(self, db: Session, group: CopyGroup, leg: CopyLeg,
                     leader_positions: dict[str, float],
                     summary: dict[str, Any]) -> None:
        follower = db.get(Account, leg.follower_account_id)
        if follower is None or leg.paused or leg.state != "active":
            return
        if not follower.copying_allowed:
            # §44.2: the engine is a surface too — the follower's copy
            # attestation gates it, and the skip says why
            log_decision(db, group_id=group.id, leg_id=leg.id, level="skip",
                         event="skipped", reason="copying not attested on the follower account")
            return

        follower_positions = {p.instrument: p.qty for p in db.scalars(
            select(Position).where(Position.account_id == follower.id,
                                    Position.status == "open"))}
        shadows = {s.leader_instrument: s for s in db.scalars(
            select(CopyShadow).where(CopyShadow.leg_id == leg.id))}

        # the managed universe: what the leader holds + what this leg tracks
        # (a leader going flat targets 0, it does not orphan the follower)
        instruments = sorted(set(leader_positions) | set(shadows))
        for instrument in instruments:
            self._converge_instrument(
                db, group, leg, follower, instrument,
                leader_positions.get(instrument, 0.0),
                follower_positions, shadows, summary)

    def _converge_instrument(self, db: Session, group: CopyGroup, leg: CopyLeg,
                             follower: Account, instrument: str, leader_qty: float,
                             follower_positions: dict[str, float],
                             shadows: dict[str, CopyShadow],
                             summary: dict[str, Any]) -> None:
        shadow = shadows.get(instrument)
        if shadow is None:
            # first sight of this instrument on this leg
            if leader_qty == 0.0:
                return
            shadow = CopyShadow(leg_id=leg.id, instrument=instrument,
                                leader_instrument=instrument)
            db.add(shadow)
            db.flush()
            shadows[instrument] = shadow

        mapped = shadow.instrument
        target = self._target_lots(db, leg, follower, instrument, leader_qty, shadow)
        actual = float(follower_positions.get(mapped, 0.0))
        shadow.target_qty = target

        # the netting shadow check (§46.5): our book vs the venue's word.
        # Drift means someone else traded the follower (or a fill the engine
        # never saw land) — the engine halts the leg and asks. It never
        # guesses whether the drift was deliberate.
        step = 0.01
        if abs(shadow.shadow_qty - actual) > step / 2.0:
            reason = (f"follower net {actual} deviates from the engine's book "
                      f"{shadow.shadow_qty} on {mapped} (external trade or missed fill)")
            self._halt_leg(db, group, leg, reason, shadow, actual, target)
            summary["halts"] += 1
            return

        diff = target - actual
        if abs(diff) < step / 2.0:
            shadow.shadow_qty = actual      # converged — the book stays honest
            return

        # §8.3: delay controls defer the convergence, not the decision
        delay = leg.delay or {}
        if delay.get("type") == "range" and leader_qty != 0.0:
            self._defer_diff(db, group, leg, shadow, mapped, diff, delay)
            return

        self._submit_diff(db, group, leg, follower, shadow, mapped, diff, summary)

    # -- the target: filters -> sizing -> ceiling -> rebase offset ------------

    def _target_lots(self, db: Session, leg: CopyLeg, follower: Account,
                     instrument: str, leader_qty: float, shadow: CopyShadow) -> float:
        if leader_qty == 0.0:
            # leader flat on a managed instrument: converge to the offset only
            # (an accepted deviation survives a flat leader)
            return shadow.rebase_offset
        outcome = apply_filters(
            {"symbol": instrument, "side": "buy" if leader_qty > 0 else "sell"},
            leg.filters or {})
        if not outcome.allowed:
            return shadow.rebase_offset    # unmanaged now: keep the deviation, converge to nothing new
        sized = size_from_profiles(
            {"symbol": instrument, "volume": abs(leader_qty) * UNITS_PER_LOT,
             "leader_equity": self._leader_equity(db, leg), "follower_equity": follower.equity},
            {"sizing_profile": leg.sizing_profile or {}})
        lots = float(sized["lots"])
        if leg.max_lot_ceiling and lots > leg.max_lot_ceiling:
            lots = leg.max_lot_ceiling
        sign = -1.0 if outcome.direction == "inverse" else 1.0
        sign *= 1.0 if leader_qty > 0 else -1.0
        return round(sign * lots + shadow.rebase_offset, 9)

    def _leader_equity(self, db: Session, leg: CopyLeg) -> float:
        group = db.get(CopyGroup, leg.group_id)
        leader = db.get(Account, group.leader_account_id) if group else None
        return float(leader.equity) if leader else 0.0

    # -- submission paths ------------------------------------------------------

    def _submit_diff(self, db: Session, group: CopyGroup, leg: CopyLeg,
                     follower: Account, shadow: CopyShadow, mapped: str,
                     diff: float, summary: dict[str, Any]) -> None:
        relay = self.runtime.relay(db)
        result = relay.submit(build_intent(
            account_id=follower.id, instrument=mapped,
            side="buy" if diff > 0 else "sell", type="market", quantity=abs(diff),
            surface="copy", source_ref=f"copy:{group.id}:{leg.id}"))
        if result.ok:
            shadow.shadow_qty = round(shadow.shadow_qty + diff, 9)
            db.add(CopyEvent(group_id=group.id, leg_id=leg.id, kind="diff_applied",
                             payload={"instrument": mapped, "diff": diff,
                                      "target": shadow.target_qty}))
            log_decision(db, group_id=group.id, leg_id=leg.id, level="info",
                         event="applied", payload={"instrument": mapped, "lots": abs(diff),
                                                   "target": shadow.target_qty})
            summary["diffs_submitted"] += 1
        else:
            rejection = result.rail_rejection
            db.add(CopyEvent(group_id=group.id, leg_id=leg.id, kind="rail_reject",
                             payload={"instrument": mapped, "diff": diff,
                                      "rail": rejection.rail if rejection else "unknown",
                                      "reason": rejection.reason if rejection else "venue rejected"}))
            log_decision(db, group_id=group.id, leg_id=leg.id, level="skip",
                         event="rejected", reason=rejection.reason if rejection else "venue rejected",
                         payload={"instrument": mapped, "lots": abs(diff)})
            self._check_divergence_halt(db, group, leg, shadow)

    def _check_divergence_halt(self, db: Session, group: CopyGroup, leg: CopyLeg,
                               shadow: CopyShadow) -> None:
        """§49.6: when the follower cannot reach the target (rails, venue
        minimums), the leg's divergence threshold decides between keep
        trying and stop trying."""
        threshold = float(leg.halt_on_divergence_pct or 0.0)
        if threshold <= 0.0:
            return
        actual = shadow.shadow_qty
        target = shadow.target_qty
        if abs(target) < 1e-12:
            return
        divergence = abs(target - actual) / abs(target) * 100.0
        if divergence >= threshold:
            reason = (f"follower diverged {divergence:.1f}% from target on "
                      f"{shadow.instrument} (threshold {threshold:.1f}%)")
            self._halt_leg(db, group, leg, reason, shadow, actual, target)

    def _halt_leg(self, db: Session, group: CopyGroup, leg: CopyLeg, reason: str,
                  shadow: CopyShadow | None, actual: float, target: float) -> None:
        leg.state = "halted"
        leg.halted_reason = reason
        db.add(CopyEvent(group_id=group.id, leg_id=leg.id, kind="halt",
                         payload={"reason": reason, "instrument": shadow.instrument if shadow else None,
                                  "actual": actual, "target": target}))
        log_decision(db, group_id=group.id, leg_id=leg.id, level="halt",
                     event="halted", reason=reason)
        logger.warning("copy leg %s halted: %s", leg.id, reason)

    # -- §8.3 deferred convergence -------------------------------------------

    def _defer_diff(self, db: Session, group: CopyGroup, leg: CopyLeg,
                    shadow: CopyShadow, mapped: str, diff: float,
                    delay: dict[str, Any]) -> None:
        waiting = db.scalars(select(DeferredIntent).where(
            DeferredIntent.leg_id == leg.id, DeferredIntent.state == "waiting")).all()
        if any(w.payload.get("instrument") == mapped for w in waiting):
            return                       # already deferred — do not stack intents
        from .deferral import defer_intent

        defer_intent(db, leg.id, {
            "instrument": mapped, "lots": abs(diff), "side": "buy" if diff > 0 else "sell",
            "leader_instrument": shadow.leader_instrument, "group_id": group.id,
        }, delay)
        log_decision(db, group_id=group.id, leg_id=leg.id, level="info",
                     event="deferred", reason=f"delay {delay.get('min_ms')}-{delay.get('max_ms')} ms",
                     payload={"instrument": mapped, "lots": abs(diff)})

    def submit_due_deferred(self, db: Session, group: CopyGroup,
                            summary: dict[str, Any]) -> None:
        """The cycle's pickup (§8.3): due deferred intents submit through the
        relay; a failure retries ONCE on a later cycle, then fails loudly."""
        from .deferral import due_intents

        for deferred in due_intents(db):
            leg = db.get(CopyLeg, deferred.leg_id)
            if leg is None or leg.group_id != group.id:
                continue
            payload = deferred.payload
            follower = db.get(Account, leg.follower_account_id)
            shadow = db.scalars(select(CopyShadow).where(
                CopyShadow.leg_id == leg.id,
                CopyShadow.instrument == payload.get("instrument"))).first()
            relay = self.runtime.relay(db)
            result = relay.submit(build_intent(
                account_id=follower.id, instrument=payload["instrument"],
                side=payload["side"], type="market", quantity=float(payload["lots"]),
                surface="copy", source_ref=f"copy:{group.id}:{leg.id}:deferred:{deferred.id}"))
            deferred.attempts += 1
            if result.ok:
                deferred.state = "applied"
                if shadow is not None:
                    signed = float(payload["lots"]) * (1.0 if payload["side"] == "buy" else -1.0)
                    shadow.shadow_qty = round(shadow.shadow_qty + signed, 9)
                summary["deferred_applied"] += 1
                log_decision(db, group_id=group.id, leg_id=leg.id, level="info",
                             event="applied", reason="deferred intent due",
                             payload=dict(payload))
            elif deferred.attempts >= 2:
                # §8.3: retried once; the second failure is terminal and loud
                deferred.state = "failed"
                deferred.last_error = str(result.rail_rejection)
                summary["deferred_failed"] += 1
                log_decision(db, group_id=group.id, leg_id=leg.id, level="error",
                             event="failed", reason=f"retry exhausted: {result.rail_rejection}",
                             payload=dict(payload))

    # -- resync / rebase (§49.6) ------------------------------------------------

    def resync(self, db: Session, leg: CopyLeg, *, confirm: bool) -> dict[str, Any]:
        """Force the follower back to the leader's shape: offset cleared,
        book re-based to the venue's word, the converging diffs submitted."""
        if not confirm:
            return {"resync": "ask",                        # the leg's default (§49.12)
                    "detail": "pass confirm=true to submit the converging diffs"}
        group = db.get(CopyGroup, leg.group_id)
        leg.halted_reason = None
        if leg.state == "halted":
            leg.state = "active"
        shadows = db.scalars(select(CopyShadow).where(CopyShadow.leg_id == leg.id)).all()
        for s in shadows:
            s.rebase_offset = 0.0
        db.add(CopyEvent(group_id=group.id, leg_id=leg.id, kind="resync",
                         payload={"mode": "batch"}))
        log_decision(db, group_id=group.id, leg_id=leg.id, level="info",
                     event="resync", reason="batch resync confirmed")
        db.commit()
        summary = {"groups": 1, "diffs_submitted": 0, "halts": 0,
                   "deferred_applied": 0, "deferred_failed": 0}
        # re-read the shadows' book from the venue before converging: the
        # whole point of resync is that the engine's book was wrong
        follower = db.get(Account, leg.follower_account_id)
        follower_positions = {p.instrument: p.qty for p in db.scalars(
            select(Position).where(Position.account_id == follower.id,
                                    Position.status == "open"))}
        for s in shadows:
            s.shadow_qty = float(follower_positions.get(s.instrument, 0.0))
        db.commit()
        self.cycle_group(db, group, summary)
        return summary

    def rebase(self, db: Session, leg: CopyLeg) -> dict[str, Any]:
        """Accept the deviation: the offset is set so the target preserves
        the follower's current shape, and copying continues from the new
        baseline — the follower's intentional deviation is respected, not
        fought."""
        group = db.get(CopyGroup, leg.group_id)
        follower = db.get(Account, leg.follower_account_id)
        follower_positions = {p.instrument: p.qty for p in db.scalars(
            select(Position).where(Position.account_id == follower.id,
                                    Position.status == "open"))}
        shadows = db.scalars(select(CopyShadow).where(CopyShadow.leg_id == leg.id)).all()
        for s in shadows:
            actual = float(follower_positions.get(s.instrument, 0.0))
            s.rebase_offset = round(s.rebase_offset + (actual - s.target_qty), 9)
            s.shadow_qty = actual
            s.target_qty = actual
        leg.halted_reason = None
        if leg.state == "halted":
            leg.state = "active"
        db.add(CopyEvent(group_id=group.id, leg_id=leg.id, kind="rebase",
                         payload={"instruments": [s.instrument for s in shadows]}))
        log_decision(db, group_id=group.id, leg_id=leg.id, level="info",
                     event="rebase", reason="deviation accepted as the new baseline")
        db.commit()
        return {"rebased": len(shadows)}


# -- the background loop (the copy heartbeat) --------------------------------

class CopyLoop:
    """Runs the engine on a short cycle (default 2 s — the copy path's
    freshness budget; fills propagate on the next tick at the latest).
    Daemon, fail-soft, and all state in tables: a restart costs at most one
    cycle."""

    def __init__(self, engine: CopyEngine, session_factory,
                 interval_s: float = 2.0) -> None:
        self.engine = engine
        self.session_factory = session_factory
        self.interval_s = interval_s
        self._stop = False
        self._thread = None

    def start(self) -> None:
        import threading

        self._thread = threading.Thread(target=self._run, name="copy-engine", daemon=True)
        self._thread.start()

    def _run(self) -> None:
        import time

        while not self._stop:
            try:
                with self.session_factory() as session:
                    self.engine.run_cycle(session)
            except Exception:  # pragma: no cover
                logger.exception("copy cycle failed; next tick retries")
            time.sleep(self.interval_s)

    def stop(self) -> None:
        self._stop = True
