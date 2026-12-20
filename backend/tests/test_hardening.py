"""Hardening (Plan §23.3, §56): the vault's envelope encryption, key
rotation, the live-trading ceremony, and terminal token rotation."""

import pytest
from fastapi.testclient import TestClient

from app.core.vault import CredentialVault, Vault, VaultError, reset_vault
from app.engines.relay import verify_chain
from app.main import app
from app.models.hardening import CeremonyRecord, SealedSecret
from app.models.trading import Venue


@pytest.fixture()
def client(db, user):
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def auth(client, db, user):
    resp = client.post("/api/auth/login", json={"email": user.email, "password": "password123"})
    return {"Authorization": f"Bearer {resp.json()['token']}"}


@pytest.fixture()
def account(db, user):
    from app.models.trading import Account

    venue = Venue(slug="paper", name="Paper", kind="paper", auth_model="none",
                  paper_default=True)
    db.add(venue)
    db.flush()
    a = Account(user_id=user.id, venue_id=venue.id, label="hard",
                environment="paper", api_enabled=True)
    db.add(a)
    db.commit()
    return a


# -- the vault (§56) ------------------------------------------------------------

def test_vault_seal_open_round_trip():
    vault = Vault(key_material=Vault.generate_key())
    sealed = vault.seal("the mt5 password")
    assert sealed.startswith("v1:")
    assert "the mt5 password" not in sealed
    assert vault.open(sealed) == "the mt5 password"


def test_vault_refuses_to_run_without_a_key():
    import os

    saved = os.environ.pop("EMPORION_VAULT_KEY", None)
    try:
        with pytest.raises(VaultError):
            Vault(key_material=None)
    finally:
        if saved:
            os.environ["EMPORION_VAULT_KEY"] = saved


def test_wrong_key_does_not_open():
    first = Vault(key_material=Vault.generate_key())
    sealed = first.seal("secret")
    other = Vault(key_material=Vault.generate_key())
    with pytest.raises(VaultError):
        other.open(sealed)


def test_key_rotation_reseals_every_secret(db):
    old = reset_vault(Vault.generate_key())
    cv = CredentialVault(old, db)
    cv.store("account", 1, "matchtrader", {"token": "mt-live-abc", "env": "live"})
    cv.store("account", 2, "tradelocker", {"username": "u", "password": "p"})

    # rotation: the OLD vault opens, the NEW vault seals — every row re-made
    new_vault = reset_vault(Vault.generate_key())
    rotated = cv.rotate_master(new_vault)
    assert rotated == 2

    # the payloads survived the rotation, and the OLD vault cannot open them
    cv_new = CredentialVault(new_vault, db)
    assert cv_new.load("account", 1, "matchtrader") == {"token": "mt-live-abc", "env": "live"}
    old_cv = CredentialVault(old, db)
    with pytest.raises(VaultError):
        old_cv.load("account", 2, "tradelocker")


def test_credentials_api_seals_and_lists(client, auth, db, account):
    resp = client.post(f"/api/accounts/{account.id}/credentials", headers=auth,
                       json={"name": "matchtrader",
                             "payload": {"token": "tok-123", "env": "demo"}})
    assert resp.status_code == 201, resp.text

    row = db.query(SealedSecret).one()
    assert row.sealed.startswith("v1:")
    assert "tok-123" not in row.sealed            # never in the clear

    listing = client.get(f"/api/accounts/{account.id}/credentials", headers=auth).json()
    assert listing["names"] == ["matchtrader"]    # names, never payloads


# -- §23.3: the live-trading ceremony --------------------------------------------

def test_ceremony_is_not_a_click_through(client, auth, db, account):
    """An unanswered item fails the ceremony loudly; nothing flips."""
    resp = client.post(f"/api/accounts/{account.id}/live-ceremony", headers=auth, json={
        "attestations_reviewed": True, "rails_reviewed": True,
        "kill_switch_tested": True, "costs_understood": True,
        "live_consequences_acknowledged": False,        # not answered
    })
    assert resp.status_code == 200
    body = resp.json()
    assert body["passed"] is False
    assert "live_consequences_acknowledged" in body["missing"]
    assert db.query(CeremonyRecord).count() == 0


