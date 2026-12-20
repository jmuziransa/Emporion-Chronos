"""The trading API (Plan §18.3, §35, §44.2, §48, §24.2, §26.1) — the
terminal's backend surface:

- venues: the venue catalog with capability declarations (§45.2)
- accounts: connect, attest, disconnect — §44.2's read-only-until-attested
- orders: intents through the relay, the seven rails' verdicts back as
  §48.9's rejection catalog (rail, reason, remedy); cancels resolve by
  venue truth (§48.7)
- positions / fills / journal: the panels' state — labeled (§55.6)
- risk calculator: §35.2's floored sizing, the same math the ticket shows
- kill switch: D8's two switches at platform/venue/account scope, one tap
  each, effective within one heartbeat, state that survives restarts
- reconciliation: cycle on demand + the §62 disagreement metric
- the account stream: SSE of fills/orders/corrections (§35.3's live panels)

Every order-placing surface converges on the relay — this API is just the
HTTP face of the same rail; there is no privileged controller (§18.1)."""

from __future__ import annotations

import asyncio
import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.db import get_db
from ..core.events import get_bus
from ..core.riskcalc import RiskCalc
from ..engines.reconciliation import ReconciliationEngine
from ..engines.relay.relay import Relay, build_intent
from ..models.identity import User
from ..models.journal import JournalEntry
from ..models.trading import (Account, Fill, KillSwitch, Order, Position,
                              ReconciliationEvent, Venue)
from ..runtime import get_runtime
from ..venues import get_adapter_registry
from .deps import get_current_user

router = APIRouter(prefix="/api", tags=["trading"])


# -- helpers -----------------------------------------------------------------

def _own_account(db: Session, user: User, account_id: int) -> Account:
    account = db.get(Account, account_id)
    if account is None or account.user_id != user.id:
        raise HTTPException(404, "account not found")
    return account


def _relay_for(db: Session) -> Relay:
    return get_runtime().relay(db)


def _account_out(db: Session, account: Account) -> dict[str, Any]:
    venue = db.get(Venue, account.venue_id)
    # §23.3: a live authorization decays after 180 days of inactivity and must
    # be renewed. Checked on read, so a stale `live_permitted=True` can never
    # outlive the ceremony that granted it.
    from .hardening import decay_live_authorization

    decay_live_authorization(db, account)
    open_positions = db.scalars(select(Position).where(
        Position.account_id == account.id, Position.status == "open")).all()
    return {
        "id": account.id, "label": account.label, "venue": venue.slug if venue else None,
        "venue_name": venue.name if venue else None, "environment": account.environment,
        "login": account.login, "currency": account.currency,
        "balance": account.balance, "equity": account.equity,
        # §44.9: the environment is surfaced prominently, never buried
        "live_permitted": account.live_permitted,
        "attestations": {"api_enabled": account.api_enabled,
                         "bots_allowed": account.bots_allowed,
                         "copying_allowed": account.copying_allowed},
        "rails": account.rails,
        "open_positions": len(open_positions),
    }


# -- venues (§45.2: the catalog + capability declarations) -------------------

@router.get("/venues")
def list_venues(user: User = Depends(get_current_user),
                db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    registry = get_adapter_registry()
    rows = db.scalars(select(Venue)).all()
    out = []
    for v in rows:
        decl = registry.declaration(v.slug) if v.slug in registry.slugs() else None
        out.append({"id": v.id, "slug": v.slug, "name": v.name, "kind": v.kind,
                    "auth_model": v.auth_model, "paper_default": v.paper_default,
                    "capability": decl})
    return out


# -- accounts (§44.2: connect, attest, disconnect) ----------------------------

class AccountCreate(BaseModel):
    label: str = Field(min_length=1, max_length=120)
    venue: str = "paper"
    environment: str = "paper"
    login: str | None = None


class AttestationsModel(BaseModel):
    api_enabled: bool | None = None
    bots_allowed: bool | None = None
    copying_allowed: bool | None = None


class RailsModel(BaseModel):
    allowlist: list[str] | None = None
    max_open_positions: int | None = None
    daily_loss_limit: float | None = None
    max_orders_per_day: int | None = None
    trading_hours: dict | None = None


class AccountUpdate(BaseModel):
    label: str | None = None
    attestations: AttestationsModel | None = None
    rails: RailsModel | None = None


@router.post("/accounts", status_code=201)
def create_account(body: AccountCreate, user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)) -> dict[str, Any]:
    venue = db.scalars(select(Venue).where(Venue.slug == body.venue)).first()
    if venue is None:
        raise HTTPException(422, f"unknown venue {body.venue!r}")
    account = Account(user_id=user.id, venue_id=venue.id, label=body.label,
                      environment=body.environment, login=body.login)
    db.add(account)
    db.commit()
    return _account_out(db, account)


