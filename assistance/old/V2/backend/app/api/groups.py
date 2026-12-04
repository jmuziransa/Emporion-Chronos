"""Account groups router — "follow the leader" groups.

A group bundles accounts; one of them can be the LEADER.  Setting a leader
auto-creates the group's copier (master = leader, followers = members), so
every position opened on the leader — manual, strategy or TWAP — is executed
on all member accounts.
"""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from ..database import Database
from ..deps import get_current_user, get_db
from ..schemas import GroupIn, GroupMemberIn, GroupPatch, LeaderIn
from ..services import groups as groups_svc

router = APIRouter(prefix="/groups", tags=["groups"])


@router.get("")
async def list_groups(user: Annotated[dict, Depends(get_current_user)],
                      db: Annotated[Database, Depends(get_db)]):
    return {"groups": groups_svc.list_groups(db, user["id"])}


@router.post("", status_code=201)
async def create_group(body: GroupIn,
                       user: Annotated[dict, Depends(get_current_user)],
                       db: Annotated[Database, Depends(get_db)]):
    try:
        group = groups_svc.create_group(db, user["id"], body.name, body.description,
                                        body.leader_account_id)
    except groups_svc.GroupError as exc:
        raise HTTPException(exc.status, str(exc))
    return {"group": groups_svc.get_group(db, user["id"], group["id"])}


@router.get("/{group_id}")
async def get_group(group_id: str, user: Annotated[dict, Depends(get_current_user)],
                    db: Annotated[Database, Depends(get_db)]):
    try:
        return {"group": groups_svc.get_group(db, user["id"], group_id)}
    except groups_svc.GroupError as exc:
        raise HTTPException(exc.status, str(exc))


@router.patch("/{group_id}")
async def update_group(group_id: str, body: GroupPatch,
                       user: Annotated[dict, Depends(get_current_user)],
                       db: Annotated[Database, Depends(get_db)]):
    fields = {k: v for k, v in body.model_dump().items() if v is not None}
    try:
        group = groups_svc.update_group(db, user["id"], group_id, **fields)
    except groups_svc.GroupError as exc:
        raise HTTPException(exc.status, str(exc))
    return {"group": groups_svc.get_group(db, user["id"], group["id"])}


@router.delete("/{group_id}", status_code=204)
async def delete_group(group_id: str, user: Annotated[dict, Depends(get_current_user)],
                       db: Annotated[Database, Depends(get_db)]):
    try:
        groups_svc.delete_group(db, user["id"], group_id)
    except groups_svc.GroupError as exc:
        raise HTTPException(exc.status, str(exc))


@router.post("/{group_id}/members", status_code=201)
async def add_member(group_id: str, body: GroupMemberIn,
                     user: Annotated[dict, Depends(get_current_user)],
                     db: Annotated[Database, Depends(get_db)]):
    try:
        groups_svc.add_member(db, user["id"], group_id, body.account_id)
    except groups_svc.GroupError as exc:
        raise HTTPException(exc.status, str(exc))
    return {"group": groups_svc.get_group(db, user["id"], group_id)}


@router.delete("/{group_id}/members/{account_id}", status_code=204)
async def remove_member(group_id: str, account_id: str,
                        user: Annotated[dict, Depends(get_current_user)],
                        db: Annotated[Database, Depends(get_db)]):
    try:
        groups_svc.remove_member(db, user["id"], group_id, account_id)
    except groups_svc.GroupError as exc:
        raise HTTPException(exc.status, str(exc))


@router.post("/{group_id}/leader")
async def set_leader(group_id: str, body: LeaderIn,
                     user: Annotated[dict, Depends(get_current_user)],
                     db: Annotated[Database, Depends(get_db)]):
    try:
        groups_svc.set_leader(db, user["id"], group_id, body.account_id)
    except groups_svc.GroupError as exc:
        raise HTTPException(exc.status, str(exc))
    return {"group": groups_svc.get_group(db, user["id"], group_id)}
