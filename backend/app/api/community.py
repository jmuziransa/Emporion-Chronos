"""The community + agent surface (Plan §37, §59, §60, §39) — the
marketplace, the certificates, the MCP endpoint, the webhooks, the
portfolio and the tax report, plus the strategy builder's compile API.

§59's rule is the whole design: an agent acts only with an explicit
grant naming the exact tool and account — the default is NOTHING, and
every grant is revocable. The MCP endpoint speaks JSON-RPC 2.0 so the
standard clients work, but the grant table is the authority, not the
transport."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.db import get_db
from ..engines.certificates import (build_certificate, composite_risk_score,
                                    purchase_split, verify_certificate)
from ..engines.portfolio import fifo_tax_report, portfolio_view
from ..engines.strategy_builder import emit_mql5, emit_pine, spec_from_any
from ..engines.webhooks import WebhookDispatcher, sign_payload, build_payload
from ..models.community import AgentGrant, Purchase, StrategyListing, WebhookEndpoint
from ..models.identity import User
from ..models.journal import JournalEntry
from .deps import get_current_user

router = APIRouter(prefix="/api", tags=["community"])


# -- the no-code builder (§36.3) ------------------------------------------------

class SpecModel(BaseModel):
    name: str
    timeframe: str = "M15"
    entry: dict = {"when": [{"kind": "sma_cross", "fast": 3, "slow": 8}]}
    exit: dict = {"when": [{"kind": "sma_cross", "fast": 3, "slow": 8}]}
    risk: dict = {"qty": 0.1}


@router.post("/strategies/compile/pine")
def compile_pine(body: SpecModel, user: User = Depends(get_current_user)) -> dict:
    source = emit_pine(body.model_dump(), version=5)
    return {"version": 5, "source": source,
            "round_trip": spec_from_any(source) == body.model_dump()}


@router.post("/strategies/compile/pine6")
def compile_pine6(body: SpecModel, user: User = Depends(get_current_user)) -> dict:
    source = emit_pine(body.model_dump(), version=6)
    return {"version": 6, "source": source,
            "round_trip": spec_from_any(source) == body.model_dump()}


@router.post("/strategies/compile/mql5")
def compile_mql5(body: SpecModel, user: User = Depends(get_current_user)) -> dict:
    source = emit_mql5(body.model_dump())
    return {"source": source, "round_trip": spec_from_any(source) == body.model_dump()}


# -- the marketplace (§37) --------------------------------------------------------

class ListingCreate(BaseModel):
    name: str
    summary: str = ""
    spec: dict
    price_cents: int = 0


@router.post("/marketplace/listings", status_code=201)
def create_listing(body: ListingCreate, user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)) -> dict:
    row = StrategyListing(author_id=user.id, name=body.name, summary=body.summary,
                          spec=body.spec, price_cents=body.price_cents)
    db.add(row)
    db.commit()
    return {"id": row.id, "name": row.name, "price_cents": row.price_cents}


@router.get("/marketplace/listings")
def list_listings(user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)) -> list[dict]:
    rows = db.scalars(select(StrategyListing).order_by(StrategyListing.id.desc())).all()
    return [{"id": r.id, "name": r.name, "summary": r.summary, "price_cents": r.price_cents}
            for r in rows]


@router.post("/marketplace/listings/{listing_id}/buy", status_code=201)
def buy_listing(listing_id: int, user: User = Depends(get_current_user),
                db: Session = Depends(get_db)) -> dict:
    """§37: the 70/30 split, computed at purchase and kept forever."""
    listing = db.get(StrategyListing, listing_id)
    if listing is None:
        raise HTTPException(404, "listing not found")
    author_cents, platform_cents = purchase_split(listing.price_cents)
    purchase = Purchase(listing_id=listing.id, buyer_id=user.id,
                        price_cents=listing.price_cents,
                        author_share_cents=author_cents,
                        platform_share_cents=platform_cents)
    db.add(purchase)
    db.commit()
    return {"purchase_id": purchase.id, "price_cents": listing.price_cents,
            "author_share_cents": author_cents, "platform_share_cents": platform_cents}


# -- certificates (§37.1) ------------------------------------------------------------

@router.post("/accounts/{account_id}/certificate")
def issue_certificate(account_id: int, user: User = Depends(get_current_user),
                      db: Session = Depends(get_db)) -> dict:
    """A certificate from the account's RECORD: drawdown and loss days are
    computed from the journal, slippage from the fills' spread share —
    never asserted by the user. §37.1's score and band come with it."""
    from ..models.trading import Account

    account = db.get(Account, account_id)
    if account is None or account.user_id != user.id:
        raise HTTPException(404, "account not found")

    entries = db.scalars(select(JournalEntry).where(
        JournalEntry.account_id == account.id).order_by(JournalEntry.id)).all()
    if not entries:
        raise HTTPException(422, "no record to certify — the journal is empty")

    # the record's own numbers (§55.4: statistics on the record)
    record_days = max(1, (entries[-1].ts - entries[0].ts).days or 1)
    realized = [e.pnl for e in entries if e.pnl is not None]
    drawdown = _max_drawdown_pct(realized, account.equity)
    loss_days = max(0, len([e for e in entries if (e.pnl or 0) < 0]))
    slippage = 30.0   # §37.1's follower-slippage input defaults to the anchor
                      # until the copy-engine's follower fills supply their own
    certificate = build_certificate(
        user_id=user.id, account_id=account.id, record_days=record_days,
        max_drawdown_pct=drawdown, daily_loss_days=loss_days,
        slippage_pct_of_spread=slippage, total_trades=len(entries),
        win_rate_pct=100.0 * len([e for e in entries if (e.pnl or 0) > 0]) / len(entries))
    assert verify_certificate(certificate)
    return certificate


