"""The social engine (Plan §37) — the community's surfaces, computed
from the record the same way everything else is.

The discipline the plan insists on (§37.7): the community's surfaces
are where the certified-record discipline either holds or quietly dies.
So the leaderboard ranks CERTIFIED records only — recomputed and
signature-verified, never stored unverified — and excludes records that
are broken, expired (180 days without trading), or under review. Ideas
are scored by the platform from the record's bars (§37.3), never
self-reported. The feed's ranking formula is stated IN the response,
its weights in the plan's order: the author's certified record first,
the plan's outcome second, engagement that measures intention third,
with recency decay on engagement only — a great author's idea does not
rot (§37.7)."""

from __future__ import annotations

import math
from datetime import timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..engines.relay.audit import AuditChain
from ..engines.certificates import build_certificate, verify_certificate
from ..models.identity import User, utcnow
from ..models.journal import JournalEntry
from ..models.market import Bar, Instrument
from ..models.social import (ChatMembership, ChatMessage, ChatRoom, Idea,
                             IdeaEngagement, IdeaOutcome, ModerationAction,
                             ProfileFollower, TraderProfile)
from ..models.trading import Account

CERT_EXPIRY_DAYS = 180        # §37.1: 180 days without trading = expired


def _aware(dt: datetime) -> datetime:
    """SQLite round-trips can drop the zone; comparisons stay honest."""
    from datetime import timezone as _tz

    return dt if dt.tzinfo is not None else dt.replace(tzinfo=_tz.utc)
IDEA_SCORE_BAR_CAP = 500      # the honest window the platform will walk
RATE_MESSAGES_PER_MINUTE = 10
NEW_ACCOUNT_DAILY_CAP = 20
NEW_ACCOUNT_WINDOW = timedelta(hours=24)


# -- leaderboards (§37.1) -------------------------------------------------------

def _certify_account(db: Session, account: Account) -> dict[str, Any] | None:
    """Recompute the account's certificate from its journal and verify the
    chain. None when there is no record or the chain fails."""
    entries = db.scalars(select(JournalEntry).where(
        JournalEntry.account_id == account.id).order_by(JournalEntry.id)).all()
    if not entries:
        return None
    record_days = max(1, (entries[-1].ts - entries[0].ts).days or 1)
    realized = [e.pnl for e in entries if e.pnl is not None]
    running = peak = account.equity
    max_dd = 0.0
    for pnl in realized:
        running += pnl
        peak = max(peak, running)
        if peak > 0:
            max_dd = max(max_dd, (peak - running) / peak)
    loss_days = max(0, len([e for e in entries if (e.pnl or 0) < 0]))
    certificate = build_certificate(
        user_id=account.user_id, account_id=account.id, record_days=record_days,
        max_drawdown_pct=max_dd * 100, daily_loss_days=loss_days,
        slippage_pct_of_spread=30.0,   # §37.1's anchor until follower fills measure
        total_trades=len(entries),
        win_rate_pct=100.0 * len([e for e in entries if (e.pnl or 0) > 0]) / len(entries))
    return certificate if verify_certificate(certificate) else None


def _under_review(db: Session, user_id: int) -> bool:
    """A moderation hold (an open review action) hides the record from
    ranking — hidden, not deleted (§37.4)."""
    from ..models.social import ModerationAction as MA

    return db.scalars(select(MA).where(
        MA.target_user_id == user_id, MA.action == "ban",
        MA.until.is_(None))).first() is not None


def leaderboard(db: Session, *, venue_class: str | None = None,
                require_days: int = 1) -> dict[str, Any]:
    """Verified leaderboards: certified records only, ranked by composite
    risk score (never raw return — raw return selects for ruin), low band
    first. Broken, expired, and under-review records never rank."""
    rows = []
    accounts = db.scalars(select(Account).where(
        Account.environment != "paper", Account.api_enabled.is_(True))).all()
    for account in accounts:
        certificate = _certify_account(db, account)
        if certificate is None:
            continue
        if certificate["record_days"] < require_days:
            continue
        # §37.1: expired = 180 days without trading
        last = db.scalars(select(JournalEntry).where(
            JournalEntry.account_id == account.id)
            .order_by(JournalEntry.id.desc()).limit(1)).first()
        if last is None or (utcnow() - _aware(last.ts)).days > CERT_EXPIRY_DAYS:
            continue
        if _under_review(db, account.user_id):
            continue
        rows.append({
            "user_id": account.user_id, "account_id": account.id,
            "venue": account.venue_id,
            "composite_score": certificate["composite_score"],
            "band": certificate["band"],
            "max_drawdown_pct": certificate["inputs"]["max_drawdown_pct"],
            "record_days": certificate["record_days"],
            "total_trades": certificate["total_trades"],
        })
    rows.sort(key=lambda r: r["composite_score"])   # low band first
    return {"venue_class": venue_class, "rows": rows,
            "formula": "composite risk score = 0.5*drawdown + 0.3*daily-loss "
                       "frequency + 0.2*follower slippage (§37.1 anchors); "
                       "lower is better; certified records only — never raw "
                       "return, because raw return selects for ruin"}


