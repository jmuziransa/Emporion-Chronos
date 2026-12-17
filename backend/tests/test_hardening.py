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


def test_ceremony_grants_live_permitted_on_the_chain(client, auth, db, account):
    resp = client.post(f"/api/accounts/{account.id}/live-ceremony", headers=auth, json={
        "attestations_reviewed": True, "rails_reviewed": True,
        "kill_switch_tested": True, "costs_understood": True,
        "live_consequences_acknowledged": True,
    })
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
    resp = client.post(f"/api/accounts/{account.id}/live-ceremony", headers=auth, json={
        "attestations_reviewed": True, "rails_reviewed": True,
        "kill_switch_tested": True, "costs_understood": True,
        "live_consequences_acknowledged": True,
    })
    assert resp.json()["passed"] is False
    assert "attestations" in resp.json()["missing"]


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