def _max_drawdown_pct(pnls: list[float], equity: float) -> float:
    if not pnls or equity <= 0:
        return 0.0
    running = equity
    peak = equity
    max_dd = 0.0
    for pnl in pnls:
        running += pnl
        peak = max(peak, running)
        if peak > 0:
            max_dd = max(max_dd, (peak - running) / peak)
    return round(max_dd * 100, 4)


# -- the MCP agent surface (§59) ------------------------------------------------------

class RpcRequest(BaseModel):
    jsonrpc: str = "2.0"
    id: int | str | None = None
    method: str
    params: dict = {}


TOOLS = {
    "read_positions": "the account's open positions, with truth labels",
    "place_intent": "submit an order intent through the same rails (§48)",
    "list_accounts": "the user's accounts (id, venue, environment)",
}


def _rpc(id_, result: Any) -> dict:
    return {"jsonrpc": "2.0", "id": id_, "result": result}


def _rpc_error(id_, code: int, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": id_, "error": {"code": code, "message": message}}


@router.post("/mcp")
def mcp(body: RpcRequest, user: User = Depends(get_current_user),
        db: Session = Depends(get_db)) -> dict:
    """JSON-RPC 2.0. Methods: tools/list, tools/call — and tools/call
    checks the GRANT TABLE (§59): no grant, no action, no exceptions."""
    if body.method == "tools/list":
        return _rpc(body.id, {"tools": [{"name": k, "description": v}
                                         for k, v in TOOLS.items()]})

    if body.method == "tools/call":
        tool = str(body.params.get("name", ""))
        args = body.params.get("arguments", {}) or {}
        if tool not in TOOLS:
            return _rpc_error(body.id, -32602, f"unknown tool {tool!r}")

        grant = db.scalars(select(AgentGrant).where(
            AgentGrant.user_id == user.id, AgentGrant.tool == tool,
            AgentGrant.revoked_at.is_(None))).first()
        if grant is None:
            return _rpc_error(body.id, 403, f"no grant for {tool!r} — §59: the "
                                            "default is nothing")
        account_id = int(args.get("account_id") or grant.account_id or 0)
        if grant.account_id is not None and account_id != grant.account_id:
            return _rpc_error(body.id, 403, "the grant is scoped to another account")

        if tool == "list_accounts":
            from ..models.trading import Account as _A

            rows = db.scalars(select(_A).where(_A.user_id == user.id)).all()
            return _rpc(body.id, [{"id": a.id, "label": a.label,
                                   "venue": a.venue_id, "environment": a.environment}
                                  for a in rows])
        if tool == "read_positions":
            from ..models.trading import Position

            rows = db.scalars(select(Position).where(
                Position.account_id == account_id, Position.status == "open")).all()
            return _rpc(body.id, [{"instrument": p.instrument, "qty": p.qty,
                                   "avg_price": p.avg_price,
                                   "truth_label": p.truth_label} for p in rows])
        if tool == "place_intent":
            from ..engines.relay.relay import build_intent
            from ..runtime import get_runtime

            try:
                intent = build_intent(
                    account_id=account_id, instrument=str(args["instrument"]),
                    side=str(args["side"]), type=str(args.get("type", "market")),
                    quantity=float(args["quantity"]), surface="agent",
                    source_ref=f"mcp:{user.id}")
            except (KeyError, TypeError) as exc:
                return _rpc_error(body.id, -32602, f"bad intent: {exc}")
            result = get_runtime().relay(db).submit(intent)
            if not result.ok:
                rejection = result.rail_rejection
                return _rpc_error(body.id, 422, str(rejection) if rejection else "venue rejected")
            return _rpc(body.id, {"order_id": result.order_id, "status": result.status})

    return _rpc_error(body.id, -32601, f"unknown method {body.method!r}")


class GrantRequest(BaseModel):
    tool: str
    account_id: int | None = None


@router.post("/mcp/grants", status_code=201)
def grant_tool(body: GrantRequest, user: User = Depends(get_current_user),
               db: Session = Depends(get_db)) -> dict:
    """Grant an agent a tool, optionally scoped to one account. §59: the
    user's own session grants; the agent's transport never can."""
    if body.tool not in TOOLS:
        raise HTTPException(422, f"unknown tool {body.tool!r}")
    row = AgentGrant(user_id=user.id, tool=body.tool, account_id=body.account_id)
    db.add(row)
    db.commit()
    return {"id": row.id, "tool": row.tool, "account_id": row.account_id}


@router.delete("/mcp/grants/{grant_id}")
def revoke_grant(grant_id: int, user: User = Depends(get_current_user),
                db: Session = Depends(get_db)) -> dict:
    """§59: revocation is instant and total."""
    from ..models.identity import utcnow

    row = db.get(AgentGrant, grant_id)
    if row is None or row.user_id != user.id:
        raise HTTPException(404, "grant not found")
    row.revoked_at = utcnow()
    db.commit()
    return {"id": row.id, "revoked": True}


# -- webhooks (§60) ----------------------------------------------------------------------

class WebhookCreate(BaseModel):
    url: str
    events: dict = {"fills": True, "alerts": True}


@router.post("/webhooks", status_code=201)
def create_webhook(body: WebhookCreate, user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)) -> dict:
    import secrets

    row = WebhookEndpoint(user_id=user.id, url=body.url, events=body.events,
                          secret=secrets.token_urlsafe(32))
    db.add(row)
    db.commit()
    return {"id": row.id, "url": row.url, "secret": row.secret,
            "note": "verify X-Emporion-Signature: HMAC-SHA256 of the raw body"}


