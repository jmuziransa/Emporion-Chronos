"""The practice API (Plan §54.3, §54.4, §37.5) — competitions and
prop-firm-sim challenges over HTTP: create (with validated rulesets),
enter (the account IS the rails), live standings with the displayed
tie-break, close-and-freeze with paper-marked winner certificates; firm
profiles, challenge start, gauges, and the verdict."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.db import get_db
from ..engines.practice import (ChallengeEngine, CompetitionEngine,
                                SHIPPED_PROFILES, TIE_BREAK, validate_ruleset)
from ..models.identity import User
from ..models.practice import Challenge, Competition, CompetitionEntry, FirmProfile
from .deps import get_current_user

router = APIRouter(prefix="/api/practice", tags=["practice"])


# -- competitions (§54.3) --------------------------------------------------------

class CompetitionCreate(BaseModel):
    name: str
    ruleset: dict
    ends_at: datetime


@router.post("/competitions", status_code=201)
def create_competition(body: CompetitionCreate,
                       user: User = Depends(get_current_user),
                       db: Session = Depends(get_db)) -> dict[str, Any]:
    """The rules ARE the entrants' rails — and they are validated before
    the competition opens: a rule the platform cannot enforce is
    rejected with its name, never quietly kept."""
    errors = validate_ruleset(body.ruleset)
    if errors:
        raise HTTPException(422, {"errors": errors})
    try:
        row = CompetitionEngine().create(db, user.id, body.name,
                                          body.ruleset, body.ends_at)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    return {"id": row.id, "name": row.name, "state": row.state,
            "ruleset": row.ruleset, "tie_break": TIE_BREAK}


@router.get("/competitions")
def list_competitions(user: User = Depends(get_current_user),
                      db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    rows = db.scalars(select(Competition).order_by(Competition.id.desc())).all()
    out = []
    for c in rows:
        entered = db.scalars(select(CompetitionEntry).where(
            CompetitionEntry.competition_id == c.id)).all()
        out.append({"id": c.id, "name": c.name, "state": c.state,
                    "ruleset": c.ruleset, "tie_break": TIE_BREAK,
                    "ends_at": c.ends_at.isoformat(),
                    "entrants": len(entered),
                    "standings": c.standings or []})
    return out


@router.post("/competitions/{competition_id}/enter", status_code=201)
def enter_competition(competition_id: int, user: User = Depends(get_current_user),
                      db: Session = Depends(get_db)) -> dict[str, Any]:
    """One click from the funnel: the entrant gets a paper account with
    the ruleset as its rails, the rules displayed before entry."""
    competition = db.get(Competition, competition_id)
    if competition is None:
        raise HTTPException(404, "competition not found")
    try:
        entry = CompetitionEngine().enter(db, competition, user.id)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    return {"entry_id": entry.id, "account_id": entry.account_id,
            "rules": competition.ruleset, "tie_break": TIE_BREAK}


@router.get("/competitions/{competition_id}/standings")
def standings(competition_id: int, user: User = Depends(get_current_user),
              db: Session = Depends(get_db)) -> dict[str, Any]:
    competition = db.get(Competition, competition_id)
    if competition is None:
        raise HTTPException(404, "competition not found")
    return {"competition_id": competition.id, "state": competition.state,
            "tie_break": TIE_BREAK,
            "standings": CompetitionEngine().standings(db, competition)}


@router.post("/competitions/{competition_id}/close")
def close_competition(competition_id: int, user: User = Depends(get_current_user),
                      db: Session = Depends(get_db)) -> dict[str, Any]:
    """Freeze at the window's end: the standings compute from the frozen
    accounts, winners publish paper-marked. Operator-only in production;
    the owner's session here."""
    competition = db.get(Competition, competition_id)
    if competition is None:
        raise HTTPException(404, "competition not found")
    if competition.created_by != user.id:
        raise HTTPException(403, "only the competition's creator can close it")
    return CompetitionEngine().close(db, competition)


# -- prop-firm-sim challenges (§54.4) ----------------------------------------------

@router.get("/profiles")
def list_profiles(user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    engine = ChallengeEngine()
    engine.ensure_shipped_profiles(db)
    rows = db.scalars(select(FirmProfile)
                      .order_by(FirmProfile.shipped.desc())).all()
    return [{"id": p.id, "name": p.name, "rules": p.rules, "shipped": p.shipped}
            for p in rows]


class ProfileCreate(BaseModel):
    name: str
    rules: dict


@router.post("/profiles", status_code=201)
def create_profile(body: ProfileCreate, user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)) -> dict[str, Any]:
    """Compose a firm profile — or pick a shipped one. The rule
    vocabulary is the same computable set competitions validate."""
    errors = validate_ruleset({
        k: v for k, v in body.rules.items()
        if k in ("starting_balance", "daily_loss_pct", "max_drawdown_pct")})
    if errors:
        raise HTTPException(422, {"errors": errors})
    row = FirmProfile(name=body.name, rules=body.rules, created_by=user.id)
    db.add(row)
    db.commit()
    return {"id": row.id, "name": row.name, "rules": row.rules}


class ChallengeStart(BaseModel):
    profile_id: int
    starting_balance: float | None = None


@router.post("/challenges", status_code=201)
def start_challenge(body: ChallengeStart, user: User = Depends(get_current_user),
                    db: Session = Depends(get_db)) -> dict[str, Any]:
    profile = db.get(FirmProfile, body.profile_id)
    if profile is None:
        raise HTTPException(404, "profile not found")
    challenge = ChallengeEngine().start(db, user.id, profile, body.starting_balance)
    return {"id": challenge.id, "account_id": challenge.account_id,
            "state": challenge.state, "rules": challenge.rules}


@router.get("/challenges")
def list_challenges(user: User = Depends(get_current_user),
                    db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    rows = db.scalars(select(Challenge).where(
        Challenge.user_id == user.id).order_by(Challenge.id.desc())).all()
    return [{"id": c.id, "state": c.state, "rules": c.rules,
             "gauges": c.gauges, "verdict_reason": c.verdict_reason,
             "account_id": c.account_id} for c in rows]


@router.get("/challenges/{challenge_id}")
def challenge_state(challenge_id: int, user: User = Depends(get_current_user),
                    db: Session = Depends(get_db)) -> dict[str, Any]:
    """The tracker: gauges computed from the account's own fills, labeled
    simulated, with the verdict at the profile's own criteria."""
    challenge = db.get(Challenge, challenge_id)
    if challenge is None or challenge.user_id != user.id:
        raise HTTPException(404, "challenge not found")
    gauges = ChallengeEngine().gauges(db, challenge)
    return {"id": challenge.id, "state": challenge.state,
            "gauges": gauges, "verdict_reason": challenge.verdict_reason}


@router.post("/challenges/{challenge_id}/evaluate")
def evaluate_challenge(challenge_id: int, user: User = Depends(get_current_user),
                       db: Session = Depends(get_db)) -> dict[str, Any]:
    """Pass or fail at the profile's own criteria, with the full record
    reviewable — a passed sim challenge is a practice certificate, not a
    claim about the real firm (§54.4)."""
    challenge = db.get(Challenge, challenge_id)
    if challenge is None or challenge.user_id != user.id:
        raise HTTPException(404, "challenge not found")
    return ChallengeEngine().evaluate(db, challenge)
