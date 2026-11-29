"""v3.2 copier-pro / sharing / community tests."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from conftest import bind_paper, make_copier

from app.engines.core.planner import (comment_allowed, in_delay_window,
                                      magic_allowed)


# ──────────────────────────────────────────────── planner primitives (unit)
def test_magic_allowed_modes():
    assert magic_allowed("", {}) is True
    assert magic_allowed("123", {"mode": "include", "list": ["123"]}) is True
    assert magic_allowed("456", {"mode": "include", "list": ["123"]}) is False
    assert magic_allowed("", {"mode": "include", "list": ["123"]}) is False
    assert magic_allowed("123", {"mode": "exclude", "list": ["123"]}) is False
    assert magic_allowed("456", {"mode": "exclude", "list": ["123"]}) is True
    assert magic_allowed("777", {"mode": "nonzero"}) is True
    assert magic_allowed("", {"mode": "nonzero"}) is False
    assert magic_allowed("0", {"mode": "nonzero"}) is False


def test_comment_allowed_modes():
    assert comment_allowed("anything", {}) is True
    assert comment_allowed("EC-abc news trade", {"mode": "include",
                                                 "list": ["NEWS"]}) is True
    assert comment_allowed("scalp", {"mode": "include", "list": ["news"]}) is False
    assert comment_allowed("grid bot", {"mode": "exclude", "list": ["GRID"]}) is False
    assert comment_allowed("scalp", {"mode": "exclude", "list": ["grid"]}) is True
    # empty term list never blocks
    assert comment_allowed("x", {"mode": "exclude", "list": []}) is True


def test_in_delay_window():
    now = datetime.now(timezone.utc)
    fresh = (now - timedelta(seconds=2)).isoformat()
    aged = (now - timedelta(seconds=600)).isoformat()
    ok = (now - timedelta(seconds=30)).isoformat()
    # disabled window
    assert in_delay_window(fresh, 0, 0) is True
    # min delay: too fresh is rejected, 30s old passes a 10s minimum
    assert in_delay_window(fresh, 10, 0) is False
    assert in_delay_window(ok, 10, 0) is True
    # max delay (staleness guard)
    assert in_delay_window(aged, 0, 60) is False
    assert in_delay_window(ok, 0, 60) is True
    # missing timestamp passes only without a minimum
    assert in_delay_window(None, 10, 0) is False
    assert in_delay_window(None, 0, 60) is True
    # malformed timestamp treated like missing
    assert in_delay_window("not-a-date", 10, 0) is False


# ──────────────────────────────────────────────────────── copier CRUD (API)
def _accounts(client, hdrs, n=2):
    return [bind_paper(client, hdrs, f"acc{i}") for i in range(n)]


def test_create_copier_with_pro_fields(client, auth):
    hdrs, _ = auth
    m, f = _accounts(client, hdrs)
    c = make_copier(client, hdrs, m["id"], [f["id"]],
                    symbol_overrides={"XAUUSD": {"risk_type": "fixed_lot",
                                                 "risk_params": {"lot": 0.2}}},
                    magic_filter={"mode": "nonzero"},
                    comment_filter={"mode": "exclude", "list": ["GRID"]},
                    delay_min_sec=5, delay_max_sec=120)
    assert c["symbol_overrides"]["XAUUSD"]["risk_type"] == "fixed_lot"
    assert c["magic_filter"]["mode"] == "nonzero"
    assert c["comment_filter"]["mode"] == "exclude"
    assert c["delay_min_sec"] == 5
    assert c["delay_max_sec"] == 120


def test_validation_rejects_bad_filters(client, auth):
    hdrs, _ = auth
    m, f = _accounts(client, hdrs)
    r = client.post("/copiers", headers=hdrs, json={
        "name": "Bad", "master_account_id": m["id"], "risk_type": "lot_multiplier",
        "risk_params": {"multiplier": 1}, "followers": [{"account_id": f["id"]}],
        "magic_filter": {"mode": "wat"}})
    assert r.status_code == 400
    r = client.post("/copiers", headers=hdrs, json={
        "name": "Bad", "master_account_id": m["id"], "risk_type": "lot_multiplier",
        "risk_params": {"multiplier": 1}, "followers": [{"account_id": f["id"]}],
        "delay_min_sec": 60, "delay_max_sec": 10})
    assert r.status_code == 400


def test_monitor_status_roundtrip(client, auth):
    hdrs, _ = auth
    m, f = _accounts(client, hdrs)
    c = make_copier(client, hdrs, m["id"], [f["id"]])
    r = client.patch(f"/copiers/{c['id']}", headers=hdrs, json={"status": "monitor"})
    assert r.status_code == 200
    assert r.json()["copier"]["status"] == "monitor"
    r = client.patch(f"/copiers/{c['id']}", headers=hdrs, json={"status": "active"})
    assert r.json()["copier"]["status"] == "active"
    r = client.patch(f"/copiers/{c['id']}", headers=hdrs, json={"status": "bogus"})
    assert r.status_code == 400 or r.json()["copier"]["status"] == "active"


def test_timed_pause_sets_and_reports(client, auth):
    hdrs, _ = auth
    m, f = _accounts(client, hdrs)
    c = make_copier(client, hdrs, m["id"], [f["id"]])
    r = client.post(f"/copiers/{c['id']}/pause", headers=hdrs, json={"minutes": 30})
    assert r.status_code == 200
    body = r.json()["copier"]
    assert body["paused_until"] is not None
    until = datetime.fromisoformat(body["paused_until"].replace("Z", "+00:00"))
    assert until > datetime.now(timezone.utc)
    # bounds
    r = client.post(f"/copiers/{c['id']}/pause", headers=hdrs, json={"minutes": 0})
    assert r.status_code == 422          # pydantic gt=0
    # a manual status change clears the timed pause
    client.patch(f"/copiers/{c['id']}", headers=hdrs, json={"status": "active"})
    got = client.get(f"/copiers/{c['id']}", headers=hdrs).json()["copier"]
    assert got["paused_until"] is None


def test_timed_pause_requires_active(client, auth):
    hdrs, _ = auth
    m, f = _accounts(client, hdrs)
    c = make_copier(client, hdrs, m["id"], [f["id"]], start_active=False)
    r = client.post(f"/copiers/{c['id']}/pause", headers=hdrs, json={"minutes": 10})
    assert r.status_code == 409


# ─────────────────────────────────────────────── templates (API + apply)
def test_template_crud_and_apply(client, auth):
    hdrs, _ = auth
    m, f = _accounts(client, hdrs)
    c = make_copier(client, hdrs, m["id"], [f["id"]],
                    symbol_overrides={"EURUSD": {"risk_type": "fixed_lot",
                                                 "risk_params": {"lot": 0.5}}})
    # save as template from an existing copier
    r = client.post(f"/copiers/templates/from-copier/{c['id']}", headers=hdrs,
                    json={"name": "Gold config"})
    assert r.status_code == 201, r.text
    tpl = r.json()["template"]
    assert tpl["config"]["risk_type"] == "lot_multiplier"
    assert tpl["config"]["symbol_overrides"]["EURUSD"]["risk_type"] == "fixed_lot"

    # duplicate names rejected
    r = client.post(f"/copiers/templates/from-copier/{c['id']}", headers=hdrs,
                    json={"name": "Gold config"})
    assert r.status_code == 409

    # list
    r = client.get("/copiers/templates", headers=hdrs)
    assert len(r.json()["templates"]) == 1

    # create a copier from the template (template defaults + new wiring)
    r = client.post(f"/copiers/templates/{tpl['id']}/create-copier", headers=hdrs,
                    json={"name": "From template", "master_account_id": m["id"],
                          "followers": [{"account_id": f["id"]}],
                          "risk_params": {"multiplier": 2.0}})
    assert r.status_code == 201, r.text
    applied = r.json()["copier"]
    assert applied["risk_type"] == "lot_multiplier"
    assert applied["risk_params"]["multiplier"] == 2.0     # caller wins
    assert applied["symbol_overrides"]["EURUSD"]["risk_type"] == "fixed_lot"

    # delete template
    r = client.delete(f"/copiers/templates/{tpl['id']}", headers=hdrs)
    assert r.json()["deleted"] is True
    assert client.get("/copiers/templates", headers=hdrs).json()["templates"] == []


def test_template_isolation_between_users(client, auth, auth2):
    hdrs, _ = auth
    hdrs2, _ = auth2
    m, f = _accounts(client, hdrs)
    tpl = client.post("/copiers/templates", headers=hdrs, json={
        "name": "Mine", "config": {"risk_type": "fixed_lot",
                                   "risk_params": {"lot": 0.1}}}).json()["template"]
    r = client.post(f"/copiers/templates/{tpl['id']}/create-copier", headers=hdrs2,
                    json={"master_account_id": "x", "followers": []})
    assert r.status_code == 404


# ───────────────────────────────────────────────────── account sharing (API)
def test_share_grant_revoke_and_scopes(client, auth, auth2):
    hdrs, user = auth
    hdrs2, user2 = auth2
    acc = bind_paper(client, hdrs, "Shared master")

    # grant view by email
    r = client.post(f"/accounts/{acc['id']}/shares", headers=hdrs,
                    json={"grantee_user_id": user2["email"], "scope": "view"})
    assert r.status_code == 201, r.text
    share = r.json()["share"]
    assert share["scope"] == "view"

    # duplicate share rejected
    r = client.post(f"/accounts/{acc['id']}/shares", headers=hdrs,
                    json={"grantee_user_id": user2["email"], "scope": "view"})
    assert r.status_code == 409

    # scope upgrade allowed
    r = client.post(f"/accounts/{acc['id']}/shares", headers=hdrs,
                    json={"grantee_user_id": user2["email"], "scope": "manage"})
    assert r.status_code == 201
    assert r.json()["share"]["scope"] == "manage"

    # grantee sees it in shared-with-me
    r = client.get("/accounts/shared/with-me", headers=hdrs2)
    shared = r.json()["shared"]
    assert any(s["account_id"] == acc["id"] and s["scope"] == "manage"
               for s in shared)

    # grantee may use a shared account as copier follower (manage scope)
    m2 = bind_paper(client, hdrs2, "own master")
    r = client.post("/copiers", headers=hdrs2, json={
        "name": "Shared follower", "master_account_id": m2["id"],
        "risk_type": "lot_multiplier", "risk_params": {"multiplier": 1},
        "followers": [{"account_id": acc["id"]}]})
    assert r.status_code == 201, r.text

    # owner lists + revokes
    r = client.get(f"/accounts/{acc['id']}/shares", headers=hdrs)
    assert len(r.json()["shares"]) == 1
    sid = r.json()["shares"][0]["id"]
    assert client.delete(f"/accounts/{acc['id']}/shares/{sid}", headers=hdrs).json()

    # after revoke the account disappears from shared-with-me
    r = client.get("/accounts/shared/with-me", headers=hdrs2)
    assert not any(s["account_id"] == acc["id"] for s in r.json()["shared"])


def test_share_self_and_unknown_grantee_rejected(client, auth):
    hdrs, user = auth
    acc = bind_paper(client, hdrs, "acc")
    r = client.post(f"/accounts/{acc['id']}/shares", headers=hdrs,
                    json={"grantee_user_id": user["email"], "scope": "view"})
    assert r.status_code == 400
    r = client.post(f"/accounts/{acc['id']}/shares", headers=hdrs,
                    json={"grantee_user_id": "ghost@example.com", "scope": "view"})
    assert r.status_code == 404


# ─────────────────────────────────────────── performance certificates (API)
def test_certificate_lifecycle(client, auth, auth2):
    hdrs, _ = auth
    acc = bind_paper(client, hdrs, "Certified")
    r = client.post(f"/accounts/{acc['id']}/certificate", headers=hdrs, json={
        "metrics": {"roi_pct": 42.5, "max_drawdown_pct": 8.1, "sharpe": 1.7,
                    "win_rate": 0.61, "trades": 120}})
    assert r.status_code == 201, r.text
    cert = r.json()
    assert cert["token"]

    # public fetch without auth
    r = client.get(f"/public/certificates/{cert['token']}")
    assert r.status_code == 200
    body = r.json()
    assert body["metrics"]["roi_pct"] == 42.5
    assert "email" not in str(body).lower()

    # owner list
    r = client.get("/certificates", headers=hdrs)
    assert len(r.json()["certificates"]) == 1

    # revoke -> public 404
    cid = r.json()["certificates"][0]["id"]
    client.delete(f"/certificates/{cid}", headers=hdrs)
    assert client.get(f"/public/certificates/{cert['token']}").status_code == 404

    # unknown token
    assert client.get("/public/certificates/nope").status_code == 404


# ─────────────────────────────────────────────────── feature requests (API)
def test_feature_requests_vote_and_order(client, auth, auth2, auth3):
    hdrs, _ = auth
    hdrs2, _ = auth2
    hdrs3, _ = auth3
    r = client.post("/feature-requests", headers=hdrs, json={
        "title": "Add TradingView webhook source", "body": "please"})
    assert r.status_code == 201
    a = r.json()["request"]
    assert a["votes"] == 1            # author auto-votes
    b = client.post("/feature-requests", headers=hdrs2, json={
        "title": "Partial TP ladders on copier legs"}).json()["request"]

    # third user votes for B -> B outranks A
    client.post(f"/feature-requests/{b['id']}/vote", headers=hdrs3)
    client.post(f"/feature-requests/{b['id']}/vote", headers=hdrs)   # A author switches
    lst = client.get("/feature-requests", headers=hdrs).json()["requests"]
    assert lst[0]["id"] == b["id"]
    assert lst[0]["votes"] == 3
    assert lst[0]["voted"] is True

    # unvote reflects
    got = client.post(f"/feature-requests/{b['id']}/unvote", headers=hdrs).json()
    assert got["request"]["votes"] == 2

    # duplicate vote is idempotent (no double count)
    client.post(f"/feature-requests/{b['id']}/vote", headers=hdrs3)
    client.post(f"/feature-requests/{b['id']}/vote", headers=hdrs3)
    got = client.get("/feature-requests", headers=hdrs3).json()["requests"]
    bb = [x for x in got if x["id"] == b["id"]][0]
    assert bb["votes"] == 2          # user2 (author) + user3 — repeat votes ignored

    # validation + moderation (auth is the admin founder; auth2 is a plain user)
    r = client.post("/feature-requests", headers=hdrs, json={"title": "no"})
    assert r.status_code == 422
    r = client.patch(f"/feature-requests/{a['id']}/status", headers=hdrs2,
                     json={"status": "planned"})
    assert r.status_code == 403       # non-admin
    r = client.patch(f"/feature-requests/{a['id']}/status", headers=hdrs,
                     json={"status": "planned"})
    assert r.status_code == 200       # admin may moderate
    assert r.json()["request"]["status"] == "planned"


def test_feature_request_status_filter(client, auth):
    hdrs, _ = auth
    a = client.post("/feature-requests", headers=hdrs, json={
        "title": "Filterable request"}).json()["request"]
    r = client.get("/feature-requests", headers=hdrs, params={"status": "open"})
    assert any(x["id"] == a["id"] for x in r.json()["requests"])
    r = client.get("/feature-requests", headers=hdrs, params={"status": "shipped"})
    assert not any(x["id"] == a["id"] for x in r.json()["requests"])
    r = client.get("/feature-requests", headers=hdrs, params={"status": "bogus"})
    assert r.status_code == 400


# ───────────────────────────────────────────── engine behaviours (copier pro)
def test_monitor_mode_skips_new_opens_but_closes_legs(client, auth):
    """Monitor-existing: no new copies; existing legs still close."""
    import asyncio

    hdrs, _ = auth
    m = bind_paper(client, hdrs, "master", 10_000)
    f = bind_paper(client, hdrs, "follower", 10_000)
    c = make_copier(client, hdrs, m["id"], [f["id"]])

    app = client.app
    db = app.state.db
    brokers = app.state.brokers
    bus = app.state.bus
    from app.engines.copying.service import CopyEngine

    eng = CopyEngine(db, bus, brokers)

    class Ctx:
        account_id = m["id"]
        credentials = {}
        base_url = ""

    async def scenario():
        paper = brokers["paper"]
        # 1. active: a master trade gets copied
        await paper.place_order(Ctx(), symbol="EURUSD", side="buy", volume=1.0)
        await eng.run_cycle()
        links1 = db.query("SELECT * FROM copy_links WHERE copier_id=?", (c["id"],))
        assert any(l["status"] in ("confirmed", "sent") for l in links1)
        master_ticket = links1[0]["master_ref"]

        # 2. switch to monitor mode
        db.execute("UPDATE copiers SET status='monitor' WHERE id=?", (c["id"],))
        # a *new* master trade must NOT be copied now
        await paper.place_order(Ctx(), symbol="GBPUSD", side="buy", volume=0.5)
        await eng.run_cycle()
        links2 = db.query("SELECT * FROM copy_links WHERE copier_id=?", (c["id"],))
        assert not any(l["master_symbol"] == "GBPUSD" for l in links2)

        # 3. closing the first master position still closes its leg
        await paper.close_position(Ctx(), master_ticket)
        await eng.run_cycle()
        links3 = db.query("SELECT * FROM copy_links WHERE copier_id=? "
                          "AND master_ref=?", (c["id"], master_ticket))
        assert links3 and all(l["status"] == "closed" for l in links3)

    asyncio.run(scenario())


def test_timed_pause_blocks_cycle_until_elapsed(client, auth):
    import asyncio
    from datetime import datetime, timedelta, timezone

    hdrs, _ = auth
    m = bind_paper(client, hdrs, "master2", 10_000)
    f = bind_paper(client, hdrs, "follower2", 10_000)
    c = make_copier(client, hdrs, m["id"], [f["id"]])

    app = client.app
    db, brokers, bus = app.state.db, app.state.brokers, app.state.bus
    from app.engines.copying.service import CopyEngine

    eng = CopyEngine(db, bus, brokers)

    class Ctx:
        account_id = m["id"]
        credentials = {}
        base_url = ""

    async def scenario():
        # pause for 30 minutes
        until = (datetime.now(timezone.utc) + timedelta(minutes=30)).isoformat(
            timespec="seconds")
        db.execute("UPDATE copiers SET paused_until=? WHERE id=?", (until, c["id"]))
        await brokers["paper"].place_order(Ctx(), symbol="EURUSD", side="sell",
                                           volume=1.0)
        summary = await eng.run_cycle()
        assert summary["timed_pauses"] == 1
        assert summary["opened"] == 0

        # expired pause auto-resumes and copies flow again
        past = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat(
            timespec="seconds")
        db.execute("UPDATE copiers SET paused_until=? WHERE id=?", (past, c["id"]))
        summary = await eng.run_cycle()
        assert summary["timed_pauses"] == 0
        assert summary["opened"] >= 1
        assert db.one("SELECT paused_until FROM copiers WHERE id=?",
                      (c["id"],))["paused_until"] is None

    asyncio.run(scenario())


def test_magic_and_comment_filters_in_engine(client, auth):
    import asyncio

    hdrs, _ = auth
    m = bind_paper(client, hdrs, "master3", 10_000)
    f = bind_paper(client, hdrs, "follower3", 10_000)
    c = make_copier(client, hdrs, m["id"], [f["id"]],
                    magic_filter={"mode": "include", "list": ["999"]},
                    comment_filter={"mode": "exclude", "list": ["GRID"]})

    app = client.app
    db, brokers, bus = app.state.db, app.state.brokers, app.state.bus
    from app.engines.copying.service import CopyEngine

    eng = CopyEngine(db, bus, brokers)

    class Ctx:
        account_id = m["id"]
        credentials = {}
        base_url = ""

    async def scenario():
        paper = brokers["paper"]
        # no magic on the position + excluded-filter is off here -> magic include
        # list [999] must block a magic-less trade
        await paper.place_order(Ctx(), symbol="EURUSD", side="buy", volume=1.0)
        await eng.run_cycle()
        links = db.query("SELECT * FROM copy_links WHERE copier_id=?", (c["id"],))
        assert not any(l["status"] in ("confirmed", "sent", "planned") for l in links)
        logs = db.query("SELECT * FROM copier_logs WHERE copier_id=? "
                        "AND action='skip'", (c["id"],))
        assert any("magic filtered" in l["detail"] for l in logs)

    asyncio.run(scenario())


def test_symbol_overrides_change_sizing(client, auth):
    import asyncio

    hdrs, _ = auth
    m = bind_paper(client, hdrs, "master4", 10_000)
    f = bind_paper(client, hdrs, "follower4", 10_000)
    # default multiplier 1.0 but XAUUSD overridden to fixed 0.30 lots
    c = make_copier(client, hdrs, m["id"], [f["id"]],
                    risk_params={"multiplier": 1.0},
                    symbol_overrides={"XAUUSD": {"risk_type": "fixed_lot",
                                                 "risk_params": {"lot": 0.3}}})

    app = client.app
    db, brokers, bus = app.state.db, app.state.brokers, app.state.bus
    from app.engines.copying.service import CopyEngine

    eng = CopyEngine(db, bus, brokers)

    class Ctx:
        account_id = m["id"]
        credentials = {}
        base_url = ""

    async def scenario():
        await brokers["paper"].place_order(Ctx(), symbol="XAUUSD", side="buy",
                                           volume=2.0)
        await eng.run_cycle()
        link = db.one("SELECT * FROM copy_links WHERE copier_id=? "
                      "AND master_symbol='XAUUSD'", (c["id"],))
        assert link is not None
        assert abs(link["volume"] - 0.30) < 1e-9

    asyncio.run(scenario())
