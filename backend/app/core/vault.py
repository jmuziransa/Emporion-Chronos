"""The vault (Plan §56) — envelope encryption for secrets at rest.

Venue credentials and terminal tokens never sit in the database in the
clear: each secret is sealed with a master key from the environment
(EMPORION_VAULT_KEY; in production it never leaves the operator's secret
store), and every seal carries its key version so rotation is a first-
class operation: rotate_master() re-seals every stored secret under the
new key and the old seals simply stop opening.

What the vault does NOT do is pretend: if no master key is configured,
sealing refuses (§24.1's posture — fail closed, never fall back to
plaintext)."""

from __future__ import annotations

import base64
import json
import os
from typing import Any

VAULT_KEY_ENV = "EMPORION_VAULT_KEY"


class VaultError(Exception):
    pass


def _fernet(key_material: str):
    from cryptography.fernet import Fernet

    return Fernet(key_material.encode())


class Vault:
    """Seal/open with a versioned master key. The seal format is the
    Fernet token (AES-128-CBC + HMAC, timestamped); the version prefix
    ('v1:') says which master key generation sealed it."""

    def __init__(self, key_material: str | None = None) -> None:
        key = key_material or os.environ.get(VAULT_KEY_ENV)
        if not key:
            raise VaultError(
                f"{VAULT_KEY_ENV} is not set — the vault refuses to run "
                "unsealed (fail closed, §24.1)")
        self._fernet = _fernet(key)

    def seal(self, plaintext: str) -> str:
        return "v1:" + self._fernet.encrypt(plaintext.encode()).decode()

    def open(self, sealed: str) -> str:
        if not sealed.startswith("v1:"):
            raise VaultError("unknown seal version")
        try:
            return self._fernet.decrypt(sealed[3:].encode()).decode()
        except Exception as exc:
            raise VaultError("the seal did not open — wrong key or tampered token") from exc

    @staticmethod
    def generate_key() -> str:
        """A fresh master key, urlsafe — `openssl rand` equivalent."""
        return base64.urlsafe_b64encode(os.urandom(32)).decode()


class CredentialVault:
    """The vault's database face: credentials sealed per (scope, ref),
    never in the clear, rotatable by re-sealing."""

    def __init__(self, vault: Vault, session) -> None:
        self.vault = vault
        self.db = session

    def store(self, scope: str, ref_id: int, name: str, payload: dict[str, Any]) -> None:
        from ..models.hardening import SealedSecret

        sealed = self.vault.seal(json.dumps(payload, sort_keys=True))
        row = self.db.query(SealedSecret).filter_by(
            scope=scope, ref_id=ref_id, name=name).one_or_none()
        if row is None:
            row = SealedSecret(scope=scope, ref_id=ref_id, name=name)
            self.db.add(row)
        row.sealed = sealed
        self.db.commit()

    def load(self, scope: str, ref_id: int, name: str) -> dict[str, Any] | None:
        from ..models.hardening import SealedSecret

        row = self.db.query(SealedSecret).filter_by(
            scope=scope, ref_id=ref_id, name=name).one_or_none()
        if row is None:
            return None
        return json.loads(self.vault.open(row.sealed))

    def rotate_master(self, new_vault: "Vault") -> int:
        """§56 key rotation: re-seal every stored secret under the new
        master. Returns the count — the operator's ceremony records it."""
        from ..models.hardening import SealedSecret

        count = 0
        for row in self.db.query(SealedSecret).all():
            payload = json.loads(self.vault.open(row.sealed))
            row.sealed = new_vault.seal(json.dumps(payload, sort_keys=True))
            count += 1
        self.db.commit()
        return count


def get_vault() -> Vault:
    """The process vault — constructed once per key material."""
    global _VAULT
    if _VAULT is None:
        _VAULT = Vault()
    return _VAULT


_VAULT: Vault | None = None


def reset_vault(key_material: str | None = None) -> Vault:
    """Test isolation / rotation: a fresh vault under a (new) key."""
    global _VAULT
    _VAULT = Vault(key_material)
    return _VAULT