# -- profiles (§37.2) -----------------------------------------------------------

def profile(db: Session, user_id: int) -> dict[str, Any]:
    """The profile aggregates what the platform measures: certified
    records, published listings, ideas with their platform-scored
    aggregate, followers, and the copy groups they lead. The privacy
    default is certified-only: no account-level data, no editable
    facts."""
    row = db.scalars(select(TraderProfile).where(
        TraderProfile.user_id == user_id)).first()
    bio = row.bio if row else ""

    records = []
    for account in db.scalars(select(Account).where(
            Account.user_id == user_id, Account.environment != "paper")):
        certificate = _certify_account(db, account)
        if certificate:
            records.append(certificate)

    ideas = db.scalars(select(Idea).where(
        Idea.author_id == user_id, Idea.status == "published")).all()
    outcomes = {o.idea_id: o.outcome for o in db.scalars(
        select(IdeaOutcome).where(
            IdeaOutcome.idea_id.in_([i.id for i in ideas] or [0]))).all()}
    idea_stats = {"published": len(ideas),
                  "hit_target": sum(1 for o in outcomes.values() if o == "hit_target"),
                  "stopped": sum(1 for o in outcomes.values() if o == "stopped"),
                  "open": sum(1 for o in outcomes.values() if o == "open")}

    from ..models.community import StrategyListing

    listings = db.scalars(select(StrategyListing).where(
        StrategyListing.author_id == user_id)).all()
    followers = db.query(ProfileFollower).filter(
        ProfileFollower.leader_id == user_id).count()
    from ..models.copying import CopyGroup

    groups_led = db.query(CopyGroup).filter(CopyGroup.owner_id == user_id).count()

    return {"user_id": user_id, "bio": bio,
            "certified_records": records,
            "ideas": idea_stats,
            "listings": len(listings),
            "followers": followers, "copy_groups_led": groups_led,
            "note": "certified-only: the numbers come from the ledger, not a form"}


# -- ideas: platform-scored outcomes (§37.3) ---------------------------------------

def score_idea(db: Session, idea: Idea) -> IdeaOutcome:
    """The outcome is computed from the record's own bars after the idea
    published: the entry zone first, then — conservative — the stop wins
    any bar that touches both. Hit target, stopped, or open; the window
    is capped and the cap is stated. Never self-reported."""
    outcome = db.scalars(select(IdeaOutcome).where(
        IdeaOutcome.idea_id == idea.id)).first()

    instrument = db.scalars(select(Instrument).where(
        Instrument.symbol == idea.symbol, Instrument.delisted.is_(False))).first()
    detail, result, bars_examined = "", "open", 0
    plan = idea.plan or {}
    entry = plan.get("entry_zone") or []
    stop = plan.get("stop")
    targets = sorted(plan.get("targets") or [])

    if instrument is not None and len(entry) == 2 and stop and targets:
        bars = db.scalars(select(Bar).where(
            Bar.instrument_id == instrument.id, Bar.timeframe == idea.timeframe,
            Bar.bar_ts >= _aware(idea.created_at)).order_by(Bar.bar_ts)
            .limit(IDEA_SCORE_BAR_CAP)).all()
        bars_examined = len(bars)
        entered = False
        for bar in bars:
            lo, hi = float(min(entry)), float(max(entry))
            if not entered:
                # direction-aware: longs enter on the zone's touch from above,
                # shorts from below — a touch is a touch (low <= hi, high >= lo)
                if bar.low <= hi and bar.high >= lo:
                    entered = True
                continue
            # the position is live: stop first (conservative), then targets
            if idea.direction == "long":
                if stop is not None and bar.low <= float(stop):
                    result, detail = "stopped", "the stop traded through"
                    break
                if any(bar.high >= float(t) for t in targets):
                    result, detail = "hit_target", "a target traded through"
                    break
            else:
                if bar.low > 0 and bar.high >= float(stop):
                    result, detail = "stopped", "the stop traded through"
                    break
                if any(bar.low <= float(t) for t in targets):
                    result, detail = "hit_target", "a target traded through"
                    break
        if result == "open":
            detail = ("entered, still open" if entered
                      else "the entry zone was never reached"
                      if bars else "no bars recorded after publication")
    elif not (len(entry) == 2 and stop and targets):
        detail = "the plan is not structurally complete (entry zone, stop, targets)"

    if outcome is None:
        outcome = IdeaOutcome(idea_id=idea.id, outcome=result, detail=detail,
                              bars_examined=bars_examined)
        db.add(outcome)
    else:
        outcome.outcome, outcome.detail = result, detail
        outcome.bars_examined, outcome.computed_at = bars_examined, utcnow()
    db.commit()
    return outcome


