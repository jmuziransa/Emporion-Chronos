"""Copier settings API — the filter panel's backend (§8.1), the lot refiner
fields (§8.2), and the delay controls (§8.3) on each leg; pause per leg
(§3.2)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..core.db import get_db
from ..models.copying import CopyGroup, CopyLeg
from ..models.identity import User
from ..models.trading import Account
from .deps import get_current_user

router = APIRouter(prefix="/api/copiers", tags=["copiers"])


class FiltersModel(BaseModel):
    symbols: dict = Field(default_factory=lambda: {"allow": [], "deny": [], "map": {}})
    magic: dict = Field(default_factory=lambda: {"allow": [], "deny": []})
    comments: dict = Field(default_factory=lambda: {"allow": [], "deny": []})
    direction: str = "same"


class SizingModel(BaseModel):
    mode: str = "multiplier"
    multiplier: float = 1.0
    fixed_lots: float = 0.10
    risk_pct: float = 1.0
    lot_refiner: dict = Field(default_factory=lambda: {"min_lots": 0.0, "max_lots": 0.0})


class DelayModel(BaseModel):
    type: str = "none"            # none | range
    min_ms: int = 0
    max_ms: int = 0


class LegUpdate(BaseModel):
    label: str | None = None
    filters: FiltersModel | None = None
    sizing_profile: SizingModel | None = None
    delay: DelayModel | None = None
    max_lot_ceiling: float | None = None
    paused: bool | None = None


class GroupCreate(BaseModel):
    name: str
    leader_account_id: int
    follower_account_id: int
    label: str | None = None


def _own_account(db: Session, user: User, account_id: int) -> Account:
    """An account the caller owns. Copy groups are made of accounts, and an
    unchecked account id here was a cross-tenant door: user A could name user
    B's leader, read their positions through the engine's decisions, and — if
    B had ever attested copying — trade B's follower account."""
    account = db.get(Account, account_id)
    if account is None or account.user_id != user.id:
        raise HTTPException(404, "account not found")
    return account


def _own_group(db: Session, user: User, group_id: int) -> CopyGroup:
    group = db.get(CopyGroup, group_id)
    if group is None or group.owner_id != user.id:
        raise HTTPException(404, "copy group not found")
    return group


@router.post("/groups", status_code=201)
def create_group(body: GroupCreate, user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)) -> dict:
    # both ends of the group must belong to the caller (§46: a copy group is
    # the owner's own capital on both sides)
    _own_account(db, user, body.leader_account_id)
    _own_account(db, user, body.follower_account_id)
    if body.leader_account_id == body.follower_account_id:
        raise HTTPException(422, detail={
            "rail": "copy_group",
            "reason": "an account cannot copy itself",
            "remedy": "pick a different follower account",
        })
    group = CopyGroup(owner_id=user.id, name=body.name, leader_account_id=body.leader_account_id)
    db.add(group)
    db.flush()
    leg = CopyLeg(group_id=group.id, follower_account_id=body.follower_account_id,
                  label=body.label)
    db.add(leg)
    db.commit()
    return {"group_id": group.id, "leg_id": leg.id}