@router.get("/accounts")
def list_accounts(user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    rows = db.scalars(select(Account).where(Account.user_id == user.id)).all()
    return [_account_out(db, a) for a in rows]


@router.get("/accounts/{account_id}")
def get_account(account_id: int, user: User = Depends(get_current_user),
                db: Session = Depends(get_db)) -> dict[str, Any]:
    return _account_out(db, _own_account(db, user, account_id))


@router.patch("/accounts/{account_id}")
def update_account(account_id: int, body: AccountUpdate,
                   user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)) -> dict[str, Any]:
    """§44.2's attestations: user-set, timestamped, in the audit stream.
    Defaults keep everything read-only — the enable action is deliberate."""
    account = _own_account(db, user, account_id)
    audit_payload: dict[str, Any] = {"account_id": account.id}
    if body.label is not None:
        account.label = body.label
    if body.attestations is not None:
        for key, value in body.attestations.model_dump(exclude_none=True).items():
            if getattr(account, key) != value:
                setattr(account, key, value)
                audit_payload[key] = value
        db.flush()
        _relay_for(db).audit.append("attestation", audit_payload)
    if body.rails is not None:
        rails = dict(account.rails or {})
        for key, value in body.rails.model_dump(exclude_none=True).items():
            rails[key] = value
        account.rails = rails
    db.commit()
    return _account_out(db, account)


@router.delete("/accounts/{account_id}", status_code=204)
def disconnect_account(account_id: int, user: User = Depends(get_current_user),
                       db: Session = Depends(get_db)) -> None:
    """§45.1's two-step disconnect: the adapter goes away and the
    attestations drop to read-only. The records stay — history is never
    deleted, only the live connection ends."""
    account = _own_account(db, user, account_id)
    account.api_enabled = False
    account.bots_allowed = False
    account.copying_allowed = False
    db.commit()
    _relay_for(db).audit.append("attestation", {
        "account_id": account.id, "disconnected": True,
        "api_enabled": False, "bots_allowed": False, "copying_allowed": False})
    db.commit()
    get_runtime().drop_adapter(account.id)


# -- orders: intents through the same rail every surface uses (§48) ----------

class OrderRequest(BaseModel):
    """§48.1's complete statement of a wanted trade, as the terminal sends
    it. The client_order_id is optional: supply it to make retries
    idempotent (§28.1); the relay generates one at formation otherwise."""
    instrument: str
    side: str                       # buy | sell
    type: str = "market"            # market | limit | stop | stop_limit
    quantity: float = Field(gt=0)
    limit_price: float | None = None
    stop_price: float | None = None
    time_in_force: str = "gtc"
    surface: str = "ticket"         # ticket | chart | pine | bot | copy | agent | kill
    source_ref: str | None = None
    client_order_id: str | None = None
    # §48.10/§48.11: attached protections. Only a venue whose declaration
    # says it supports them may receive them — otherwise the ticket is
    # refused with the capability named, not silently ignored.
    sl: float | None = None
    tp: float | None = None
    trailing: float | None = None


ATTESTATION_REQUIRED = {  # §44.2: which attestations gate which surfaces
    "pine": ("bots_allowed", "strategy automation is not attested on this account"),
    "bot": ("bots_allowed", "bot trading is not attested on this account"),
    "copy": ("copying_allowed", "copy trading is not attested on this account"),
}


def _reject(code: int, rail: str, reason: str, remedy: str,
            *, fields: list[str] | None = None) -> HTTPException:
    """§48.9's rejection catalog: every rejection names its rail, its
    reason, and its remedy — a rejection without a remedy is a dead end.

    `fields` is the machine-readable half: the ticket greys out exactly these
    controls instead of guessing from a prose reason (§45.2's
    disable-and-say-why rule needs the name of the thing to disable).
    """
    detail: dict[str, Any] = {"rail": rail, "reason": reason, "remedy": remedy}
    if fields:
        detail["fields"] = fields
    return HTTPException(code, detail=detail)


