"""The community layer (Plan §37): verified leaderboards that rank
certified records by composite risk score (never raw return), profiles
whose numbers come from the ledger, ideas with platform-scored outcomes,
the honest feed ranking (§37.7's stated formula), chat with moderation
and rate limits, and copy discovery."""

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app.engines.social import feed, leaderboard, score_idea
from app.main import app
from app.models.trading import Venue


@pytest.fixture()
def paper(db):
    venue = Venue(slug="paper", name="Paper", kind="paper", auth_model="none",
                  paper_default=True)
    db.add(venue)
    db.commit()
    return venue


@pytest.fixture()
def client(db, user):
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def auth(client, db, user):
    resp = client.post("/api/auth/login", json={"email": user.email, "password": "password123"})
    return {"Authorization": f"Bearer {resp.json()['token']}"}


@pytest.fixture()
def trader(db, paper):
    """A second user with a LIVE account and a journal record the
    leaderboard can certify (§37.1: live certified records only)."""
    from app.core.security import hash_password
    from app.models.identity import User
    from app.models.journal import JournalEntry
    from app.models.trading import Account, Venue

    live_venue = Venue(slug="mt5-live", name="MT5 Live", kind="mt5", auth_model="api_key")
    db.add(live_venue)
    db.flush()
    other = User(email="trader@t.io", hashed_password=hash_password("password123"),
                 display_name="Trader")
    db.add(other)
    db.flush()
    account = Account(user_id=other.id, venue_id=live_venue.id,
                      label="live-1", environment="live", equity=100_000,
                      api_enabled=True)
    db.add(account)
    db.flush()
    base = None
    for i, pnl in enumerate([10, 20, -5, 15, 8, 12, 30, -4, 18, 22]):
        entry = JournalEntry(account_id=account.id, source="auto", instrument="EURUSD",
                            side="buy", qty=0.1, entry_price=1.08, pnl=pnl)
        db.add(entry)
        db.flush()
        if base is None:
            base = entry.ts
        entry.ts = base + timedelta(days=i * 30)   # a 270-day record
        db.add(entry)
    db.commit()
    return {"user": other, "account": account}


# -- leaderboards (§37.1) ----------------------------------------------------------

def test_leaderboard_ranks_certified_records_only(client, auth, db, user, paper, trader):
    """A live account with a record ranks by composite score; a paper
    account never appears; a user with no record never appears."""
    board = client.get("/api/social/leaderboard", headers=auth).json()
    assert board["rows"], "the certified record must rank"
    top = board["rows"][0]
    assert top["user_id"] == trader["user"].id
    assert "composite_score" in top and "band" in top
    # low band first (lower score = better), the formula stated in the response
    scores = [r["composite_score"] for r in board["rows"]]
    assert scores == sorted(scores)
    assert "never raw return" in board["formula"] or "raw return" in board["formula"]


def test_leaderboard_expires_silent_records(client, auth, db, user, paper, trader):
    """§37.1: a record 180 days without trading never ranks."""
    from app.models.journal import JournalEntry

    for entry in db.query(JournalEntry).filter_by(
            account_id=trader["account"].id).all():
        entry.ts = entry.ts - timedelta(days=800)
    db.commit()
    board = client.get("/api/social/leaderboard", headers=auth).json()
    assert board["rows"] == []


# -- profiles (§37.2) -----------------------------------------------------------------

def test_profile_aggregates_from_the_ledger(client, auth, db, user, paper, trader):
    resp = client.put("/api/social/profiles/me/bio", headers=auth,
                      json={"bio": "patient, diversified, allergic to raw-return talk"})
    assert resp.status_code == 200

    body = client.get("/api/social/profiles/"
                      f"{trader['user'].id}", headers=auth).json()
    assert body["bio"] == ""
    assert body["certified_records"], "the record certifies from the journal"
    cert = body["certified_records"][0]
    assert cert["truth_label"] == "declared"
    assert body["ideas"]["published"] == 0
    assert "not a form" in body["note"]


# -- ideas: platform-scored outcomes (§37.3) ---------------------------------------------

@pytest.fixture()
def idea_bars(db, paper):
    """EURUSD bars after a known publish moment: the price dips into the
    entry zone, then trades through the target."""
    from datetime import datetime, timezone

    from app.data.registry import InstrumentRegistry
    from app.models.trading import Venue

    venue = db.query(Venue).filter_by(slug="paper").first()
    instrument, err = InstrumentRegistry(db).propose(
        venue.id, "EURUSD", symbol="EURUSD", kind="forex",
        units_per_lot=100_000.0, lot_step=0.01)
    assert err is None
    db.commit()
    return instrument


