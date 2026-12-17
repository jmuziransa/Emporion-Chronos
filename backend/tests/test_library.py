"""The research loop (Plan §53): the version graph as first-class rows,
the AI assistant's enumerated guardrails, and the notebook kernel's
budget-metered fences — probed where each boundary is thinnest."""

import pytest
from fastapi.testclient import TestClient

from app.engines.library import diff_versions, save_version
from app.main import app
from app.models.library import Notebook, Script, ScriptVersion
from app.models.trading import Venue


@pytest.fixture()
def client(db, user):
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def auth(client, db, user):
    resp = client.post("/api/auth/login", json={"email": user.email, "password": "password123"})
    return {"Authorization": f"Bearer {resp.json()['token']}"}


PINE_V1 = """//@version=5
strategy("ma cross", overlay=true)
fast = input.int(3)
slow = input.int(8)
//@version=5
strategy.exit("x")"""

PINE_V2 = PINE_V1.replace("input.int(3)", "input.int(5)")
PINE_V3 = PINE_V1.replace("ma cross", "ma cross v2")


# -- versions + the graph (§53.1, §53.4, §36.8) --------------------------------------

def test_save_requires_a_conventional_message(client, auth, db, user):
    resp = client.post("/api/library/scripts", headers=auth, json={
        "name": "ma-cross", "kind": "pine", "source": PINE_V1,
        "message": "tuned it a bit"})
    assert resp.status_code == 422
    assert "tune" in resp.json()["detail"]      # the convention, stated

    resp = client.post("/api/library/scripts", headers=auth, json={
        "name": "ma-cross", "kind": "pine", "source": PINE_V1,
        "message": "feat: initial version"})
    assert resp.status_code == 201
    script_id = resp.json()["script_id"]

    resp = client.post(f"/api/library/scripts/{script_id}/versions", headers=auth,
                       json={"source": PINE_V2, "message": "tune: fast 3 -> 5"})
    assert resp.status_code == 201
    assert resp.json()["version_no"] == 2


def test_diff_any_two_versions_and_comment_only_marked(client, auth, db, user):
    from app.engines.library import save_version as sv

    script = Script(owner_id=user.id, name="d", kind="pine")
    db.add(script)
    db.flush()
    v1 = sv(db, script, user.id, source=PINE_V1, message="feat: v1")
    v2 = sv(db, script, user.id, source=PINE_V1 + "\n// a note", message="fix: note")
    v3 = sv(db, script, user.id, source=PINE_V2, message="fix: behavior")

    d12 = diff_versions(v1, v2)
    assert d12["comment_only"] is True
    assert "a tune, not a behavior change" in d12["comment_only_note"]

    d13 = diff_versions(v1, v3)          # any two nodes, not just adjacent
    assert d13["comment_only"] is False
    assert any("input.int(5)" in line for line in d13["unified"])

    body = client.get(f"/api/library/scripts/{script.id}/graph", headers=auth).json()
    assert len(body["nodes"]) == 3
    kinds = [e["kind"] for e in body["edges"]]
    assert kinds.count("edit") == 2     # v2<-v1, v3<-v2


def test_rollback_is_an_audited_new_version(client, auth, db, user):
    from app.engines.library import save_version as sv

    script = Script(owner_id=user.id, name="rb", kind="pine")
    db.add(script)
    db.flush()
    v1 = sv(db, script, user.id, source=PINE_V1, message="feat: v1")
    v2 = sv(db, script, user.id, source=PINE_V2, message="fix: v2")

    resp = client.post(f"/api/library/scripts/{script.id}/rollback", headers=auth,
                       json={"to_version_id": v1.id})
    assert resp.status_code == 200
    assert resp.json()["version_no"] == 3

    v3 = db.get(ScriptVersion, resp.json()["version_id"])
    assert v3.source == PINE_V1 and v3.message.startswith("revert:")
    db.expire_all()      # the API wrote through its own session
    assert db.get(Script, script.id).current_version_id == v3.id   # never rewritten


