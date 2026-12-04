"""Community router — feature-request board, voting, public certificates."""
from __future__ import annotations

from typing import Annotated, Optional

from fastapi import APIRouter, Depends, HTTPException

from ..database import Database
from ..deps import get_current_user, get_db
from ..schemas import FeatureRequestIn, FeatureStatusIn
from ..services import community as community_svc
from ..services.community import CommunityError
from ..services import sharing as sharing_svc

router = APIRouter(tags=["community"])


# --------------------------------------------------------- feature requests
@router.get("/feature-requests")
async def list_requests(user: Annotated[dict, Depends(get_current_user)],
                        db: Annotated[Database, Depends(get_db)],
                        status: Optional[str] = None):
    try:
        return {"requests": community_svc.list_requests(db, user["id"], status)}
    except CommunityError as exc:
        raise HTTPException(exc.status, str(exc))


@router.post("/feature-requests", status_code=201)
async def create_request(body: FeatureRequestIn,
                         user: Annotated[dict, Depends(get_current_user)],
                         db: Annotated[Database, Depends(get_db)]):
    try:
        return {"request": community_svc.create_request(db, user["id"],
                                                        body.title, body.body)}
    except CommunityError as exc:
        raise HTTPException(exc.status, str(exc))


@router.post("/feature-requests/{request_id}/vote")
async def vote_request(request_id: str,
                       user: Annotated[dict, Depends(get_current_user)],
                       db: Annotated[Database, Depends(get_db)]):
    try:
        return {"request": community_svc.vote(db, user["id"], request_id)}
    except CommunityError as exc:
        raise HTTPException(exc.status, str(exc))


@router.post("/feature-requests/{request_id}/unvote")
async def unvote_request(request_id: str,
                         user: Annotated[dict, Depends(get_current_user)],
                         db: Annotated[Database, Depends(get_db)]):
    try:
        return {"request": community_svc.unvote(db, user["id"], request_id)}
    except CommunityError as exc:
        raise HTTPException(exc.status, str(exc))


@router.patch("/feature-requests/{request_id}/status")
async def set_request_status(request_id: str, body: FeatureStatusIn,
                             user: Annotated[dict, Depends(get_current_user)],
                             db: Annotated[Database, Depends(get_db)]):
    try:
        return {"request": community_svc.set_status(db, user["id"], request_id,
                                                    body.status)}
    except CommunityError as exc:
        raise HTTPException(exc.status, str(exc))


# ------------------------------------------------------- public certificates
@router.get("/public/certificates/{token}")
async def public_certificate(token: str,
                             db: Annotated[Database, Depends(get_db)]):
    """Unauthenticated read-only performance certificate (revocable token)."""
    cert = sharing_svc.public_certificate(db, token)
    if not cert:
        raise HTTPException(404, "certificate not found or revoked")
    return cert


# -------------------------------------------------- my certificates (owner)
@router.get("/certificates")
async def my_certificates(user: Annotated[dict, Depends(get_current_user)],
                          db: Annotated[Database, Depends(get_db)]):
    return {"certificates": sharing_svc.list_certificates(db, user["id"])}


@router.delete("/certificates/{cert_id}")
async def revoke_certificate(cert_id: str,
                             user: Annotated[dict, Depends(get_current_user)],
                             db: Annotated[Database, Depends(get_db)]):
    if not sharing_svc.revoke_certificate(db, user["id"], cert_id):
        raise HTTPException(404, "certificate not found")
    return {"revoked": True}
