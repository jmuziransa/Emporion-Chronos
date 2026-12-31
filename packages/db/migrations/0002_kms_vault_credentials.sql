-- 0002 — KMS vault references (D17, §23.1.1, §56.4).
--
-- HARD BOUNDARY: the boot-env KEK material itself is NEVER stored here —
-- only its metadata. Per-account DEKs are sealed by that KEK; plaintext
-- venue credentials exist only inside adapter process memory. The
-- credential_access_log is the user-facing transparency log (§56.7).

-- Key metadata only: id, algorithm, lifecycle. No key material, ever.
CREATE TABLE kms_keys (
  id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  -- Human-readable key id, e.g. kek-0001 (VAULT_KEK_ID in .env).
  key_id      text NOT NULL UNIQUE,
  algorithm   text NOT NULL CHECK (algorithm = 'aes-256-gcm'),
  created_at  timestamptz NOT NULL DEFAULT now(),
  retired_at  timestamptz,
  created_by  text NOT NULL DEFAULT current_user
);

-- One envelope per sealed secret: DEK wrapped by the KEK + ciphertext.
CREATE TABLE credential_envelopes (
  id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  owner_user_id     uuid NOT NULL REFERENCES users (id),
  -- NULL for platform-level secrets; set for per-account venue credentials.
  venue_account_id  uuid,
  kms_key_id        uuid NOT NULL REFERENCES kms_keys (id),
  -- DEK sealed by the KEK (AES-256-GCM).
  wrapped_dek       bytea NOT NULL,
  aead_nonce        bytea NOT NULL,
  ciphertext        bytea NOT NULL,
  version           integer NOT NULL DEFAULT 1,
  created_at        timestamptz NOT NULL DEFAULT now(),
  rotated_at        timestamptz
);
CREATE INDEX credential_envelopes_owner_idx ON credential_envelopes (owner_user_id);
CREATE INDEX credential_envelopes_account_idx ON credential_envelopes (venue_account_id);

-- Transparency log: who unsealed which envelope, when, and why. Append-only
-- (INSERT/SELECT granted in 0016; no UPDATE/DELETE for emporion_app).
CREATE TABLE credential_access_log (
  id                   bigint PRIMARY KEY GENERATED ALWAYS AS IDENTITY,
  envelope_id          uuid NOT NULL REFERENCES credential_envelopes (id),
  accessed_by_user_id  uuid NOT NULL REFERENCES users (id),
  purpose              text NOT NULL,
  ts                   timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX credential_access_log_envelope_idx ON credential_access_log (envelope_id, ts);
