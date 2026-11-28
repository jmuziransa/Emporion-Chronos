"""Marketplace router — listings, subscriptions, leaderboard.

Listings CRUD is table-backed; subscribe/unsubscribe/verify are marketplace
engine operations (events, verification stats) and 503 when the engine is
not loaded.  All amounts are 0.00 during beta (fields exist, values zero).
"""
from __future__ import annotations

import inspect

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from ..database import Database, new_id, now
from ..deps import get_current_user, get_db, get_engines
from ..engines import EngineHub

router = APIRouter(prefix="/api/v1/marketplace", tags=["marketplace"])

KINDS = ("strategy", "signals", "copier", "agent")
_UNSET = object()


async def _call(engine, names: tuple[str, ...], *args, **kwargs):
    """First-callable dispatch — sibling engines land in parallel, so try the
    contract method names in order; awaits async engine methods transparently."""
    for name in names:
        fn = getattr(engine, name, None)
        if callable(fn):
            try:
                result = fn(*args, **kwargs)
            except TypeError:
                continue          # signature mismatch — try the next contract name
            if inspect.isawaitable(result):
                result = await result
            return result
    return _UNSET


def _unavailable() -> JSONResponse:
    return JSONResponse({"ok": False, "error": "engine not available"},
                        status_code=503)


def _row_out(row) -> dict:
    d = dict(row)
    d["stats"] = Database.pj(d.get("stats"), {})
    return d


def _get_listing(db: Database, listing_id: str):
    row = db.one("SELECT * FROM marketplace_listings WHERE id=?", (listing_id,))
    if row is None:
        raise HTTPException(404, "listing not found")
    return row


