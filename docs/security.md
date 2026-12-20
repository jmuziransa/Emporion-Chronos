# Security (Plan §21, §23, §56)

What the platform actually enforces, where the enforcement lives, and what it
deliberately does not do yet. Every claim below names the code that makes it
true; if a claim stops being true, this file is wrong and the test that guards
it is the one that failed.

---

## 1. The signing key (§23.1)

| Setting | Default | Production |
| --- | --- | --- |
| `EMPORION_SECRET_KEY` | `dev-secret-change-me` | 32+ random bytes |
| `EMPORION_REQUIRE_STRONG_SECRET` | `false` | `true` (compose sets it) |

`core/security.py:assert_secret_strength()` runs **before the database is
opened** in the app's lifespan (`main.py`). With the switch on, the dev
placeholder or a key under 32 bytes is a startup failure — not a warning in a
log nobody reads. `tests/test_config.py` asserts both directions.

Generate one:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

## 1a. Passwords (§21)

Hashed with **bcrypt** (`core/security.py`), never stored or logged in clear.
The scheme is `bcrypt_sha256` — bcrypt over a SHA-256 of the password — for one
concrete reason: bcrypt silently truncates at 72 bytes and `passlib` **raises**
above it, so a long passphrase answered `500 Internal Server Error` on signup
while a truncated one silently weakened the credential. The pre-hash removes
the ceiling without changing the cost.

Plain `bcrypt` rows (`$2b$…`) stay readable as a second scheme, so nobody
written before the change is locked out, and `verify_and_update_password`
rewrites them to the new scheme on their next successful login — the upgrade
happens where the password is known, not in a migration. Both paths are
covered by `tests/test_security_tokens.py`.

Signup caps the field at 512 characters (a request body is not a place to
accept a megabyte of "password") and the API rejects a short one as a `422`
naming the field, which the login screen renders under the input rather than
as a JSON blob.

**Recovery is local, because there is no mail server.** An operator on the
host runs

```bash
cd backend && python -m app.core.passwords reset you@example.com
```

which reads the new password from the terminal (not from an argument, which
would land in shell history and `ps`), applies the same length rule the API
does, rewrites the hash, **revokes that account's sessions** and appends
`auth/password_reset` to the audit chain. A reset that leaves a stolen token
working is not a reset — `tests/test_security_tokens.py` asserts exactly that.

## 2. Sessions and revocation (§23.1)

Every token minted by `POST /api/auth/login` or `POST /api/auth/signup` carries
a `jti` and is written to the `auth_sessions` table in the same motion
(`api/auth.py:_start_session`). `api/deps.py:get_current_user` resolves the
`jti` on every request and rejects a revoked or unknown session with a
rail-shaped 401 (`rail: "session"`).

| Call | Effect |
| --- | --- |
| `GET /api/auth/sessions` | the device list, with the times |
| `DELETE /api/auth/sessions/{id}` | sign one device out |
| `POST /api/auth/logout` | sign every device out |

Tokens **without** a `jti` are accepted only when they name no session — that
is the shape the MT5 bridge and the test suite mint. They are not revocable,
which is exactly why the login path never produces them.

## 3. The second factor (§23.1, §23.3)

`core/totp.py` is RFC 6238 (SHA-1, 6 digits, 30-second step, ±1 step window);
`tests/test_security_tokens.py` checks it against the RFC's own vectors rather
than against itself.

* `POST /api/auth/totp/enroll` issues a secret and an `otpauth://` URI and
  **does not store it**.
* `POST /api/auth/totp/verify` stores it only once a code proves the
  authenticator can compute one — a mistyped enrollment cannot lock anyone out.
* `POST /api/auth/totp/disable` requires a current code.
* `POST /api/auth/login` demands a code whenever the user has enrolled.

## 3a. Credential throttling (§21)

`POST /api/auth/login` counts **failures** per address+client
(`core/ratelimit.py`, `client_key`). Ten wrong passwords inside five minutes
is `429` with `rail: "rate_limit"`, a reason, a `Retry-After`, and the wait in
the body — even when the next guess would have been right. A *successful*
login clears the count, so an attacker cannot lock a real user out by guessing
at their address; the bucket is address-scoped so one client cannot lock out
an office behind a NAT.

Sized by `EMPORION_AUTH_RATE_LIMIT_ATTEMPTS` (10),
`EMPORION_AUTH_RATE_LIMIT_WINDOW_S` (300) and switched by
`EMPORION_AUTH_RATE_LIMIT_ENABLED`. Tests: `tests/test_security_tokens.py`
(the window, the slide, the clearing, and the disabled case).

## 4. The live-trading ceremony (§23.3)

Two steps with a cooling delay between them, in `api/hardening.py`:

1. `POST /api/accounts/{id}/live-ceremony` — five answered checklist items, a
   **typed** phrase (`TRADE LIVE <ACCOUNT LABEL>`), and a TOTP code when
   enrolled. Writes a `passed=false` `ceremony_records` row and an audit event
   `ceremony/requested`. Nothing is granted.
2. `POST /api/accounts/{id}/live-ceremony/confirm` — after
   `EMPORION_LIVE_CEREMONY_COOLING_S` (24 h by default) has elapsed, with a
   fresh code. Only then does `accounts.live_permitted` flip, with a
   `ceremony/granted` audit event.

An authorization **decays** after `EMPORION_LIVE_AUTHORIZATION_VALID_DAYS`
(180): `decay_live_authorization` runs on every account read and revokes it,
auditing `event: "expired"`. A permission granted in March is not a permission
in December.

