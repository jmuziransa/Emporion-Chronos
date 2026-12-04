"""Trade journal — entry CRUD + sync from the deals mirror.

``sync_from_deals`` walks closed trades in the ``deals`` table (an entry deal
+ exit deal sharing a ``position_id``) and upserts them into
``journal_entries`` with pnl, entry/exit prices, size, R-multiple and (best
effort, via the data engine through the hub) MFE/MAE candle excursions.

R-multiple = pnl / risk where risk = |entry - SL| when the stop is derivable
from the mirrored position row, else |pnl| * 0.5 fallback.
"""
from __future__ import annotations

from datetime import datetime, timezone

from ...database import Database, new_id, now


# ------------------------------------------------------------ excursions
def compute_mfe_mae(candles: list[dict], side: str, entry_price: float) -> dict:
    """Max favorable / adverse excursion (price units) from a candle window.

    ``mfe`` is the best excursion in the trade's direction, ``mae`` the worst
    against it — both as positive distances from the entry price.
    """
    if not candles:
        return {"mfe": None, "mae": None}
    try:
        entry = float(entry_price)
    except (TypeError, ValueError):
        return {"mfe": None, "mae": None}
    highs, lows = [], []
    for c in candles:
        try:
            highs.append(float(c["high"]))
            lows.append(float(c["low"]))
        except (KeyError, TypeError, ValueError):
            continue
    if not highs:
        return {"mfe": None, "mae": None}
    if str(side).lower() in ("sell", "short"):
        mfe = entry - min(lows)
        mae = max(highs) - entry
    else:  # buy / long
        mfe = max(highs) - entry
        mae = entry - min(lows)
    return {"mfe": round(max(mfe, 0.0), 5), "mae": round(max(mae, 0.0), 5)}


def _candles_between(hub, symbol: str, opened_at: str | None,
                     closed_at: str | None) -> list[dict]:
    """Candles covering the trade window via the data engine (never raises)."""
    if hub is None:
        return []
    data = getattr(hub, "data", None)
    if data is None or not hasattr(data, "latest"):
        return []
    try:
        candles = data.latest(symbol, "1h", 500) or []
    except Exception:  # noqa: BLE001 — analytics never depends on data health
        return []
    lo = str(opened_at or "")[:19]
    hi = str(closed_at or "")[:19]
    if lo:
        candles = [c for c in candles if str(c.get("ts", ""))[:19] >= lo]
    if hi:
        candles = [c for c in candles if str(c.get("ts", ""))[:19] <= hi]
    return candles


# ------------------------------------------------------------ CRUD
def create_entry(db: Database, user_id: str, entry: dict) -> dict:
    """Insert a manual journal entry."""
    entry_id = new_id()
    db.execute(
        "INSERT INTO journal_entries(id,user_id,account_id,deal_ref,symbol,side,"
        "opened_at,closed_at,entry_price,exit_price,size,pnl,r_multiple,mfe,mae,"
        "tags,notes,source,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (entry_id, user_id, entry.get("account_id"), entry.get("deal_ref"),
         str(entry.get("symbol") or ""), str(entry.get("side") or "buy"),
         entry.get("opened_at"), entry.get("closed_at"),
         entry.get("entry_price"), entry.get("exit_price"), entry.get("size"),
         entry.get("pnl"), entry.get("r_multiple"), entry.get("mfe"),
         entry.get("mae"),
         db.j(entry.get("tags") or []), entry.get("notes"),
         str(entry.get("source") or "manual"), now()))
    row = db.one("SELECT * FROM journal_entries WHERE id=?", (entry_id,))
    return row_to_dict(row)


def row_to_dict(r) -> dict:
    return {
        "id": r["id"], "user_id": r["user_id"], "account_id": r["account_id"],
        "deal_ref": r["deal_ref"], "symbol": r["symbol"], "side": r["side"],
        "opened_at": r["opened_at"], "closed_at": r["closed_at"],
        "entry_price": r["entry_price"], "exit_price": r["exit_price"],
        "size": r["size"], "pnl": r["pnl"], "r_multiple": r["r_multiple"],
        "mfe": r["mfe"], "mae": r["mae"],
        "tags": Database.pj(r["tags"], []), "notes": r["notes"],
        "source": r["source"], "created_at": r["created_at"],
    }


def get_entry(db: Database, entry_id: str) -> dict | None:
    row = db.one("SELECT * FROM journal_entries WHERE id=?", (entry_id,))
    return row_to_dict(row) if row else None


