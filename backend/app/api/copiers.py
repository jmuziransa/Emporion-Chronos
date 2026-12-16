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


def _own_group(db: Session, user: User, group_id: int) -> CopyGroup:
    group = db.get(CopyGroup, group_id)
    if group is None or group.owner_id != user.id:
        raise HTTPException(404, "copy group not found")
    return group


@router.post("/groups", status_code=201)
def create_group(body: GroupCreate, user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)) -> dict:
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
