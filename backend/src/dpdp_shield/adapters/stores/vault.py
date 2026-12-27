"""Encrypted Postgres vault for PII values.

Real values are stored encrypted at rest (Fernet), scoped by ``user_id``.
Only tokens leave this module.
"""

from __future__ import annotations

from cryptography.fernet import Fernet
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from dpdp_shield.adapters.stores.models.vault import VaultEntry
from dpdp_shield.domain.models import ErasureReceipt
from dpdp_shield.domain.ports import ErasureStore, Vault


class PostgresVault(Vault, ErasureStore):
    """Postgres-backed encrypted vault.

    Every stored record carries a ``user_id``. Values are encrypted with
    Fernet before being written to Postgres and decrypted only when retrieved
    by the owning user.
    """

    def __init__(self, session: Session, encryption_key: str) -> None:
        self._session = session
        key = encryption_key.encode() if isinstance(encryption_key, str) else encryption_key
        self._fernet = Fernet(key)

    def _next_number(self, user_id: str, kind: str) -> int:
        prefix = f"<{kind.upper()}_"
        count = self._session.scalar(
            select(func.count())
            .select_from(VaultEntry)
            .where(
                VaultEntry.user_id == user_id,
                VaultEntry.token.like(prefix + "%"),
            )
        )
        return (count or 0) + 1

    def store(self, user_id: str, kind: str, value: str) -> str:
        """Encrypt and store ``value`` for ``user_id``, returning a token."""
        token = f"<{kind.upper()}_{self._next_number(user_id, kind)}>"
        encrypted = self._fernet.encrypt(value.encode("utf-8")).decode("utf-8")
        stmt = (
            pg_insert(VaultEntry)
            .values(
                user_id=user_id,
                token=token,
                kind=kind,
                encrypted_value=encrypted,
            )
            .on_conflict_do_update(
                index_elements=["user_id", "token"],
                set_={"kind": kind, "encrypted_value": encrypted},
            )
        )
        self._session.execute(stmt)
        self._session.commit()
        return token

    def retrieve(self, user_id: str, token: str) -> str | None:
        """Return the original value for ``token`` owned by ``user_id``.

        Returns ``None`` if unknown or owned by another user.
        """
        encrypted = self._session.scalar(
            select(VaultEntry.encrypted_value).where(
                VaultEntry.user_id == user_id,
                VaultEntry.token == token,
            )
        )
        if encrypted is None:
            return None
        return self._fernet.decrypt(encrypted.encode("utf-8")).decode("utf-8")

    def delete_user(self, user_id: str) -> int:
        """Delete all vault entries for ``user_id``. Returns count deleted."""
        result = self._session.execute(
            delete(VaultEntry).where(VaultEntry.user_id == user_id)
        )
        self._session.commit()
        return result.rowcount or 0

    def list_users(self) -> list[str]:
        """Return all user IDs that have data in this store."""
        user_ids = self._session.scalars(select(VaultEntry.user_id).distinct()).all()
        return sorted(user_ids)

    def get_user_data(self, user_id: str) -> list[dict]:
        """Return masked token data for ``user_id`` (never raw PII)."""
        rows = self._session.execute(
            select(VaultEntry.token, VaultEntry.kind).where(
                VaultEntry.user_id == user_id
            )
        ).all()
        return [
            {
                "id": f"vault:{token}",
                "masked_text": token,
                "kind": kind,
                "metadata": {"store": "vault"},
            }
            for token, kind in rows
        ]

    def erase(self, user_id: str) -> ErasureReceipt:
        """Erase ``user_id``'s data from this store.

        Returns a receipt describing what was deleted. Vault data has no
        legal retention requirement beyond the user's erasure request.
        """
        user_data = self.get_user_data(user_id)
        self.delete_user(user_id)

        deleted_descriptions = [f"vault:{item['id'].split(':', 1)[1]}" for item in user_data]

        return ErasureReceipt(
            deleted=deleted_descriptions,
            retained=[],
        )