CHECKLIST = {"attestations_reviewed": True, "rails_reviewed": True,
             "kill_switch_tested": True, "costs_understood": True,
             "live_consequences_acknowledged": True}


def test_ceremony_grants_live_permitted_on_the_chain(client, auth, db, account):
    resp = client.post(f"/api/accounts/{account.id}/live-ceremony", headers=auth,
                       json={**CHECKLIST, "phrase": f"TRADE LIVE {account.label.upper()}"})
    assert resp.status_code == 200 and resp.json()["passed"] is True

    from app.models.trading import Account as _A

    db.expire_all()      # the API committed on its own session
    assert db.get(_A, account.id).live_permitted is True
    record = db.query(CeremonyRecord).one()
    assert record.passed is True and record.checklist["rails_reviewed"] is True

    # the ceremony is on the hash-chained audit record
    assert verify_chain(db)
    kinds = [e.kind for e in db.query(
        __import__("app.models.trading", fromlist=["RelayEvent"]).RelayEvent).all()]
    assert "ceremony" in kinds


def test_ceremony_requires_the_attestation_first(client, auth, db, account):
    account.api_enabled = False
    db.commit()
    resp = client.post(f"/api/accounts/{account.id}/live-ceremony", headers=auth,
                       json={**CHECKLIST, "phrase": f"TRADE LIVE {account.label.upper()}"})
    assert resp.json()["passed"] is False
    assert "attestations" in resp.json()["missing"]


def test_ceremony_requires_the_typed_phrase(client, auth, db, account):
    """§23.3: the acknowledgment is transcribed, not clicked."""
    resp = client.post(f"/api/accounts/{account.id}/live-ceremony", headers=auth,
                       json={**CHECKLIST, "phrase": "yes i agree"})
    body = resp.json()
    assert body["passed"] is False and body["missing"] == ["phrase"]
    assert body["expected_phrase"] == "TRADE LIVE HARD"
    db.expire_all()
    assert db.get(type(account), account.id).live_permitted is not True


def test_ceremony_holds_through_the_cooling_delay(client, auth, db, account, monkeypatch):
    """§23.3: the 24-hour delay is real — request, then confirm too early."""
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "live_ceremony_cooling_s", 6 * 3600)
    resp = client.post(f"/api/accounts/{account.id}/live-ceremony", headers=auth,
                       json={**CHECKLIST, "phrase": f"TRADE LIVE {account.label.upper()}"})
    body = resp.json()
    assert body["pending"] is True and body["granted"] is False
    assert body["grants_at"]

    db.expire_all()
    assert db.get(type(account), account.id).live_permitted is not True

    early = client.post(f"/api/accounts/{account.id}/live-ceremony/confirm",
                        headers=auth, json={})
    assert early.status_code == 425                       # Too Early, literally
    assert early.json()["detail"]["rail"] == "ceremony"

    # rewind the pending request so the delay has elapsed, then confirm
    record = db.query(CeremonyRecord).order_by(CeremonyRecord.id.desc()).first()
    record.checklist = {**record.checklist,
                        "requested_at": "2020-01-01T00:00:00+00:00"}
    db.commit()
    late = client.post(f"/api/accounts/{account.id}/live-ceremony/confirm",
                       headers=auth, json={})
    assert late.status_code == 200 and late.json()["passed"] is True
    db.expire_all()
    assert db.get(type(account), account.id).live_permitted is True