def test_idea_outcome_is_platform_scored(client, auth, db, user, idea_bars):
    from datetime import datetime, timezone

    from app.data.rollup import ClosedBar
    from app.models.market import Bar

    published = datetime(2026, 10, 5, 9, 0, tzinfo=timezone.utc)
    resp = client.post("/api/social/ideas", headers=auth, json={
        "symbol": "EURUSD", "timeframe": "H1", "direction": "long",
        "title": "dip buy", "analysis": "fade the flush",
        "plan": {"entry_zone": [1.0790, 1.0800], "stop": 1.0750,
                 "targets": [1.0900], "invalidation": "below 1.0750"}})
    assert resp.status_code == 201, resp.text

    # force the publish moment back so the fixture bars count as "after"
    from app.models.social import Idea

    idea = db.query(Idea).one()
    idea.created_at = published
    db.commit()

    t0 = published
    bars = [
        (1.0810, 1.0815, 1.0805),   # above the zone — not entered
        (1.0805, 1.0808, 1.0792),   # dips into the zone — entered
        (1.0795, 1.0820, 1.0790),   # runs up — no stop, no target yet
        (1.0820, 1.0905, 1.0818),   # trades through the target
    ]
    for i, (o, h, low) in enumerate(bars):
        db.add(Bar(instrument_id=idea_bars.id, timeframe="H1",
                   bar_ts=t0 + timedelta(hours=i + 1), open=o, high=h,
                   low=low, close=(h + low) / 2, volume=10.0))
    db.commit()

    out = client.post("/api/social/ideas/1/score", headers=auth).json()
    assert out["outcome"] == "hit_target"
    assert out["bars_examined"] == 4


def test_idea_stop_wins_a_bar_that_touches_both(client, auth, db, user, idea_bars):
    """Conservative scoring: a bar that touches both the stop and the
    target stops the idea (§52.2's conservatism applied to scoring)."""
    from datetime import datetime, timezone

    from app.models.market import Bar
    from app.models.social import Idea

    published = datetime(2026, 10, 6, 9, 0, tzinfo=timezone.utc)
    idea = Idea(author_id=user.id, symbol="EURUSD", timeframe="H1",
                direction="long", title="bad call",
                plan={"entry_zone": [1.0790, 1.0800], "stop": 1.0750,
                      "targets": [1.0900]})
    db.add(idea)
    db.commit()
    idea.created_at = published
    db.commit()

    db.add(Bar(instrument_id=idea_bars.id, timeframe="H1",
               bar_ts=published + timedelta(hours=1),
               open=1.0795, high=1.0810, low=1.0785, close=1.08))
    # one bar touches BOTH the stop and the target
    db.add(Bar(instrument_id=idea_bars.id, timeframe="H1",
               bar_ts=published + timedelta(hours=2),
               open=1.0780, high=1.0905, low=1.0740, close=1.075))
    db.commit()

    out = score_idea(db, idea)
    assert out.outcome == "stopped"


def test_idea_requires_a_structured_plan(client, auth, db, user):
    resp = client.post("/api/social/ideas", headers=auth, json={
        "symbol": "EURUSD", "title": "vibes", "plan": {"entry_zone": [1.08]}})
    assert resp.status_code == 422
    assert "structured" in resp.json()["detail"]


# -- the feed's honest ranking (§37.7) ---------------------------------------------------

def test_feed_ranks_record_before_engagement(client, auth, db, user, paper, trader, idea_bars):
    """§37.7's order: the author's certified record outranks engagement —
    a certified author's unsaved idea ranks above a nobody's heavily
    engaged one, and the formula ships with the response."""
    from app.models.social import Idea

    strong = Idea(author_id=trader["user"].id, symbol="EURUSD", timeframe="H1",
                  direction="long", title="the certified call",
                  plan={"entry_zone": [1.0790, 1.0800], "stop": 1.0750,
                        "targets": [1.0900]})
    loud = Idea(author_id=user.id, symbol="EURUSD", timeframe="H1",
                direction="long", title="the loud call",
                plan={"entry_zone": [1.0790, 1.0800], "stop": 1.0750,
                      "targets": [1.0900]})
    db.add_all([strong, loud])
    db.commit()
    # engagement is unique per user (one save, one reaction each) — five
    # savers and nine reactors, not one user clicking repeatedly
    from app.models.social import IdeaEngagement as IE
    from app.core.security import hash_password
    from app.models.identity import User as U

    for n in range(14):
        fan = U(email=f"fan{n}@t.io", hashed_password=hash_password("password123"),
                display_name=f"fan{n}")
        db.add(fan)
        db.flush()
        db.add(IE(idea_id=loud.id, user_id=fan.id, kind="save" if n < 5 else "react"))
    db.commit()

    body = client.get("/api/social/feed", headers=auth).json()
    rows = body["rows"]
    assert rows[0]["title"] == "the certified call"
    assert rows[0]["author_record_band"] is not None
    assert rows[1]["saves"] == 5 and rows[1]["reactions"] == 9
    # the decay applies to engagement only — stated in the formula
    assert "no paid placement" in body["formula"]