@router.get("/groups")
def list_groups(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[dict]:
    groups = db.query(CopyGroup).filter(CopyGroup.owner_id == user.id).all()
    return [
        {
            "id": g.id, "name": g.name, "leader_account_id": g.leader_account_id,
            "closed_at": g.closed_at.isoformat() if g.closed_at else None,
            "legs": [
                {
                    "id": leg.id, "label": leg.label, "state": leg.state,
                    "paused": leg.paused, "filters": leg.filters,
                    "sizing_profile": leg.sizing_profile, "delay": leg.delay,
                    "max_lot_ceiling": leg.max_lot_ceiling,
                }
                for leg in g.legs
            ],
        }
        for g in groups
    ]


@router.patch("/groups/{group_id}/legs/{leg_id}")
def update_leg(group_id: int, leg_id: int, body: LegUpdate,
              user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    group = _own_group(db, user, group_id)
    leg = next((l for l in group.legs if l.id == leg_id), None)
    if leg is None:
        raise HTTPException(404, "leg not found")
    if body.label is not None:
        leg.label = body.label
    if body.filters is not None:
        leg.filters = body.filters.model_dump()
    if body.sizing_profile is not None:
        # merge: keep lot_refiner sub-fields not supplied
        profile = dict(leg.sizing_profile or {})
        profile.update(body.sizing_profile.model_dump())
        leg.sizing_profile = profile
    if body.delay is not None:
        leg.delay = body.delay.model_dump()
    if body.max_lot_ceiling is not None:
        leg.max_lot_ceiling = body.max_lot_ceiling
    if body.paused is not None:
        leg.paused = body.paused
    db.commit()
    return {"ok": True, "leg_id": leg.id}


# -- the engine surface (§49.6): cycle, state, resync/rebase, halt/resume -----

def _own_leg(db: Session, user: User, group_id: int, leg_id: int) -> tuple[CopyGroup, CopyLeg]:
    group = _own_group(db, user, group_id)
    leg = next((l for l in group.legs if l.id == leg_id), None)
    if leg is None:
        raise HTTPException(404, "leg not found")
    return group, leg


def _engine(db: Session):
    from ..engines.copying import CopyEngine
    from ..runtime import get_runtime

    return CopyEngine(get_runtime())


@router.post("/groups/{group_id}/cycle")
def run_cycle(group_id: int, user: User = Depends(get_current_user),
              db: Session = Depends(get_db)) -> dict:
    """One leader-diff cycle now — the same code the engine loop runs on
    its 2-second heartbeat (§49.3): read leader truth, converge legs,
    pick up due deferred intents."""
    group = _own_group(db, user, group_id)
    return _engine(db).cycle_group(db, group)


@router.get("/groups/{group_id}/state")
def group_state(group_id: int, user: User = Depends(get_current_user),
                db: Session = Depends(get_db)) -> dict:
    """The convergence panel: per leg and instrument, target vs actual vs
    the engine's book — divergence visible before it becomes a halt."""
    from sqlalchemy import select as _select

    from ..models.copying import CopyShadow
    from ..models.trading import Position

    group = _own_group(db, user, group_id)
    legs = []
    for leg in group.legs:
        shadows = db.scalars(_select(CopyShadow).where(CopyShadow.leg_id == leg.id)).all()
        positions = {p.instrument: p.qty for p in db.scalars(
            _select(Position).where(Position.account_id == leg.follower_account_id,
                                     Position.status == "open"))}
        instruments = [{
            "instrument": s.instrument, "leader_instrument": s.leader_instrument,
            "target": s.target_qty, "actual": positions.get(s.instrument, 0.0),
            "engine_book": s.shadow_qty, "rebase_offset": s.rebase_offset,
            "divergent": abs(positions.get(s.instrument, 0.0) - s.target_qty) > 0.005,
        } for s in shadows]
        legs.append({"id": leg.id, "label": leg.label, "state": leg.state,
                     "paused": leg.paused, "halted_reason": leg.halted_reason,
                     "instruments": instruments})
    return {"group_id": group.id, "leader_account_id": group.leader_account_id,
            "legs": legs}


class ResyncRequest(BaseModel):
    confirm: bool = False      # §49.12: resync_default 'ask' — a confirmation


@router.post("/groups/{group_id}/legs/{leg_id}/resync")
def resync_leg(group_id: int, leg_id: int, body: ResyncRequest,
               user: User = Depends(get_current_user),
               db: Session = Depends(get_db)) -> dict:
    """§49.6: force the follower back to the leader's shape. The default is
    ask — the converging diffs submit only with confirm=true."""
    group, leg = _own_leg(db, user, group_id, leg_id)
    return _engine(db).resync(db, leg, confirm=body.confirm)


@router.post("/groups/{group_id}/legs/{leg_id}/rebase")
def rebase_leg(group_id: int, leg_id: int, user: User = Depends(get_current_user),
               db: Session = Depends(get_db)) -> dict:
    """§49.6: accept the deviation — the offset preserves the follower's
    current shape and copying continues from the new baseline."""
    group, leg = _own_leg(db, user, group_id, leg_id)
    return _engine(db).rebase(db, leg)


class HaltRequest(BaseModel):
    reason: str | None = None


@router.post("/groups/{group_id}/legs/{leg_id}/halt")
def halt_leg(group_id: int, leg_id: int, body: HaltRequest,
             user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    group, leg = _own_leg(db, user, group_id, leg_id)
    leg.state = "halted"
    leg.halted_reason = body.reason or "halted by owner"
    db.commit()
    return {"leg_id": leg.id, "state": "halted"}


@router.post("/groups/{group_id}/legs/{leg_id}/resume")
def resume_leg(group_id: int, leg_id: int, user: User = Depends(get_current_user),
               db: Session = Depends(get_db)) -> dict:
    """Resume keeps the current book — positions are NOT converged until a
    resync/rebase decides what the baseline is (§49.6's explicit choice)."""
    group, leg = _own_leg(db, user, group_id, leg_id)
    leg.state = "active"
    leg.halted_reason = None
    db.commit()
    return {"leg_id": leg.id, "state": "active"}