def test_ceremony_requires_the_second_factor_when_enrolled(client, auth, db, user, account):
    """§23.1/§23.3: 2FA is a step-up on the ceremony, not a login-only nicety."""
    from app.core import totp

    user.totp_secret = totp.generate_secret()
    db.commit()

    resp = client.post(f"/api/accounts/{account.id}/live-ceremony", headers=auth,
                       json={**CHECKLIST, "phrase": f"TRADE LIVE {account.label.upper()}"})
    assert resp.json()["missing"] == ["totp_code"]

    wrong = client.post(f"/api/accounts/{account.id}/live-ceremony", headers=auth,
                        json={**CHECKLIST, "totp_code": "000000",
                              "phrase": f"TRADE LIVE {account.label.upper()}"})
    assert wrong.json()["missing"] == ["totp_code"]

    good = client.post(f"/api/accounts/{account.id}/live-ceremony", headers=auth,
                       json={**CHECKLIST, "totp_code": totp.code_at(user.totp_secret),
                             "phrase": f"TRADE LIVE {account.label.upper()}"})
    assert good.json()["passed"] is True


def test_live_authorization_decays(db, account):
    """§23.3: 180 days after the ceremony the permission is re-earned."""
    from datetime import datetime, timedelta, timezone

    from app.api.hardening import decay_live_authorization

    account.live_permitted = True
    db.add(CeremonyRecord(account_id=account.id, user_id=account.user_id,
                          checklist={"phrase_ok": True}, passed=True,
                          ts=datetime.now(timezone.utc) - timedelta(days=200)))
    db.commit()

    decay_live_authorization(db, account)
    db.commit()
    db.refresh(account)
    assert account.live_permitted is False


# -- §56: terminal token rotation --------------------------------------------------

def test_terminal_token_rotation(client, auth, db, user):
    import hashlib

    from app.models.fleet import Machine, MT5Server, Terminal

    machine = Machine(owner_id=user.id, name="m", fingerprint="f-1")
    db.add(machine)
    db.flush()
    server = MT5Server(name="S")
    db.add(server)
    db.flush()
    terminal = Terminal(machine_id=machine.id, server_id=server.id, login="1",
                        token_hash=hashlib.sha256(b"old").hexdigest())
    db.add(terminal)
    db.commit()

    resp = client.post(f"/api/fleet/terminals/{terminal.id}/rotate-token", headers=auth)
    assert resp.status_code == 200
    new_token = resp.json()["token"]
    assert len(new_token) >= 32

    db.refresh(terminal)
    assert terminal.token_hash == hashlib.sha256(new_token.encode()).hexdigest()
    assert terminal.token_hash != hashlib.sha256(b"old").hexdigest()


def test_the_terminal_can_read_the_whole_ceremony_state(client, auth, db, account,
                                                        monkeypatch):
    """The panel on `/kill` renders from `GET …/live-ceremony` alone.

    Every key it reads is asserted here, so a rename on the core side breaks a
    test instead of leaving "Confirm" permanently disabled on a screen nobody
    loads in CI.
    """
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "live_ceremony_cooling_s", 6 * 3600)
    blank = client.get(f"/api/accounts/{account.id}/live-ceremony", headers=auth).json()
    assert blank["expected_phrase"] == f"TRADE LIVE {account.label.upper()}"
    assert blank["pending"] is None and blank["live_permitted"] is False
    assert blank["totp_required"] is False

    client.post(f"/api/accounts/{account.id}/live-ceremony", headers=auth,
                json={**CHECKLIST, "phrase": f"TRADE LIVE {account.label.upper()}"})
    state = client.get(f"/api/accounts/{account.id}/live-ceremony", headers=auth).json()
    assert state["pending"]["ceremony_id"]
    assert state["pending"]["grants_at"]
    assert state["pending"]["ready"] is False          # the delay is running
    assert state["pending"]["requested_at"]

    # once it has elapsed, the panel is told it may confirm
    record = db.query(CeremonyRecord).order_by(CeremonyRecord.id.desc()).first()
    record.checklist = {**record.checklist, "requested_at": "2020-01-01T00:00:00+00:00"}
    db.commit()
    ready = client.get(f"/api/accounts/{account.id}/live-ceremony", headers=auth).json()
    assert ready["pending"]["ready"] is True