# ------------------------------------------------------------- listings CRUD
class ListingIn(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    description: str = ""
    kind: str = "strategy"
    ref_id: str | None = None
    price_monthly: float = 0.0        # beta: always 0


class ListingPatch(BaseModel):
    title: str | None = None
    description: str | None = None
    kind: str | None = None
    price_monthly: float | None = None
    active: bool | None = None


@router.get("/listings")
async def list_listings(user: Annotated[dict, Depends(get_current_user)],
                        db: Annotated[Database, Depends(get_db)],
                        engines: Annotated[EngineHub, Depends(get_engines)],
                        kind: str | None = None, limit: int = 100,
                        offset: int = 0):
    marketplace = engines.marketplace
    if marketplace is not None:
        result = await _call(marketplace, ("list_listings", "list"),
                             True, kind)
        if isinstance(result, list):
            return {"ok": True, "listings": result[:limit], "total": len(result)}
    sql = "SELECT * FROM marketplace_listings WHERE active=1"
    params: list[Any] = []
    if kind:
        sql += " AND kind=?"
        params.append(kind)
    sql += " ORDER BY created_at DESC LIMIT ? OFFSET ?"
    params += [limit, offset]
    rows = db.query(sql, params)
    total = db.one("SELECT COUNT(*) AS n FROM marketplace_listings WHERE active=1")
    return {"ok": True, "listings": [_row_out(r) for r in rows],
            "total": total["n"] if total else 0}


@router.post("/listings", status_code=201)
async def create_listing(body: ListingIn,
                         user: Annotated[dict, Depends(get_current_user)],
                         db: Annotated[Database, Depends(get_db)],
                         engines: Annotated[EngineHub, Depends(get_engines)]):
    if body.kind not in KINDS:
        raise HTTPException(422, f"kind must be one of {KINDS}")
    marketplace = engines.marketplace
    if marketplace is not None:
        try:
            result = await _call(marketplace, ("create_listing",),
                                 user["id"], body.title, body.description,
                                 body.kind, body.ref_id, body.price_monthly)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        if isinstance(result, dict):
            return {"ok": True, "listing": result}
    lid = new_id()
    db.execute(
        "INSERT INTO marketplace_listings(id,seller_id,title,description,kind,"
        "ref_id,price_monthly,verified,stats,active,created_at)"
        " VALUES(?,?,?,?,?,?,?,?,?,?,?)",
        (lid, user["id"], body.title, body.description, body.kind, body.ref_id,
         0.0, 0, "{}", 1, now()),
    )
    return {"ok": True, "listing": _row_out(_get_listing(db, lid))}


@router.get("/listings/{listing_id}")
async def get_listing(listing_id: str,
                      user: Annotated[dict, Depends(get_current_user)],
                      db: Annotated[Database, Depends(get_db)]):
    return {"ok": True, "listing": _row_out(_get_listing(db, listing_id))}


@router.patch("/listings/{listing_id}")
async def patch_listing(listing_id: str, body: ListingPatch,
                        user: Annotated[dict, Depends(get_current_user)],
                        db: Annotated[Database, Depends(get_db)]):
    row = _get_listing(db, listing_id)
    if row["seller_id"] != user["id"]:
        raise HTTPException(403, "only the seller can edit a listing")
    sets, params = [], []
    if body.title is not None:
        sets.append("title=?"); params.append(body.title)
    if body.description is not None:
        sets.append("description=?"); params.append(body.description)
    if body.kind is not None:
        if body.kind not in KINDS:
            raise HTTPException(422, f"kind must be one of {KINDS}")
        sets.append("kind=?"); params.append(body.kind)
    if body.price_monthly is not None:
        sets.append("price_monthly=?"); params.append(0.0)   # beta: always 0
    if body.active is not None:
        sets.append("active=?"); params.append(1 if body.active else 0)
    if not sets:
        raise HTTPException(422, "nothing to update")
    params.append(listing_id)
    db.execute(f"UPDATE marketplace_listings SET {', '.join(sets)} WHERE id=?",
               params)
    return {"ok": True, "listing": _row_out(_get_listing(db, listing_id))}


@router.delete("/listings/{listing_id}")
async def delete_listing(listing_id: str,
                         user: Annotated[dict, Depends(get_current_user)],
                         db: Annotated[Database, Depends(get_db)]):
    row = _get_listing(db, listing_id)
    if row["seller_id"] != user["id"]:
        raise HTTPException(403, "only the seller can delete a listing")
    db.execute("UPDATE marketplace_listings SET active=0 WHERE id=?", (listing_id,))
    return {"ok": True, "deleted": listing_id}


# ---------------------------------------------------- subscribe / verify
@router.post("/listings/{listing_id}/subscribe")
async def subscribe(listing_id: str,
                    user: Annotated[dict, Depends(get_current_user)],
                    db: Annotated[Database, Depends(get_db)],
                    engines: Annotated[EngineHub, Depends(get_engines)]):
    _get_listing(db, listing_id)
    marketplace = engines.marketplace
    if marketplace is None:
        return _unavailable()
    result = await _call(marketplace, ("subscribe",), listing_id, user["id"])
    if result is _UNSET:
        result = await _call(marketplace, ("subscribe",), listing_id)
    if result is _UNSET:
        return _unavailable()
    out = result if isinstance(result, dict) else {"subscribed": bool(result)}
    return {"ok": True, **out}


@router.post("/listings/{listing_id}/unsubscribe")
async def unsubscribe(listing_id: str,
                      user: Annotated[dict, Depends(get_current_user)],
                      db: Annotated[Database, Depends(get_db)],
                      engines: Annotated[EngineHub, Depends(get_engines)]):
    _get_listing(db, listing_id)
    marketplace = engines.marketplace
    if marketplace is None:
        return _unavailable()
    result = await _call(marketplace, ("unsubscribe", "cancel"), listing_id, user["id"])
    if result is _UNSET:
        result = await _call(marketplace, ("unsubscribe", "cancel"), listing_id)
    if result is _UNSET:
        return _unavailable()
    out = result if isinstance(result, dict) else {"unsubscribed": bool(result)}
    return {"ok": True, **out}


@router.post("/listings/{listing_id}/verify")
async def verify(listing_id: str,
                 user: Annotated[dict, Depends(get_current_user)],
                 db: Annotated[Database, Depends(get_db)],
                 engines: Annotated[EngineHub, Depends(get_engines)]):
    """Compute the verified track record from analytics (win rate, sharpe, dd)."""
    _get_listing(db, listing_id)
    marketplace = engines.marketplace
    if marketplace is None:
        return _unavailable()
    result = await _call(marketplace, ("verify",), listing_id)
    if result is _UNSET:
        return _unavailable()
    out = result if isinstance(result, dict) else {"verified": bool(result)}
    fresh = db.one("SELECT * FROM marketplace_listings WHERE id=?", (listing_id,))
    return {"ok": True, "listing": _row_out(fresh) if fresh else None, **out}


# ------------------------------------------------------- leaderboard / subs
@router.get("/leaderboard")
async def leaderboard(user: Annotated[dict, Depends(get_current_user)],
                      db: Annotated[Database, Depends(get_db)],
                      engines: Annotated[EngineHub, Depends(get_engines)],
                      scope: str = "all"):
    """Risk-adjusted ranking (sharpe) — engine-computed, DB fallback."""
    marketplace = engines.marketplace
    if marketplace is not None:
        result = await _call(marketplace, ("leaderboard", "rank"), scope)
        if isinstance(result, (list, tuple)) and result:
            return {"ok": True, "scope": scope,
                    "entries": [dict(e) for e in result]}
        if isinstance(result, dict) and result:
            return {"ok": True, "scope": scope, **result}

    # fallback: rank active listings by stored stats.sharpe
    rows = db.query("SELECT * FROM marketplace_listings WHERE active=1")
    entries = []
    for r in rows:
        stats = Database.pj(r["stats"], {})
        if not stats:
            continue
        entries.append({
            "id": r["id"], "title": r["title"], "kind": r["kind"],
            "seller_id": r["seller_id"], "verified": bool(r["verified"]),
            "sharpe": stats.get("sharpe"), "sortino": stats.get("sortino"),
            "max_dd": stats.get("max_dd"), "roi": stats.get("roi"),
            "months": stats.get("months"),
            "profit_factor": stats.get("profit_factor"),
        })
    entries.sort(key=lambda e: (e.get("sharpe") is not None,
                                e.get("sharpe") or 0.0), reverse=True)
    return {"ok": True, "scope": scope, "entries": entries,
            "source": "fallback"}


@router.get("/subscriptions")
async def subscriptions(user: Annotated[dict, Depends(get_current_user)],
                        db: Annotated[Database, Depends(get_db)],
                        engines: Annotated[EngineHub, Depends(get_engines)]):
    marketplace = engines.marketplace
    if marketplace is not None:
        result = await _call(marketplace, ("subscriptions", "list_subscriptions"),
                             user["id"])
        if isinstance(result, list):
            return {"ok": True, "subscriptions": result, "total": len(result)}
    rows = db.query(
        "SELECT s.*, l.title AS listing_title, l.kind AS listing_kind "
        "FROM marketplace_subs s JOIN marketplace_listings l ON l.id=s.listing_id "
        "WHERE s.user_id=? ORDER BY s.created_at DESC", (user["id"],))
    out = []
    for r in rows:
        d = dict(r)
        out.append(d)
    return {"ok": True, "subscriptions": out, "total": len(out)}