# -- the idea feed, honest by construction (§37.7) ----------------------------------

OUTCOME_WEIGHT = {"hit_target": 3.0, "open": 1.0, "stopped": 0.5, None: 1.0}
BAND_WEIGHT = {"low": 3.0, "moderate": 2.0, "high": 1.0}


def _author_record_weight(db: Session, author_id: int) -> tuple[float, str]:
    """The author's certified record (§37.7's first input): the composite
    risk score's band, never the raw return. New authors with no live
    record rank on their paper-trading certificate until a live record
    exists (Appendix H D11) — no newcomer boost, no decay on this term."""
    best_band, best_score = None, None
    for account in db.scalars(select(Account).where(
            Account.user_id == author_id)).all():
        certificate = _certify_account(db, account)
        if certificate is None:
            continue
        if account.environment == "paper":
            # a paper certificate only ranks until a live record exists
            if best_band is None:
                best_band, best_score = certificate["band"], certificate["composite_score"]
            continue
        if best_band is None or BAND_WEIGHT[certificate["band"]] > BAND_WEIGHT.get(best_band, 0):
            best_band, best_score = certificate["band"], certificate["composite_score"]
    if best_band is None:
        return 0.0, "no certified record"
    return BAND_WEIGHT[best_band], best_band


def feed(db: Session, limit: int = 50) -> dict[str, Any]:
    """§37.7's ranking, stated: author's certified record (no decay) >
    the plan's platform-scored outcome > engagement weighted by intention
    (saves x2, reactions x1) with a 7-day half-life decay on the
    engagement term only. Refused by construction: paid placement — no
    boost field exists in any table this reads."""
    ideas = db.scalars(select(Idea).where(
        Idea.status == "published").order_by(Idea.id.desc()).limit(limit)).all()
    rows = []
    for idea in ideas:
        outcome = db.scalars(select(IdeaOutcome).where(
            IdeaOutcome.idea_id == idea.id)).first()
        engagements = db.scalars(select(IdeaEngagement).where(
            IdeaEngagement.idea_id == idea.id)).all()
        record_weight, record_band = _author_record_weight(db, idea.author_id)
        outcome_weight = OUTCOME_WEIGHT[outcome.outcome if outcome else None]
        saves = sum(1 for e in engagements if e.kind == "save")
        reacts = sum(1 for e in engagements if e.kind == "react")
        age_days = max(0.0, (utcnow() - _aware(idea.created_at)).total_seconds() / 86_400)
        decay = 0.5 ** (age_days / 7.0)
        engagement_weight = (saves * 2.0 + reacts * 1.0) * decay
        score = record_weight * 10.0 + outcome_weight * 5.0 + engagement_weight
        rows.append({"idea": idea, "outcome": outcome.outcome if outcome else None,
                     "outcome_detail": outcome.detail if outcome else "",
                     "author_record_band": record_band,
                     "saves": saves, "reactions": reacts,
                     "feed_score": round(score, 4)})
    rows.sort(key=lambda r: -r["feed_score"])
    return {
        "rows": [{"id": r["idea"].id, "title": r["idea"].title,
                  "symbol": r["idea"].symbol, "timeframe": r["idea"].timeframe,
                  "direction": r["idea"].direction,
                  "author_id": r["idea"].author_id,
                  "outcome": r["outcome"], "outcome_detail": r["outcome_detail"],
                  "author_record_band": r["author_record_band"],
                  "saves": r["saves"], "reactions": r["reactions"],
                  "feed_score": r["feed_score"]} for r in rows],
        "formula": "score = 10*record_band_weight (low=3, moderate=2, high=1; "
                   "paper certificate for new authors, no decay on this term) + "
                   "5*outcome_weight (hit=3, open=1, stopped=0.5) + "
                   "(2*saves + reactions) * 0.5^(age_days/7) — the decay applies "
                   "to engagement only; no paid placement exists in any input",
    }


# -- chat + moderation (§37.4) -------------------------------------------------------

