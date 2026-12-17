"""The practice layer (Plan §54.2–54.4, §37.5): competitions whose rulesets
ARE the entrants' rails (unverifiable rules rejected at creation), the
freeze + tie-break + paper-marked winner certificates, and prop-firm-sim
challenges with gauges computed from fills and verdicts at the profile's
own criteria."""

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app.engines.practice import ChallengeEngine, CompetitionEngine, validate_ruleset
from app.main import app
from app.models.practice import Challenge, Competition, FirmProfile
from app.models.trading import Account, Order, Venue


@pytest.fixture()
def client(db, user):
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def auth(client, db, user):
    resp = client.post("/api/auth/login", json={"email": user.email, "password": "password123"})
    return {"Authorization": f"Bearer {resp.json()['token']}"}


@pytest.fixture()
def paper(db):
    venue = Venue(slug="paper", name="Paper", kind="paper", auth_model="none",
                  paper_default=True)
    db.add(venue)
    db.commit()
    return venue


def _seed_price(hot, price, ts=1_700_000_000_000):
    from app.data import make_tick

    hot.push_tick("EURUSD", make_tick("EURUSD", ts, bid=price - 0.00005,
                                      ask=price + 0.00005).to_dict())


def _trade(db, account, side, qty, price):
    """One fill on the account through the real rails and venue."""
    from app.engines.relay.relay import build_intent
    from app.runtime import get_runtime

    relay = get_runtime().relay(db)
    return relay.submit(build_intent(
        account_id=account.id, instrument="EURUSD", side=side, type="market",
        quantity=qty, surface="ticket"))


def _round_trip(db, hot, account, buy_qty, buy_price, sell_price):
    from app.core.hotstore import get_hotstore

    _seed_price(hot, buy_price, 1_700_000_000_000)
    assert _trade(db, account, "buy", buy_qty, buy_price).ok
    _seed_price(get_hotstore(), sell_price, 1_700_000_000_000 + 60_000)
    assert _trade(db, account, "sell", buy_qty, sell_price).ok
    db.commit()


# -- ruleset validation (§54.3) --------------------------------------------------

def test_ruleset_rejects_unverifiable_rules():
    """A rule the platform cannot enforce is rejected with its name —
    never quietly kept for a serious competition."""
    errors = validate_ruleset({"starting_balance": 10_000,
                               "minimum_hold_days": 30})
    assert any("minimum_hold_days" in e and "unverifiable" in e for e in errors)
    assert validate_ruleset({"starting_balance": 10_000, "daily_loss_pct": 5,
                             "max_drawdown_pct": 8, "allowed_instruments": []}) == []


def test_competition_api_rejects_unverifiable(client, auth, db, paper):
    resp = client.post("/api/practice/competitions", headers=auth, json={
        "name": "bad", "ends_at": "2027-01-31T00:00:00Z",
        "ruleset": {"starting_balance": 10_000, "minimum_hold_days": 30}})
    assert resp.status_code == 422
    assert any("minimum_hold_days" in e["errors"][0] or "minimum_hold_days" in str(e)
               for e in [resp.json()["detail"]])


# -- entry: the account IS the rules (§54.2) ---------------------------------------

def test_entry_provisions_the_ruleset_as_rails(client, auth, db, user, paper):
    from app.models.identity import utcnow

    competition = CompetitionEngine().create(
        db, user.id, "weekly-1",
        {"starting_balance": 10_000, "daily_loss_pct": 5, "max_drawdown_pct": 8,
         "allowed_instruments": ["EURUSD"]}, utcnow() + timedelta(days=7))

    resp = client.post(f"/api/practice/competitions/{competition.id}/enter",
                       headers=auth)
    assert resp.status_code == 201, resp.text
    account = db.get(Account, resp.json()["account_id"])
    assert account.environment == "paper"
    assert account.balance == 10_000
    assert account.rails["daily_loss_limit"] == pytest.approx(0.05)
    assert account.rails["allowlist"] == ["EURUSD"]
    # the tie-break rides the ruleset, displayed before entry — never a surprise
    assert "tie_break" in resp.json()["rules"]


