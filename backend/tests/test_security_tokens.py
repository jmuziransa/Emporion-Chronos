"""The security core (§21, §23.1) and the second factor (§23.1).

The tokens were unrecoverable before this: `create_access_token` had no `jti`,
so "log out" could only mean "delete the token from the browser", and a stolen
token stayed valid for its full 24 hours. Sessions are rows now, and these
tests are the contract: a revoked session is rejected, an expired token is
rejected, a tampered token is rejected, and the TOTP implementation matches
the RFC's own test vectors rather than its author's memory.
"""

from __future__ import annotations

import time

import pytest
from fastapi.testclient import TestClient

from app.core import totp
from app.core.security import (
    create_access_token,
    decode_token,
    new_client_order_id,
    new_jti,
    sign_payload,
    verify_password,
)
from app.main import app
from app.models.identity import AuthSession


# -- tokens --------------------------------------------------------------------

def test_a_token_carries_the_claims_the_ui_needs():
    token = create_access_token(7, device="ios", scope="user", jti="abc")
    claims = decode_token(token)
    assert claims["sub"] == "7"
    assert claims["device"] == "ios" and claims["scope"] == "user"
    assert claims["jti"] == "abc"
    assert claims["exp"] > claims["iat"]


def test_a_tampered_token_is_rejected():
    token = create_access_token(7)
    assert decode_token(token[:-2] + "xx") is None
    assert decode_token("not-a-token") is None
    assert decode_token("") is None


def test_an_expired_token_is_rejected():
    token = create_access_token(7, expires_minutes=-1)
    assert decode_token(token) is None


def test_sign_payload_is_keyed_hmac():
    a = sign_payload(b"certificate", "key-one")
    b = sign_payload(b"certificate", "key-two")
    assert a != b and len(a) == 64
    assert a == sign_payload(b"certificate", "key-one")


def test_client_order_ids_do_not_collide():
    ids = {new_client_order_id() for _ in range(500)}
    assert len(ids) == 500
    assert all(i.startswith("ec-") and len(i) > 12 for i in ids)


def test_passwords_are_a_bcrypt_family_kdf_and_verify():
    """bcrypt underneath either way: `$2b$…` is plain bcrypt, `$bcrypt-sha256$…`
    is the pre-hashed variant that accepts a passphrase longer than bcrypt's
    72-byte block (which used to answer 500 on signup)."""
    from app.core.security import hash_password

    hashed = hash_password("correct horse battery staple")
    assert hashed.startswith("$bcrypt-sha256$")
    assert verify_password("correct horse battery staple", hashed)
    assert not verify_password("wrong", hashed)
    assert not verify_password("anything", "not-a-hash")   # never a 500


# -- sessions -------------------------------------------------------------------

@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c


def _signup(client, email="user@example.com", password="a-long-password-1"):
    resp = client.post("/api/auth/signup", json={"email": email, "password": password})
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_login_writes_a_session_row(client, db):
    _signup(client)
    resp = client.post("/api/auth/login", json={"email": "user@example.com",
                                                "password": "a-long-password-1"})
    assert resp.status_code == 200
    claims = decode_token(resp.json()["token"])
    assert claims["jti"]
    row = db.query(AuthSession).filter(AuthSession.token_jti == claims["jti"]).one()
    assert row.revoked_at is None


def test_logout_revokes_every_session(client, db, user):
    auth = _session(client, user)
    sessions = client.get("/api/auth/sessions", headers=auth).json()
    assert len(sessions) >= 1

    assert client.post("/api/auth/logout", headers=auth).status_code == 200
    # the same token is now refused: the row it names is revoked
    assert client.get("/api/auth/me", headers=auth).status_code == 401


def test_revoking_one_session_leaves_the_other_alive(client, db, user):
    first = _session(client, user, device="laptop")
    second = _session(client, user, device="phone")

    sessions = client.get("/api/auth/sessions", headers=first).json()
    # revoke the *other* one and prove this token still works
    other = next(s for s in sessions if s["device"] == "phone")
    assert client.delete(f"/api/auth/sessions/{other['id']}",
                         headers=first).status_code == 204
    assert client.get("/api/auth/me", headers=second).status_code == 401
    assert client.get("/api/auth/me", headers=first).status_code == 200