# -- chat + moderation (§37.4) ----------------------------------------------------------------

def test_chat_rate_limit_and_moderation(client, auth, db, user):
    room = client.post("/api/social/rooms", headers=auth,
                       json={"slug": "eurusd", "kind": "symbol",
                             "subject": "EURUSD"}).json()
    for i in range(10):
        resp = client.post(f"/api/social/rooms/{room['id']}/messages", headers=auth,
                           json={"body": f"message {i}"})
        assert resp.json()["posted"] is True
    # the eleventh message this minute is refused
    resp = client.post(f"/api/social/rooms/{room['id']}/messages", headers=auth,
                       json={"body": "one too many"})
    assert resp.json()["posted"] is False
    assert "rate limit" in resp.json()["reason"]

    msgs = client.get(f"/api/social/rooms/{room['id']}/messages", headers=auth).json()
    assert len(msgs) == 10 and msgs[0]["body"] == "message 0"


def test_moderation_hides_with_reason_and_audits(client, auth, db, user):
    from app.models.identity import User
    from app.core.security import hash_password

    loud = User(email="loud@t.io", hashed_password=hash_password("password123"),
                display_name="Loud")
    db.add(loud)
    db.commit()
    loud_token = client.post("/api/auth/login", json={
        "email": "loud@t.io", "password": "password123"}).json()["token"]
    loud_auth = {"Authorization": f"Bearer {loud_token}"}

    room = client.post("/api/social/rooms", headers=auth,
                      json={"slug": "gbpusd", "kind": "symbol",
                            "subject": "GBPUSD"}).json()
    mid = client.post(f"/api/social/rooms/{room['id']}/messages", headers=loud_auth,
                      json={"body": "guaranteed 400% this week"}).json()["message_id"]

    # moderation without a reason is refused (§37.4)
    resp = client.post(f"/api/social/rooms/{room['id']}/moderate", headers=auth,
                       json={"action": "remove_message", "target_message_id": mid,
                             "reason": ""})
    assert resp.status_code == 422

    resp = client.post(f"/api/social/rooms/{room['id']}/moderate", headers=auth,
                       json={"action": "remove_message", "target_message_id": mid,
                             "reason": "unverifiable performance claim (§37.4: "
                                       "chat never carries trading authority)"})
    assert resp.status_code == 200

    msgs = client.get(f"/api/social/rooms/{room['id']}/messages", headers=auth).json()
    removed = [m for m in msgs if m["id"] == mid][0]
    assert removed["hidden"] is True and "trading authority" in removed["hidden_reason"]

    # the moderated user is muted for an hour: the next message is refused
    resp = client.post(f"/api/social/rooms/{room['id']}/moderate", headers=auth,
                       json={"action": "mute", "target_user_id": loud.id,
                             "reason": "repeated claims", "minutes": 60})
    assert resp.status_code == 200
    resp = client.post(f"/api/social/rooms/{room['id']}/messages", headers=loud_auth,
                       json={"body": "hello again"})
    assert resp.json()["posted"] is False and "muted" in resp.json()["reason"]


def test_private_rooms_require_membership(client, auth, db, user):
    room = client.post("/api/social/rooms", headers=auth,
                       json={"slug": "team-alpha", "kind": "team",
                             "is_private": True}).json()
    listed = client.get("/api/social/rooms", headers=auth).json()
    assert any(r["slug"] == "team-alpha" for r in listed)
    resp = client.post(f"/api/social/rooms/{room['id']}/messages", headers=auth,
                       json={"body": "internal"})
    assert resp.json()["posted"] is True

    # a non-member cannot even see the room
    from app.core.security import hash_password
    from app.models.identity import User

    outsider = User(email="out@t.io", hashed_password=hash_password("password123"),
                    display_name="Out")
    db.add(outsider)
    db.commit()
    token = client.post("/api/auth/login", json={
        "email": "out@t.io", "password": "password123"}).json()["token"]
    listed = client.get("/api/social/rooms", headers={"Authorization": f"Bearer {token}"}).json()
    assert all(r["slug"] != "team-alpha" for r in listed)


# -- copy discovery (§37.6) ----------------------------------------------------------------------

def test_discovery_requires_certified_record_days(client, auth, db, user, paper, trader):
    """The default view requires 90 days certified (§37.6); the join note
    points at the copy-group rail action."""
    body = client.get("/api/social/discovery", headers=auth).json()
    assert body["filters"]["min_record_days"] == 90
    assert body["rows"], "the 270-day certified record must be discoverable"
    row = body["rows"][0]
    assert row["record_days"] >= 90
    assert row["user_id"] == trader["user"].id
    assert "anchor" in row["slippage_divergence"]
    assert "rail action" in body["join_note"]