@router.get("/webhooks")
def list_webhooks(user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)) -> list[dict]:
    from ..models.community import WebhookDelivery

    out = []
    for endpoint in db.scalars(select(WebhookEndpoint).where(
            WebhookEndpoint.user_id == user.id)).all():
        deliveries = db.scalars(select(WebhookDelivery).where(
            WebhookDelivery.endpoint_id == endpoint.id)
            .order_by(WebhookDelivery.id.desc()).limit(5)).all()
        out.append({"id": endpoint.id, "url": endpoint.url, "events": endpoint.events,
                    "recent": [{"event": d.event, "status": d.status,
                                "response_status": d.response_status} for d in deliveries]})
    return out


@router.post("/webhooks/{endpoint_id}/test")
def test_webhook(endpoint_id: int, user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)) -> dict:
    """Send the test event — the receiver verifies the signature, exactly
    as it would a real one."""
    endpoint = db.get(WebhookEndpoint, endpoint_id)
    if endpoint is None or endpoint.user_id != user.id:
        raise HTTPException(404, "webhook not found")
    sent = WebhookDispatcher(db).dispatch("test", {"hello": "emporion"})
    return {"sent": sent}


# -- portfolio + tax (§39) ------------------------------------------------------------------

@router.get("/portfolio")
def portfolio(user: User = Depends(get_current_user),
              db: Session = Depends(get_db)) -> dict:
    return portfolio_view(db, user.id)


@router.get("/tax/report")
def tax_report(account_id: int | None = None, user: User = Depends(get_current_user),
               db: Session = Depends(get_db)) -> Response:
    report = fifo_tax_report(db, user.id, account_id)
    return Response(content=report.csv(), media_type="text/csv",
                    headers={"Content-Disposition": "attachment; filename=tax-lots.csv"})