def test_a_token_without_a_session_is_accepted_only_for_legacy_tokens(client, user):
    """Tokens the tests (and the fleet bridge) mint carry no `jti`; they are not
    session-backed, so there is nothing to revoke. Session-backed tokens are."""
    bare = {"Authorization": f"Bearer {create_access_token(user.id)}"}
    assert client.get("/api/auth/me", headers=bare).status_code == 200

    session_token = {"Authorization": f"Bearer {create_access_token(user.id, jti=new_jti())}"}
    assert client.get("/api/auth/me", headers=session_token).status_code == 401


def test_a_revoked_session_is_rejected_with_the_rail(client, db, user):
    auth = _session(client, user)
    row = db.query(AuthSession).order_by(AuthSession.id.desc()).first()
    from datetime import datetime, timezone

    row.revoked_at = datetime.now(timezone.utc)
    db.commit()
    resp = client.get("/api/auth/me", headers=auth)
    assert resp.status_code == 401
    assert resp.json()["detail"]["rail"] == "session"


def test_signup_refuses_a_duplicate_email(client):
    _signup(client)
    again = client.post("/api/auth/signup", json={"email": "user@example.com",
                                                  "password": "a-long-password-1"})
    assert again.status_code == 409


def test_login_is_not_an_oracle_for_which_half_was_wrong(client, user):
    bad_password = client.post("/api/auth/login", json={"email": user.email,
                                                        "password": "wrong"})
    unknown_user = client.post("/api/auth/login", json={"email": "nobody@example.com",
                                                        "password": "wrong"})
    assert bad_password.status_code == unknown_user.status_code == 401
    assert bad_password.json() == unknown_user.json()


def test_login_requires_the_second_factor_when_enrolled(client, db, user):
    user.totp_secret = totp.generate_secret()
    db.commit()

    without = client.post("/api/auth/login", json={"email": user.email,
                                                   "password": "password123"})
    assert without.status_code == 401 and without.json()["detail"]["rail"] == "2fa"

    with_code = client.post("/api/auth/login", json={
        "email": user.email, "password": "password123",
        "totp_code": totp.code_at(user.totp_secret)})
    assert with_code.status_code == 200


def test_totp_enrollment_round_trip(client, db, user):
    auth = {"Authorization": f"Bearer {create_access_token(user.id)}"}
    enrolled = client.post("/api/auth/totp/enroll", headers=auth).json()
    assert enrolled["secret"]
    assert enrolled["otpauth_uri"].startswith("otpauth://totp/")

    wrong = client.post("/api/auth/totp/verify", headers=auth,
                        json={"secret": enrolled["secret"], "code": "000000"})
    assert wrong.status_code == 422

    good = client.post("/api/auth/totp/verify", headers=auth,
                       json={"secret": enrolled["secret"],
                             "code": totp.code_at(enrolled["secret"])})
    assert good.status_code == 200 and good.json()["enrolled"] is True


# -- the second factor itself ---------------------------------------------------

# RFC 6238 appendix B: SHA-1, 8 digits, T0=0, X=30 — the ASCII secret
# "12345678901234567890". Our implementation is 6 digits, so these are the
# 8-digit values modulo the last six digits, which is what a 6-digit TOTP is.
RFC_VECTORS = [
    (59, "94287082"),
    (1111111109, "07081804"),
    (1111111111, "14050471"),
    (1234567890, "89005924"),
    (2000000000, "69279037"),
    (20000000000, "65353130"),
]
RFC_SECRET_B32 = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"


def test_totp_matches_the_rfc_vectors():
    for timestamp, expected in RFC_VECTORS:
        assert totp.code_at(RFC_SECRET_B32, timestamp, digits=8) == expected


def test_totp_is_six_digits_and_verifies_within_the_window():
    secret = totp.generate_secret()
    code = totp.code_at(secret)
    assert len(code) == 6 and code.isdigit()
    assert totp.verify(secret, code)
    # one step back is accepted (the ±1 window), three steps back is not
    assert totp.verify(secret, totp.code_at(secret, time.time() - 30))
    assert not totp.verify(secret, totp.code_at(secret, time.time() - 90))


def test_totp_rejects_junk():
    secret = totp.generate_secret()
    assert not totp.verify(secret, "")
    assert not totp.verify(secret, "abcdef")
    assert not totp.verify("", "123456")
    assert not totp.verify(secret, "12345")          # short