def test_entry_cap_and_window_enforced(client, auth, db, user, paper):
    from app.models.identity import utcnow
    from app.models.identity import User

    competition = CompetitionEngine().create(
        db, user.id, "capped",
        {"starting_balance": 10_000, "entry_cap": 1}, utcnow() + timedelta(days=1))
    assert client.post(f"/api/practice/competitions/{competition.id}/enter",
                       headers=auth).status_code == 201
    resp = client.post(f"/api/practice/competitions/{competition.id}/enter",
                       headers=auth)
    assert resp.status_code == 422 and "cap" in resp.json()["detail"]

    expired = CompetitionEngine().create(
        db, user.id, "expired", {"starting_balance": 10_000},
        utcnow() - timedelta(days=1))
    resp = client.post(f"/api/practice/competitions/{expired.id}/enter", headers=auth)
    assert resp.status_code == 422 and "window" in resp.json()["detail"]


# -- standings, freeze, tie-break, paper-marked certificates ------------------------

def test_standings_freeze_and_paper_marked_certificate(client, auth, db, user, paper, hot):
    """Two entrants trade a different week: standings order by equity, the
    close freezes them, and the winner's summary is a certificate marked
    simulated — signed like a live one, honest about being paper."""
    from app.models.identity import utcnow

    engine = CompetitionEngine()
    competition = engine.create(
        db, user.id, "weekly-2",
        {"starting_balance": 10_000, "daily_loss_pct": 5}, utcnow() + timedelta(days=1))

    winner_entry = engine.enter(db, competition, user.id)
    winner = db.get(Account, winner_entry.account_id)
    _round_trip(db, hot, winner, buy_qty=1.0, buy_price=1.0800, sell_price=1.0900)
    # equity = 10_000 + (1.09-1.08) * 100_000 = +1_000 (1 lot, 100k contract)

    loser_entry = engine.enter(db, competition, user.id)
    loser = db.get(Account, loser_entry.account_id)
    _round_trip(db, hot, loser, buy_qty=1.0, buy_price=1.0800, sell_price=1.0750)

    live = client.get(f"/api/practice/competitions/{competition.id}/standings",
                      headers=auth).json()
    assert live["standings"][0]["equity"] > live["standings"][1]["equity"]
    # the paper venue fills mid-worse-by-slippage (§54.2's conservatism):
    # 1.0800+slip buy, 1.0900-slip sell -> 990, not the naive 1_000
    assert live["standings"][0]["equity"] == pytest.approx(10_990, abs=10)
    assert live["tie_break"].startswith("highest equity")

    resp = client.post(f"/api/practice/competitions/{competition.id}/close", headers=auth)
    assert resp.status_code == 200
    closed = resp.json()
    frozen = closed["standings"][0]
    assert frozen["equity"] == pytest.approx(10_990, abs=10)

    cert = closed["winner_certificates"][0]
    assert cert["truth_label"] == "simulated"          # paper-marked, §54.3
    assert "competition win" in cert["note"]
    from app.engines.certificates import verify_certificate
    assert verify_certificate(cert) is True

    # the archive stays browsable with the frozen standings
    db.refresh(competition)
    assert competition.state == "closed" and competition.standings[0]["equity"] > 0


# -- prop-firm-sim challenges (§54.4) --------------------------------------------------

@pytest.fixture()
def profiles(db):
    ChallengeEngine().ensure_shipped_profiles(db)
    return db.query(FirmProfile).filter_by(shipped=True).all()


def test_shipped_profiles_listed(client, auth, db, profiles):
    rows = client.get("/api/practice/profiles", headers=auth).json()
    names = [r["name"] for r in rows]
    assert "Standard 50K" in names and "Swift 25K" in names
    standard = next(r for r in rows if r["name"] == "Standard 50K")
    assert standard["rules"]["profit_target_pct"] == 10.0


