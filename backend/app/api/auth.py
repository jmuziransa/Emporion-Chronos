"""Auth — sign-up, login, me. 2FA fields exist (§23.1); the step-up
ceremonies arrive with Phase 2's hardening (§56.2)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

from ..core.db import get_db
from ..core.security import create_access_token, hash_password, verify_password
from ..models.identity import User
from .deps import get_current_user

router = APIRouter(prefix="/api/auth", tags=["auth"])


class SignUpRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)
    display_name: str | None = None


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


@router.post("/signup", status_code=201)
def signup(body: SignUpRequest, db: Session = Depends(get_db)) -> dict:
    if db.query(User).filter(User.email == body.email).first():
        raise HTTPException(409, "email already registered")
    user = User(email=body.email, hashed_password=hash_password(body.password),
                display_name=body.display_name)
    db.add(user)
    db.commit()
    db.refresh(user)
    return {"id": user.id, "email": user.email, "token": create_access_token(user.id)}


@router.post("/login")
def login(body: LoginRequest, db: Session = Depends(get_db)) -> dict:
    user = db.query(User).filter(User.email == body.email).first()
    if not user or not verify_password(body.password, user.hashed_password):
        raise HTTPException(401, "invalid credentials")
    return {"id": user.id, "email": user.email, "token": create_access_token(user.id)}


@router.get("/me")
def me(user: User = Depends(get_current_user)) -> dict:
    return {"id": user.id, "email": user.email, "display_name": user.display_name,
            "is_operator": user.is_operator}