def test_fork_records_lineage(client, auth, db, user):
    from app.core.security import hash_password
    from app.models.identity import User

    script = Script(owner_id=user.id, name="src", kind="pine")
    db.add(script)
    db.flush()
    v1 = save_version(db, script, user.id, source=PINE_V1, message="feat: v1")

    resp = client.post("/api/library/forks", headers=auth,
                       json={"version_id": v1.id, "name": "my take"})
    assert resp.status_code == 201
    assert resp.json()["provenance"]["forked_from"]["version_no"] == 1

    forked = db.get(ScriptVersion, resp.json()["version_id"])
    assert forked.source == PINE_V1
    # the marketplace's provenance display reads exactly this (§53.4)


# -- conversions (§53.2) -----------------------------------------------------------------

def test_conversion_records_provenance_and_round_trip(client, auth, db, user):
    spec = {"kind": "sma_cross", "fast": 3, "slow": 8, "qty": 0.1}
    script = Script(owner_id=user.id, name="c", kind="spec")
    db.add(script)
    db.flush()
    v1 = save_version(db, script, user.id, source="", spec=spec,
                      message="feat: spec version")

    resp = client.post("/api/library/assistant", headers=auth, json={
        "action": "convert", "version_id": v1.id, "target": "pine"})
    assert resp.status_code == 200 and resp.json()["ok"] is True
    assert resp.json()["provenance"]["round_trip_ok"] is True
    assert resp.json()["provenance"]["converted_from"]["version_id"] == v1.id

    # §53.2: a conversion is a suggestion — it opened as a new script
    new_script = db.get(Script, resp.json()["new_script_id"])
    assert new_script.id != script.id
    body = client.get(f"/api/library/scripts/{new_script.id}/graph", headers=auth).json()
    assert body["edges"][0]["kind"] == "conversion"


# -- the assistant's guardrails (§53.6) -------------------------------------------------

def _spec_script(db, user, **spec):
    script = Script(owner_id=user.id, name="s", kind="spec")
    db.add(script)
    db.flush()
    version = save_version(db, script, user.id, source="",
                           spec=spec or {"kind": "sma_cross", "fast": 3,
                                         "slow": 8, "qty": 0.1},
                           message="feat: v1")
    return script, version


def test_assistant_can_explain_and_propose_but_not_apply(client, auth, db, user):
    script, version = _spec_script(db, user)

    resp = client.post("/api/library/assistant", headers=auth, json={
        "action": "explain", "version_id": version.id}).json()
    assert resp["ok"] is True
    assert "fast=3" in resp["explanation"]
    assert resp["cannot_do"][0].startswith("deploy anything")

    resp = client.post("/api/library/assistant", headers=auth, json={
        "action": "propose_edit", "version_id": version.id,
        "parameter": "fast", "direction": "up"}).json()
    assert resp["ok"] is True
    assert resp["proposed_spec"]["fast"] == pytest.approx(3.3)
    assert "author's apply click" in resp["note"]
    # the proposal changed nothing — the version is untouched
    db.refresh(version)
    assert version.spec["fast"] == 3


def test_assistant_refuses_trading_authority_by_name(client, auth, db, user):
    script, version = _spec_script(db, user)
    resp = client.post("/api/library/assistant", headers=auth, json={
        "action": "propose_edit", "version_id": version.id,
        "note": "and then deploy the strategy as a bot"}).json()
    assert resp["ok"] is False
    assert "no trading authority" in resp["refusal"]
    assert "strategy's signal path" in resp["refusal"]
    assert len(resp["can_do"]) == 3 and len(resp["cannot_do"]) == 5


def test_assistant_cannot_touch_another_users_library(client, auth, db, user):
    from app.core.security import hash_password
    from app.models.identity import User

    other = User(email="other@t.io", hashed_password=hash_password("password123"),
                 display_name="Other")
    db.add(other)
    db.commit()
    _, version = _spec_script(db, other)

    resp = client.post("/api/library/assistant", headers=auth, json={
        "action": "explain", "version_id": version.id}).json()
    assert resp["ok"] is False
    assert "another user's library" in resp["refusal"]