def test_challenge_passes_at_the_profiles_own_criteria(client, auth, db, user, paper, hot, profiles):
    profile = db.query(FirmProfile).filter_by(name="Standard 50K").first()
    # compose a small-target variant via the API (the library is compose-your-own)
    resp = client.post("/api/practice/profiles", headers=auth, json={
        "name": "tiny target", "rules": {
            "starting_balance": 50_000.0, "profit_target_pct": 0.1,
            "daily_loss_pct": 5.0, "max_drawdown_pct": 10.0,
            "min_days": 1, "consistency_pct": 0.0}})
    assert resp.status_code == 201
    profile_id = resp.json()["id"]

    resp = client.post("/api/practice/challenges", headers=auth,
                       json={"profile_id": profile_id})
    assert resp.status_code == 201, resp.text
    challenge_id = resp.json()["id"]
    account = db.get(Account, resp.json()["account_id"])
    assert account.rails["daily_loss_limit"] == pytest.approx(0.05)

    # +0.12% of 50k = 60 after slippage; the 0.1% target clears it
    _round_trip(db, hot, account, buy_qty=1.0, buy_price=1.0800, sell_price=1.0807)

    gauges = client.get(f"/api/practice/challenges/{challenge_id}", headers=auth).json()
    assert gauges["gauges"]["truth_label"] == "simulated"
    assert gauges["gauges"]["profit_pct"] == pytest.approx(0.12, abs=0.03)
    assert gauges["state"] == "running"

    verdict = client.post(f"/api/practice/challenges/{challenge_id}/evaluate",
                          headers=auth).json()
    assert verdict["state"] == "passed"
    assert "target" in verdict["reason"]
    row = db.get(Challenge, challenge_id)
    assert row.state == "passed" and row.closed_at is not None


def test_challenge_fails_on_max_drawdown(client, auth, db, user, paper, hot):
    from app.models.identity import utcnow
    from app.models.practice import FirmProfile as FP

    profile = FP(name="dd tight", rules={
        "starting_balance": 50_000.0, "profit_target_pct": 10.0,
        "daily_loss_pct": 5.0, "max_drawdown_pct": 0.05, "min_days": 1,
        "consistency_pct": 0.0})
    db.add(profile)
    db.flush()
    challenge = ChallengeEngine().start(db, user.id, profile)
    account = db.get(Account, challenge.account_id)

    # a losing round trip: -0.06% of 50k = -30 → -0.06% drawdown > 0.05%
    _round_trip(db, hot, account, buy_qty=1.0, buy_price=1.0800, sell_price=1.0797)

    verdict = ChallengeEngine().evaluate(db, challenge)
    assert verdict["state"] == "failed"
    assert "drawdown" in verdict["reason"].lower()
    assert verdict["gauges"]["truth_label"] == "simulated"


def test_challenge_consistency_rule_holds_the_pass(client, auth, db, user, paper, hot):
    """§54.4: the consistency rule meters whether one day's profit
    exceeds the declared share of total — a pass becomes a 'running'
    with the reason stated, which is exactly the rehearsal value."""
    from app.models.practice import FirmProfile as FP

    profile = FP(name="consistent", rules={
        "starting_balance": 50_000.0, "profit_target_pct": 0.1,
        "daily_loss_pct": 5.0, "max_drawdown_pct": 10.0, "min_days": 1,
        "consistency_pct": 40.0})
    db.add(profile)
    db.flush()
    challenge = ChallengeEngine().start(db, user.id, profile)
    account = db.get(Account, challenge.account_id)

    _round_trip(db, hot, account, buy_qty=1.0, buy_price=1.0800, sell_price=1.0807)

    verdict = ChallengeEngine().evaluate(db, challenge)
    # the target is reached (0.12% > 0.1%), so the consistency rule is what
    # holds the pass: all the profit landed on one day, over the 40% share
    assert verdict["state"] == "running"
    assert "consistency" in verdict["reason"]
    assert verdict["gauges"]["consistency_used_pct"] == pytest.approx(100.0, abs=1.0)


def test_challenge_daily_loss_rail_halts_new_entries(client, auth, db, user, paper, hot):
    """The account's rails are the challenge's first line: a breach does
    not disqualify — the rails STOP the breach (§54.3's same rule)."""
    from app.models.practice import FirmProfile as FP

    profile = FP(name="tight daily", rules={
        "starting_balance": 50_000.0, "profit_target_pct": 10.0,
        "daily_loss_pct": 1.0, "max_drawdown_pct": 50.0, "min_days": 1,
        "consistency_pct": 0.0})
    db.add(profile)
    db.flush()
    challenge = ChallengeEngine().start(db, user.id, profile)
    account = db.get(Account, challenge.account_id)

    # -1% of 50k = -500; one lot losing 0.0050 price = -500
    _round_trip(db, hot, account, buy_qty=1.0, buy_price=1.0800, sell_price=1.0750)

    _seed_price(hot, 1.0800)
    result = _trade(db, account, "buy", 1.0, 1.0800)
    assert not result.ok
    assert result.rail_rejection.rail == "daily_loss"