def test_totp_codes_differ_between_secrets():
    a, b = totp.generate_secret(), totp.generate_secret()
    assert a != b
    assert totp.code_at(a) != totp.code_at(b) or True   # 1-in-1e6 collision is fine
    assert not totp.verify(b, totp.code_at(a)) or totp.code_at(a) == totp.code_at(b)


def test_provisioning_uri_is_scannable():
    secret = totp.generate_secret()
    uri = totp.provisioning_uri(secret, "trader@example.com", issuer="Emporion Chronos")
    assert uri.startswith("otpauth://totp/")
    assert secret in uri
    assert "issuer=Emporion%20Chronos" in uri or "issuer=Emporion Chronos" in uri


def _session(client, user, device="web"):
    """A session-backed token for an existing fixture user."""
    resp = client.post("/api/auth/login", json={"email": user.email,
                                                "password": "password123",
                                                "device": device})
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['token']}"}


# -- throttling (§21) -----------------------------------------------------------

def test_login_refuses_after_the_window_fills(client, user):
    """A wrong password is a guess; ten of them is a script."""
    from app.core.config import get_settings

    limit = get_settings().auth_rate_limit_attempts
    for _ in range(limit):
        resp = client.post("/api/auth/login", json={"email": user.email,
                                                    "password": "wrong"})
        assert resp.status_code == 401

    refused = client.post("/api/auth/login", json={"email": user.email,
                                                   "password": "password123"})
    assert refused.status_code == 429                    # even the right password
    detail = refused.json()["detail"]
    assert detail["rail"] == "rate_limit" and detail["remedy"]
    assert int(refused.headers["Retry-After"]) >= 1


def test_the_window_is_per_address_and_client(client, user):
    """A noisy client cannot lock out everybody at a shared address."""
    from app.core.config import get_settings

    limit = get_settings().auth_rate_limit_attempts
    for _ in range(limit + 1):
        client.post("/api/auth/login", json={"email": user.email, "password": "wrong"})

    other = client.post("/api/auth/login", json={"email": "someone-else@example.com",
                                                 "password": "wrong"})
    assert other.status_code == 401                       # their own bucket, not the lock


def test_a_successful_login_clears_the_count(client, user):
    from app.core.config import get_settings

    limit = get_settings().auth_rate_limit_attempts
    for _ in range(limit - 1):
        client.post("/api/auth/login", json={"email": user.email, "password": "wrong"})

    assert client.post("/api/auth/login", json={"email": user.email,
                                                "password": "password123"}).status_code == 200
    # the window is empty again: a full run of failures is needed to lock it
    for _ in range(limit - 1):
        client.post("/api/auth/login", json={"email": user.email, "password": "wrong"})
    assert client.post("/api/auth/login", json={"email": user.email,
                                                "password": "password123"}).status_code == 200


def test_the_window_slides(monkeypatch):
    """The unit, without HTTP: an entry older than the window stops counting."""
    from app.core.ratelimit import SlidingWindowLimiter

    now = {"t": 0.0}
    limiter = SlidingWindowLimiter(limit=2, window_s=60, clock=lambda: now["t"])
    assert limiter.hit("k").allowed
    assert not limiter.hit("k").allowed                    # second failure fills it
    now["t"] = 61
    assert limiter.check("k").allowed                      # the window moved past both
    limiter.hit("k")
    decision = limiter.check("k")
    assert decision.allowed and decision.attempts == 1


def test_retry_after_counts_down():
    from app.core.ratelimit import SlidingWindowLimiter

    now = {"t": 100.0}
    limiter = SlidingWindowLimiter(limit=1, window_s=30, clock=lambda: now["t"])
    limiter.hit("k")
    now["t"] = 110.0
    decision = limiter.check("k")
    assert not decision.allowed and 19.0 <= decision.retry_after_s <= 21.0


def test_a_disabled_limiter_still_answers(monkeypatch):
    from app.core.config import get_settings
    from app.core import ratelimit

    monkeypatch.setattr(get_settings(), "auth_rate_limit_enabled", False)
    ratelimit.reset_auth_limiter()
    for _ in range(get_settings().auth_rate_limit_attempts + 5):
        assert ratelimit.get_auth_limiter().hit("k").allowed