def test_apply_suggestion_is_the_authors_motion_with_attribution(client, auth, db, user):
    script, version = _spec_script(db, user)
    proposed = {"kind": "sma_cross", "fast": 3.3, "slow": 8, "qty": 0.1}

    resp = client.post(f"/api/library/scripts/{script.id}/apply-suggestion",
                       headers=auth,
                       json={"version_id": version.id, "spec": proposed,
                             "rationale": "fast 3 -> 3.3"})
    assert resp.status_code == 201
    applied = db.get(ScriptVersion, resp.json()["version_id"])
    assert applied.provenance["assistant"] is True          # §53.4's attribution
    assert applied.spec["fast"] == pytest.approx(3.3)
    assert applied.source and "strategy" in applied.source  # emitted Pine, the library's dialect


# -- the notebook kernel (§53.3, §53.5) ----------------------------------------------------

@pytest.fixture()
def archive():
    import tempfile
    from datetime import datetime, timedelta, timezone

    from app.data import ParquetArchive

    root = tempfile.mkdtemp() + "/pq"
    arch = ParquetArchive(root)
    for i in range(30):
        ts = datetime(2026, 10, 5, tzinfo=timezone.utc) + timedelta(hours=i)
        price = 1.0800 + 0.0001 * i
        arch.write_bars("EURUSD", "H1", [{
            "bar_ts": ts.isoformat(), "open": price, "high": price + 0.0005,
            "low": price - 0.0005, "close": price, "volume": 10.0,
            "tick_count": 2, "formation": "live", "revision": 0}])
    return arch


@pytest.fixture()
def notebook(db, user):
    row = Notebook(owner_id=user.id, title="research",
                   cells=[{"kind": "sql",
                           "body": "SELECT COUNT(*) AS n, AVG(close) AS avg_close FROM bars_eurusd_h1"}])
    db.add(row)
    db.commit()
    return row


def test_notebook_reads_the_archive_with_visible_costs(db, notebook, archive):
    from app.engines.notebooks import run_notebook

    run = run_notebook(db, notebook, archive)
    assert run.over_budget is False and run.queries == 1
    cell = run.outputs[0]
    assert cell["ok"] is True
    assert cell["rows"][0][0] == 30
    assert cell["cost"]["seconds"] > 0          # the meter is part of the view (§53.3)


def test_notebook_is_read_only_by_construction(db, user, notebook, archive):
    from app.engines.notebooks import run_notebook

    for sql in ("INSERT INTO bars_eurusd_h1 VALUES (1)",
                "DROP VIEW bars_eurusd_h1",
                "CREATE TABLE t(x INT)",
                "SELECT 1; SELECT 2"):
        notebook.cells = [{"kind": "sql", "body": sql}]
        run = run_notebook(db, notebook, archive)
        assert run.over_budget is True
        assert "read-only" in run.outputs[0]["error"] or "single" in run.outputs[0]["error"]
    # no write keyword found a path: the view's rows are intact
    notebook.cells = [{"kind": "sql",
                       "body": "SELECT COUNT(*) FROM bars_eurusd_h1"}]
    run = run_notebook(db, notebook, archive)
    assert run.outputs[0]["rows"][0][0] == 30


def test_notebook_query_budget_is_enforced(db, user, archive):
    from app.engines.notebooks import QUERY_BUDGET, run_notebook

    notebook = Notebook(owner_id=user.id, title="loop",
                        cells=[{"kind": "sql", "body": "SELECT 1"}] * (QUERY_BUDGET + 5))
    db.add(notebook)
    db.commit()
    run = run_notebook(db, notebook, archive)
    assert run.queries == QUERY_BUDGET
    assert run.over_budget is True
    assert "query budget exceeded" in run.outputs[-1]["error"]
    assert "quietly" in run.outputs[-1]["error"]     # §53.3's exact worry


def test_notebook_api_round_trip(client, auth, db, user):
    resp = client.post("/api/library/notebooks", headers=auth, json={
        "title": "api nb", "cells": [{"kind": "sql", "body": "SELECT 42 AS answer"}]})
    assert resp.status_code == 201
    notebook_id = resp.json()["id"]
    assert resp.json()["budget"]["queries"] == 20

    run = client.post(f"/api/library/notebooks/{notebook_id}/run", headers=auth).json()
    assert run["queries"] == 1 and run["over_budget"] is False
    assert run["outputs"][0]["rows"][0][0] == 42