@router.post("/accounts/{account_id}/orders", status_code=201)
def place_order(account_id: int, body: OrderRequest,
                user: User = Depends(get_current_user),
                db: Session = Depends(get_db)) -> dict[str, Any]:
    account = _own_account(db, user, account_id)

    # §44.2: read-only until attested — the disable-and-say-why rule, as an
    # explicit pre-rail verdict so the reason is never a mystery
    if not account.api_enabled and body.surface != "kill":
        raise _reject(403, "attestation",
                      f"API trading is not enabled on account '{account.label}'",
                      "Enable API trading in the account's attestation settings")
    if body.surface in ATTESTATION_REQUIRED:
        flag, why = ATTESTATION_REQUIRED[body.surface]
        if not getattr(account, flag):
            raise _reject(403, "attestation", why,
                          "Enable the corresponding attestation in the account settings")

    # §45.2's disable-and-say-why rule, enforced against the venue's real
    # declaration: the paper venue does not implement OCO/trailing stops, and
    # advertising "emulated" without the logic was a truth-label violation
    protective = {"sl": body.sl, "tp": body.tp, "trailing": body.trailing}
    requested = {k: v for k, v in protective.items() if v is not None}
    if requested:
        venue = db.get(Venue, account.venue_id)
        declaration = get_adapter_registry().declaration(venue.slug) if venue else None
        supports = bool(declaration) and (
            (declaration.get("attached_protections") or declaration.get("oco") == "native")
            and (body.trailing is None or declaration.get("trailing_stops") == "native"))
        if not supports:
            raise _reject(
                422, "capability",
                f"the {venue.slug if venue else 'venue'} venue does not support attached "
                f"{'/'.join(sorted(requested))} on this order",
                "place the entry first and then a separate stop/limit order (exits are "
                "always allowed), or connect a venue whose declaration supports "
                "attached protections",
                fields=sorted(requested))

    kwargs = body.model_dump()
    kwargs.pop("client_order_id", None)
    for key in ("sl", "tp", "trailing"):
        kwargs.pop(key, None)
    if body.client_order_id:
        kwargs["client_order_id"] = body.client_order_id
    intent = build_intent(account_id=account.id, **kwargs)
    result = _relay_for(db).submit(intent)

    if not result.ok:
        if result.rail_rejection is not None:
            raise _reject(422, result.rail_rejection.rail,
                          result.rail_rejection.reason, result.rail_rejection.remedy)
        # a venue-side rejection (§45.15 taxonomy): the reason is the
        # adapter's normalized word, carried with the same catalog shape
        order = db.get(Order, result.order_id)
        raise _reject(422, "venue", order.reject_reason if order else "venue rejected",
                      "the venue rejected the order; the audit chain has the venue's own word")
    order = db.get(Order, result.order_id)
    return {
        "order_id": order.id, "client_order_id": order.client_order_id,
        "status": order.status, "surface": order.surface,
        "instrument": order.instrument, "side": order.side, "quantity": order.quantity,
        "venue_order_id": order.venue_order_id,
        "rails": [{"rail": o.rail, "passed": o.passed, "detail": o.detail}
                  for o in (result.rails.outcomes if result.rails else [])],
        "fill": result.fill,
    }


@router.get("/accounts/{account_id}/orders")
def list_orders(account_id: int, status: str | None = None,
                user: User = Depends(get_current_user),
                db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    _own_account(db, user, account_id)
    q = select(Order).where(Order.account_id == account_id).order_by(Order.id.desc()).limit(200)
    if status:
        q = q.where(Order.status == status)
    return [{
        "id": o.id, "client_order_id": o.client_order_id, "surface": o.surface,
        "source_ref": o.source_ref, "instrument": o.instrument, "side": o.side,
        "type": o.type, "quantity": o.quantity, "limit_price": o.limit_price,
        "stop_price": o.stop_price, "status": o.status, "venue_order_id": o.venue_order_id,
        "reject_reason": o.reject_reason, "created_at": o.created_at.isoformat(),
    } for o in db.scalars(q)]


@router.post("/orders/{order_id}/cancel")
def cancel_order(order_id: int, user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)) -> dict[str, Any]:
    """§48.7: a cancel that races a fill resolves by venue truth — the fill
    stands and the cancel reports too-late-with-fill."""
    order = db.get(Order, order_id)
    if order is None:
        raise HTTPException(404, "order not found")
    owner = db.get(Account, order.account_id)
    if owner is None or owner.user_id != user.id:
        raise HTTPException(404, "order not found")
    result = _relay_for(db).cancel(order_id)
    if result.status == "unknown":
        raise HTTPException(404, "order not found")
    too_late = not result.ok
    return {"order_id": order_id, "status": result.status, "cancelled": result.ok,
            "too_late_with_fill": too_late}


