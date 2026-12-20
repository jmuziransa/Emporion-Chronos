"""The health probe (§16.3, §30.6).

`{"status": "ok"}` used to mean "the process is up" — which was true of a
deployment with no venues and no instruments, i.e. a terminal that renders and
cannot trade. The probe now reports what a fresh install gets wrong silently,
so a compose healthcheck, a CI job and a human with `curl` agree about the
difference between *running* and *usable*.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.core.bootstrap import ensure_core_records
from app.main import app


@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c


def test_a_seeded_database_is_ok(client, db):
    ensure_core_records(db)
    db.commit()
    body = client.get("/api/health").json()
    assert body["status"] == "ok"
    assert body["core"]["venues"] >= 1
    assert body["core"]["instruments"] >= 1
    assert body["hot_store"] is True          # the probe reaches the hot store


def test_an_empty_database_is_degraded_not_healthy(client):
    """The bug this replaced: nothing to trade, and the probe said "ok"."""
    body = client.get("/api/health").json()
    assert body["status"] == "degraded"
    assert body["core"]["venues"] == 0
    assert body["core"]["instruments"] == 0


def test_the_probe_needs_no_token(client):
    """A healthcheck that needs a credential is a healthcheck nobody runs."""
    assert client.get("/api/health").status_code == 200