## 5. Sealed credentials (§56)

`core/vault.py` is envelope encryption (AES-GCM under a data key, data key
wrapped by `EMPORION_VAULT_KEY`). `CredentialVault` stores payloads as
`v1:<ciphertext>`; the API lists **names only**, never payloads. Rotation is
`CredentialVault.rotate_master(new_vault)`, which re-seals every row and leaves
the old vault unable to open them (tested).

**Unset vault key = no credential storage.** The API answers 503 with that
remedy rather than falling back to plaintext.

## 6. The notebook kernel (§53.3, §53.5)

The kernel executes SQL that a user wrote, so it is treated as untrusted:

* the archive's partitions are materialized into in-memory tables by a trusted
  connection, **then** `enable_external_access=false` and
  `lock_configuration=true` are set — after which `read_text`, `read_csv`,
  `read_parquet`, `glob`, `ATTACH`, `COPY` and extension loading all fail at
  DuckDB's own layer;
* if the lock cannot be set, the run is recorded and **no cell executes**;
* one statement per cell, `SELECT`/`WITH` only, a function allowlist, and a
  forbidden-identifier list run before the engine sees the SQL;
* query, wall-clock, row and memory budgets are enforced and reported in the
  output.

The escape this replaced: `SELECT * FROM read_text('/proc/self/environ')`
passed the old keyword blocklist and returned `EMPORION_VAULT_KEY`,
`EMPORION_SECRET_KEY` and every DSN. `tests/test_notebook_isolation.py` keeps
that door shut.

**Still open (D5's second half):** one container per kernel. The process-level
isolation above makes the *data plane* unreachable; it does not make a
malicious query harmless to the core process (a query can still burn its
CPU/memory slice). The plan's target is a kernel container with a read-only
mount of the Parquet archive and no network. Until that lands, notebooks are
trusted-user research tools, and the workspace must not be multi-tenant on the
notebook route.

## 7. Who is an operator (§23.5)

`accounts`-level operations are the user's own; **platform** operations are
the operator's:

| Operator only | Why |
| --- | --- |
| `GET /api/audit/verify` | the chain proves integrity; verifying it is an audit act |
| `POST /api/kill` with `level: "platform"`, and clearing it | it halts every user |
| `POST /api/market/instruments` | it changes what every account can trade |
| fleet enrolment and token rotation | it authorizes a terminal to trade |

A self-hosted install needs an operator on day one, so the **first** signup
gets `is_operator` when `EMPORION_ALLOW_FIRST_USER_OPERATOR` is on (compose
defaults it on). Turn the switch off once that account exists — the flag is
never granted automatically again.

### 7a. Where the terminal shows this

The API is the enforcement; the terminal must not be a place where a rule
disappears. Every surface below exists because one of these rules was
reachable by `curl` and invisible in the UI:

| Surface | Shows |
| --- | --- |
| `/login` | two explicit modes (sign in / create account), inline field errors for every `422`, `401` shown as "wrong email or password" instead of a page reload, `401 {rail: "2fa"}` opening the authenticator field and retrying with `totp_code`, `429 {rail: "rate_limit"}` showing the wait, `409` pointing at sign-in, confirmation of the password on signup, and a route onward that matches reality (onboarding when the account has no accounts yet) |
| Settings → Security (`components/SecurityPanel.tsx`) | the account and its `is_operator`, 2FA enroll → verify → disable (a secret is kept only once a code proves it), the `auth_sessions` list with per-device revoke, every failure as `reason` + `remedy` |
| Settings → Log out | `POST /api/auth/logout` first (server revoke), then the local token — the local clear happens even when the revoke cannot |
| `/kill` (`components/LiveCeremony.tsx`) | the ceremony for live accounts: checklist, typed phrase (echoed back by the server, never guessed), code, `grants_at`, `confirm` disabled until the cooling delay elapses, and the 425 during the wait shown as the hours left |
| `/trade` | a live account without authorization says "live orders are locked — earn live authorization" instead of leaving the user to a rejected order |
| Kill switch widget | a **platform** switch is visible to everyone it stops, but only an operator is offered the release; a failed set/release shows its rail |

## 8. Tenant separation

Where the API filters by owner, it filters by owner on **every** path, and the
tests assert 404 rather than 403 for someone else's resource (existence is not
information either):

* accounts, orders, positions, fills — `_own_account` on every route;
* `GET /api/kill` returns the platform switch, the caller's venues, and the
  caller's accounts — another user's account halt and its reason are not
  returned;
* copy groups require both the leader and the follower account to be owned by
  the caller, and refuse self-copy;
* credentials are listed by name, for accounts the caller owns.

## 9. What this document does not cover

* **Transport.** TLS is the edge's job (§30.6, D43); the core speaks plain HTTP
  inside the compose network, which is why it must never be published directly.
* **At rest.** Postgres' encryption and the volume's keys belong to the
  operator's platform, not this process.
* **Rate limiting beyond authentication.** The credential surface is throttled
  (§3 below); the rest of the API is not, and the plan asks for it per-surface
  in §29. Until then, put the API behind the edge's limiter. The limiter's
  window is also per process: one core process (what compose runs) means one
  window; a multi-worker deployment must move it to Redis — `core/ratelimit.py`
  exposes `check`/`hit`/`clear`, so that is a local change.
* **Vendor SDKs.** `assistance/` is reference material, never imported
  (`scripts/check_manifest.py`, `THIRD-PARTY-NOTICES.md`).