def list_entries(db: Database, user_id: str | None = None,
                 symbol: str | None = None, tags: list[str] | None = None,
                 limit: int = 200) -> list[dict]:
    """Journal entries (newest first) with optional filters."""
    sql = "SELECT * FROM journal_entries WHERE 1=1"
    params: list = []
    if user_id:
        sql += " AND user_id=?"
        params.append(user_id)
    if symbol:
        sql += " AND symbol=?"
        params.append(symbol.upper())
    rows = db.query(sql + " ORDER BY created_at DESC, id DESC LIMIT ?",
                    params + [max(1, int(limit))])
    out = [row_to_dict(r) for r in rows]
    if tags:
        wanted = {str(t).lower() for t in tags}
        out = [e for e in out
               if wanted & {str(t).lower() for t in (e["tags"] or [])}]
    return out


def update_entry(db: Database, entry_id: str, notes: str | None = None,
                 tags: list[str] | None = None) -> dict | None:
    """Update an entry's notes and/or tags."""
    row = db.one("SELECT * FROM journal_entries WHERE id=?", (entry_id,))
    if row is None:
        return None
    if notes is not None:
        db.execute("UPDATE journal_entries SET notes=? WHERE id=?",
                   (str(notes), entry_id))
    if tags is not None:
        db.execute("UPDATE journal_entries SET tags=? WHERE id=?",
                   (db.j([str(t) for t in tags]), entry_id))
    return get_entry(db, entry_id)


def delete_entry(db: Database, entry_id: str) -> bool:
    cur = db.execute("DELETE FROM journal_entries WHERE id=?", (entry_id,))
    return bool(cur.rowcount) if cur.rowcount is not None else False


# ------------------------------------------------------------ sync
def sync_from_deals(db: Database, hub=None, user_id: str | None = None) -> dict:
    """Build journal entries from closed trades in the deals mirror.

    Idempotent: an exit deal already journaled (``deal_ref`` match) is
    skipped, so syncing repeatedly only picks up new closes.
    """
    params: list = []
    sql = "SELECT * FROM deals WHERE kind='exit'"
    if user_id:
        sql += " AND user_id=?"
        params.append(user_id)
    exits = db.query(sql + " ORDER BY ts ASC", params)
    existing = {r["deal_ref"] for r in db.query(
        "SELECT deal_ref FROM journal_entries WHERE source='deal' "
        "AND deal_ref IS NOT NULL")}
    created = skipped = 0
    for deal in exits:
        if deal["id"] in existing:
            skipped += 1
            continue
        entry_deal = None
        position = None
        if deal["position_id"]:
            entry_deal = db.one(
                "SELECT * FROM deals WHERE position_id=? AND kind='entry' "
                "ORDER BY ts ASC LIMIT 1", (deal["position_id"],))
            position = db.one("SELECT * FROM positions WHERE id=?",
                              (deal["position_id"],))
        entry_price = (entry_deal["price"] if entry_deal else
                       position["open_price"] if position else deal["price"])
        opened_at = (entry_deal["ts"] if entry_deal else
                     position["opened_at"] if position else deal["ts"])
        # journal "side" is the trade direction: the entry deal's side (a
        # closed long has a *sell* exit deal — that is not the trade side)
        side = (entry_deal["side"] if entry_deal else
                position["side"] if position else deal["side"])
        exit_price = deal["price"]
        closed_at = deal["ts"]
        pnl = float(deal["profit"] or 0.0) - float(deal["commission"] or 0.0) \
            - float(deal["swap"] or 0.0)

        sl = position["sl"] if position else None
        if sl is not None:
            risk = abs(float(entry_price) - float(sl))
        else:
            risk = abs(pnl) * 0.5
        r_multiple = round(pnl / risk, 3) if risk > 1e-12 else None

        candles = _candles_between(hub, deal["symbol"], opened_at, closed_at)
        exc = compute_mfe_mae(candles, side, entry_price) \
            if candles else {"mfe": None, "mae": None}

        db.execute(
            "INSERT INTO journal_entries(id,user_id,account_id,deal_ref,symbol,"
            "side,opened_at,closed_at,entry_price,exit_price,size,pnl,r_multiple,"
            "mfe,mae,tags,notes,source,created_at) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (new_id(), deal["user_id"], deal["account_id"], deal["id"],
             deal["symbol"], side, opened_at, closed_at, entry_price,
             exit_price, deal["volume"], round(pnl, 2), r_multiple,
             exc["mfe"], exc["mae"], "[]", None, "deal", now()))
        created += 1
    return {"created": created, "skipped_existing": skipped,
            "scanned": len(exits)}
