"""Pydantic API schemas."""
from __future__ import annotations

import re
from typing import Optional

from pydantic import BaseModel, Field, field_validator

# Lenient email check: shape only (x@y.z), no deliverability / special-use
# domain rejection — self-hosted platforms accept any real domain.
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class LenientEmail(str):
    """String that must look like an email address (shape-only validation)."""


def _validate_email(v: str) -> str:
    if not _EMAIL_RE.match(v or ""):
        raise ValueError("must be a valid email address")
    return v.lower().strip()


# ---------------------------------------------------------------- auth
class RegisterIn(BaseModel):
    email: str
    password: str = Field(min_length=8, max_length=128)
    role: Optional[str] = None        # ignored unless first user (becomes admin)

    @field_validator("email")
    @classmethod
    def _email(cls, v):
        return _validate_email(v)


class LoginIn(BaseModel):
    email: str
    password: str

    @field_validator("email")
    @classmethod
    def _email(cls, v):
        return _validate_email(v)


class RefreshIn(BaseModel):
    refresh_token: str


class UserOut(BaseModel):
    id: str
    email: str
    role: str
    created_at: str


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    user: UserOut


# ---------------------------------------------------------------- accounts
class BindAccountIn(BaseModel):
    platform: str
    label: str = Field(min_length=1, max_length=64)
    credentials: dict = Field(default_factory=dict)
    login_ref: str = ""


# ---------------------------------------------------------------- copiers
class FollowerIn(BaseModel):
    account_id: str
    risk_override: Optional[dict] = None