# -- the panels' state (§35.3): positions, fills, journal ----------------------

@router.get("/accounts/{account_id}/positions")
def list_positions(account_id: int, user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    _own_account(db, user, account_id)
    rows = db.scalars(select(Position).where(
        Position.account_id == account_id, Position.status == "open")).all()
    return [{
        "instrument": p.instrument, "qty": p.qty, "avg_price": p.avg_price,
        "opened_at": p.opened_at.isoformat() if p.opened_at else None,
        # §55.6: every number carries its confidence word
        "truth_label": p.truth_label,
    } for p in rows]


@router.get("/accounts/{account_id}/fills")
def list_fills(account_id: int, user: User = Depends(get_current_user),
               db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    _own_account(db, user, account_id)
    rows = db.scalars(select(Fill).join(Order).where(
        Order.account_id == account_id).order_by(Fill.id.desc()).limit(200)).all()
    return [{
        "id": f.id, "order_id": f.order_id, "venue_fill_id": f.venue_fill_id,
        "qty": f.qty, "price": f.price, "fee": f.fee,
        "filled_at": f.filled_at.isoformat(),
    } for f in rows]


@router.get("/journal")
def list_journal(account_id: int | None = None,
                 user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    """§17.1's record: the journal's entries, auto-fed in the same motion as
    fills; the notes field is the user's own voice layered on top."""
    q = select(JournalEntry).order_by(JournalEntry.id.desc()).limit(200)
    account_ids = {a.id for a in db.scalars(
        select(Account).where(Account.user_id == user.id))}
    if account_id is not None:
        if account_id not in account_ids:
            raise HTTPException(404, "account not found")
        q = q.where(JournalEntry.account_id == account_id)
    else:
        q = q.where(JournalEntry.account_id.in_(account_ids))
    return [{
        "id": e.id, "account_id": e.account_id, "source": e.source,
        "fill_ids": e.fill_ids, "instrument": e.instrument, "side": e.side,
        "qty": e.qty, "entry_price": e.entry_price, "exit_price": e.exit_price,
        "pnl": e.pnl, "r_multiple": e.r_multiple,
        "strategy_ref": e.strategy_ref, "tags": e.tags, "notes": e.notes,
        "replay": e.replay, "ts": e.ts.isoformat(),
    } for e in db.scalars(q)]


# -- the risk calculator (§35.2) ----------------------------------------------

class RiskRequest(BaseModel):
    equity: float | None = None        # defaults to the account's equity
    risk_pct: float = 1.0
    stop_pips: float = 15.0
    pip_value_per_lot: float = 10.0
    contract_size: float = 100_000.0
    lot_step: float = 0.01
    price: float = 1.08432
    leverage: float = 30.0


@router.post("/accounts/{account_id}/risk-calculator")
def risk_calculator(account_id: int, body: RiskRequest,
                    user: User = Depends(get_current_user),
                    db: Session = Depends(get_db)) -> dict[str, Any]:
    """The ticket's live preview: floored sizing, never rounded — what the
    user sees here is exactly what the ticket would submit."""
    account = _own_account(db, user, account_id)
    calc = RiskCalc(equity=body.equity if body.equity is not None else account.equity,
                    risk_pct=body.risk_pct, stop_pips=body.stop_pips,
                    pip_value_per_lot=body.pip_value_per_lot,
                    contract_size=body.contract_size, lot_step=body.lot_step,
                    price=body.price, leverage=body.leverage)
    out = calc.size()
    out["floored"] = out["lots"] < out["raw_lots"]
    out["account_equity_used"] = body.equity is None
    return out


# -- the kill switch (§26.1, D8): both switches, one tap each ------------------

class KillRequest(BaseModel):
    level: str = "account"              # platform | venue | account
    scope_id: int | None = None
    stop_intents: bool = False
    flatten: bool = False
    reason: str | None = None


def _kill_row(db: Session, level: str, scope_id: int | None) -> KillSwitch:
    row = db.scalars(select(KillSwitch).where(
        KillSwitch.level == level, KillSwitch.scope_id == scope_id)).first()
    if row is None:
        row = KillSwitch(level=level, scope_id=scope_id)
        db.add(row)
    return row


@router.get("/kill")
def kill_state(user: User = Depends(get_current_user),
               db: Session = Depends(get_db)) -> dict[str, Any]:
    """The switches that affect **this user**: the platform scope (which
    affects everyone, so everyone may see it), the venues their accounts trade
    on, and their own accounts. Another user's account-level halt and its
    reason are not theirs to read."""
    account_ids = {a.id for a in db.scalars(
        select(Account).where(Account.user_id == user.id))}
    venue_ids = {a.venue_id for a in db.scalars(
        select(Account).where(Account.user_id == user.id))}
    rows = [k for k in db.scalars(select(KillSwitch)).all()
            if k.level == "platform"
            or (k.level == "account" and k.scope_id in account_ids)
            or (k.level == "venue" and k.scope_id in venue_ids)]
    return {"switches": [{
        "id": k.id, "level": k.level, "scope_id": k.scope_id,
        "stop_intents": k.stop_intents, "flatten": k.flatten,
        "reason": k.reason, "updated_at": k.updated_at.isoformat(),
    } for k in rows]}


@router.post("/kill", status_code=201)
def set_kill(body: KillRequest, user: User = Depends(get_current_user),
             db: Session = Depends(get_db)) -> dict[str, Any]:
    """D8's two switches. `stop_intents` blocks new entries at the last
    rail (exits still pass); `flatten` immediately closes every open
    position in scope through the same relay — effective within one
    heartbeat, not on the next cycle. Table state, so it survives
    restarts, and a kill-switch-on crash stays killed (§24.1)."""
    if body.level not in ("platform", "venue", "account"):
        raise HTTPException(422, "level must be platform, venue or account")
    if body.level in ("venue", "account") and body.scope_id is None:
        raise HTTPException(422, f"{body.level}-level kill needs a scope_id")
    if body.level == "account":
        _own_account(db, user, body.scope_id)
    if body.level == "platform" and not user.is_operator:
        raise HTTPException(403, detail={
            "rail": "authorization",
            "reason": "a platform-wide halt stops every user's trading",
            "remedy": "an operator flips the platform switch; halt your own venue "
                      "or account instead",
        })
    if not body.stop_intents and not body.flatten:
        raise HTTPException(422, "nothing to do: pick stop_intents and/or flatten")

    row = _kill_row(db, body.level, body.scope_id)
    row.stop_intents = body.stop_intents or row.stop_intents
    row.flatten = body.flatten or row.flatten
    row.reason = body.reason or row.reason   # the second switch's tap keeps the first's reason
    db.commit()
    relay = _relay_for(db)
    relay.audit.append("kill", {
        "level": body.level, "scope_id": body.scope_id,
        "stop_intents": row.stop_intents, "flatten": row.flatten, "reason": body.reason,
    })
    db.commit()

    flattened = 0
    cancelled = 0
    if body.flatten:
        # D8's second switch is "flatten everything (cancel all working orders
        # at the venues)": resting orders are exposure too, and leaving them
        # working after a flatten means the account can re-enter by itself
        working = db.scalars(select(Order).where(
            Order.status.in_(("working", "dispatched")))).all()
        for order in working:
            account = db.get(Account, order.account_id)
            if account is None or account.user_id != user.id:
                continue
            in_scope = (
                body.level == "platform"
                or (body.level == "venue" and account.venue_id == body.scope_id)
                or (body.level == "account" and account.id == body.scope_id))
            if not in_scope:
                continue
            if relay.cancel(order.id).ok:
                cancelled += 1
        # flatten now, not on the next cycle: market-close every open
        # position in scope through the same rail (surface=kill — exits
        # always pass, §48.2)
        positions = db.scalars(select(Position).where(Position.status == "open")).all()
        for p in positions:
            account = db.get(Account, p.account_id)
            if account is None or account.user_id != user.id:
                continue
            in_scope = (
                body.level == "platform"
                or (body.level == "venue" and account.venue_id == body.scope_id)
                or (body.level == "account" and account.id == body.scope_id))
            if not in_scope:
                continue
            side = "sell" if p.qty > 0 else "buy"
            result = relay.submit(build_intent(
                account_id=account.id, instrument=p.instrument, side=side,
                type="market", quantity=abs(p.qty), surface="kill",
                source_ref=f"kill:{body.level}"))
            if result.ok:
                flattened += 1
    return {"level": body.level, "scope_id": body.scope_id,
            "stop_intents": row.stop_intents, "flatten": row.flatten,
            "positions_flattened": flattened, "orders_cancelled": cancelled}


@router.post("/kill/clear", status_code=200)
def clear_kill(body: KillRequest, user: User = Depends(get_current_user),
               db: Session = Depends(get_db)) -> dict[str, Any]:
    """Releasing a switch is as deliberate as setting it — one call, the
    same scope, both flags cleared."""
    if body.level == "account":
        _own_account(db, user, body.scope_id)
    if body.level == "platform" and not user.is_operator:
        raise HTTPException(403, detail={
            "rail": "authorization",
            "reason": "a platform-wide switch is an operator action",
            "remedy": "clear your own account or venue scope instead",
        })
    row = _kill_row(db, body.level, body.scope_id)
    row.stop_intents = False
    row.flatten = False
    db.commit()
    _relay_for(db).audit.append("kill", {
        "level": body.level, "scope_id": body.scope_id, "cleared": True})
    db.commit()
    return {"level": body.level, "scope_id": body.scope_id,
            "stop_intents": False, "flatten": False}


# -- reconciliation (§24.2): cycle + the §62 metric ----------------------------

@router.post("/accounts/{account_id}/reconcile")
def reconcile_account(account_id: int, user: User = Depends(get_current_user),
                      db: Session = Depends(get_db)) -> dict[str, Any]:
    """Pull venue truth for one account now and correct toward it — the
    same code the 60-second heartbeat runs, on demand."""
    account = _own_account(db, user, account_id)
    result = ReconciliationEngine(get_runtime()).reconcile_account(db, account)
    db.commit()
    return result


@router.get("/reconciliation")
def reconciliation_events(account_id: int | None = None,
                          user: User = Depends(get_current_user),
                          db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    account_ids = {a.id for a in db.scalars(
        select(Account).where(Account.user_id == user.id))}
    q = select(ReconciliationEvent).order_by(ReconciliationEvent.id.desc()).limit(100)
    if account_id is not None:
        if account_id not in account_ids:
            raise HTTPException(404, "account not found")
        q = q.where(ReconciliationEvent.account_id == account_id)
    else:
        q = q.where(ReconciliationEvent.account_id.in_(account_ids))
    return [{
        "id": e.id, "account_id": e.account_id, "disagree": e.disagree,
        "divergences": e.divergences, "positions_corrected": e.positions_corrected,
        "positions_closed": e.positions_closed, "venue_label": e.venue_label,
        "finished_at": e.finished_at.isoformat() if e.finished_at else None,
    } for e in db.scalars(q)]


@router.get("/reconciliation/metric")
def reconciliation_metric(user: User = Depends(get_current_user),
                          db: Session = Depends(get_db)) -> dict[str, Any]:
    """§62's disagreement metric: divergence over recorded cycles, from the
    tables — restarts cannot forget it."""
    return ReconciliationEngine(get_runtime()).disagreement_rate(db)


# -- the account stream (§35.3): the panels' live feed ------------------------

@router.get("/accounts/{account_id}/stream")
async def account_stream(account_id: int,
                         user: User = Depends(get_current_user),
                         db: Session = Depends(get_db)) -> StreamingResponse:
    """SSE of everything that happens to the account: fills, order events,
    corrections. The panels' pattern (§35.4): surfaces read state, they
    never guess — and here they read it as it happens."""
    _own_account(db, user, account_id)
    topics = (f"account.{account_id}:fill", f"account.{account_id}:order",
              f"account.{account_id}:reconciliation")

    async def gen():
        bus = get_bus()
        bus.keepalive(f"account.{account_id}:fill", 10)
        async with bus.subscribe(*topics, replay=False) as next_payload:
            yield f"event: open\ndata: {json.dumps({'account_id': account_id})}\n\n"
            while True:
                payload = next_payload()
                if payload is None:
                    await asyncio.sleep(0.25)
                    yield ": keepalive\n\n"
                    continue
                yield f"data: {json.dumps(payload)}\n\n"

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache"})