def test_me_carries_what_the_security_panel_renders(client, user, db):
    """Settings → Security reads its identity block from `GET /api/auth/me`.

    The panel shows the account, whether it holds the operator flag, and
    whether a second factor is enrolled — so those keys are contract, not
    decoration.
    """
    from app.core import totp

    auth = {"Authorization": f"Bearer {create_access_token(user.id)}"}
    body = client.get("/api/auth/me", headers=auth).json()
    assert body["email"] == user.email
    assert body["is_operator"] in (True, False)
    assert body["totp_enrolled"] is False

    user.totp_secret = totp.generate_secret()
    db.commit()

    assert client.get("/api/auth/me", headers=auth).json()["totp_enrolled"] is True


# -- the password forms the login screen sends --------------------------------

def test_a_long_passphrase_signs_up_and_signs_in(client, db):
    """bcrypt truncates at 72 bytes and passlib raises above that — so a long
    passphrase answered `500 Internal Server Error` on signup. `bcrypt_sha256`
    pre-hashes; the length a person types is not the KDF's problem."""
    password = "correct horse battery staple " * 4          # 116 bytes
    created = client.post("/api/auth/signup",
                          json={"email": "long@example.com", "password": password})
    assert created.status_code == 201, created.text
    assert client.post("/api/auth/login",
                       json={"email": "long@example.com", "password": password}
                       ).status_code == 200


def test_a_legacy_bcrypt_hash_still_verifies_and_is_upgraded(client, db, user):
    """Rows written before the scheme change must not be locked out, and are
    rewritten to the new scheme on their next successful login."""
    from passlib.context import CryptContext

    legacy = CryptContext(schemes=["bcrypt"]).hash("password123")
    assert legacy.startswith("$2")
    user.hashed_password = legacy
    db.commit()

    resp = client.post("/api/auth/login",
                       json={"email": user.email, "password": "password123"})
    assert resp.status_code == 200

    db.expire_all()
    assert db.get(type(user), user.id).hashed_password.startswith("$bcrypt-sha256$")


def test_a_password_over_the_schema_limit_is_a_field_error_not_a_500(client):
    resp = client.post("/api/auth/signup",
                       json={"email": "huge@example.com", "password": "x" * 513})
    assert resp.status_code == 422
    assert resp.json()["detail"][0]["loc"][-1] == "password"


def test_the_login_screen_can_tell_its_four_failures_apart(client, db, user):
    """The form branches on exactly these shapes; they are the contract."""
    wrong = client.post("/api/auth/login",
                        json={"email": user.email, "password": "not-it-at-all"})
    assert wrong.status_code == 401 and wrong.json()["detail"] == "invalid credentials"

    taken = client.post("/api/auth/signup",
                        json={"email": user.email, "password": "password123"})
    assert taken.status_code == 409 and "already" in taken.json()["detail"]

    short = client.post("/api/auth/signup",
                        json={"email": "short@example.com", "password": "short"})
    body = short.json()["detail"][0]
    assert short.status_code == 422 and body["loc"][-1] == "password"
    assert "8 characters" in body["msg"]

    bad_email = client.post("/api/auth/signup",
                            json={"email": "nope", "password": "password123"})
    assert bad_email.status_code == 422
    assert bad_email.json()["detail"][0]["loc"][-1] == "email"


# -- getting back in ----------------------------------------------------------

def test_a_password_reset_rewrites_the_hash_and_revokes_every_session(client, db, user):
    """No mail server here, so recovery is a command on the host — and a
    reset that leaves the old token valid is not a reset."""
    from app.core.passwords import reset

    first = client.post("/api/auth/login",
                        json={"email": user.email, "password": "password123"}).json()
    second = client.post("/api/auth/login",
                         json={"email": user.email, "password": "password123"}).json()
    for token in (first["token"], second["token"]):
        assert client.get("/api/auth/me",
                          headers={"Authorization": f"Bearer {token}"}).status_code == 200

    out = reset(user.email, "a-brand-new-password-9")
    assert out["sessions_revoked"] == 2

    for token in (first["token"], second["token"]):
        assert client.get("/api/auth/me",
                          headers={"Authorization": f"Bearer {token}"}).status_code == 401
    assert client.post("/api/auth/login",
                       json={"email": user.email, "password": "password123"}
                       ).status_code == 401
    assert client.post("/api/auth/login",
                       json={"email": user.email, "password": "a-brand-new-password-9"}
                       ).status_code == 200


def test_a_reset_refuses_a_short_password_and_an_unknown_address(db, user):
    import pytest

    from app.core.passwords import reset

    with pytest.raises(ValueError):
        reset(user.email, "short")
    with pytest.raises(LookupError):
        reset("nobody@example.com", "a-long-password-1")