class CopierIn(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    master_account_id: str
    risk_type: str
    risk_params: dict = Field(default_factory=dict)
    followers: list[FollowerIn]
    copy_sl: bool = True
    copy_tp: bool = True
    copy_pending: bool = False
    reverse_mode: bool = False
    min_lot: Optional[float] = None
    max_lot: Optional[float] = None
    max_deviation: float = 20
    symbol_map: dict = Field(default_factory=dict)
    symbol_filter: dict = Field(default_factory=dict)
    trading_hours: list[dict] = Field(default_factory=list)
    custom_comment: Optional[str] = None
    custom_magic: Optional[str] = None
    copy_expiry_min: int = 0
    strict_close: bool = True
    copy_existing_on_create: bool = False
    equity_guard: dict = Field(default_factory=dict)
    symbol_overrides: dict = Field(default_factory=dict)
    magic_filter: dict = Field(default_factory=dict)
    comment_filter: dict = Field(default_factory=dict)
    delay_min_sec: float = 0
    delay_max_sec: float = 0
    start_active: bool = True


class CopierPatch(BaseModel):
    name: Optional[str] = None
    master_account_id: Optional[str] = None
    status: Optional[str] = None
    risk_type: Optional[str] = None
    risk_params: Optional[dict] = None
    followers: Optional[list[FollowerIn]] = None
    copy_sl: Optional[bool] = None
    copy_tp: Optional[bool] = None
    copy_pending: Optional[bool] = None
    reverse_mode: Optional[bool] = None
    min_lot: Optional[float] = None
    max_lot: Optional[float] = None
    max_deviation: Optional[float] = None
    symbol_map: Optional[dict] = None
    symbol_filter: Optional[dict] = None
    trading_hours: Optional[list[dict]] = None
    custom_comment: Optional[str] = None
    custom_magic: Optional[str] = None
    copy_expiry_min: Optional[int] = None
    strict_close: Optional[bool] = None
    copy_existing_on_create: Optional[bool] = None
    equity_guard: Optional[dict] = None
    symbol_overrides: Optional[dict] = None
    magic_filter: Optional[dict] = None
    comment_filter: Optional[dict] = None
    delay_min_sec: Optional[float] = None
    delay_max_sec: Optional[float] = None


class CopierPauseIn(BaseModel):
    minutes: float = Field(gt=0, le=10080)


class TemplateIn(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    config: dict = Field(default_factory=dict)


class TemplateFromCopierIn(BaseModel):
    name: Optional[str] = Field(default=None, max_length=64)


class CopierFromTemplateIn(BaseModel):
    name: Optional[str] = Field(default=None, max_length=64)
    master_account_id: str
    followers: list[FollowerIn]
    risk_params: Optional[dict] = None
    start_active: bool = True


# ---------------------------------------------------------------- sharing
class ShareIn(BaseModel):
    grantee_user_id: str
    scope: str = "view"          # view | manage


class CertificateIn(BaseModel):
    metrics: dict = Field(default_factory=dict)


# ---------------------------------------------------------------- community
class FeatureRequestIn(BaseModel):
    title: str = Field(min_length=3, max_length=120)
    body: str = Field(default="", max_length=4000)


class FeatureStatusIn(BaseModel):
    status: str                  # open | planned | shipped | declined


# ---------------------------------------------------------------- trading
class OrderIn(BaseModel):
    account_id: str
    symbol: str = Field(min_length=1, max_length=32)
    side: str
    order_type: str = "market"
    volume: float = Field(gt=0)
    price: Optional[float] = None
    sl: Optional[float] = None
    tp: Optional[float] = None
    deviation: float = 20
    comment: str = ""
    client_order_id: str = ""


class CloseIn(BaseModel):
    volume: Optional[float] = None


class ModifyIn(BaseModel):
    sl: Optional[float] = None
    tp: Optional[float] = None


# ---------------------------------------------------------------- admin
class KillSwitchIn(BaseModel):
    enabled: bool


class ApiKeyIn(BaseModel):
    label: str = "ops"


# ---------------------------------------------------------------- groups
class GroupIn(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    description: str = ""
    leader_account_id: Optional[str] = None


class GroupPatch(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    leader_account_id: Optional[str] = None
    status: Optional[str] = None


class GroupMemberIn(BaseModel):
    account_id: str


class LeaderIn(BaseModel):
    account_id: str


# ---------------------------------------------------------------- strategies
class StrategyIn(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    description: str = ""
    account_id: str                       # hooked main (leader) account
    group_id: Optional[str] = None
    symbols: list[str] = Field(min_length=1)
    rules: dict = Field(default_factory=dict)
    risk: dict = Field(default_factory=dict)
    execution: dict = Field(default_factory=dict)
    start_active: bool = False


class StrategyPatch(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    account_id: Optional[str] = None
    group_id: Optional[str] = None
    symbols: Optional[list[str]] = None
    rules: Optional[dict] = None
    risk: Optional[dict] = None
    execution: Optional[dict] = None
    status: Optional[str] = None          # active | paused


# ---------------------------------------------------------------- smart orders
class SmartOrderIn(BaseModel):
    """Attach a trailing stop or TP ladder to an open position."""
    position_id: str
    kind: str                             # trailing_stop | tp_ladder
    config: dict | list = Field(default_factory=dict)   # trailing: dict, ladder: rungs list


class TwapIn(BaseModel):
    """Submit a TWAP (time-weighted) order — sliced to minimise slippage."""
    account_id: str
    symbol: str = Field(min_length=1, max_length=32)
    side: str
    volume: float = Field(gt=0)
    sl: Optional[float] = None
    tp: Optional[float] = None
    slices: int = Field(default=4, ge=2, le=50)
    window_sec: float = Field(default=60, gt=0, le=3600)
    comment: str = ""


# ---------------------------------------------------------------- trading (smart routing)
class OrderIntentIn(BaseModel):
    """Manual order with smart-routing extras (TWAP mode / trailing / ladder)."""
    account_id: str
    symbol: str = Field(min_length=1, max_length=32)
    side: str
    order_type: str = "market"
    volume: float = Field(gt=0)
    price: Optional[float] = None
    sl: Optional[float] = None
    tp: Optional[float] = None
    deviation: float = 20
    comment: str = ""
    client_order_id: str = ""
    execution: dict = Field(default_factory=dict)      # {"mode": "twap", ...}
    trailing: dict = Field(default_factory=dict)
    tp_ladder: list[dict] = Field(default_factory=list)


# ---------------------------------------------------------------- monitoring
class AlertResolveIn(BaseModel):
    resolved: bool = True