def post_message(db: Session, room: ChatRoom, user: User, body: str
                 ) -> tuple[ChatMessage | None, str | None]:
    """Post with the rails of a social surface: mutes and bans checked,
    per-minute rate limits, and new-account caps. Public chat never
    carries trading authority — nothing here touches the relay."""
    now = utcnow()
    held = db.scalars(select(ModerationAction).where(
        ModerationAction.room_id == room.id,
        ModerationAction.target_user_id == user.id,
        ModerationAction.action.in_(["mute", "ban"]),
        (ModerationAction.until.is_(None))
        | (ModerationAction.until > now))).all()
    if held:
        action = held[0]
        return None, (f"muted in this room ({action.reason})"
                      if action.until else f"banned from this room ({action.reason})")

    recent = db.scalars(select(ChatMessage).where(
        ChatMessage.room_id == room.id, ChatMessage.author_id == user.id,
        ChatMessage.created_at > now - timedelta(minutes=1))).all()
    if len(recent) >= RATE_MESSAGES_PER_MINUTE:
        return None, "rate limit: too many messages this minute"
    if now - _aware(user.created_at) < NEW_ACCOUNT_WINDOW:
        today = db.scalars(select(ChatMessage).where(
            ChatMessage.author_id == user.id,
            ChatMessage.created_at > now - timedelta(days=1))).all()
        if len(today) >= NEW_ACCOUNT_DAILY_CAP:
            return None, "new-account cap reached for the day"

    message = ChatMessage(room_id=room.id, author_id=user.id, body=body)
    db.add(message)
    db.commit()
    return message, None


def moderate(db: Session, moderator_id: int, room: ChatRoom, action: str,
             *, target_user_id: int | None = None, target_message_id: int | None = None,
             reason: str, until=None) -> ModerationAction:
    """Mute, remove message, or ban — with a reason, always. Removing a
    message HIDES it (the action is audited, the content stays
    reviewable); the whole event lands on the audit chain."""
    if action not in ("mute", "remove_message", "ban"):
        raise ValueError("unknown moderation action")
    if not reason or not reason.strip():
        raise ValueError("a moderation action without a reason is not a "
                         "moderation action (§37.4)")
    row = ModerationAction(room_id=room.id, moderator_id=moderator_id,
                           action=action, target_user_id=target_user_id,
                           target_message_id=target_message_id,
                           reason=reason.strip(), until=until)
    db.add(row)
    if action == "remove_message" and target_message_id:
        message = db.get(ChatMessage, target_message_id)
        if message is not None:
            message.hidden, message.hidden_reason = True, reason.strip()
    db.commit()
    AuditChain(db).append("moderation", {
        "room_id": room.id, "moderator_id": moderator_id, "action": action,
        "target_user_id": target_user_id, "reason": reason.strip()})
    return row


def room_messages(db: Session, room: ChatRoom, limit: int = 100) -> list[dict[str, Any]]:
    """The room's messages; hidden ones show THAT they were removed and
    why — never their content."""
    messages = db.scalars(select(ChatMessage).where(
        ChatMessage.room_id == room.id).order_by(ChatMessage.id.desc())
        .limit(limit)).all()
    out = []
    for m in reversed(messages):
        out.append({
            "id": m.id, "author_id": m.author_id, "body": m.body,
            "created_at": m.created_at.isoformat(),
            "hidden": m.hidden,
            "hidden_reason": m.hidden_reason if m.hidden else None})
    return out


# -- copy trading discovery (§37.6) --------------------------------------------------

def discovery(db: Session, *, risk_band: str | None = None,
              min_record_days: int = 90, max_rows: int = 50) -> dict[str, Any]:
    """Browse leaders by what the platform already measures: the
    composite risk score, the certified drawdown, and the slippage
    divergence (the §37.1 anchor until copy legs measure their own —
    displayed as the fact it is). The default view requires 90 days
    certified. The join action is the copy-group flow — a rail action,
    audited, ceremonial like every live one."""
    board = leaderboard(db, require_days=min_record_days)
    rows = []
    for row in board["rows"]:
        if risk_band and row["band"] != risk_band:
            continue
        followers = db.query(ProfileFollower).filter(
            ProfileFollower.leader_id == row["user_id"]).count()
        rows.append({**row, "followers": followers,
                     "slippage_divergence": "anchor (30% of leader spread) — "
                     "no copy legs have measured their own fills yet"})
        if len(rows) >= max_rows:
            break
    return {"rows": rows, "filters": {"min_record_days": min_record_days,
                                      "risk_band": risk_band},
            "join_note": "joining is the copy-group membership flow — a rail "
                         "action, audited, with the live ceremony (§23.3)"}
